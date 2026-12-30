"""Load the trained CBA-V1 candidate and produce a pregame forecast."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from SHARED.prediction_archive import archive_forecast
from SHARED.market_calibration import apply_market_calibration
from SHARED.market_validation import forecast_quality_gate, validate_basketball_probability_consistency
from CBA.model import CBAPregameModel
from CBA.team_aliases import resolve_team

DEFAULT_MODEL = Path(__file__).resolve().parents[1] / "artifacts" / "CBA" / "model.json"


def load_model(path: Path) -> CBAPregameModel:
    payload = json.loads(path.read_text(encoding="utf-8"))
    model = CBAPregameModel.from_dict(payload)
    if model.trained_games < 4000:
        raise ValueError(f"model has insufficient training history: {model.trained_games}")
    return model


def add_recommendations(result: dict, page_markets: dict | None = None) -> dict:
    """Separate model lean from a price-qualified market decision.

    A probability above 50% alone is not a betting edge: it ignores the
    offered price and bookmaker margin. Keep the model's directional lean
    visible, but do not label it a playable recommendation without paired
    current odds.
    """
    result = apply_market_calibration(result)
    # Shared calibration keeps a pre-calibration snapshot. Preserve the model's
    # true raw Monte Carlo total probability instead of relabeling the
    # already-shrunk probability as raw in the public market payload.
    baseline_total = result.get("baseline_markets", {}).get("total")
    current_total = result.get("markets", {}).get("total")
    if baseline_total is not None and current_total is not None:
        current_total["raw_over"] = baseline_total.get("raw_over", current_total.get("raw_over"))
    result["market_integrity"] = validate_basketball_probability_consistency(result)
    probs = result["probabilities"]
    recommendations = {
        "winner": "HOME" if probs["home_win"] >= 0.5 else "AWAY",
        "winner_probability": max(probs["home_win"], probs["away_win"]),
    }
    markets = result.get("markets", {})
    if "home_handicap" in markets:
        p_home = float(markets["home_handicap"]["home_cover"])
        recommendations["handicap_lean"] = "HOME" if p_home >= 0.5 else "AWAY"
        recommendations["handicap_lean_probability"] = max(p_home, 1.0-p_home)
        recommendations["handicap"] = "NO_PRICE_EVALUATION" if page_markets is not None else "NO_PAIRED_ODDS"
    if "total" in markets:
        p_over = float(markets["total"]["over"])
        recommendations["total_lean"] = "OVER" if p_over >= 0.5 else "UNDER"
        recommendations["total_lean_probability"] = max(p_over, 1.0-p_over)
        recommendations["total"] = "NO_PRICE_EVALUATION" if page_markets is not None else "NO_PAIRED_ODDS"
    result["recommendations"] = recommendations
    result["recommendation_policy"] = (
        "model_direction_is_reported_as_lean; spread_and_total_are_not_playable "
        "until paired current prices are evaluated with price-adjusted expected-value checks"
    )
    return result


def main() -> None:
    p = argparse.ArgumentParser(description="CBA-V1 pregame prediction")
    p.add_argument("--home-team", required=True)
    p.add_argument("--away-team", required=True)
    p.add_argument("--home-spread", type=float, default=None,
                   help="Home team signed handicap line, e.g. -4.5")
    p.add_argument("--source-raw-home-line", type=float, default=None,
                   help="Unnormalized source line; requires --source-line-convention")
    p.add_argument("--source-line-convention", choices=("home_signed", "favorite_signed"), default=None,
                   help="Explicit source sign convention; never inferred")
    p.add_argument("--total-line", type=float, default=None)
    p.add_argument("--simulations", type=int, default=20000)
    p.add_argument("--seed", type=int, default=20261220)
    p.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    p.add_argument("--competition", default="UNSPECIFIED")
    p.add_argument("--event-id", default=None)
    p.add_argument("--source-url", default=None)
    p.add_argument("--kickoff", default=None)
    p.add_argument("--source-captured-at", default=None)
    p.add_argument("--no-archive", action="store_true", help="Print forecast without writing a match record")
    a = p.parse_args()
    if a.source_raw_home_line is not None or a.source_line_convention is not None:
        forecast_quality_gate(
            home_team=a.home_team, away_team=a.away_team,
            home_signed_line=a.home_spread,
            source_raw_line=a.source_raw_home_line,
            source_convention=a.source_line_convention,
        )
    model = load_model(a.model)
    home_team = resolve_team(model, a.home_team)
    away_team = resolve_team(model, a.away_team)
    result = model.predict(home_team, away_team,
                           home_spread=a.home_spread,
                           total_line=a.total_line,
                           simulations=a.simulations, seed=a.seed)
    result = add_recommendations(result)
    result["model_status"] = "CANDIDATE"
    result["artifact_path"] = str(a.model)
    if not a.no_archive:
        archive_root = Path(__file__).resolve().parents[1] / "historical_archive" / "predictions"
        result["archive"] = archive_forecast(
            archive_root, sport="CBA", competition=a.competition,
            home_team=a.home_team, away_team=a.away_team, result=result,
            event_id=a.event_id, source_url=a.source_url, kickoff=a.kickoff,
            source_captured_at=a.source_captured_at,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
