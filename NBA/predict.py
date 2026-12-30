"""Load the trained NBA candidate and produce a pregame forecast."""
from __future__ import annotations
import argparse
import json
import pickle
from pathlib import Path
from SHARED.prediction_archive import archive_forecast
from SHARED.market_calibration import apply_market_calibration
from SHARED.market_validation import forecast_quality_gate, validate_basketball_probability_consistency
from NBA.model import NBAPregameModel
from NBA.team_aliases import resolve_team
from NBA.score_residual_shadow import CANDIDATE as SCORE_RESIDUAL_CANDIDATE, forecast_pair as score_residual_forecast_pair

DEFAULT_MODEL = Path(__file__).resolve().parents[1] / "artifacts" / "NBA" / "model.pkl"


def load_model(path: Path) -> NBAPregameModel:
    with path.open("rb") as stream:
        model = pickle.load(stream)
    if not isinstance(model, NBAPregameModel) or model.trained_games < 100:
        raise ValueError("NBA model artifact is missing, invalid, or insufficiently trained")
    return model


def apply_score_residual_candidate(result: dict, candidate: dict) -> dict:
    """Apply an explicitly selected shadow residual forecast to a validation output."""
    forecasts = candidate.get("forecasts", {})
    selected = forecasts.get("candidate")
    if not selected:
        raise ValueError("score residual candidate forecast is missing")
    if int(selected.get("simulation", {}).get("iterations", 0)) < 1000:
        raise ValueError("candidate forecast must include at least 1000 Monte Carlo iterations")
    out = dict(result)
    for key in ("projected_home_score", "projected_away_score", "projected_total",
                "projected_home_margin", "probabilities", "markets", "simulation"):
        if key in selected:
            out[key] = selected[key]
    empirical = selected["simulation"].get("empirical", {})
    analytic = {
        "home_win": selected["probabilities"]["home_win"],
        "home_cover": selected.get("markets", {}).get("home_handicap", {}).get("home_cover"),
        "over": selected.get("markets", {}).get("total", {}).get("over"),
    }
    out["probability_diagnostics"] = {
        "final_probability_source": "candidate_adjusted_analytic_normal_marginals",
        "monte_carlo_empirical": empirical,
        "analytic_reference": analytic,
        "absolute_delta": {
            key: abs(float(empirical[key]) - float(value))
            for key, value in analytic.items()
            if value is not None and empirical.get(key) is not None
        },
    }
    out["score_residual_candidate"] = {
        "status": "CANDIDATE_VALIDATION_ONLY",
        "offsets": candidate.get("candidate_offsets"),
        "simulation_iterations": selected["simulation"]["iterations"],
    }
    out["model_status"] = "CANDIDATE_VALIDATION_ONLY"
    return out


def add_recommendations(result: dict, page_markets: dict | None = None) -> dict:
    """Separate model lean from a price-qualified market decision.

    A probability above 50% alone is not a betting edge: it ignores the
    offered price and bookmaker margin. Keep the model's directional lean
    visible, but do not label it a playable recommendation without paired
    current odds.
    """
    result = apply_market_calibration(result)
    diagnostics = result.get("probability_diagnostics")
    if isinstance(diagnostics, dict):
        markets_now = result.get("markets", {})
        reference = {
            "home_win": result["probabilities"]["home_win"],
            "home_cover": markets_now.get("home_handicap", {}).get("home_cover"),
            "over": markets_now.get("total", {}).get("over"),
        }
        empirical = diagnostics.get("monte_carlo_empirical") or {}
        diagnostics["analytic_reference"] = reference
        diagnostics["absolute_delta"] = {
            key: abs(float(empirical[key]) - float(value))
            for key, value in reference.items()
            if value is not None and empirical.get(key) is not None
        }
        source = str(diagnostics.get("final_probability_source", "analytic_normal_marginals"))
        if result.get("model_status") == "CANDIDATE_VALIDATION_ONLY":
            source += "_after_market_calibration"
        diagnostics["final_probability_source"] = source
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
    p = argparse.ArgumentParser(description="NBA pregame prediction")
    p.add_argument("--home-team", required=True)
    p.add_argument("--away-team", required=True)
    p.add_argument("--home-spread", type=float, default=None,
                   help="Home team's signed handicap line, e.g. -4.5")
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
    p.add_argument("--use-score-residual-candidate", action="store_true",
                   help="Use the shadow residual candidate for an isolated validation forecast; never enable by default")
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
    result = model.predict(
        home_team, away_team, home_spread=a.home_spread,
        total_line=a.total_line, simulations=a.simulations, seed=a.seed)
    # Shadow candidate runs alongside the official forecast. It is deliberately
    # excluded from recommendation selection and Telegram/publishing decisions.
    shadow_pair = score_residual_forecast_pair(
        model, home_team, away_team, home_spread=a.home_spread,
        total_line=a.total_line, simulations=1000, seed=a.seed + 1,
        offsets=SCORE_RESIDUAL_CANDIDATE)
    result["score_residual_shadow"] = {
        "status": "SHADOW_ONLY",
        "candidate_published": False,
        "official_forecast_source": "baseline_only",
        "production_artifact_modified": False,
        "candidate_offsets": SCORE_RESIDUAL_CANDIDATE,
        "monte_carlo_iterations": 1000,
        "forecasts": shadow_pair,
    }
    if a.use_score_residual_candidate:
        if not a.no_archive:
            raise ValueError("--use-score-residual-candidate requires --no-archive; validation forecasts must not enter production archives")
        validation_pair = score_residual_forecast_pair(
            model, home_team, away_team, home_spread=a.home_spread,
            total_line=a.total_line, simulations=a.simulations, seed=a.seed + 2,
            offsets=SCORE_RESIDUAL_CANDIDATE)
        result = apply_score_residual_candidate(result, {
            "forecasts": validation_pair,
            "candidate_offsets": SCORE_RESIDUAL_CANDIDATE,
        })
    result = add_recommendations(result)
    if not a.use_score_residual_candidate:
        result["model_status"] = "CANDIDATE"
    result["artifact_path"] = str(a.model)
    if not a.no_archive:
        archive_root = Path(__file__).resolve().parents[1] / "historical_archive" / "predictions"
        result["archive"] = archive_forecast(
            archive_root, sport="NBA", competition=a.competition,
            home_team=a.home_team, away_team=a.away_team, result=result,
            event_id=a.event_id, source_url=a.source_url, kickoff=a.kickoff,
            source_captured_at=a.source_captured_at,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
