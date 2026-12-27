"""Chronological pregame evaluation helper; model instances remain sport-specific."""
from __future__ import annotations

import csv
import gzip
import json
import math
import pickle
from itertools import groupby
from pathlib import Path
from typing import Type


def load_games(path: str) -> list[dict]:
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        required = {"date", "home_team", "away_team", "home_score", "away_score"}
        fields = set(reader.fieldnames or [])
        rows = list(reader)
    # NBA archive uses stable league team IDs; football/CBA archives use display names or IDs.
    for row in rows:
        if "home_team" not in row and "home_team_id" in row:
            row["home_team"] = row["home_team_id"]
        if "away_team" not in row and "away_team_id" in row:
            row["away_team"] = row["away_team_id"]
    missing = required.difference(set(rows[0].keys()) if rows else fields)
    if missing:
        raise ValueError(f"dataset missing columns: {sorted(missing)}")
    for n, row in enumerate(rows, start=2):
        if not all(row.get(k) for k in ("date", "home_team", "away_team")):
            raise ValueError(f"row {n}: missing date or team")
        if row["home_team"] == row["away_team"]:
            raise ValueError(f"row {n}: home and away team are identical")
        row["home_score"] = float(row["home_score"])
        row["away_score"] = float(row["away_score"])
        if row["home_score"] < 0 or row["away_score"] < 0:
            raise ValueError(f"row {n}: negative score")
    rows.sort(key=lambda x: (x["date"], x["home_team"], x["away_team"]))
    if not rows:
        raise ValueError("dataset is empty")
    return rows


def _class(row: dict, sport: str) -> str:
    h, a = row["home_score"], row["away_score"]
    if h > a:
        return "home_win"
    if h < a:
        return "away_win"
    return "draw" if sport == "FOOTBALL" else "tie"


def _metrics(prob_rows: list[tuple[dict, str]]) -> dict:
    if not prob_rows:
        raise ValueError("no out-of-sample predictions were generated")
    keys = sorted({k for probs, _ in prob_rows for k in probs})
    brier = 0.0
    logloss = 0.0
    correct = 0
    confidences = []
    for probs, actual in prob_rows:
        total = sum(float(probs.get(k, 0.0)) for k in keys)
        if not 0.999 <= total <= 1.001:
            raise ValueError(f"probability sum outside tolerance: {total}")
        brier += sum((float(probs.get(k, 0.0)) - (1.0 if k == actual else 0.0)) ** 2 for k in keys)
        logloss -= math.log(max(1e-15, float(probs.get(actual, 0.0))))
        predicted = max(keys, key=lambda k: probs.get(k, 0.0))
        correct += predicted == actual
        confidences.append((max(probs.values()), predicted == actual))
    ece = 0.0
    for bin_no in range(10):
        bucket = [x for x in confidences if min(9, int(x[0] * 10)) == bin_no]
        if bucket:
            avg_conf = sum(x[0] for x in bucket) / len(bucket)
            avg_acc = sum(1.0 if x[1] else 0.0 for x in bucket) / len(bucket)
            ece += len(bucket) / len(confidences) * abs(avg_conf - avg_acc)
    n = len(prob_rows)
    return {
        "games": n,
        "accuracy": correct / n,
        "multiclass_brier": brier / n,
        "multiclass_log_loss": logloss / n,
        "expected_calibration_error_10_bins": ece,
    }


def run_walk_forward(*, sport: str, model_class: Type, input_path: str,
                     report_path: str, model_path: str,
                     warmup_fraction: float = 0.70,
                     simulations: int = 1000,
                     seed: int = 20261220,
                     model_kwargs: dict | None = None) -> dict:
    if not 0.5 <= warmup_fraction < 0.95:
        raise ValueError("warmup_fraction must be between 0.5 and 0.95")
    rows = load_games(input_path)
    warmup_index = max(100, int(len(rows) * warmup_fraction))
    if warmup_index >= len(rows) - 50:
        raise ValueError("need at least 50 chronological holdout games")
    # Split only on whole calendar dates; no match on a date can train another match on that same date.
    cutoff_date = rows[warmup_index]["date"]
    train_rows = [g for g in rows if g["date"] < cutoff_date]
    test_rows = [g for g in rows if g["date"] >= cutoff_date]
    if len(train_rows) < 100 or len(test_rows) < 50:
        raise ValueError("insufficient train/test games after date-grouped split")

    model_kwargs = dict(model_kwargs or {})
    model = model_class(**model_kwargs).fit(train_rows)
    model_probs_and_labels = []
    score_abs_errors = []
    football_score_log_losses = []
    football_score_log_loss_games = 0
    simulation_iterations = []
    simulation_methods = set()
    # A whole date is forecast from the same pre-date state, then that date is added to training.
    for date, day_iter in groupby(test_rows, key=lambda x: x["date"]):
        day_games = list(day_iter)
        day_updates = []
        for game in day_games:
            if sport in ("NBA", "CBA"):
                prediction = model.predict(
                    str(game["home_team"]), str(game["away_team"]),
                    simulations=simulations, seed=seed + len(model_probs_and_labels),
                    exact_probabilities=False,
                )
            else:
                prediction = model.predict(
                    str(game["home_team"]), str(game["away_team"]),
                    simulations=simulations, seed=seed + len(model_probs_and_labels),
                    exact_only=False,
                )
            probs = dict(prediction["probabilities"])
            sim = prediction.get("simulation", {})
            simulation_iterations.append(int(sim.get("iterations", 0)))
            simulation_methods.add(str(sim.get("method", "missing")))
            actual = _class(game, sport)
            if actual not in probs:
                probs[actual] = 0.0
            if sport in ("NBA", "CBA"):
                score_abs_errors.extend([
                    abs(float(prediction["projected_home_score"]) - game["home_score"]),
                    abs(float(prediction["projected_away_score"]) - game["away_score"]),
                ])
            else:
                score_abs_errors.extend([
                    abs(float(prediction["expected_home_goals"]) - game["home_score"]),
                    abs(float(prediction["expected_away_goals"]) - game["away_score"]),
                ])
                matrix = prediction.get("score_matrix", [])
                actual_home, actual_away = int(game["home_score"]), int(game["away_score"])
                if actual_home < len(matrix) and actual_away < len(matrix[actual_home]):
                    probability = max(1e-12, float(matrix[actual_home][actual_away]))
                    football_score_log_losses.append(-math.log(probability))
                    football_score_log_loss_games += 1
            model_probs_and_labels.append((probs, actual))
            day_updates.append(game)
        model.fit(day_updates)

    if len(simulation_iterations) != len(test_rows) or any(n != simulations for n in simulation_iterations):
        raise RuntimeError(
            f"{sport}: Monte Carlo verification failed; expected {simulations} iterations "
            f"for each of {len(test_rows)} games, got {len(simulation_iterations)} games "
            f"and {sum(simulation_iterations)} total iterations"
        )
    model_metrics = _metrics(model_probs_and_labels)
    model_metrics["score_mae_per_team"] = sum(score_abs_errors) / len(score_abs_errors)
    if sport == "FOOTBALL":
        model_metrics["exact_score_log_loss"] = (
            sum(football_score_log_losses) / len(football_score_log_losses)
            if football_score_log_losses else None
        )
        model_metrics["exact_score_log_loss_games"] = football_score_log_loss_games
        model_metrics["exact_score_log_loss_coverage"] = football_score_log_loss_games / len(test_rows)

    # Fixed prior baseline from the training period, not a market benchmark.
    classes = sorted({k for probs, _ in model_probs_and_labels for k in probs})
    train_counts = {k: sum(1 for g in train_rows if _class(g, sport) == k) for k in classes}
    base_probs = {k: train_counts[k] / len(train_rows) for k in classes}
    base_rows = [(base_probs, actual) for _, actual in model_probs_and_labels]
    baseline_metrics = _metrics(base_rows)
    baseline_metrics["majority_class"] = max(classes, key=lambda k: base_probs[k])
    baseline_metrics["score_mae_per_team"] = (
        sum(abs((sum(g["home_score"] for g in train_rows) / len(train_rows)) - g["home_score"])
            + abs((sum(g["away_score"] for g in train_rows) / len(train_rows)) - g["away_score"])
            for g in test_rows) / (2 * len(test_rows))
    )

    final_model = model_class(**model_kwargs).fit(rows)
    Path(model_path).parent.mkdir(parents=True, exist_ok=True)
    with open(model_path, "wb") as stream:
        pickle.dump(final_model, stream, protocol=pickle.HIGHEST_PROTOCOL)
    report = {
        "sport": sport,
        "validation": "date-grouped expanding walk-forward; all matches on a date are forecast before any same-date result updates the model",
        "input": input_path,
        "total_completed_games": len(rows),
        "initial_training_games": len(train_rows),
        "out_of_sample_games": len(test_rows),
        "training_date_range": [train_rows[0]["date"], train_rows[-1]["date"]],
        "test_date_range": [test_rows[0]["date"], test_rows[-1]["date"]],
        "monte_carlo_iterations_per_game": simulations,
        "simulation_games_with_nonzero_iterations": sum(x > 0 for x in simulation_iterations),
        "simulation_iterations_total": sum(simulation_iterations),
        "simulation_methods": sorted(simulation_methods),
        "probability_method": {
            "NBA": "analytic_normal_marginals",
            "CBA": "analytic_normal_marginals",
            "FOOTBALL": "exact_poisson_score_matrix",
        }[sport],
        "model_metrics": model_metrics,
        "fixed_training_prior_baseline": baseline_metrics,
        "markets": "not evaluated: no verified historical pregame spread/total lines were joined to every game",
        "model_parameters": model_kwargs,
        "final_model_games": final_model.trained_games,
        "final_model_path": model_path,
    }
    Path(report_path).parent.mkdir(parents=True, exist_ok=True)
    Path(report_path).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report
