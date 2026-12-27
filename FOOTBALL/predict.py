"""Load the trained football candidate and produce a pregame forecast."""
from __future__ import annotations
import argparse
import json
import pickle
from pathlib import Path
from SHARED.prediction_archive import archive_forecast
from SHARED.market_calibration import apply_market_calibration
from SHARED.market_validation import forecast_quality_gate
from FOOTBALL.model import FootballPregameModel
from FOOTBALL.team_aliases import resolve_team

DEFAULT_MODEL = Path(__file__).resolve().parents[1] / "artifacts" / "FOOTBALL" / "model.pkl"


def load_model(path: Path) -> FootballPregameModel:
    with path.open("rb") as stream:
        model = pickle.load(stream)
    if not isinstance(model, FootballPregameModel) or model.trained_games < 100:
        raise ValueError("football model artifact is missing, invalid, or insufficiently trained")
    return model


def _conditional_directional_probabilities(positive: float, negative: float) -> tuple[float | None, float | None]:
    """Return decisive win probabilities, excluding pushes from the denominator."""
    decisive_mass = float(positive) + float(negative)
    if decisive_mass <= 0.0:
        return None, None
    return float(positive) / decisive_mass, float(negative) / decisive_mass


def add_recommendations(result: dict) -> dict:
    result = apply_market_calibration(result)
    probs = result["probabilities"]
    recommendations = {
        "1X2": max(probs, key=probs.get).upper(),
        "1X2_probability": max(probs.values()),
    }
    markets = result.get("markets", {})
    if "asian_handicap_home" in markets:
        ah = markets["asian_handicap_home"]
        home_positive = float(ah.get("full_win", 0.0)) + float(ah.get("half_win", 0.0))
        away_positive = float(ah.get("full_loss", 0.0)) + float(ah.get("half_loss", 0.0))
        home_p, away_p = _conditional_directional_probabilities(home_positive, away_positive)
        recommendations["asian_handicap"] = (
            "HOME" if home_positive > away_positive else
            "AWAY" if away_positive > home_positive else
            "UNAVAILABLE" if home_p is None else "HOME"
        )
        recommendations["asian_handicap_home_conditional_win_probability"] = home_p
        recommendations["asian_handicap_away_conditional_win_probability"] = away_p
        recommendations["asian_handicap_positive_settlement_probability"] = max(home_positive, away_positive)
        recommendations["asian_handicap_push_probability"] = float(ah.get("push", 0.0))
    if "total" in markets:
        total = markets["total"]
        over_positive = float(total.get("full_win", 0.0)) + float(total.get("half_win", 0.0))
        under_positive = float(total.get("full_loss", 0.0)) + float(total.get("half_loss", 0.0))
        over_p, under_p = _conditional_directional_probabilities(over_positive, under_positive)
        recommendations["total_goals"] = (
            "OVER" if over_positive > under_positive else
            "UNDER" if under_positive > over_positive else
            "UNAVAILABLE" if over_p is None else "OVER"
        )
        recommendations["total_over_conditional_win_probability"] = over_p
        recommendations["total_under_conditional_win_probability"] = under_p
        recommendations["total_positive_settlement_probability"] = max(over_positive, under_positive)
        recommendations["total_push_probability"] = float(total.get("push", 0.0))
    result["recommendations"] = recommendations
    return result


def main() -> None:
    p = argparse.ArgumentParser(description="Football pregame prediction")
    p.add_argument("--home-team", required=True)
    p.add_argument("--away-team", required=True)
    p.add_argument("--asian-handicap-home", type=float, default=None,
                   help="Home team's signed Asian handicap, e.g. -0.75")
    p.add_argument("--source-raw-home-line", type=float, default=None,
                   help="Unnormalized source line; requires --source-line-convention")
    p.add_argument("--source-line-convention", choices=("home_signed", "favorite_signed"), default=None,
                   help="Explicit source sign convention; never inferred")
    p.add_argument("--company-home-lines", type=float, nargs="+", default=None,
                   help="At least three bookmaker home-perspective lines for consensus validation")
    p.add_argument("--total-line", type=float, default=None,
                   help="Actual match total-goals line")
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
    market_validation = None
    if (a.asian_handicap_home is not None or a.source_raw_home_line is not None
            or a.source_line_convention is not None or a.company_home_lines is not None):
        market_validation = forecast_quality_gate(
            home_team=a.home_team, away_team=a.away_team,
            home_signed_line=a.asian_handicap_home,
            source_raw_line=a.source_raw_home_line,
            source_convention=a.source_line_convention,
            company_lines=a.company_home_lines,
            require_market_evidence=(a.asian_handicap_home is not None),
        )
    model = load_model(a.model)
    home_team = resolve_team(model, a.home_team)
    away_team = resolve_team(model, a.away_team)
    result = model.predict(
        home_team, away_team, asian_handicap_home=a.asian_handicap_home,
        total_line=a.total_line, simulations=a.simulations, seed=a.seed)
    result = add_recommendations(result)
    if market_validation is not None:
        result["market_validation"] = market_validation
    result["model_status"] = "CANDIDATE"
    result["artifact_path"] = str(a.model)
    if not a.no_archive:
        archive_root = Path(__file__).resolve().parents[1] / "historical_archive" / "predictions"
        result["archive"] = archive_forecast(
            archive_root, sport="FOOTBALL", competition=a.competition,
            home_team=a.home_team, away_team=a.away_team, result=result,
            event_id=a.event_id, source_url=a.source_url, kickoff=a.kickoff,
            source_captured_at=a.source_captured_at,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
