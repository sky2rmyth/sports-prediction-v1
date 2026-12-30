"""Rebuild the football production artifact on the refreshed full corpus.

This is a data-only refresh: it preserves the currently deployed model
hyperparameters. Tuned alternatives are not promoted unless their separate
paired outer-holdout gates pass.
"""
from __future__ import annotations

import argparse
import json
import pickle
from pathlib import Path

from FOOTBALL.model import FootballPregameModel
from SHARED.walk_forward_eval import load_games

PARAMETERS = (
    "home_advantage_log", "ewma_alpha", "dc_rho",
    "probability_temperature", "max_goals", "goal_dispersion",
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--production-model", required=True)
    parser.add_argument("--output-model", required=True)
    parser.add_argument("--report", required=True)
    args = parser.parse_args()

    with open(args.production_model, "rb") as stream:
        old_model = pickle.load(stream)
    params = {name: getattr(old_model, name) for name in PARAMETERS}
    games = load_games(args.input)
    if len(games) < 20000:
        raise ValueError(f"refreshed football corpus too small: {len(games)}")

    refreshed = FootballPregameModel(**params).fit(games)
    if refreshed.trained_games != len(games):
        raise ValueError(
            f"training count mismatch: model={refreshed.trained_games}, corpus={len(games)}"
        )
    actual_params = {name: getattr(refreshed, name) for name in PARAMETERS}
    if actual_params != params:
        raise ValueError("football production hyperparameters changed during data-only refresh")

    output = Path(args.output_model)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("wb") as stream:
        pickle.dump(refreshed, stream, protocol=pickle.HIGHEST_PROTOCOL)

    first = games[-1]
    smoke = refreshed.predict(
        str(first["home_team"]), str(first["away_team"]),
        simulations=1000, seed=20261230,
    )
    if smoke["simulation"]["iterations"] != 1000:
        raise ValueError("football production refresh Monte Carlo smoke test failed")
    report = {
        "status": "DATA_REFRESH_ONLY_PRODUCTION_MODEL",
        "parameters_changed": False,
        "production_hyperparameters_preserved": params,
        "old_production_trained_games": int(old_model.trained_games),
        "new_production_trained_games": int(refreshed.trained_games),
        "training_games": len(games),
        "training_date_range": [games[0]["date"], games[-1]["date"]],
        "incremental_training_count_vs_old_artifact": int(refreshed.trained_games - old_model.trained_games),
        "monte_carlo_smoke_test_iterations": smoke["simulation"]["iterations"],
        "output_model": str(output),
        "policy": "The tuned candidate failed the independent outer holdout; keep production hyperparameters unchanged and rebuild the production state from the deduplicated refreshed corpus."
    }
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
