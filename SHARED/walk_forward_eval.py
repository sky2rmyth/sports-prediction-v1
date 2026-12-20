"""Chronological pregame evaluation helper; model instances remain sport-specific."""
from __future__ import annotations

import csv
import gzip
import json
import math
import pickle
from pathlib import Path
from typing import Type


def load_games(path: str) -> list[dict]:
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        required = {"date", "home_team", "away_team", "home_score", "away_score"}
        fields = set(reader.fieldnames or [])
        rows = list(reader)
    # NBA archive uses stable league team IDs; football/CBA archives use display names.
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
                     seed: int = 20261220) -> dict:
    if not 0.5 <= warmup_fraction < 0.95:
        raise ValueError("warmup_fraction must be between 0.5 and 0.95")
    rows = load_games(input_path)
    warmup = max(100, int(len(rows) * warmup_fraction))
    if len(rows) - warmup < 50:
        raise ValueError("need at least 50 chronological holdout games")
    train_rows, test_rows = rows[:warmup], rows[warmup:]
    model = model_class().fit(train_rows)

    probs_and_labels = []
    score_abs_errors = []
    for i, game in enumerate(test_rows):
        prediction = model.predict(
            str(game["home_team"]), str(game["away_team"]),
            simulations=simulations, seed=seed + i,
        )
        probs = prediction["probabilities"]
        # Tie is not a final NBA/CBA result under normal overtime rules; retain it only if model emits it.
        actual = _class(game, sport)
        if actual not in probs:
            probs = dict(probs)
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
        probs_and_labels.append((probs, actual))
        # Only after the forecast is scored is this completed game allowed to update the model.
        model.fit([game])

    metrics = _metrics(probs_and_labels)
    metrics["score_mae_per_team"] = sum(score_abs_errors) / len(score_abs_errors)
    final_model = model_class().fit(rows)
    Path(model_path).parent.mkdir(parents=True, exist_ok=True)
    with open(model_path, "wb") as stream:
        pickle.dump(final_model, stream, protocol=pickle.HIGHEST_PROTOCOL)
    report = {
        "sport": sport,
        "validation": "chronological expanding walk-forward; each test prediction precedes that game's update",
        "input": input_path,
        "total_completed_games": len(rows),
        "initial_training_games": len(train_rows),
        "out_of_sample_games": len(test_rows),
        "training_date_range": [train_rows[0]["date"], train_rows[-1]["date"]],
        "test_date_range": [test_rows[0]["date"], test_rows[-1]["date"]],
        "simulation_iterations_per_game": simulations,
        "metrics": metrics,
        "markets": "not evaluated: no verified historical pregame spread/total lines were joined to every game",
        "final_model_games": final_model.trained_games,
        "final_model_path": model_path,
    }
    Path(report_path).parent.mkdir(parents=True, exist_ok=True)
    Path(report_path).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report
