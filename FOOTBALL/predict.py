"""Load the trained football candidate and produce a pregame forecast."""
from __future__ import annotations
import argparse
import json
import pickle
from pathlib import Path
from SHARED.prediction_archive import archive_forecast
from SHARED.market_calibration import apply_market_calibration
from FOOTBALL.model import FootballPregameModel
from FOOTBALL.team_aliases import resolve_team

DEFAULT_MODEL = Path(__file__).resolve().parents[1] / "artifacts" / "FOOTBALL" / "model.pkl"


def load_model(path: Path) -> FootballPregameModel:
    with path.open("rb") as stream:
        model = pickle.load(stream)
    if not isinstance(model, FootballPregameModel) or model.trained_games < 100:
        raise ValueError("football model artifact is missing, invalid, or insufficiently trained")
    return model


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
        home_positive = ah["full_win"] + ah["half_win"]
        away_positive = ah["full_loss"] + ah["half_loss"]
        recommendations["asian_handicap"] = "HOME" if home_positive >= away_positive else "AWAY"
        recommendations["asian_handicap_positive_settlement_probability"] = max(home_positive, away_positive)
    if "total" in markets:
        total = markets["total"]
        over_positive = total["full_win"] + total["half_win"]
        under_positive = total["full_loss"] + total["half_loss"]
        recommendations["total_goals"] = "OVER" if over_positive >= under_positive else "UNDER"
        recommendations["total_positive_settlement_probability"] = max(over_positive, under_positive)
    result["recommendations"] = recommendations
    return result


def main() -> None:
    p = argparse.ArgumentParser(description="Football pregame prediction")
    p.add_argument("--home-team", required=True)
    p.add_argument("--away-team", required=True)
    p.add_argument("--asian-handicap-home", type=float, default=None,
                   help="Home team's signed Asian handicap, e.g. -0.75")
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
    model = load_model(a.model)
    home_team = resolve_team(model, a.home_team)
    away_team = resolve_team(model, a.away_team)
    result = model.predict(
        home_team, away_team, asian_handicap_home=a.asian_handicap_home,
        total_line=a.total_line, simulations=a.simulations, seed=a.seed)
    result = add_recommendations(result)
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
