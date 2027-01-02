"""Football-only nested temporal tuning for result and total-goals accuracy.

The candidate objective balances 1X2, exact-score, and match-total log loss.
No outer holdout data participates in parameter selection.
"""
from __future__ import annotations

import math
from itertools import groupby

from SHARED.walk_forward_eval import load_games
from FOOTBALL.model import FootballPregameModel


CLASSES = ("home_win", "draw", "away_win")


def _actual(game):
    if game["home_score"] > game["away_score"]:
        return "home_win"
    if game["home_score"] < game["away_score"]:
        return "away_win"
    return "draw"


def _loss(rows, temperature=1.0):
    total = 0.0
    for row in rows:
        probs = row["probabilities"]
        vals = [max(1e-12, probs[k]) for k in CLASSES]
        logits = [math.log(v) / temperature for v in vals]
        peak = max(logits)
        ex = [math.exp(v - peak) for v in logits]
        z = sum(ex)
        calibrated = {k: ex[i] / z for i, k in enumerate(CLASSES)}
        total -= math.log(max(1e-12, calibrated[row["actual"]]))
    return total / len(rows)


def _score_loss(rows):
    losses = []
    for row in rows:
        hg, ag = row["home_score"], row["away_score"]
        matrix = row["score_matrix"]
        if hg < len(matrix) and ag < len(matrix[hg]):
            losses.append(-math.log(max(1e-12, float(matrix[hg][ag]))))
    return {
        "games": len(losses),
        "coverage": len(losses) / len(rows) if rows else 0.0,
        "log_loss": sum(losses) / len(losses) if losses else None,
    }


def _total_loss(rows):
    """Evaluate the marginal distribution of total goals, not only exact scores."""
    losses = []
    for row in rows:
        matrix = row["score_matrix"]
        actual_total = int(row["home_score"]) + int(row["away_score"])
        total_probs = [0.0] * (2 * len(matrix) - 1)
        for home_goals, score_row in enumerate(matrix):
            for away_goals, probability in enumerate(score_row):
                total_probs[home_goals + away_goals] += float(probability)
        if 0 <= actual_total < len(total_probs):
            losses.append(-math.log(max(1e-12, total_probs[actual_total])))
    return {
        "games": len(losses),
        "coverage": len(losses) / len(rows) if rows else 0.0,
        "log_loss": sum(losses) / len(losses) if losses else None,
    }


def _evaluate(train, valid, params):
    model = FootballPregameModel(**params).fit(train)
    outputs = []
    for _, day_iter in groupby(valid, key=lambda x: x["date"]):
        day = list(day_iter)
        updates = []
        for game in day:
            pred = model.predict(
                str(game["home_team"]), str(game["away_team"]),
                simulations=1000, exact_only=True,
            )
            outputs.append({
                "probabilities": pred["probabilities"],
                "score_matrix": pred["score_matrix"],
                "actual": _actual(game),
                "home_score": int(game["home_score"]),
                "away_score": int(game["away_score"]),
            })
            updates.append(game)
        model.fit(updates)
    return outputs


def tune_parameters(path):
    rows = load_games(path)
    n = len(rows)
    tune_cut = max(100, int(n * 0.56))
    calibration_cut = max(tune_cut + 100, int(n * 0.63))
    outer_cut = max(calibration_cut + 100, int(n * 0.70))
    tune_date = rows[tune_cut]["date"]
    calibration_date = rows[calibration_cut]["date"]
    outer_date = rows[outer_cut]["date"]
    train = [g for g in rows if g["date"] < tune_date]
    tune = [g for g in rows if tune_date <= g["date"] < calibration_date]
    calibration = [g for g in rows if calibration_date <= g["date"] < outer_date]
    if len(train) < 1000 or len(tune) < 500 or len(calibration) < 500:
        raise ValueError("insufficient independent chronological tuning/calibration samples")

    # Evaluate the existing defaults on the same parameter-selection block.
    baseline_params = {
        "ewma_alpha": 0.16,
        "home_advantage_log": 0.08,
        "dc_rho": -0.06,
        "result_home_bias": 0.0,
        "result_draw_bias": 0.0,
    }
    print(
        f"FOOTBALL tuning data: total={n}, fit={len(train)}, "
        f"selection={len(tune)}, calibration={len(calibration)}; "
        "running baseline",
        flush=True,
    )
    baseline_rows = _evaluate(train, tune, baseline_params)
    baseline_1x2 = _loss(baseline_rows)
    baseline_score = _score_loss(baseline_rows)
    baseline_total = _total_loss(baseline_rows)
    print(
        f"FOOTBALL baseline complete: 1X2 log-loss={baseline_1x2:.6f}, "
        f"score log-loss={baseline_score['log_loss']:.6f}, "
        f"total-goals log-loss={baseline_total['log_loss']:.6f}",
        flush=True,
    )
    if baseline_score["log_loss"] is None or baseline_score["coverage"] < 0.995:
        raise ValueError("score-likelihood tuning lacks adequate exact-score coverage")
    if baseline_total["log_loss"] is None or baseline_total["coverage"] < 0.995:
        raise ValueError("total-goals tuning lacks adequate match-total coverage")

    # A balanced 27-point, three-level screening design replaces the
    # prohibitively expensive 135-point full factorial. Every parameter level
    # is represented nine times; all historical rows in each temporal block
    # are still evaluated. The untouched outer 30% remains reserved for OOS.
    alpha_levels = (0.08, 0.16, 0.24)
    home_levels = (0.04, 0.08, 0.12)
    rho_levels = (-0.03, -0.06, -0.09)
    dispersion_levels = (None, 10.0, 30.0)
    result_home_bias_levels = (-0.08, 0.0, 0.08)
    result_draw_bias_levels = (-0.12, 0.0, 0.12)
    parameter_grid = []
    for i in range(3):
        for j in range(3):
            for k in range(3):
                parameter_grid.append({
                    "ewma_alpha": alpha_levels[i],
                    "home_advantage_log": home_levels[j],
                    "dc_rho": rho_levels[(i + j + k) % 3],
                    "goal_dispersion": dispersion_levels[(i + 2 * j + k) % 3],
                    "result_home_bias": result_home_bias_levels[(i + k) % 3],
                    "result_draw_bias": result_draw_bias_levels[(j + k) % 3],
                })

    candidates = []
    total_candidates = len(parameter_grid)
    print(
        f"FOOTBALL parameter search: {total_candidates} balanced candidates "
        f"(down from 135); all {len(tune)} selection matches retained",
        flush=True,
    )
    for candidate_no, params in enumerate(parameter_grid, start=1):
        outputs = _evaluate(train, tune, params)
        one_x_two = _loss(outputs)
        score = _score_loss(outputs)
        total = _total_loss(outputs)
        if (score["log_loss"] is None or score["coverage"] < 0.995
                or total["log_loss"] is None or total["coverage"] < 0.995):
            print(
                f"FOOTBALL candidate {candidate_no}/{total_candidates}: "
                "rejected for score/total-goals coverage",
                flush=True,
            )
            continue
        # Hard guardrail: a candidate that worsens chronological match-total
        # log-loss versus the baseline is not eligible. This prevents a gain in
        # 1X2/exact-score fit from silently buying a worse goals distribution,
        # which can systematically skew O/U recommendations.
        if total["log_loss"] > baseline_total["log_loss"] + 1e-12:
            print(
                f"FOOTBALL candidate {candidate_no}/{total_candidates}: "
                f"rejected because total-goals log-loss worsened "
                f"({total['log_loss']:.6f} > {baseline_total['log_loss']:.6f})",
                flush=True,
            )
            continue
        # Equal relative weights give match-total probabilities an explicit objective.
        objective = (
            (one_x_two / baseline_1x2)
            + (score["log_loss"] / baseline_score["log_loss"])
            + (total["log_loss"] / baseline_total["log_loss"])
        ) / 3.0
        candidates.append({
            "objective": objective,
            "one_x_two_log_loss": one_x_two,
            "score_log_loss": score["log_loss"],
            "score_coverage": score["coverage"],
            "total_goals_log_loss": total["log_loss"],
            "total_goals_coverage": total["coverage"],
            "parameters": params,
        })
        print(
            f"FOOTBALL candidate {candidate_no}/{total_candidates} complete: "
            f"objective={objective:.6f}",
            flush=True,
        )
    if not candidates:
        raise ValueError("no valid joint result/score candidates")
    candidates.sort(key=lambda x: x["objective"])
    selected = candidates[0]

    # Calibrate only on a later block never used to choose model parameters.
    print(
        "FOOTBALL parameter screening complete; starting independent "
        f"calibration on {len(calibration)} matches",
        flush=True,
    )
    calibration_outputs = _evaluate(train + tune, calibration, selected["parameters"])
    temperatures = (0.70, 0.80, 0.90, 0.95, 1.0, 1.05, 1.10, 1.20, 1.30)
    calibrated = sorted((_loss(calibration_outputs, t), t) for t in temperatures)
    best_loss, best_temp = calibrated[0]
    uncalibrated_loss = _loss(calibration_outputs, 1.0)
    params = dict(selected["parameters"])
    params["probability_temperature"] = best_temp

    return {
        "method": (
            "nested chronological tuning: 56% fit, 7% joint 1X2/exact-score "
            "parameter selection, 7% independent 1X2 temperature calibration, "
            "final 30% reserved for outer walk-forward"
        ),
        "objective": "equal-weight mean of candidate/baseline relative 1X2, exact-score, and match-total-goals log-loss; includes Poisson vs NB2 goal-dispersion search and coherent outcome-region score-matrix calibration",
        "training_games": len(train),
        "parameter_selection_games": len(tune),
        "calibration_games": len(calibration),
        "baseline_parameters": baseline_params,
        "baseline_parameter_selection": {
            "one_x_two_log_loss": baseline_1x2,
            "score_log_loss": baseline_score["log_loss"],
            "score_coverage": baseline_score["coverage"],
            "total_goals_log_loss": baseline_total["log_loss"],
            "total_goals_coverage": baseline_total["coverage"],
        },
        "candidate_count": len(candidates),
        "selected_candidate": selected,
        "candidate_leaderboard": candidates,
        "calibration_log_loss_before": uncalibrated_loss,
        "calibration_log_loss_after": best_loss,
        "temperature": best_temp,
        "parameters": params,
    }
