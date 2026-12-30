"""Paired date-grouped holdout comparison of a tuned football candidate vs production."""
from __future__ import annotations

import argparse
import json
import math
import pickle
import random
from collections import defaultdict
from itertools import groupby
from pathlib import Path

from FOOTBALL.model import FootballPregameModel
from SHARED.walk_forward_eval import load_games

CLASSES = ("home_win", "draw", "away_win")
PRODUCTION_HYPERPARAMETERS = (
    "home_advantage_log", "ewma_alpha", "dc_rho",
    "probability_temperature", "max_goals", "goal_dispersion",
    "result_home_bias", "result_draw_bias",
)


def actual_class(game):
    if game["home_score"] > game["away_score"]:
        return "home_win"
    if game["home_score"] < game["away_score"]:
        return "away_win"
    return "draw"


def summarize(rows):
    n = len(rows)
    if not n:
        raise ValueError("empty football holdout")
    correct = 0
    brier = 0.0
    logloss = 0.0
    score_loss = 0.0
    score_loss_n = 0
    score_mae = 0.0
    for row in rows:
        probs = row["probabilities"]
        target = row["actual"]
        predicted = max(CLASSES, key=lambda key: probs[key])
        correct += predicted == target
        brier += sum((probs[k] - (1.0 if k == target else 0.0)) ** 2 for k in CLASSES)
        logloss -= math.log(max(1e-12, probs[target]))
        score_mae += row["score_mae"]
        if row["exact_score_logloss"] is not None:
            score_loss += row["exact_score_logloss"]
            score_loss_n += 1
    return {
        "games": n,
        "accuracy": correct / n,
        "multiclass_brier": brier / n,
        "multiclass_log_loss": logloss / n,
        "exact_score_log_loss": score_loss / score_loss_n if score_loss_n else None,
        "exact_score_log_loss_games": score_loss_n,
        "score_mae_per_team": score_mae / n,
    }


def paired_bootstrap(candidate, baseline, iterations=3000, seed=20261230):
    if len(candidate) != len(baseline) or not candidate:
        raise ValueError("paired bootstrap requires matched non-empty holdout arrays")
    deltas = [float(a) - float(b) for a, b in zip(candidate, baseline)]
    rng = random.Random(seed)
    n = len(deltas)
    means = sorted(
        sum(deltas[rng.randrange(n)] for _ in range(n)) / n
        for _ in range(iterations)
    )
    return {
        "games": n,
        "iterations": iterations,
        "mean_delta_candidate_minus_production": sum(deltas) / n,
        "ci_95": [means[int(iterations * 0.025)],
                  means[min(iterations - 1, int(iterations * 0.975))]],
        "interpretation": "negative favors the tuned candidate; interval excluding zero indicates paired evidence",
    }



def paired_date_cluster_bootstrap(candidate, baseline, dates, iterations=3000, seed=20261230):
    """Resample whole match dates, preserving same-day dependence."""
    if not (len(candidate) == len(baseline) == len(dates)) or not candidate:
        raise ValueError("date-cluster bootstrap requires matched non-empty arrays")
    by_date = defaultdict(list)
    for c_value, b_value, date in zip(candidate, baseline, dates):
        by_date[str(date)].append(float(c_value) - float(b_value))
    date_keys = sorted(by_date)
    rng = random.Random(seed)
    means = []
    for _ in range(iterations):
        sampled = [rng.choice(date_keys) for _ in date_keys]
        values = [delta for date in sampled for delta in by_date[date]]
        means.append(sum(values) / len(values))
    means.sort()
    return {
        "dates": len(date_keys),
        "games": len(candidate),
        "iterations": iterations,
        "mean_delta_candidate_minus_production": sum(
            float(a) - float(b) for a, b in zip(candidate, baseline)
        ) / len(candidate),
        "ci_95": [means[int(iterations * 0.025)],
                  means[min(iterations - 1, int(iterations * 0.975))]],
        "interpretation": "negative favors candidate; whole dates are resampled to preserve same-day dependence",
    }


def diagnostic_slices(candidate_rows, baseline_rows):
    """Report where candidate gains/losses occur by competition and actual outcome."""
    def build(groups):
        output = {}
        for label, c_rows, b_rows in groups:
            if len(c_rows) < 30:
                continue
            cm, bm = summarize(c_rows), summarize(b_rows)
            output[label] = {
                "games": len(c_rows),
                "candidate": cm,
                "production": bm,
                "candidate_minus_production": {
                    key: cm[key] - bm[key]
                    for key in ("accuracy", "multiclass_brier", "multiclass_log_loss",
                                "exact_score_log_loss", "score_mae_per_team")
                    if cm.get(key) is not None and bm.get(key) is not None
                },
            }
        return output

    competitions = sorted({str(row.get("competition") or row.get("source_path") or "UNKNOWN")
                           for row in candidate_rows})
    comp_groups = []
    for competition in competitions:
        comp_groups.append((
            competition,
            [r for r in candidate_rows if str(r.get("competition") or r.get("source_path") or "UNKNOWN") == competition],
            [r for r in baseline_rows if str(r.get("competition") or r.get("source_path") or "UNKNOWN") == competition],
        ))
    outcomes = sorted({str(row["actual"]) for row in candidate_rows})
    outcome_groups = []
    for outcome in outcomes:
        outcome_groups.append((
            outcome,
            [r for r in candidate_rows if r["actual"] == outcome],
            [r for r in baseline_rows if r["actual"] == outcome],
        ))
    return {
        "by_competition_min_30_games": build(comp_groups),
        "by_actual_outcome_min_30_games": build(outcome_groups),
    }

def evaluate_pair(train, test, candidate_params, production_params, simulations):
    candidate = FootballPregameModel(**candidate_params).fit(train)
    baseline = FootballPregameModel(**production_params).fit(train)
    candidate_rows, baseline_rows = [], []
    sim_count = 0
    for date, iterator in groupby(test, key=lambda row: row["date"]):
        day = list(iterator)
        updates = []
        for game in day:
            seed = 20261230 + sim_count
            sim_count += 1
            target = actual_class(game)
            hg, ag = int(game["home_score"]), int(game["away_score"])
            outputs = []
            for model in (candidate, baseline):
                pred = model.predict(
                    str(game["home_team"]), str(game["away_team"]),
                    simulations=simulations, seed=seed, exact_only=False,
                )
                if pred["simulation"]["iterations"] != simulations:
                    raise RuntimeError("football Monte Carlo iteration count mismatch")
                matrix = pred["score_matrix"]
                exact_prob = (
                    float(matrix[hg][ag])
                    if hg < len(matrix) and ag < len(matrix[hg]) else 0.0
                )
                outputs.append({
                    "probabilities": {k: float(pred["probabilities"][k]) for k in CLASSES},
                    "actual": target,
                    "exact_score_logloss": -math.log(max(1e-12, exact_prob)),
                    "score_mae": (
                        abs(float(pred["expected_home_goals"]) - hg)
                        + abs(float(pred["expected_away_goals"]) - ag)
                    ) / 2.0,
                    "date": str(game["date"]),
                    "competition": str(game.get("competition") or game.get("source_path") or "UNKNOWN"),
                })
            candidate_rows.append(outputs[0])
            baseline_rows.append(outputs[1])
            updates.append(game)
        # No same-date result is allowed to update either model before that date's forecasts.
        candidate.fit(updates)
        baseline.fit(updates)

    candidate_metrics = summarize(candidate_rows)
    baseline_metrics = summarize(baseline_rows)
    candidate_winner_losses = [
        -math.log(max(1e-12, row["probabilities"][row["actual"]]))
        for row in candidate_rows
    ]
    baseline_winner_losses = [
        -math.log(max(1e-12, row["probabilities"][row["actual"]]))
        for row in baseline_rows
    ]
    candidate_score_losses = [row["exact_score_logloss"] for row in candidate_rows]
    baseline_score_losses = [row["exact_score_logloss"] for row in baseline_rows]
    candidate_score_mae = [row["score_mae"] for row in candidate_rows]
    baseline_score_mae = [row["score_mae"] for row in baseline_rows]
    dates = [str(row["date"]) for row in candidate_rows]
    winner_bootstrap = paired_date_cluster_bootstrap(
        candidate_winner_losses, baseline_winner_losses, dates, seed=20261230)
    exact_bootstrap = paired_date_cluster_bootstrap(
        candidate_score_losses, baseline_score_losses, dates, seed=20261231)
    score_mae_bootstrap = paired_date_cluster_bootstrap(
        candidate_score_mae, baseline_score_mae, dates, seed=20261232)
    outcome_diagnostics = diagnostic_slices(candidate_rows, baseline_rows)["by_actual_outcome_min_30_games"]
    outcome_log_loss_deltas = {
        outcome: metrics["candidate_minus_production"]["multiclass_log_loss"]
        for outcome, metrics in outcome_diagnostics.items()
    }
    # A global 1X2 gain must not conceal a material regression for any actual
    # result class (home win, draw, away win). This is a promotion safety gate,
    # not a tuning objective, and is evaluated only on the untouched outer holdout.
    gates = {
        "winner_log_loss_ci_upper_below_zero": winner_bootstrap["ci_95"][1] < 0,
        "exact_score_log_loss_ci_upper_below_zero": exact_bootstrap["ci_95"][1] < 0,
        "multiclass_brier_not_worse": candidate_metrics["multiclass_brier"] <= baseline_metrics["multiclass_brier"],
        "score_mae_not_worse": candidate_metrics["score_mae_per_team"] <= baseline_metrics["score_mae_per_team"],
        "each_outcome_log_loss_not_worse": bool(outcome_log_loss_deltas) and all(
            delta <= 0.0 for delta in outcome_log_loss_deltas.values()
        ),
    }
    return {
        "holdout_games": len(test),
        "holdout_date_range": [test[0]["date"], test[-1]["date"]],
        "monte_carlo_iterations_per_model_per_game": simulations,
        "monte_carlo_predictions": sim_count * 2,
        "candidate_metrics": candidate_metrics,
        "production_parameter_baseline_metrics": baseline_metrics,
        "candidate_minus_baseline": {
            key: candidate_metrics[key] - baseline_metrics[key]
            for key in ("accuracy", "multiclass_brier", "multiclass_log_loss",
                        "exact_score_log_loss", "score_mae_per_team")
        },
        "paired_date_cluster_bootstrap_3000": {
            "winner_log_loss": winner_bootstrap,
            "exact_score_log_loss": exact_bootstrap,
            "score_mae_per_team": score_mae_bootstrap,
        },
        "diagnostic_slices": {
            "by_competition_min_30_games": diagnostic_slices(candidate_rows, baseline_rows)["by_competition_min_30_games"],
            "by_actual_outcome_min_30_games": outcome_diagnostics,
        },
        "outcome_log_loss_delta_by_actual_class": outcome_log_loss_deltas,
        "market_validation": {
            "status": "NOT_EVALUATED",
            "reason": "verified historical pregame 1X2, Asian handicap, and total odds are not joined to every holdout fixture",
        },
        "promotion_gates": gates,
        "status": "PROMOTED_CANDIDATE_ELIGIBLE" if all(gates.values()) else "CANDIDATE_ONLY_NOT_PROMOTED",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--backtest-report", required=True)
    parser.add_argument("--production-model", default="artifacts/FOOTBALL/model.pkl")
    parser.add_argument("--report", default="reports/backtest/FOOTBALL_2026_27_PROMOTION_GATE.json")
    parser.add_argument("--simulations", type=int, default=1000)
    args = parser.parse_args()

    rows = load_games(args.input)
    backtest = json.loads(Path(args.backtest_report).read_text(encoding="utf-8"))
    candidate_params = backtest["inner_temporal_tuning"]["parameters"]
    with open(args.production_model, "rb") as stream:
        old_model = pickle.load(stream)
    production_params = {
        key: getattr(old_model, key, 0.0 if key in ("result_home_bias", "result_draw_bias") else None)
        for key in PRODUCTION_HYPERPARAMETERS
        if hasattr(old_model, key) or key in ("result_home_bias", "result_draw_bias")
    }
    # League scoring priors and pseudo-counts remain at constructor defaults;
    # copying post-fit cumulative means from the old artifact would leak holdout data.
    warmup_index = max(100, int(len(rows) * 0.70))
    cutoff_date = rows[warmup_index]["date"]
    train = [row for row in rows if row["date"] < cutoff_date]
    test = [row for row in rows if row["date"] >= cutoff_date]
    if len(train) < 1000 or len(test) < 500:
        raise ValueError("football paired holdout is underpowered")
    result = evaluate_pair(train, test, candidate_params, production_params, args.simulations)
    result["training_games"] = len(train)
    result["training_date_range"] = [train[0]["date"], train[-1]["date"]]
    result["candidate_parameters"] = candidate_params
    result["production_hyperparameters"] = production_params
    out = Path(args.report)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
