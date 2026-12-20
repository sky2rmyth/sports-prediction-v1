"""Load the trained football candidate and produce a pregame forecast."""
from __future__ import annotations
import argparse
import json
import pickle
from pathlib import Path
from FOOTBALL.model import FootballPregameModel

DEFAULT_MODEL = Path(__file__).resolve().parents[1] / "artifacts" / "FOOTBALL" / "model.pkl"

def load_model(path: Path) -> FootballPregameModel:
    with path.open("rb") as stream:
        model = pickle.load(stream)
    if not isinstance(model, FootballPregameModel) or model.trained_games < 100:
        raise ValueError("football model artifact is missing, invalid, or insufficiently trained")
    return model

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
    a = p.parse_args()
    result = load_model(a.model).predict(
        a.home_team, a.away_team, asian_handicap_home=a.asian_handicap_home,
        total_line=a.total_line, simulations=a.simulations, seed=a.seed)
    result["model_status"] = "CANDIDATE"
    result["artifact_path"] = str(a.model)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
