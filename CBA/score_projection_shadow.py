"""CBA score-projection shadow candidate.

The candidate is evaluated alongside production for score projections only.
Its winner/handicap/total probabilities are retained for diagnostics and must
never drive recommendations or notifications.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from CBA.model import CBAPregameModel

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CANDIDATE_MODEL = (
    ROOT / "artifacts" / "CBA" / "candidates" / "season_2026_27"
    / "score_candidate_model.json"
)
PARAMETER_KEYS = (
    "home_advantage", "score_bias_alpha", "ewma_alpha",
    "residual_alpha", "elo_margin_factor",
)


def describe_candidate(model: CBAPregameModel) -> dict:
    return {key: float(getattr(model, key)) for key in PARAMETER_KEYS}


def load_candidate_model(path: str | Path = DEFAULT_CANDIDATE_MODEL) -> CBAPregameModel:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    model = CBAPregameModel.from_dict(payload)
    if model.trained_games < 4000:
        raise ValueError(f"CBA shadow candidate has insufficient history: {model.trained_games}")
    return model


def _compact(prediction: dict) -> dict:
    return {
        "projected_home_score": prediction["projected_home_score"],
        "projected_away_score": prediction["projected_away_score"],
        "projected_total": prediction["projected_total"],
        "projected_home_margin": prediction["projected_home_margin"],
        "probabilities": prediction["probabilities"],
        "markets": prediction.get("markets", {}),
        "simulation": {
            "iterations": prediction["simulation"]["iterations"],
            "seed": prediction["simulation"]["seed"],
            "method": prediction["simulation"]["method"],
        },
    }


def forecast_pair(production_model: CBAPregameModel,
                  candidate_model: CBAPregameModel,
                  home: str, away: str, *,
                  home_spread: float | None, total_line: float | None,
                  simulations: int = 1000, seed: int = 20261230) -> dict:
    """Run baseline and candidate with common random numbers for paired comparison."""
    pair = {}
    for name, model in (("baseline", production_model), ("candidate", candidate_model)):
        prediction = model.predict(
            home, away, home_spread=home_spread, total_line=total_line,
            simulations=simulations, seed=seed,
        )
        pair[name] = _compact(prediction)
    return pair


def validate_pair(pair: dict, simulations: int) -> None:
    if set(pair) != {"baseline", "candidate"}:
        raise ValueError("CBA shadow pair must contain baseline and candidate")
    for name, prediction in pair.items():
        if prediction["simulation"]["iterations"] != simulations:
            raise ValueError(f"{name}: CBA shadow Monte Carlo iteration mismatch")
        for key in ("projected_home_score", "projected_away_score",
                    "projected_total", "projected_home_margin"):
            value = float(prediction[key])
            if not math.isfinite(value):
                raise ValueError(f"{name}: non-finite {key}")
        if min(prediction["projected_home_score"], prediction["projected_away_score"]) < 65:
            raise ValueError(f"{name}: implausible projected score")
        probs = prediction["probabilities"]
        if any(not 0.0 <= float(probs[key]) <= 1.0 for key in ("home_win", "away_win")):
            raise ValueError(f"{name}: invalid winner probability")
        if abs(float(probs["home_win"]) + float(probs["away_win"]) - 1.0) > 1e-9:
            raise ValueError(f"{name}: winner probabilities do not sum to one")
        markets = prediction.get("markets", {})
        for market, keys in (("home_handicap", ("home_cover", "away_cover")),
                             ("total", ("over", "under"))):
            if market in markets:
                values = [float(markets[market][key]) for key in keys]
                if any(not 0.0 <= value <= 1.0 for value in values):
                    raise ValueError(f"{name}: invalid {market} probability")
                if abs(sum(values) - 1.0) > 1e-9:
                    raise ValueError(f"{name}: {market} probabilities do not sum to one")
