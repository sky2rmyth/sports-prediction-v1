"""Load the trained CBA-V1 candidate and produce a pregame forecast."""
from __future__ import annotations
import argparse, json, pickle
from pathlib import Path

DEFAULT_MODEL = Path(__file__).resolve().parents[1] / "artifacts" / "CBA" / "model.pkl"

def load_model(path: Path):
    with path.open("rb") as stream:
        model = pickle.load(stream)
    from CBA.model import CBAPregameModel
    if not isinstance(model, CBAPregameModel):
        raise TypeError("artifact is not a CBA-V1 model")
    if model.trained_games < 4000:
        raise ValueError(f"model has insufficient training history: {model.trained_games}")
    return model

def main():
    p = argparse.ArgumentParser(description="CBA-V1 pregame prediction")
    p.add_argument("--home-team", required=True)
    p.add_argument("--away-team", required=True)
    p.add_argument("--home-spread", type=float, default=None,
                   help="Home team handicap line, e.g. -4.5")
    p.add_argument("--total-line", type=float, default=None)
    p.add_argument("--simulations", type=int, default=20000)
    p.add_argument("--seed", type=int, default=20261220)
    p.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    a = p.parse_args()
    model = load_model(a.model)
    result = model.predict(a.home_team, a.away_team,
                           home_spread=a.home_spread,
                           total_line=a.total_line,
                           simulations=a.simulations, seed=a.seed)
    result["model_status"] = "CANDIDATE"
    result["artifact_path"] = str(a.model)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
