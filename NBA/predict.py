"""Load the trained NBA candidate and produce a pregame forecast."""
from __future__ import annotations
import argparse
import json
import pickle
from pathlib import Path
from NBA.model import NBAPregameModel

DEFAULT_MODEL = Path(__file__).resolve().parents[1] / "artifacts" / "NBA" / "model.pkl"

def load_model(path: Path) -> NBAPregameModel:
    with path.open("rb") as stream:
        model = pickle.load(stream)
    if not isinstance(model, NBAPregameModel) or model.trained_games < 100:
        raise ValueError("NBA model artifact is missing, invalid, or insufficiently trained")
    return model

def main() -> None:
    p = argparse.ArgumentParser(description="NBA pregame prediction")
    p.add_argument("--home-team", required=True)
    p.add_argument("--away-team", required=True)
    p.add_argument("--home-spread", type=float, default=None,
                   help="Home team's signed handicap line, e.g. -4.5")
    p.add_argument("--total-line", type=float, default=None)
    p.add_argument("--simulations", type=int, default=20000)
    p.add_argument("--seed", type=int, default=20261220)
    p.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    a = p.parse_args()
    result = load_model(a.model).predict(
        a.home_team, a.away_team, home_spread=a.home_spread,
        total_line=a.total_line, simulations=a.simulations, seed=a.seed)
    result["model_status"] = "CANDIDATE"
    result["artifact_path"] = str(a.model)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
