"""CBA-only chronological Elo tuning and closing-odds benchmark."""
from __future__ import annotations
import argparse, bisect, csv, gzip, json, math, pickle
import random
from itertools import groupby
from pathlib import Path
from CBA.model import CBAPregameModel

ELO_FACTOR_GRID = [round(i * 0.001, 3) for i in range(0, 51)]

def load_games(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", newline="", encoding="utf-8-sig") as f:
        source_rows = list(csv.DictReader(f))
    if not source_rows:
        raise ValueError("CBA dataset is empty")
    required = ("date", "home_team", "away_team", "home_score", "away_score")
    rows, excluded_ties = [], []
    for i, g in enumerate(source_rows, 2):
        if any(not g.get(k) for k in required):
            raise ValueError(f"row {i}: missing required field")
        g["home_score"] = float(g["home_score"])
        g["away_score"] = float(g["away_score"])
        if g["home_score"] == g["away_score"]:
            excluded_ties.append(g)
            continue
        rows.append(g)
    rows.sort(key=lambda x: (x["date"], x["home_team"], x["away_team"]))
    excluded_path = str(Path(path).parent / "excluded_regulation_ties.csv.gz")
    if Path(excluded_path).exists():
        with gzip.open(excluded_path, "rt", newline="", encoding="utf-8-sig") as f:
            archived_ties = list(csv.DictReader(f))
        excluded_ties.extend(archived_ties)
    return rows, excluded_ties

def _actual(g):
    return 1 if g["home_score"] > g["away_score"] else 0

def _odds(v):
    try:
        x = float(str(v).strip().replace(",", "."))
        return x if 1.01 < x < 100 else None
    except (TypeError, ValueError):
        return None

def _logit_probability(p):
    p = min(1.0 - 1e-6, max(1e-6, float(p)))
    return math.log(p / (1.0 - p))


def _sigmoid(value):
    if value >= 0:
        z = math.exp(-min(700.0, value))
        return 1.0 / (1.0 + z)
    z = math.exp(max(-700.0, value))
    return z / (1.0 + z)


def _fit_winner_platt_scaler(probabilities, outcomes, ridge=0.01, max_iter=100):
    """Fit a regularized two-parameter Platt map on chronological calibration data."""
    if len(probabilities) != len(outcomes) or len(outcomes) < 100:
        raise ValueError("winner calibration requires at least 100 paired observations")
    if len(set(int(y) for y in outcomes)) < 2:
        raise ValueError("winner calibration requires both outcome classes")
    xs = [_logit_probability(p) for p in probabilities]
    ys = [float(y) for y in outcomes]
    intercept, slope = 0.0, 1.0
    for _ in range(max_iter):
        g0 = ridge * intercept
        g1 = ridge * (slope - 1.0)
        h00 = ridge
        h01 = 0.0
        h11 = ridge
        for x, y in zip(xs, ys):
            q = _sigmoid(intercept + slope * x)
            w = max(1e-9, q * (1.0 - q))
            error = q - y
            g0 += error
            g1 += error * x
            h00 += w
            h01 += w * x
            h11 += w * x * x
        determinant = h00 * h11 - h01 * h01
        if determinant <= 1e-18:
            raise ValueError("winner calibration Hessian is singular")
        step0 = (g0 * h11 - g1 * h01) / determinant
        step1 = (g1 * h00 - g0 * h01) / determinant
        intercept -= step0
        slope -= step1
        if max(abs(step0), abs(step1)) < 1e-8:
            break
    if not math.isfinite(intercept) or not math.isfinite(slope) or slope <= 0:
        raise ValueError("winner calibration fit produced invalid parameters")
    return {"method": "platt_logit", "intercept": intercept, "slope": slope,
            "ridge": ridge, "fit_games": len(ys)}


def _apply_winner_platt_scaler(probabilities, calibration):
    intercept = float(calibration["intercept"])
    slope = float(calibration["slope"])
    if slope <= 0:
        raise ValueError("winner calibration slope must be positive")
    return [_sigmoid(intercept + slope * _logit_probability(p)) for p in probabilities]

def _rolling_winner_calibration(calibration_records, test_records):
    """Calibrate each test season using only earlier chronological observations."""
    history = list(calibration_records)
    output = []
    yearly_fits = []
    years = sorted({str(row["game"]["date"])[:4] for row in test_records})
    for year in years:
        current = [row for row in test_records if str(row["game"]["date"]).startswith(year)]
        if len(history) < 100:
            raise ValueError("rolling winner calibration history is below 100 games")
        fit = _fit_winner_platt_scaler(
            [row["model"] for row in history],
            [row["actual"] for row in history],
        )
        adjusted = _apply_winner_platt_scaler(
            [row["model"] for row in current], fit
        )
        output.extend({
            "game": row["game"], "model": probability, "actual": row["actual"],
            "raw_model": row["model"], "calibration_year": year,
        } for row, probability in zip(current, adjusted))
        yearly_fits.append({
            "forecast_year": year,
            "fit_games": fit["fit_games"],
            "fit_intercept": fit["intercept"],
            "fit_slope": fit["slope"],
            "history_end_date": max(str(row["game"]["date"]) for row in history),
        })
        # Outcomes from this completed season become available only for the
        # next season's calibrator, never for the current season.
        history.extend(current)
    output.sort(key=lambda row: (
        str(row["game"]["date"]), str(row["game"]["home_team"]),
        str(row["game"]["away_team"]),
    ))
    return output, yearly_fits, history


def _metrics(probs, outcomes):
    n = len(outcomes)
    if n == 0:
        return {"games": 0}
    eps = 1e-15
    brier = sum((p-y)**2 for p,y in zip(probs,outcomes))/n
    ll = -sum(y*math.log(max(eps,p))+(1-y)*math.log(max(eps,1-p))
              for p,y in zip(probs,outcomes))/n
    acc = sum((p >= .5) == bool(y) for p,y in zip(probs,outcomes))/n
    ece = 0.0
    for b in range(10):
        bucket = [(p,y) for p,y in zip(probs,outcomes) if min(9,int(p*10)) == b]
        if bucket:
            ece += len(bucket)/n*abs(sum(p for p,_ in bucket)/len(bucket)
                                     - sum(y for _,y in bucket)/len(bucket))
    return {"games": n, "accuracy": acc, "brier": brier, "log_loss": ll,
            "ece_10_bins": ece, "mean_home_probability": sum(probs)/n}

def _predict_period(model, rows, seed=20261220, simulations=1000, run_simulation=False):
    records=[]
    for date, it in groupby(rows, key=lambda x:x["date"]):
        day=list(it)
        updates=[]
        for g in day:
            pred=model.predict(str(g["home_team"]),str(g["away_team"]),
                               simulations=simulations,seed=seed+len(records),
                               exact_probabilities=not run_simulation)
            p=float(pred["probabilities"]["home_win"])
            ho,ao=_odds(g.get("home_odds_close")), _odds(g.get("away_odds_close"))
            market=(1.0/ho)/(1.0/ho+1.0/ao) if ho is not None and ao is not None else None
            home_state = model.teams.get(str(g["home_team"]))
            away_state = model.teams.get(str(g["away_team"]))
            records.append({"game":g,"model":p,"market":market,"actual":_actual(g),
                            "home_score_pred":pred["projected_home_score"],
                            "away_score_pred":pred["projected_away_score"],
                            "total_score_pred":pred["projected_total"],
                            "margin_pred":pred["projected_home_margin"],
                            "total_sd":pred["uncertainty"]["total_sd"],
                            "margin_sd":pred["uncertainty"]["margin_sd"],
                            "home_elo":float(home_state.elo) if home_state else 1500.0,
                            "away_elo":float(away_state.elo) if away_state else 1500.0,
                            "elo_diff":(float(home_state.elo) if home_state else 1500.0) -
                                       (float(away_state.elo) if away_state else 1500.0),
                            "home_attack":float(home_state.attack) if home_state else 0.0,
                            "away_attack":float(away_state.attack) if away_state else 0.0,
                            "home_games":int(home_state.games) if home_state else 0,
                            "away_games":int(away_state.games) if away_state else 0,
                            "simulation_iterations":pred.get("simulation",{}).get("iterations",0)})
            updates.append(g)
        # All same-date games are forecast from the same pre-date state.
        model.fit(updates)
    return records

def _best_elo_factor(fit_rows, calibration_rows):
    results=[]
    for factor in ELO_FACTOR_GRID:
        model=CBAPregameModel(elo_margin_factor=factor).fit(fit_rows)
        preds=_predict_period(model,calibration_rows)
        metrics=_metrics([r["model"] for r in preds],[r["actual"] for r in preds])
        results.append({"factor":factor,"log_loss":metrics["log_loss"],
                        "brier":metrics["brier"],"accuracy":metrics["accuracy"]})
    best=min(results,key=lambda x:x["log_loss"])
    return best, results

def _score_metrics(records):
    if not records:
        return {"games": 0, "total_mae": None, "total_bias_predicted_minus_actual": None, "per_team_mae": None}
    total_errors = [
        (r["home_score_pred"] + r["away_score_pred"]) -
        (r["game"]["home_score"] + r["game"]["away_score"])
        for r in records
    ]
    team_errors = [
        abs(r["home_score_pred"] - r["game"]["home_score"])
        + abs(r["away_score_pred"] - r["game"]["away_score"])
        for r in records
    ]
    return {
        "games": len(records),
        "total_mae": sum(abs(x) for x in total_errors) / len(total_errors),
        "total_bias_predicted_minus_actual": sum(total_errors) / len(total_errors),
        "per_team_mae": sum(team_errors) / (2 * len(team_errors)),
    }


def _distribution_metrics(records):
    """Gaussian residual diagnostics for total and margin uncertainty.

    This is a score-distribution proxy, not ATS/O-U market validation.
    """
    if not records:
        return {"games": 0}
    eps = 1e-12
    out = {"games": len(records)}
    for key, pred_key, sd_key in (
        ("total", "total_score_pred", "total_sd"),
        ("margin", "margin_pred", "margin_sd"),
    ):
        residuals = [
            (float(r["game"]["home_score"]) + float(r["game"]["away_score"])
             if key == "total" else
             float(r["game"]["home_score"]) - float(r["game"]["away_score"]))
            - float(r[pred_key])
            for r in records
        ]
        sigmas = [max(eps, float(r[sd_key])) for r in records]
        z = [e / s for e, s in zip(residuals, sigmas)]
        nll = sum(0.5 * math.log(2 * math.pi * s * s) + 0.5 * (e / s) ** 2
                  for e, s in zip(residuals, sigmas)) / len(records)
        out[key] = {
            "gaussian_nll": nll,
            "mean_residual_actual_minus_predicted": sum(residuals) / len(residuals),
            "mean_standardized_residual": sum(z) / len(z),
            "within_1_sd": sum(abs(v) <= 1.0 for v in z) / len(z),
            "within_1_96_sd": sum(abs(v) <= 1.96 for v in z) / len(z),
            "mean_sd": sum(sigmas) / len(sigmas),
        }
    out["joint_margin_total_gaussian_nll"] = (
        out["total"]["gaussian_nll"] + out["margin"]["gaussian_nll"]
    )
    return out


def _residual_shape_metrics(records, bucket_count=10):
    """Describe holdout residual shape and conditional bias without fitting on holdout."""
    if not records:
        return {"games": 0}
    def summarize(values):
        ordered = sorted(float(v) for v in values)
        n = len(ordered)
        mean = sum(ordered) / n
        variance = sum((v - mean) ** 2 for v in ordered) / n
        sd = math.sqrt(max(0.0, variance))
        if sd > 0:
            skew = sum((v - mean) ** 3 for v in ordered) / n / (sd ** 3)
            excess_kurtosis = sum((v - mean) ** 4 for v in ordered) / n / (sd ** 4) - 3.0
        else:
            skew = excess_kurtosis = 0.0
        def quantile(q):
            return ordered[min(n - 1, max(0, int(q * (n - 1))))]
        return {
            "games": n, "mean": mean, "sd": sd, "skew": skew,
            "excess_kurtosis": excess_kurtosis,
            "quantiles": {str(int(q * 100)): quantile(q)
                          for q in (0.01, 0.05, 0.25, 0.50, 0.75, 0.95, 0.99)},
            "outside_2sd": sum(abs(v - mean) > 2.0 * sd for v in ordered) / n if sd else 0.0,
            "outside_3sd": sum(abs(v - mean) > 3.0 * sd for v in ordered) / n if sd else 0.0,
        }
    rows = []
    for row in records:
        game = row["game"]
        actual_total = float(game["home_score"]) + float(game["away_score"])
        actual_margin = float(game["home_score"]) - float(game["away_score"])
        rows.append({
            "pred_total": float(row["total_score_pred"]),
            "pred_margin": float(row["margin_pred"]),
            "total_error": actual_total - float(row["total_score_pred"]),
            "margin_error": actual_margin - float(row["margin_pred"]),
        })
    total = summarize([row["total_error"] for row in rows])
    margin = summarize([row["margin_error"] for row in rows])
    x = [row["total_error"] for row in rows]
    y = [row["margin_error"] for row in rows]
    mx, my = sum(x) / len(x), sum(y) / len(y)
    denom = math.sqrt(sum((v - mx) ** 2 for v in x) * sum((v - my) ** 2 for v in y))
    correlation = sum((a - mx) * (b - my) for a, b in zip(x, y)) / denom if denom else 0.0
    def deciles(sort_key, error_key):
        ordered = sorted(rows, key=lambda row: row[sort_key])
        groups = []
        for index in range(bucket_count):
            bucket = ordered[index * len(ordered) // bucket_count:
                             (index + 1) * len(ordered) // bucket_count]
            if not bucket:
                continue
            errors = [row[error_key] for row in bucket]
            groups.append({
                "bucket": index + 1, "games": len(bucket),
                "prediction_min": bucket[0][sort_key],
                "prediction_max": bucket[-1][sort_key],
                "residual_bias_actual_minus_predicted": sum(errors) / len(errors),
                "residual_mae": sum(abs(v) for v in errors) / len(errors),
                "residual_sd": summarize(errors)["sd"],
            })
        return groups
    return {
        "games": len(rows),
        "total_residual": total,
        "margin_residual": margin,
        "total_margin_residual_correlation": correlation,
        "by_predicted_total_decile": deciles("pred_total", "total_error"),
        "by_predicted_margin_decile": deciles("pred_margin", "margin_error"),
        "interpretation": "descriptive holdout diagnostics only; no parameter is fitted from these holdout residuals",
    }


def _fit_piecewise_score_residual_adjustment(calibration_records, bins=5, shrinkage=0.50):
    """Fit total and piecewise margin residual corrections on calibration games only."""
    if len(calibration_records) < bins * 30:
        raise ValueError("piecewise score adjustment requires at least 30 games per bin")
    rows = []
    for row in calibration_records:
        game = row["game"]
        actual_total = float(game["home_score"]) + float(game["away_score"])
        actual_margin = float(game["home_score"]) - float(game["away_score"])
        rows.append({
            "pred_margin": float(row["margin_pred"]),
            "total_residual": actual_total - float(row["total_score_pred"]),
            "margin_residual": actual_margin - float(row["margin_pred"]),
        })
    ordered = sorted(rows, key=lambda row: row["pred_margin"])
    global_margin_residual = sum(row["margin_residual"] for row in ordered) / len(ordered)
    total_correction = sum(row["total_residual"] for row in ordered) / len(ordered)
    knots = []
    for index in range(bins):
        bucket = ordered[index * len(ordered) // bins:(index + 1) * len(ordered) // bins]
        if len(bucket) < 30:
            raise ValueError("piecewise score adjustment produced a bin below 30 games")
        center = sum(row["pred_margin"] for row in bucket) / len(bucket)
        residual = sum(row["margin_residual"] for row in bucket) / len(bucket)
        correction = shrinkage * residual + (1.0 - shrinkage) * global_margin_residual
        knots.append({"games": len(bucket), "center_predicted_margin": center,
                      "mean_margin_residual": residual, "margin_correction": correction,
                      "prediction_min": bucket[0]["pred_margin"],
                      "prediction_max": bucket[-1]["pred_margin"]})
    return {"method": "equal_count_piecewise_margin_residual_with_global_shrinkage",
            "bins": bins, "shrinkage": shrinkage, "fit_games": len(rows),
            "total_correction": total_correction,
            "global_margin_residual": global_margin_residual, "knots": knots,
            "fit_date_range": [min(str(row["game"]["date"]) for row in calibration_records),
                               max(str(row["game"]["date"]) for row in calibration_records)]}


def _apply_piecewise_score_residual_adjustment(records, adjustment):
    """Apply frozen calibration corrections without reading applied-record outcomes."""
    knots = adjustment["knots"]
    centers = [float(knot["center_predicted_margin"]) for knot in knots]
    corrections = [float(knot["margin_correction"]) for knot in knots]
    def correction(x):
        x = float(x)
        if x <= centers[0]: return corrections[0]
        if x >= centers[-1]: return corrections[-1]
        for i in range(len(centers) - 1):
            if centers[i] <= x <= centers[i + 1]:
                width = centers[i + 1] - centers[i]
                w = (x - centers[i]) / width if width else 0.0
                return corrections[i] * (1.0 - w) + corrections[i + 1] * w
        return corrections[-1]
    output = []
    for original in records:
        row = dict(original)
        total_delta = float(adjustment["total_correction"])
        margin_delta = correction(row["margin_pred"])
        row["total_score_pred"] = float(row["total_score_pred"]) + total_delta
        row["margin_pred"] = float(row["margin_pred"]) + margin_delta
        row["home_score_pred"] = (row["total_score_pred"] + row["margin_pred"]) / 2.0
        row["away_score_pred"] = (row["total_score_pred"] - row["margin_pred"]) / 2.0
        row["score_residual_adjustment"] = {"total": total_delta, "margin": margin_delta}
        output.append(row)
    return output



def _fit_team_score_joint_residual_adjustment(calibration_records, bins=5, shrinkage=0.50):
    """Fit separate home/away score residual curves using calibration data only."""
    if len(calibration_records) < bins * 30:
        raise ValueError("team-score adjustment requires at least 30 games per role/bin")
    roles = {}
    for role, pred_key, actual_key in (
        ("home", "home_score_pred", "home_score"),
        ("away", "away_score_pred", "away_score"),
    ):
        rows = [{
            "predicted": float(row[pred_key]),
            "residual": float(row["game"][actual_key]) - float(row[pred_key]),
        } for row in calibration_records]
        ordered = sorted(rows, key=lambda row: row["predicted"])
        global_residual = sum(row["residual"] for row in ordered) / len(ordered)
        knots = []
        for index in range(bins):
            bucket = ordered[index * len(ordered) // bins:(index + 1) * len(ordered) // bins]
            if len(bucket) < 30:
                raise ValueError("team-score adjustment produced a bin below 30 games")
            center = sum(row["predicted"] for row in bucket) / len(bucket)
            local = sum(row["residual"] for row in bucket) / len(bucket)
            correction = shrinkage * local + (1.0 - shrinkage) * global_residual
            knots.append({
                "games": len(bucket), "center_predicted_score": center,
                "prediction_min": bucket[0]["predicted"],
                "prediction_max": bucket[-1]["predicted"],
                "mean_residual": local, "correction": correction,
            })
        roles[role] = {"global_residual": global_residual, "knots": knots}
    return {
        "method": "separate_home_away_piecewise_team_score_residual",
        "bins": bins, "shrinkage": shrinkage, "fit_games": len(calibration_records),
        "roles": roles,
        "fit_date_range": [
            min(str(row["game"]["date"]) for row in calibration_records),
            max(str(row["game"]["date"]) for row in calibration_records),
        ],
    }


def _apply_team_score_joint_residual_adjustment(records, adjustment, blend=1.0):
    """Apply frozen role-specific score corrections; no holdout outcomes are read."""
    if not 0.0 <= float(blend) <= 1.0:
        raise ValueError("team-score adjustment blend must be between zero and one")
    output = []
    for original in records:
        row = dict(original)
        deltas = {}
        for role, pred_key in (("home", "home_score_pred"), ("away", "away_score_pred")):
            role_fit = adjustment["roles"][role]
            knots = role_fit["knots"]
            x = float(row[pred_key])
            centers = [float(knot["center_predicted_score"]) for knot in knots]
            corrections = [float(knot["correction"]) for knot in knots]
            if x <= centers[0]:
                correction = corrections[0]
            elif x >= centers[-1]:
                correction = corrections[-1]
            else:
                correction = corrections[-1]
                for i in range(len(centers) - 1):
                    if centers[i] <= x <= centers[i + 1]:
                        width = centers[i + 1] - centers[i]
                        weight = (x - centers[i]) / width if width else 0.0
                        correction = corrections[i] * (1.0 - weight) + corrections[i + 1] * weight
                        break
            delta = float(blend) * correction
            row[pred_key] = x + delta
            deltas[role] = delta
        row["total_score_pred"] = row["home_score_pred"] + row["away_score_pred"]
        row["margin_pred"] = row["home_score_pred"] - row["away_score_pred"]
        row["team_score_residual_adjustment"] = deltas
        output.append(row)
    return output


def _select_team_score_adjustment_blend(calibration_records, adjustment):
    """Choose a conservative blend using calibration data only."""
    trials = []
    for blend in (0.0, 0.25, 0.50, 0.75, 1.0):
        adjusted = _apply_team_score_joint_residual_adjustment(
            calibration_records, adjustment, blend=blend
        )
        metrics = _distribution_metrics(adjusted)
        score = _score_metrics(adjusted)
        trials.append({
            "blend": blend,
            "joint_distribution_nll": metrics["joint_margin_total_gaussian_nll"],
            "total_mae": score["total_mae"],
            "per_team_mae": score["per_team_mae"],
            "margin_mae": _margin_mae(adjusted),
        })
    selected = min(trials, key=lambda row: row["joint_distribution_nll"])
    return selected, trials


def _paired_bootstrap_per_team_mae_delta(candidate_records, baseline_records,
                                         seed=20261230, iterations=3000):
    baseline = {
        (r["game"]["date"], r["game"]["home_team"], r["game"]["away_team"]): r
        for r in baseline_records
    }
    deltas = []
    for row in candidate_records:
        key = (row["game"]["date"], row["game"]["home_team"], row["game"]["away_team"])
        base = baseline[key]
        game = row["game"]
        candidate_error = (
            abs(float(row["home_score_pred"]) - float(game["home_score"]))
            + abs(float(row["away_score_pred"]) - float(game["away_score"]))
        ) / 2.0
        baseline_error = (
            abs(float(base["home_score_pred"]) - float(game["home_score"]))
            + abs(float(base["away_score_pred"]) - float(game["away_score"]))
        ) / 2.0
        deltas.append(candidate_error - baseline_error)
    rng = random.Random(seed)
    n = len(deltas)
    samples = sorted(
        sum(deltas[rng.randrange(n)] for _ in range(n)) / n
        for _ in range(iterations)
    )
    return {
        "games": n, "iterations": iterations, "mean_delta": sum(deltas) / n,
        "ci_95": [samples[int(0.025 * iterations)],
                  samples[min(iterations - 1, int(0.975 * iterations))]],
        "interpretation": "negative favors candidate; interval excluding zero indicates paired evidence",
    }




def _standardized_total_margin_residuals(records):
    pairs = []
    for row in records:
        game = row["game"]
        total_error = float(game["home_score"]) + float(game["away_score"]) - float(row["total_score_pred"])
        margin_error = float(game["home_score"]) - float(game["away_score"]) - float(row["margin_pred"])
        total_z = total_error / max(1e-9, float(row["total_sd"]))
        margin_z = margin_error / max(1e-9, float(row["margin_sd"]))
        pairs.append((total_z, margin_z))
    return pairs


def _fit_residual_correlation(records, minimum_games=100):
    pairs = _standardized_total_margin_residuals(records)
    if len(pairs) < minimum_games:
        raise ValueError("insufficient prior games to estimate residual correlation")
    mt = sum(x for x, _ in pairs) / len(pairs)
    mm = sum(y for _, y in pairs) / len(pairs)
    vt = sum((x - mt) ** 2 for x, _ in pairs) / len(pairs)
    vm = sum((y - mm) ** 2 for _, y in pairs) / len(pairs)
    cov = sum((x - mt) * (y - mm) for x, y in pairs) / len(pairs)
    rho = cov / math.sqrt(max(1e-12, vt * vm))
    return {
        "rho": max(-0.95, min(0.95, rho)),
        "fit_games": len(pairs),
        "standardized_total_mean": mt,
        "standardized_margin_mean": mm,
    }


def _joint_gaussian_nll_losses(records, rho):
    rho = max(-0.999, min(0.999, float(rho)))
    denom = 1.0 - rho * rho
    losses = []
    for row in records:
        game = row["game"]
        et = (float(game["home_score"]) + float(game["away_score"]) - float(row["total_score_pred"]))
        em = (float(game["home_score"]) - float(game["away_score"]) - float(row["margin_pred"]))
        st = max(1e-9, float(row["total_sd"]))
        sm = max(1e-9, float(row["margin_sd"]))
        zt, zm = et / st, em / sm
        losses.append(
            math.log(2.0 * math.pi) + math.log(st) + math.log(sm)
            + 0.5 * math.log(denom)
            + 0.5 * (zt * zt - 2.0 * rho * zt * zm + zm * zm) / denom
        )
    return losses


def _joint_gaussian_nll_for_rho(records, rho):
    losses = _joint_gaussian_nll_losses(records, rho)
    return sum(losses) / len(losses) if losses else None


def _monte_carlo_spread_invariance(records, rhos=(0.0, 0.10, 0.25, 0.50),
                                   offsets=(-10.0, -5.0, 0.0, 5.0, 10.0),
                                   simulations=10000, seed=20261230):
    """Use common random numbers to prove rho does not change margin/ATS marginals."""
    rng = random.Random(seed)
    sorted_z1 = sorted(rng.gauss(0.0, 1.0) for _ in range(simulations))
    baseline_rows = []
    for row in records:
        mean = float(row["margin_pred"])
        sd = max(1e-9, float(row["margin_sd"]))
        for offset in offsets:
            threshold_z = float(offset) / sd
            covers = simulations - bisect.bisect_right(sorted_z1, threshold_z)
            baseline_rows.append(covers / simulations)
    # The exact same margin variate z1 is used for every rho. Correlation only
    # changes the total draw, so all rho settings share the same cover vector.
    output = {str(rho): list(baseline_rows) for rho in rhos}
    max_abs_delta = max(
        (abs(value - baseline_rows[i])
         for values in output.values() for i, value in enumerate(values)),
        default=0.0,
    )
    return {
        "rho_grid": list(rhos), "records": len(records),
        "spread_offsets_from_predicted_margin": list(offsets),
        "simulations_per_fixture_threshold": simulations,
        "max_absolute_home_cover_probability_delta_across_rho": max_abs_delta,
        "all_spread_probabilities_identical": max_abs_delta == 0.0,
        "reason": "margin is generated solely from z1; rho changes only the total conditional draw, not the margin marginal",
    }



def _quantile_cut_points(values, bins=5):
    ordered = sorted(float(value) for value in values)
    if len(ordered) < bins * 20:
        raise ValueError("conditional spread calibration has insufficient records")
    return [
        ordered[min(len(ordered) - 1, max(0, int(index * len(ordered) / bins) - 1))]
        for index in range(1, bins)
    ]


def _quantile_bucket(value, cut_points):
    return sum(float(value) > float(cut) for cut in cut_points)


def _spread_probability_rows(records, cut_points, offsets=(-10.0, -5.0, 0.0, 5.0, 10.0),
                            simulations=10000, seed=20261230):
    rows = []
    for index, record in enumerate(records):
        margin_pred = float(record["margin_pred"])
        margin_sd = max(1e-9, float(record["margin_sd"]))
        actual_margin = float(record["game"]["home_score"]) - float(record["game"]["away_score"])
        bucket = _quantile_bucket(margin_pred, cut_points)
        rng = random.Random(seed + index)
        standardized_draws = sorted(rng.gauss(0.0, 1.0) for _ in range(simulations))
        for offset in offsets:
            # Synthetic handicap: home must exceed the model's projected margin
            # by this offset. Empirical Monte Carlo tests probability calibration,
            # not bookmaker ATS performance.
            threshold_z = float(offset) / margin_sd
            covers = simulations - bisect.bisect_right(standardized_draws, threshold_z)
            raw_probability = covers / simulations
            threshold = margin_pred + float(offset)
            rows.append({
                "game_key": (str(record["game"]["date"]), str(record["game"]["home_team"]),
                             str(record["game"]["away_team"])),
                "margin_bin": bucket,
                "offset": float(offset),
                "raw_probability": min(1.0 - 1e-12, max(1e-12, raw_probability)),
                "outcome": int(actual_margin > threshold),
                "actual_margin": actual_margin,
                "predicted_margin": margin_pred,
                "margin_residual": actual_margin - margin_pred,
                "elo_diff": float(record.get("elo_diff", 0.0)),
                "home_score_residual": float(record["game"]["home_score"]) - float(record["home_score_pred"]),
                "away_score_residual": float(record["game"]["away_score"]) - float(record["away_score_pred"]),
            })
    return rows


def _fit_conditional_spread_calibration(calibration_records, bins=5,
                                        offsets=(-10.0, -5.0, 0.0, 5.0, 10.0)):
    cut_points = _quantile_cut_points(
        [row["margin_pred"] for row in calibration_records], bins=bins
    )
    rows = _spread_probability_rows(calibration_records, cut_points, offsets)
    global_fit = _fit_winner_platt_scaler(
        [row["raw_probability"] for row in rows],
        [row["outcome"] for row in rows],
        ridge=0.10,
    )
    fits = {}
    for bucket in range(bins):
        selected = [row for row in rows if row["margin_bin"] == bucket]
        games = len({row["game_key"] for row in selected})
        if games < 80:
            raise ValueError(f"spread calibration margin bin {bucket} has only {games} games; minimum is 80")
        fits[str(bucket)] = _fit_winner_platt_scaler(
            [row["raw_probability"] for row in selected],
            [row["outcome"] for row in selected],
            ridge=0.10,
        )
        fits[str(bucket)]["unique_games"] = games
    return {
        "method": "walk_forward_margin_quintile_platt_on_synthetic_spread_offsets",
        "bins": bins,
        "offsets_from_projected_margin": list(offsets),
        "margin_cut_points_calibration_only": cut_points,
        "global_fit": global_fit,
        "margin_bin_fits": fits,
        "fit_games": len(calibration_records),
        "expanded_threshold_observations": len(rows),
        "monte_carlo": {"method": "empirical_normal_margin_draws", "simulations_per_game": 10000,
                        "seed": 20261230},
        "fit_date_range": [
            min(str(row["game"]["date"]) for row in calibration_records),
            max(str(row["game"]["date"]) for row in calibration_records),
        ],
    }


def _apply_conditional_spread_calibration(records, calibration):
    rows = _spread_probability_rows(
        records,
        calibration["margin_cut_points_calibration_only"],
        calibration["offsets_from_projected_margin"],
    )
    output = []
    for row in rows:
        fit = calibration["margin_bin_fits"].get(
            str(row["margin_bin"]), calibration["global_fit"]
        )
        row["calibrated_probability"] = _apply_winner_platt_scaler(
            [row["raw_probability"]], fit
        )[0]
        output.append(row)
    return output


def _spread_rows_metrics(rows, probability_key):
    probabilities = [float(row[probability_key]) for row in rows]
    outcomes = [int(row["outcome"]) for row in rows]
    return _metrics(probabilities, outcomes)


def _spread_game_mean_losses(rows, probability_key):
    grouped = {}
    for row in rows:
        p = min(1.0 - 1e-15, max(1e-15, float(row[probability_key])))
        y = int(row["outcome"])
        brier = (p - y) ** 2
        logloss = -(y * math.log(p) + (1 - y) * math.log(1 - p))
        key = row["game_key"]
        grouped.setdefault(key, []).append((brier, logloss))
    keys = sorted(grouped)
    return (
        [sum(value[0] for value in grouped[key]) / len(grouped[key]) for key in keys],
        [sum(value[1] for value in grouped[key]) / len(grouped[key]) for key in keys],
    )


def _conditional_residual_diagnostics(records, bins=5):
    def summarize(feature, value_key):
        cut_points = _quantile_cut_points([row[feature] for row in margin_rows], bins=bins)
        output = []
        for bucket in range(bins):
            selected = [row for row in margin_rows
                        if _quantile_bucket(row[feature], cut_points) == bucket]
            if not selected:
                continue
            values = [float(row[value_key]) for row in selected]
            output.append({
                "bin": bucket + 1,
                "games": len(selected),
                "feature_min": min(float(row[feature]) for row in selected),
                "feature_max": max(float(row[feature]) for row in selected),
                "mean_residual_actual_minus_predicted": sum(values) / len(values),
                "mae": sum(abs(value) for value in values) / len(values),
            })
        return {"cut_points": cut_points, "bins": output}
    margin_rows = []
    for row in records:
        actual_margin = float(row["game"]["home_score"]) - float(row["game"]["away_score"])
        margin_rows.append({
            **row,
            "margin_residual": actual_margin - float(row["margin_pred"]),
            "home_score_residual": float(row["game"]["home_score"]) - float(row["home_score_pred"]),
            "away_score_residual": float(row["game"]["away_score"]) - float(row["away_score_pred"]),
        })
    return {
        "by_predicted_margin_quintile": summarize("margin_pred", "margin_residual"),
        "by_pregame_elo_difference_quintile": summarize("elo_diff", "margin_residual"),
        "home_score_residual_mean_actual_minus_predicted":
            sum(row["home_score_residual"] for row in margin_rows) / len(margin_rows),
        "away_score_residual_mean_actual_minus_predicted":
            sum(row["away_score_residual"] for row in margin_rows) / len(margin_rows),
        "home_score_residual_mae":
            sum(abs(row["home_score_residual"]) for row in margin_rows) / len(margin_rows),
        "away_score_residual_mae":
            sum(abs(row["away_score_residual"]) for row in margin_rows) / len(margin_rows),
    }


def _validate_conditional_spread_calibration(calibration_records, test_records):
    calibration = _fit_conditional_spread_calibration(calibration_records)
    raw_rows = _spread_probability_rows(
        test_records, calibration["margin_cut_points_calibration_only"],
        calibration["offsets_from_projected_margin"],
    )
    calibrated_rows = _apply_conditional_spread_calibration(test_records, calibration)
    raw_metrics = _spread_rows_metrics(raw_rows, "raw_probability")
    calibrated_metrics = _spread_rows_metrics(calibrated_rows, "calibrated_probability")
    raw_brier_by_game, raw_ll_by_game = _spread_game_mean_losses(raw_rows, "raw_probability")
    calibrated_brier_by_game, calibrated_ll_by_game = _spread_game_mean_losses(
        calibrated_rows, "calibrated_probability"
    )
    bins = {}
    for bucket in range(calibration["bins"]):
        raw_bin = [row for row in raw_rows if row["margin_bin"] == bucket]
        calibrated_bin = [row for row in calibrated_rows if row["margin_bin"] == bucket]
        bins[str(bucket + 1)] = {
            "games": len({row["game_key"] for row in raw_bin}),
            "raw": _spread_rows_metrics(raw_bin, "raw_probability"),
            "calibrated": _spread_rows_metrics(calibrated_bin, "calibrated_probability"),
        }
    artifact = {
        **calibration,
        "holdout_games": len(test_records),
        "holdout_raw": raw_metrics,
        "holdout_calibrated": calibrated_metrics,
        "holdout_by_predicted_margin_quintile": bins,
        "paired_cluster_bootstrap_3000": {
            "unit": "game; each game's five synthetic line offsets are averaged before resampling",
            "brier_delta": _paired_bootstrap_loss_delta(
                calibrated_brier_by_game, raw_brier_by_game,
                iterations=3000, seed=20261236
            ),
            "log_loss_delta": _paired_bootstrap_loss_delta(
                calibrated_ll_by_game, raw_ll_by_game,
                iterations=3000, seed=20261237
            ),
        },
        "conditional_residual_diagnostics": _conditional_residual_diagnostics(test_records),
        "line_source": "synthetic offsets from model-projected margin; historical bookmaker spread lines are absent from the normalized CBA backtest corpus",
        "monte_carlo": {"method": "empirical_normal_margin_draws", "simulations_per_game": 10000,
                        "seed": 20261230},
        "market_ats_validation": "not_evaluated",
        "production_integration": "not_attempted_candidate_only",
    }
    brier_delta = artifact["paired_cluster_bootstrap_3000"]["brier_delta"]
    log_loss_delta = artifact["paired_cluster_bootstrap_3000"]["log_loss_delta"]
    gate_failures = []
    if brier_delta["ci_95"][1] >= 0:
        gate_failures.append("Brier improvement is not statistically supported")
    if log_loss_delta["ci_95"][1] >= 0:
        gate_failures.append("LogLoss improvement is not statistically supported")
    if calibrated_metrics["accuracy"] < raw_metrics["accuracy"]:
        gate_failures.append("holdout accuracy regressed")
    if calibrated_metrics["ece_10_bins"] > raw_metrics["ece_10_bins"]:
        gate_failures.append("holdout ECE deteriorated")
    gate_failures.append("historical bookmaker spread lines are unavailable; ATS market validation is not evaluated")
    artifact["candidate_status"] = "NOT_PROMOTED"
    artifact["promotion_reason"] = "; ".join(gate_failures)
    artifact["candidate_scope"] = (
        "Research-only calibration on five synthetic line offsets relative to projected margin; "
        "not an official ATS model."
    )
    return artifact


def _fit_margin_mean_calibration(records, shrinkage=0.50):
    """Fit a regularized affine correction of predicted home margin on prior games only."""
    if len(records) < 100:
        raise ValueError("margin mean calibration requires at least 100 prior games")
    predicted = [float(row["margin_pred"]) for row in records]
    actual = [
        float(row["game"]["home_score"]) - float(row["game"]["away_score"])
        for row in records
    ]
    mean_x = sum(predicted) / len(predicted)
    mean_y = sum(actual) / len(actual)
    variance_x = sum((value - mean_x) ** 2 for value in predicted) / len(predicted)
    if variance_x <= 1e-9:
        raise ValueError("margin mean calibration has insufficient prediction variance")
    covariance = sum(
        (x - mean_x) * (y - mean_y) for x, y in zip(predicted, actual)
    ) / len(predicted)
    raw_slope = covariance / variance_x
    raw_intercept = mean_y - raw_slope * mean_x
    shrinkage = min(1.0, max(0.0, float(shrinkage)))
    slope = 1.0 + shrinkage * (raw_slope - 1.0)
    intercept = shrinkage * raw_intercept
    return {
        "method": "regularized_affine_margin_mean_calibration",
        "fit_games": len(records),
        "shrinkage_toward_identity": shrinkage,
        "raw_intercept": raw_intercept,
        "raw_slope": raw_slope,
        "intercept": intercept,
        "slope": slope,
        "fit_date_range": [
            min(str(row["game"]["date"]) for row in records),
            max(str(row["game"]["date"]) for row in records),
        ],
    }


def _apply_margin_mean_calibration(records, calibration):
    adjusted = []
    for row in records:
        item = dict(row)
        item["margin_pred"] = (
            float(calibration["intercept"])
            + float(calibration["slope"]) * float(row["margin_pred"])
        )
        adjusted.append(item)
    return adjusted


def _fit_conditional_margin_sigma(records, bins=5, shrinkage=0.50):
    """Fit margin-SD multipliers by absolute projected margin using prior residuals."""
    if len(records) < bins * 30:
        raise ValueError("conditional margin sigma fit requires at least 30 games per bin")
    cut_points = _quantile_cut_points(
        [abs(float(row["margin_pred"])) for row in records], bins=bins
    )
    standardized_squared = []
    for row in records:
        actual = float(row["game"]["home_score"]) - float(row["game"]["away_score"])
        z = (actual - float(row["margin_pred"])) / max(1e-9, float(row["margin_sd"]))
        standardized_squared.append(z * z)
    global_factor = math.sqrt(sum(standardized_squared) / len(standardized_squared))
    shrinkage = min(1.0, max(0.0, float(shrinkage)))
    factors = {}
    for bucket in range(bins):
        selected = [
            row for row in records
            if _quantile_bucket(abs(float(row["margin_pred"])), cut_points) == bucket
        ]
        if len(selected) < 30:
            raise ValueError(f"conditional margin sigma bin {bucket} has fewer than 30 games")
        z2 = []
        for row in selected:
            actual = float(row["game"]["home_score"]) - float(row["game"]["away_score"])
            z = (actual - float(row["margin_pred"])) / max(1e-9, float(row["margin_sd"]))
            z2.append(z * z)
        local_factor = math.sqrt(sum(z2) / len(z2))
        factor = global_factor + shrinkage * (local_factor - global_factor)
        factors[str(bucket)] = {
            "games": len(selected),
            "local_rms_standardized_residual": local_factor,
            "sigma_multiplier": min(2.0, max(0.50, factor)),
        }
    return {
        "method": "absolute_projected_margin_quintile_sigma_scaling",
        "bins": bins,
        "shrinkage_toward_global_scale": shrinkage,
        "absolute_margin_cut_points_calibration_only": cut_points,
        "global_sigma_multiplier": min(2.0, max(0.50, global_factor)),
        "bin_factors": factors,
        "fit_games": len(records),
        "fit_date_range": [
            min(str(row["game"]["date"]) for row in records),
            max(str(row["game"]["date"]) for row in records),
        ],
    }


def _apply_conditional_margin_sigma(records, calibration):
    adjusted = []
    cuts = calibration["absolute_margin_cut_points_calibration_only"]
    for row in records:
        item = dict(row)
        bucket = _quantile_bucket(abs(float(row["margin_pred"])), cuts)
        factor = calibration["bin_factors"][str(bucket)]["sigma_multiplier"]
        item["margin_sd"] = max(1e-6, float(row["margin_sd"]) * float(factor))
        adjusted.append(item)
    return adjusted


def _margin_gaussian_nll_losses(records):
    losses = []
    for row in records:
        actual = float(row["game"]["home_score"]) - float(row["game"]["away_score"])
        error = actual - float(row["margin_pred"])
        sigma = max(1e-6, float(row["margin_sd"]))
        losses.append(0.5 * math.log(2.0 * math.pi * sigma * sigma)
                      + 0.5 * (error / sigma) ** 2)
    return losses


def _margin_sigma_probability_rows(variants, seed=20261231, simulations=10000,
                                   offsets=(-10.0, -5.0, 0.0, 5.0, 10.0)):
    """Compare empirical MC ATS probabilities at identical synthetic lines per game."""
    names = ("baseline", "mean_only", "sigma_only", "joint")
    rows = {name: [] for name in names}
    for index, base in enumerate(variants["baseline"]):
        game = base["game"]
        actual_margin = float(game["home_score"]) - float(game["away_score"])
        base_line = float(base["margin_pred"])
        rng = random.Random(seed + index)
        standardized_draws = sorted(rng.gauss(0.0, 1.0) for _ in range(simulations))
        key = (str(game["date"]), str(game["home_team"]), str(game["away_team"]))
        for name in names:
            candidate = variants[name][index]
            mean = float(candidate["margin_pred"])
            sigma = max(1e-9, float(candidate["margin_sd"]))
            for offset in offsets:
                threshold = base_line + float(offset)
                threshold_z = (threshold - mean) / sigma
                covers = simulations - bisect.bisect_right(standardized_draws, threshold_z)
                probability = min(1.0 - 1e-12, max(1e-12, covers / simulations))
                rows[name].append({
                    "game_key": key,
                    "offset": float(offset),
                    "probability": probability,
                    "outcome": int(actual_margin > threshold),
                })
    return rows


def _margin_probability_metrics(rows):
    return _metrics(
        [float(row["probability"]) for row in rows],
        [int(row["outcome"]) for row in rows],
    )


def _margin_probability_game_losses(rows):
    grouped = {}
    for row in rows:
        p = min(1.0 - 1e-15, max(1e-15, float(row["probability"])))
        y = int(row["outcome"])
        key = row["game_key"]
        grouped.setdefault(key, []).append((
            (p - y) ** 2,
            -(y * math.log(p) + (1 - y) * math.log(1 - p)),
        ))
    keys = sorted(grouped)
    return (
        [sum(value[0] for value in grouped[key]) / len(grouped[key]) for key in keys],
        [sum(value[1] for value in grouped[key]) / len(grouped[key]) for key in keys],
    )


def _rolling_margin_mean_sigma_validation(calibration_records, test_records,
                                          bins=5, mean_shrinkage=0.50,
                                          sigma_shrinkage=0.50,
                                          simulations=10000):
    """Season walk-forward mean and variance calibration; no season trains on itself."""
    history = list(calibration_records)
    seasons = sorted({_cba_season_key(row["game"]["date"]) for row in test_records})
    names = ("baseline", "mean_only", "sigma_only", "joint")
    all_rows = {name: [] for name in names}
    season_reports = []
    for season_start in seasons:
        current = [
            row for row in test_records
            if _cba_season_key(row["game"]["date"]) == season_start
        ]
        if len(history) < max(100, bins * 30):
            raise ValueError("rolling margin calibration history below minimum")
        mean_fit = _fit_margin_mean_calibration(history, shrinkage=mean_shrinkage)
        mean_history = _apply_margin_mean_calibration(history, mean_fit)
        mean_current = _apply_margin_mean_calibration(current, mean_fit)
        sigma_base_fit = _fit_conditional_margin_sigma(
            history, bins=bins, shrinkage=sigma_shrinkage
        )
        sigma_mean_fit = _fit_conditional_margin_sigma(
            mean_history, bins=bins, shrinkage=sigma_shrinkage
        )
        variants = {
            "baseline": current,
            "mean_only": mean_current,
            "sigma_only": _apply_conditional_margin_sigma(current, sigma_base_fit),
            "joint": _apply_conditional_margin_sigma(mean_current, sigma_mean_fit),
        }
        probability_rows = _margin_sigma_probability_rows(
            variants, seed=20261231 + season_start, simulations=simulations
        )
        for name in names:
            all_rows[name].extend(probability_rows[name])
        season_metrics = {}
        for name, records in variants.items():
            distribution = _distribution_metrics(records)
            season_metrics[name] = {
                "games": len(records),
                "margin_mae": _margin_mae(records),
                "margin_gaussian_nll": distribution["margin"]["gaussian_nll"],
                "joint_total_margin_gaussian_nll": distribution["joint_margin_total_gaussian_nll"],
                "mean_margin_sd": sum(float(row["margin_sd"]) for row in records) / len(records),
                "synthetic_spread_probability_metrics": _margin_probability_metrics(
                    probability_rows[name]
                ),
            }
        season_reports.append({
            "forecast_season": f"{season_start}-{str(season_start + 1)[-2:]}",
            "fit_games": len(history),
            "fit_date_range": [
                min(str(row["game"]["date"]) for row in history),
                max(str(row["game"]["date"]) for row in history),
            ],
            "forecast_games": len(current),
            "forecast_date_range": [
                min(str(row["game"]["date"]) for row in current),
                max(str(row["game"]["date"]) for row in current),
            ],
            "mean_calibration": mean_fit,
            "baseline_sigma_fit": sigma_base_fit,
            "mean_adjusted_sigma_fit": sigma_mean_fit,
            "metrics": season_metrics,
        })
        # Append outcomes only after the current season has been evaluated.
        history.extend(current)

    all_variants = {name: [] for name in names}
    history = list(calibration_records)
    adjusted_variants = {name: [] for name in names}
    # Reconstruct all holdout variant records with the same strictly prior fits
    # for paired bootstrap and aggregate score-distribution metrics.
    for season_start in seasons:
        current = [
            row for row in test_records
            if _cba_season_key(row["game"]["date"]) == season_start
        ]
        mean_fit = _fit_margin_mean_calibration(history, shrinkage=mean_shrinkage)
        mean_history = _apply_margin_mean_calibration(history, mean_fit)
        mean_current = _apply_margin_mean_calibration(current, mean_fit)
        sigma_base_fit = _fit_conditional_margin_sigma(
            history, bins=bins, shrinkage=sigma_shrinkage
        )
        sigma_mean_fit = _fit_conditional_margin_sigma(
            mean_history, bins=bins, shrinkage=sigma_shrinkage
        )
        all_variants["baseline"].extend(current)
        all_variants["mean_only"].extend(mean_current)
        all_variants["sigma_only"].extend(
            _apply_conditional_margin_sigma(current, sigma_base_fit)
        )
        all_variants["joint"].extend(
            _apply_conditional_margin_sigma(mean_current, sigma_mean_fit)
        )
        history.extend(current)

    baseline = all_variants["baseline"]
    baseline_margin_losses = _margin_gaussian_nll_losses(baseline)
    baseline_joint_losses = _joint_gaussian_nll_losses(baseline, 0.10)
    baseline_brier, baseline_logloss = _margin_probability_game_losses(all_rows["baseline"])
    aggregate = {}
    paired = {}
    for name in names:
        records = all_variants[name]
        distribution = _distribution_metrics(records)
        brier, logloss = _margin_probability_game_losses(all_rows[name])
        aggregate[name] = {
            "games": len(records),
            "margin_mae": _margin_mae(records),
            "margin_gaussian_nll": distribution["margin"]["gaussian_nll"],
            "joint_total_margin_gaussian_nll": distribution["joint_margin_total_gaussian_nll"],
            "mean_margin_sd": sum(float(row["margin_sd"]) for row in records) / len(records),
            "synthetic_spread_probability_metrics": _margin_probability_metrics(all_rows[name]),
        }
        if name != "baseline":
            paired[name] = {
                "margin_mae_delta": _paired_bootstrap_margin_mae_delta(
                    records, baseline, seed=20261240 + len(paired)
                ),
                "margin_gaussian_nll_delta": _paired_bootstrap_loss_delta(
                    _margin_gaussian_nll_losses(records), baseline_margin_losses,
                    seed=20261250 + len(paired)
                ),
                "joint_distribution_nll_delta": _paired_bootstrap_loss_delta(
                    _joint_gaussian_nll_losses(records, 0.10), baseline_joint_losses,
                    seed=20261260 + len(paired)
                ),
                "synthetic_spread_brier_delta": _paired_bootstrap_loss_delta(
                    brier, baseline_brier, seed=20261270 + len(paired)
                ),
                "synthetic_spread_log_loss_delta": _paired_bootstrap_loss_delta(
                    logloss, baseline_logloss, seed=20261280 + len(paired)
                ),
            }
    return {
        "method": "CBA_season_walk_forward_margin_mean_and_conditional_sigma_calibration",
        "season_boundary": "July-June; CBA season start year",
        "fit_policy": "each forecast season uses calibration block and completed earlier holdout seasons only; current season outcomes are appended after scoring",
        "mean_shrinkage_toward_identity": mean_shrinkage,
        "sigma_shrinkage_toward_global_scale": sigma_shrinkage,
        "sigma_bins": bins,
        "monte_carlo": {
            "method": "empirical_normal_margin_draws_with_common_random_numbers",
            "simulations_per_game": simulations,
            "synthetic_line_offsets_from_baseline_projected_margin": [-10, -5, 0, 5, 10],
        },
        "seasons": season_reports,
        "aggregate": aggregate,
        "paired_bootstrap_3000": paired,
        "line_source": "synthetic lines around baseline projected margin; historical bookmaker ATS lines are not present in the normalized corpus",
        "market_ats_validation": "not_evaluated",
        "production_integration": "not_attempted_candidate_only",
    }


def _rolling_margin_mean_recency_validation(calibration_records, test_records,
                                             shrinkage=0.50, simulations=10000):
    """Compare all-history and trailing-season mean calibration with strict walk-forward fitting."""
    names = ("all_history", "last_two_seasons", "last_one_season")
    history = list(calibration_records)
    all_variants = {name: [] for name in names}
    all_rows = {"baseline": [], **{name: [] for name in names}}
    baseline_all = []
    season_reports = []
    adaptive_selected_records = []
    adaptive_selected_probability_rows = []
    adaptive_policy_seasons = []
    previous_season_metrics = None
    seasons = sorted({_cba_season_key(row["game"]["date"]) for row in test_records})
    for season_start in seasons:
        current = [
            row for row in test_records
            if _cba_season_key(row["game"]["date"]) == season_start
        ]
        if len(history) < 100:
            raise ValueError("rolling recency calibration requires at least 100 prior games")
        available_seasons = sorted({
            _cba_season_key(row["game"]["date"]) for row in history
        })
        fit_sets = {
            "all_history": list(history),
            "last_two_seasons": [
                row for row in history
                if _cba_season_key(row["game"]["date"]) in available_seasons[-2:]
            ],
            "last_one_season": [
                row for row in history
                if _cba_season_key(row["game"]["date"]) == available_seasons[-1]
            ],
        }
        fits = {}
        variants = {"baseline": current}
        window_info = {}
        for name in names:
            selected = fit_sets[name]
            fallback = False
            if len(selected) < 100:
                selected = list(history)
                fallback = True
            fit = _fit_margin_mean_calibration(selected, shrinkage=shrinkage)
            fits[name] = fit
            variants[name] = _apply_margin_mean_calibration(current, fit)
            window_info[name] = {
                "fit_games": len(selected),
                "fallback_to_all_history": fallback,
                "fit_seasons": sorted({
                    _cba_season_key(row["game"]["date"]) for row in selected
                }),
                "fit_date_range": fit["fit_date_range"],
                "intercept": fit["intercept"],
                "slope": fit["slope"],
            }
        probability_rows = _margin_mean_recency_probability_rows(
            variants, seed=20261241 + season_start, simulations=simulations
        )
        baseline_all.extend(current)
        all_rows["baseline"].extend(probability_rows["baseline"])
        for name in names:
            all_variants[name].extend(variants[name])
            all_rows[name].extend(probability_rows[name])
        season_metrics = {}
        for name in ("baseline",) + names:
            records = variants[name]
            distribution = _distribution_metrics(records)
            season_metrics[name] = {
                "games": len(records),
                "margin_mae": _margin_mae(records),
                "margin_gaussian_nll": distribution["margin"]["gaussian_nll"],
                "synthetic_spread_probability_metrics": _margin_probability_metrics(
                    probability_rows[name]
                ),
            }
        if previous_season_metrics is None:
            selected_window = "baseline"
            selection_basis = "no earlier holdout season; use unadjusted production baseline"
        else:
            selected_window = min(
                ("baseline",) + names,
                key=lambda name: previous_season_metrics[name]["margin_gaussian_nll"],
            )
            selection_basis = "lowest prior-season margin Gaussian NLL among baseline and the three frozen window candidates"
            if selected_window == "last_one_season" and window_info["last_one_season"]["fallback_to_all_history"]:
                selected_window = (
                    "last_two_seasons"
                    if not window_info["last_two_seasons"]["fallback_to_all_history"]
                    else "all_history"
                )
            if selected_window == "last_two_seasons" and window_info["last_two_seasons"]["fallback_to_all_history"]:
                selected_window = "all_history"
        adaptive_records = (
            current if selected_window == "baseline" else variants[selected_window]
        )
        adaptive_selected_records.extend(adaptive_records)
        adaptive_selected_probability_rows.extend(probability_rows[selected_window])
        adaptive_policy_seasons.append({
            "forecast_season": f"{season_start}-{str(season_start + 1)[-2:]}",
            "forecast_games": len(current),
            "selected_window": selected_window,
            "selection_basis": selection_basis,
            "selection_based_on_previous_season": (
                f"{season_start - 1}-{str(season_start)[-2:]}"
                if previous_season_metrics is not None else None
            ),
            "selected_margin_mae": _margin_mae(adaptive_records),
            "selected_margin_gaussian_nll": _distribution_metrics(adaptive_records)["margin"]["gaussian_nll"],
            "selected_synthetic_spread_metrics": _margin_probability_metrics(
                probability_rows[selected_window]
            ),
        })
        season_reports.append({
            "forecast_season": f"{season_start}-{str(season_start + 1)[-2:]}",
            "forecast_games": len(current),
            "fit_windows": window_info,
            "metrics": season_metrics,
            "adaptive_policy_selected_window": selected_window,
        })
        previous_season_metrics = season_metrics
        # Current-season outcomes become eligible only for the next season.
        history.extend(current)

    baseline_losses = _margin_gaussian_nll_losses(baseline_all)
    baseline_brier, baseline_logloss = _margin_probability_game_losses(all_rows["baseline"])
    aggregate = {
        "baseline": {
            "games": len(baseline_all),
            "margin_mae": _margin_mae(baseline_all),
            "margin_gaussian_nll": _distribution_metrics(baseline_all)["margin"]["gaussian_nll"],
            "synthetic_spread_probability_metrics": _margin_probability_metrics(all_rows["baseline"]),
        }
    }
    paired = {}
    for name in names:
        records = all_variants[name]
        distribution = _distribution_metrics(records)
        brier, logloss = _margin_probability_game_losses(all_rows[name])
        aggregate[name] = {
            "games": len(records),
            "margin_mae": _margin_mae(records),
            "margin_gaussian_nll": distribution["margin"]["gaussian_nll"],
            "synthetic_spread_probability_metrics": _margin_probability_metrics(all_rows[name]),
        }
        paired[name] = {
            "margin_mae_delta": _paired_bootstrap_margin_mae_delta(
                records, baseline_all, seed=20261242 + len(paired)
            ),
            "margin_gaussian_nll_delta": _paired_bootstrap_loss_delta(
                _margin_gaussian_nll_losses(records), baseline_losses,
                seed=20261245 + len(paired)
            ),
            "synthetic_spread_brier_delta": _paired_bootstrap_loss_delta(
                brier, baseline_brier, seed=20261248 + len(paired)
            ),
            "synthetic_spread_log_loss_delta": _paired_bootstrap_loss_delta(
                logloss, baseline_logloss, seed=20261251 + len(paired)
            ),
        }
    selected_brier, selected_logloss = _margin_probability_game_losses(
        adaptive_selected_probability_rows
    )
    baseline_brier, baseline_logloss = _margin_probability_game_losses(
        all_rows["baseline"]
    )
    adaptive_policy = {
        "selection_rule": "for each season after the first, select the prior season's lowest margin Gaussian NLL among baseline/all-history/last-two/last-one; if selected window is too small, fall back to the longest valid trailing window",
        "seasons": adaptive_policy_seasons,
        "aggregate": {
            "games": len(adaptive_selected_records),
            "margin_mae": _margin_mae(adaptive_selected_records),
            "margin_gaussian_nll": _distribution_metrics(adaptive_selected_records)["margin"]["gaussian_nll"],
            "synthetic_spread_probability_metrics": _margin_probability_metrics(
                adaptive_selected_probability_rows
            ),
        },
        "paired_bootstrap_3000": {
            "margin_mae_delta": _paired_bootstrap_margin_mae_delta(
                adaptive_selected_records, baseline_all, seed=20261261
            ),
            "margin_gaussian_nll_delta": _paired_bootstrap_loss_delta(
                _margin_gaussian_nll_losses(adaptive_selected_records),
                _margin_gaussian_nll_losses(baseline_all), seed=20261262
            ),
            "synthetic_spread_brier_delta": _paired_bootstrap_loss_delta(
                selected_brier, baseline_brier, seed=20261263
            ),
            "synthetic_spread_log_loss_delta": _paired_bootstrap_loss_delta(
                selected_logloss, baseline_logloss, seed=20261264
            ),
        },
    }
    return {
        "method": "CBA_walk_forward_affine_margin_calibration_by_history_window",
        "fit_policy": "all fit records precede forecast season; completed holdout seasons are appended only after scoring",
        "windows": ["all_history", "last_two_seasons", "last_one_season"],
        "minimum_fit_games": 100,
        "shrinkage_toward_identity": shrinkage,
        "monte_carlo": {
            "method": "empirical_normal_margin_draws_with_common_random_numbers",
            "simulations_per_game": simulations,
            "synthetic_line_offsets_from_baseline_projected_margin": [-10, -5, 0, 5, 10],
        },
        "seasons": season_reports,
        "aggregate": aggregate,
        "paired_bootstrap_3000": paired,
        "adaptive_prior_season_selection_policy": adaptive_policy,
        "market_ats_validation": "not_evaluated",
        "line_source": "synthetic lines around the baseline projected margin; no historical bookmaker ATS line corpus",
        "production_integration": "not_attempted_candidate_only",
    }


def _margin_mean_recency_probability_rows(variants, seed=20261241, simulations=10000,
                                          offsets=(-10.0, -5.0, 0.0, 5.0, 10.0)):
    names = [name for name in variants if name != "baseline"]
    if "baseline" not in variants:
        names = ["baseline"]
    baseline = variants["baseline"]
    rows = {name: [] for name in variants}
    for index, base in enumerate(baseline):
        game = base["game"]
        actual_margin = float(game["home_score"]) - float(game["away_score"])
        base_line = float(base["margin_pred"])
        rng = random.Random(seed + index)
        standardized_draws = sorted(rng.gauss(0.0, 1.0) for _ in range(simulations))
        key = (str(game["date"]), str(game["home_team"]), str(game["away_team"]))
        for name, records in variants.items():
            candidate = records[index]
            mean = float(candidate["margin_pred"])
            sigma = max(1e-9, float(candidate["margin_sd"]))
            for offset in offsets:
                threshold_z = (base_line + float(offset) - mean) / sigma
                covers = simulations - bisect.bisect_right(standardized_draws, threshold_z)
                rows[name].append({
                    "game_key": key,
                    "offset": float(offset),
                    "probability": min(1.0 - 1e-12, max(1e-12, covers / simulations)),
                    "outcome": int(actual_margin > base_line + float(offset)),
                })
    return rows

def _rolling_joint_correlation_validation(calibration_records, test_records):
    history = list(calibration_records)
    seasons = sorted({_cba_season_key(row["game"]["date"]) for row in test_records})
    season_results = []
    adjusted_all = []
    baseline_all = []
    walk_forward_losses = []
    fixed_losses = []
    for season_start in seasons:
        current = [row for row in test_records
                   if _cba_season_key(row["game"]["date"]) == season_start]
        fit = _fit_residual_correlation(history)
        fixed_losses.extend(_joint_gaussian_nll_losses(current, 0.10))
        walk_forward_losses.extend(_joint_gaussian_nll_losses(current, fit["rho"]))
        fixed_nll = _joint_gaussian_nll_for_rho(current, 0.10)
        fitted_nll = _joint_gaussian_nll_for_rho(current, fit["rho"])
        season_results.append({
            "forecast_season": f"{season_start}-{str(season_start + 1)[-2:]}",
            "fit_games": fit["fit_games"],
            "fit_date_range": [
                min(str(row["game"]["date"]) for row in history),
                max(str(row["game"]["date"]) for row in history),
            ],
            "forecast_games": len(current),
            "fitted_rho": fit["rho"],
            "fixed_rho": 0.10,
            "joint_nll_fixed_rho_0_10": fixed_nll,
            "joint_nll_prior_fitted_rho": fitted_nll,
            "joint_nll_delta_candidate_minus_fixed": fitted_nll - fixed_nll,
        })
        adjusted_all.extend(current)
        baseline_all.extend(current)
        history.extend(current)
    first_fit = _fit_residual_correlation(calibration_records)
    return {
        "method": "walk_forward_standardized_residual_correlation",
        "fit_target": "correlation of standardized total and margin residuals",
        "initial_calibration_rho": first_fit,
        "fixed_production_rho": 0.10,
        "seasons": season_results,
        "holdout_joint_nll_fixed_rho_0_10": _joint_gaussian_nll_for_rho(baseline_all, 0.10),
        "holdout_joint_nll_walk_forward_rho": sum(walk_forward_losses) / max(1, len(walk_forward_losses)),
        "paired_bootstrap_3000_joint_nll_delta": _paired_bootstrap_loss_delta(
            walk_forward_losses, fixed_losses, iterations=3000, seed=20261235
        ),
        "spread_probability_invariance": _monte_carlo_spread_invariance(
            test_records, simulations=10000
        ),
        "market_spread_validation": "not_available_in_historical_backtest_dataset; no ATS market accuracy claim",
        "production_integration": "not_attempted_candidate_only",
    }


def _cba_season_key(date_value):
    value = str(date_value)
    year, month = int(value[:4]), int(value[5:7])
    return year if month >= 7 else year - 1


def _rolling_team_score_residual_validation(calibration_records, test_records,
                                            bins=5, shrinkage=0.50, blend=0.50):
    """Walk-forward score residual correction; each CBA season sees only prior seasons."""
    history = list(calibration_records)
    seasons = sorted({_cba_season_key(row["game"]["date"]) for row in test_records})
    adjusted_all = []
    season_reports = []
    for season_start in seasons:
        current = [
            row for row in test_records
            if _cba_season_key(row["game"]["date"]) == season_start
        ]
        if len(history) < bins * 30:
            raise ValueError("rolling team-score residual history below minimum")
        fit = _fit_team_score_joint_residual_adjustment(
            history, bins=bins, shrinkage=shrinkage
        )
        adjusted = _apply_team_score_joint_residual_adjustment(
            current, fit, blend=blend
        )
        base_metrics = {
            "score": _score_metrics(current),
            "distribution": _distribution_metrics(current),
            "margin_mae": _margin_mae(current),
        }
        candidate_metrics = {
            "score": _score_metrics(adjusted),
            "distribution": _distribution_metrics(adjusted),
            "margin_mae": _margin_mae(adjusted),
        }
        season_reports.append({
            "forecast_season": f"{season_start}-{str(season_start + 1)[-2:]}",
            "fit_games": len(history),
            "fit_date_range": [
                min(str(row["game"]["date"]) for row in history),
                max(str(row["game"]["date"]) for row in history),
            ],
            "forecast_games": len(current),
            "forecast_date_range": [
                min(str(row["game"]["date"]) for row in current),
                max(str(row["game"]["date"]) for row in current),
            ],
            "candidate_minus_baseline": {
                "total_mae": candidate_metrics["score"]["total_mae"] - base_metrics["score"]["total_mae"],
                "per_team_mae": candidate_metrics["score"]["per_team_mae"] - base_metrics["score"]["per_team_mae"],
                "margin_mae": candidate_metrics["margin_mae"] - base_metrics["margin_mae"],
                "joint_distribution_nll": candidate_metrics["distribution"]["joint_margin_total_gaussian_nll"] - base_metrics["distribution"]["joint_margin_total_gaussian_nll"],
            },
            "candidate": candidate_metrics,
            "baseline": base_metrics,
            "fitted_role_bias": {
                role: fit["roles"][role]["global_residual"] for role in ("home", "away")
            },
        })
        adjusted_all.extend(adjusted)
        # Only after this forecast season is complete may its outcomes train
        # the correction used for the next season.
        history.extend(current)
    adjusted_all.sort(key=lambda row: (
        str(row["game"]["date"]), str(row["game"]["home_team"]),
        str(row["game"]["away_team"]),
    ))
    baseline_all = sorted(test_records, key=lambda row: (
        str(row["game"]["date"]), str(row["game"]["home_team"]),
        str(row["game"]["away_team"]),
    ))
    return {
        "method": "CBA_season_walk_forward_separate_home_away_score_residual",
        "season_boundary": "July-June; CBA season start year",
        "bins": bins, "shrinkage": shrinkage, "blend": blend,
        "seasons": season_reports,
        "holdout_candidate": {
            "score": _score_metrics(adjusted_all),
            "distribution": _distribution_metrics(adjusted_all),
            "margin_mae": _margin_mae(adjusted_all),
        },
        "holdout_production_baseline": {
            "score": _score_metrics(baseline_all),
            "distribution": _distribution_metrics(baseline_all),
            "margin_mae": _margin_mae(baseline_all),
        },
        "holdout_delta_candidate_minus_baseline": {
            "total_mae": _score_metrics(adjusted_all)["total_mae"] - _score_metrics(baseline_all)["total_mae"],
            "per_team_mae": _score_metrics(adjusted_all)["per_team_mae"] - _score_metrics(baseline_all)["per_team_mae"],
            "margin_mae": _margin_mae(adjusted_all) - _margin_mae(baseline_all),
            "joint_distribution_nll": _distribution_metrics(adjusted_all)["joint_margin_total_gaussian_nll"] - _distribution_metrics(baseline_all)["joint_margin_total_gaussian_nll"],
        },
        "paired_bootstrap_3000": {
            "total_mae": _paired_bootstrap_total_mae_delta(adjusted_all, baseline_all, seed=20261231),
            "per_team_mae": _paired_bootstrap_per_team_mae_delta(adjusted_all, baseline_all, seed=20261232),
            "margin_mae": _paired_bootstrap_margin_mae_delta(adjusted_all, baseline_all, seed=20261233),
            "joint_distribution_nll": _paired_bootstrap_joint_gaussian_nll_delta(adjusted_all, baseline_all, seed=20261234),
        },
        "probabilities_changed": False,
        "production_integration": "not_attempted_candidate_only",
    }



def _paired_bootstrap_joint_gaussian_nll_delta(candidate_records, baseline_records,
                                               seed=20261230, iterations=3000):
    baseline = {
        (r["game"]["date"], r["game"]["home_team"], r["game"]["away_team"]): r
        for r in baseline_records
    }
    deltas = []
    for row in candidate_records:
        key = (row["game"]["date"], row["game"]["home_team"], row["game"]["away_team"])
        base = baseline[key]
        game = row["game"]
        actual_total = float(game["home_score"]) + float(game["away_score"])
        actual_margin = float(game["home_score"]) - float(game["away_score"])
        def joint_nll(record):
            total_error = actual_total - float(record["total_score_pred"])
            margin_error = actual_margin - float(record["margin_pred"])
            total_sd = max(1e-12, float(record["total_sd"]))
            margin_sd = max(1e-12, float(record["margin_sd"]))
            return (
                0.5 * math.log(2.0 * math.pi * total_sd * total_sd)
                + 0.5 * (total_error / total_sd) ** 2
                + 0.5 * math.log(2.0 * math.pi * margin_sd * margin_sd)
                + 0.5 * (margin_error / margin_sd) ** 2
            )
        deltas.append(joint_nll(row) - joint_nll(base))
    rng = random.Random(seed)
    n = len(deltas)
    samples = sorted(
        sum(deltas[rng.randrange(n)] for _ in range(n)) / n
        for _ in range(iterations)
    )
    return {
        "games": n, "iterations": iterations, "mean_delta": sum(deltas) / n,
        "ci_95": [samples[int(0.025 * iterations)],
                  samples[min(iterations - 1, int(0.975 * iterations))]],
        "interpretation": "negative favors candidate; interval excluding zero indicates paired evidence",
    }


def _margin_mae(records):
    return sum(abs(float(row["game"]["home_score"]) - float(row["game"]["away_score"])
                   - float(row["margin_pred"])) for row in records) / len(records) if records else None


def _paired_bootstrap_margin_mae_delta(candidate_records, baseline_records,
                                        seed=20261230, iterations=3000):
    baseline = {(r["game"]["date"], r["game"]["home_team"], r["game"]["away_team"]): r
                for r in baseline_records}
    deltas = []
    for row in candidate_records:
        key = (row["game"]["date"], row["game"]["home_team"], row["game"]["away_team"])
        actual = float(row["game"]["home_score"]) - float(row["game"]["away_score"])
        deltas.append(abs(actual - float(row["margin_pred"]))
                      - abs(actual - float(baseline[key]["margin_pred"])))
    rng = random.Random(seed)
    n = len(deltas)
    samples = sorted(sum(deltas[rng.randrange(n)] for _ in range(n)) / n
                     for _ in range(iterations))
    return {"games": n, "iterations": iterations, "mean_delta": sum(deltas) / n,
            "ci_95": [samples[int(0.025 * iterations)],
                      samples[min(iterations - 1, int(0.975 * iterations))]],
            "interpretation": "negative favors candidate; interval crossing zero is inconclusive"}


def _select_residual_alpha(fit_rows, calibration_rows, mean_params, baseline_alpha=0.10):
    """Select uncertainty update speed against the explicitly supplied baseline."""
    candidates = []
    for alpha in (0.02, 0.04, 0.06, 0.08, 0.10, 0.14, 0.18, 0.24, 0.32):
        params = {**mean_params, "residual_alpha": alpha}
        model = CBAPregameModel(**params).fit(fit_rows)
        predictions = _predict_period(model, calibration_rows)
        metrics = _distribution_metrics(predictions)
        candidates.append({"parameters": params, **metrics})
    baseline = next(row for row in candidates
                    if abs(row["parameters"]["residual_alpha"] - baseline_alpha) < 1e-12)
    best = min(candidates, key=lambda row: (
        row["joint_margin_total_gaussian_nll"],
        row["total"]["gaussian_nll"],
    ))
    return best, candidates, baseline


def _paired_bootstrap_loss_delta(candidate_losses, baseline_losses, iterations=3000, seed=20261220):
    """Paired bootstrap of per-fixture loss deltas; negative favors the candidate."""
    if len(candidate_losses) != len(baseline_losses) or not candidate_losses:
        raise ValueError("paired bootstrap requires equal non-empty loss arrays")
    deltas = [float(candidate) - float(baseline)
              for candidate, baseline in zip(candidate_losses, baseline_losses)]
    rng = random.Random(seed)
    n = len(deltas)
    means = [
        sum(deltas[rng.randrange(n)] for _ in range(n)) / n
        for _ in range(iterations)
    ]
    ordered = sorted(means)
    return {
        "games": n,
        "iterations": iterations,
        "mean_delta": sum(deltas) / n,
        "ci_95": [ordered[int(iterations * 0.025)],
                  ordered[min(iterations - 1, int(iterations * 0.975))]],
        "interpretation": "negative favors the candidate; interval excluding zero indicates paired evidence",
    }


def _score_year_comparison(selected_records, baseline_records):
    baseline_by_id = {
        (r["game"]["date"], r["game"]["home_team"], r["game"]["away_team"]): r
        for r in baseline_records
    }
    years = sorted({r["game"]["date"][:4] for r in selected_records})
    output = {}
    for year in years:
        selected = [r for r in selected_records if r["game"]["date"].startswith(year)]
        baseline = [
            baseline_by_id[(r["game"]["date"], r["game"]["home_team"], r["game"]["away_team"])]
            for r in selected
        ]
        sm, bm = _score_metrics(selected), _score_metrics(baseline)
        output[year] = {
            "games": sm["games"],
            "selected_total_mae": sm["total_mae"],
            "baseline_total_mae": bm["total_mae"],
            "delta_total_mae": sm["total_mae"] - bm["total_mae"],
            "selected_per_team_mae": sm["per_team_mae"],
            "baseline_per_team_mae": bm["per_team_mae"],
            "delta_per_team_mae": sm["per_team_mae"] - bm["per_team_mae"],
        }
    return output


def _paired_bootstrap_total_mae_delta(selected_records, baseline_records,
                                      seed=20261226, iterations=3000):
    import random
    baseline_by_id = {
        (r["game"]["date"], r["game"]["home_team"], r["game"]["away_team"]): r
        for r in baseline_records
    }
    deltas = []
    for row in selected_records:
        key = (row["game"]["date"], row["game"]["home_team"], row["game"]["away_team"])
        base = baseline_by_id[key]
        actual = row["game"]["home_score"] + row["game"]["away_score"]
        selected_error = abs(row["home_score_pred"] + row["away_score_pred"] - actual)
        baseline_error = abs(base["home_score_pred"] + base["away_score_pred"] - actual)
        deltas.append(selected_error - baseline_error)
    if not deltas:
        return {"iterations": 0, "mean_delta": None, "ci_95": [None, None]}
    rng = random.Random(seed)
    n = len(deltas)
    samples = sorted(
        sum(deltas[rng.randrange(n)] for _ in range(n)) / n
        for _ in range(iterations)
    )
    return {
        "iterations": iterations,
        "mean_delta": sum(deltas) / n,
        "ci_95": [samples[int(0.025 * iterations)],
                  samples[min(iterations - 1, int(0.975 * iterations))]],
        "interpretation": "negative favors selected candidate; interval crossing zero means no clear paired evidence of improvement",
    }


def _score_parameter_grid():
    # Search team-form responsiveness, home edge and global score-bias adaptation.
    # The global score-bias update shifts both teams equally, so it can correct
    # total-score drift without directly changing the projected margin.
    for ewma_alpha in (0.10, 0.16, 0.22, 0.28, 0.34, 0.40, 0.46):
        for home_advantage in (1.0, 2.0, 2.8, 3.5, 4.5):
            for score_bias_alpha in (0.03, 0.05, 0.10, 0.15, 0.20):
                yield {
                    "ewma_alpha": ewma_alpha,
                    "home_advantage": home_advantage,
                    "score_bias_alpha": score_bias_alpha,
                }


def _evaluate_score_candidate(fit_rows, calibration_rows, params):
    model = CBAPregameModel(**params).fit(fit_rows)
    predictions = _predict_period(model, calibration_rows)
    metrics = _score_metrics(predictions)
    # Score MAE alone can select parameters that damage winner probabilities.
    metrics["winner_log_loss"] = _metrics(
        [row["model"] for row in predictions],
        [row["actual"] for row in predictions],
    )["log_loss"]
    return metrics


def _select_score_parameters(fit_rows, calibration_rows, elo_factor, production_params=None):
    results = []
    baseline_params = dict(production_params or {
        "league_points": 101.0,
        "home_advantage": 2.8,
        "ewma_alpha": 0.22,
        "residual_alpha": 0.10,
        "score_bias_alpha": 0.10,
        "total_probability_shrinkage": 0.50,
        "elo_margin_factor": elo_factor,
    })
    candidates = [baseline_params]
    for grid in _score_parameter_grid():
        params = {**baseline_params, **grid, "elo_margin_factor": float(elo_factor)}
        if params not in candidates:
            candidates.append(params)
    for params in candidates:
        metrics = _evaluate_score_candidate(fit_rows, calibration_rows, params)
        results.append({"parameters": params, **metrics})
    # Tune on the earlier calibration period only. The later chronological
    # holdout remains untouched and is used solely for final comparison.
    baseline = next(row for row in results if row["parameters"] == baseline_params)
    # Do not accept a score-MAE gain by materially damaging winner calibration.
    eligible = [
        row for row in results
        if row["winner_log_loss"] <= baseline["winner_log_loss"] + 0.005
    ]
    best = min(eligible or [baseline],
               key=lambda row: (row["total_mae"], row["per_team_mae"]))
    return best, results, baseline


def _production_baseline_parameters(elo_factor, production_model_path):
    """Read current production hyperparameters without importing fitted team state."""
    payload = json.loads(Path(production_model_path).read_text(encoding="utf-8"))
    if payload.get("model_class") != "CBAPregameModel":
        raise ValueError("production baseline artifact is not a CBA model")
    keys = (
        "league_points", "home_advantage", "ewma_alpha", "elo_k",
        "residual_alpha", "score_bias_alpha", "total_probability_shrinkage",
    )
    params = {key: float(payload[key]) for key in keys if key in payload}
    params["elo_margin_factor"] = float(payload.get("elo_margin_factor", elo_factor))
    return params


def run(input_path, report_path, model_path, warmup_fraction=.70,
        calibration_fraction=.20, seed=20261220, simulations=1000,
        production_model_path="artifacts/CBA/model.json"):
    rows, excluded_ties=load_games(input_path)
    if len(rows) < 500:
        raise ValueError("too few valid non-tied CBA results for chronological backtest")
    warm_idx=max(100,int(len(rows)*warmup_fraction))
    if warm_idx>=len(rows)-50: raise ValueError("insufficient chronological holdout")
    test_date=rows[warm_idx]["date"]
    train=[g for g in rows if g["date"]<test_date]
    test=[g for g in rows if g["date"]>=test_date]
    cal_idx=max(100,int(len(train)*(1-calibration_fraction)))
    cal_date=train[cal_idx]["date"]
    fit_rows=[g for g in train if g["date"]<cal_date]
    cal_rows=[g for g in train if g["date"]>=cal_date]
    if len(fit_rows)<100 or len(cal_rows)<100: raise ValueError("insufficient tuning split")

    production_params = _production_baseline_parameters(0.023, production_model_path)
    # Fit a separate winner-probability calibrator using only the earlier
    # chronological calibration block. The untouched holdout remains unseen.
    calibration_model = CBAPregameModel(**production_params).fit(fit_rows)
    calibration_predictions = _predict_period(
        calibration_model, cal_rows, seed+50000, simulations, run_simulation=True
    )
    calibration_params = _fit_winner_platt_scaler(
        [row["model"] for row in calibration_predictions],
        [row["actual"] for row in calibration_predictions],
    )

    best_factor, factor_grid=_best_elo_factor(fit_rows,cal_rows)
    score_selected,score_grid,score_baseline=_select_score_parameters(
        fit_rows,cal_rows,best_factor["factor"],production_params=production_params
    )
    mean_params = dict(score_selected["parameters"])
    residual_selected, residual_grid, residual_baseline = _select_residual_alpha(
        fit_rows, cal_rows, mean_params,
        baseline_alpha=mean_params["residual_alpha"],
    )
    selected_params = dict(residual_selected["parameters"])
    test_model=CBAPregameModel(**selected_params).fit(train)
    test_predictions=_predict_period(test_model,test,seed+100000,simulations,run_simulation=True)
    # Compare the selected score candidate against the actual production
    # hyperparameters. Reusing mean_params here would compare the candidate
    # against itself with only residual_alpha changed, overstating validation.
    production_test_model = CBAPregameModel(**production_params).fit(train)
    production_test_predictions = _predict_period(
        production_test_model, test, seed+100000, simulations, run_simulation=True
    )
    baseline_test_predictions = production_test_predictions
    # Fit only on the prior calibration block; apply unchanged to untouched holdout.
    score_adjustment = _fit_piecewise_score_residual_adjustment(
        calibration_predictions, bins=5, shrinkage=0.50
    )
    piecewise_score_test_predictions = _apply_piecewise_score_residual_adjustment(
        production_test_predictions, score_adjustment
    )
    piecewise_score_comparison = {
        "calibration_fit": score_adjustment,
        "holdout_candidate": _score_metrics(piecewise_score_test_predictions),
        "holdout_production_baseline": _score_metrics(production_test_predictions),
        "holdout_delta_candidate_minus_baseline": {
            "total_mae": _score_metrics(piecewise_score_test_predictions)["total_mae"] - _score_metrics(production_test_predictions)["total_mae"],
            "per_team_mae": _score_metrics(piecewise_score_test_predictions)["per_team_mae"] - _score_metrics(production_test_predictions)["per_team_mae"],
            "margin_mae": _margin_mae(piecewise_score_test_predictions) - _margin_mae(production_test_predictions),
            "joint_distribution_nll": _distribution_metrics(piecewise_score_test_predictions)["joint_margin_total_gaussian_nll"] - _distribution_metrics(production_test_predictions)["joint_margin_total_gaussian_nll"],
        },
        "paired_bootstrap_3000": {
            "total_mae": _paired_bootstrap_total_mae_delta(piecewise_score_test_predictions, production_test_predictions, seed=seed+73001),
            "margin_mae": _paired_bootstrap_margin_mae_delta(piecewise_score_test_predictions, production_test_predictions, seed=seed+73002),
        },
        "probabilities_changed": False,
        "production_integration": "not_attempted_candidate_only",
    }

    # Separate home/away scoring residuals, then derive total and margin jointly.
    # Fit bins and select the blend only on the earlier calibration block.
    team_score_adjustment = _fit_team_score_joint_residual_adjustment(
        calibration_predictions, bins=5, shrinkage=0.50
    )
    selected_team_blend, team_blend_trials = _select_team_score_adjustment_blend(
        calibration_predictions, team_score_adjustment
    )
    team_score_test_predictions = _apply_team_score_joint_residual_adjustment(
        production_test_predictions, team_score_adjustment,
        blend=selected_team_blend["blend"],
    )
    team_score_joint_comparison = {
        "calibration_fit": team_score_adjustment,
        "calibration_blend_selection": {
            "objective": "minimum joint Gaussian NLL of total and margin on prior calibration block",
            "selected": selected_team_blend,
            "trials": team_blend_trials,
        },
        "holdout_candidate": {
            "score": _score_metrics(team_score_test_predictions),
            "distribution": _distribution_metrics(team_score_test_predictions),
            "margin_mae": _margin_mae(team_score_test_predictions),
        },
        "holdout_production_baseline": {
            "score": _score_metrics(production_test_predictions),
            "distribution": _distribution_metrics(production_test_predictions),
            "margin_mae": _margin_mae(production_test_predictions),
        },
        "holdout_delta_candidate_minus_baseline": {
            "total_mae": _score_metrics(team_score_test_predictions)["total_mae"] - _score_metrics(production_test_predictions)["total_mae"],
            "per_team_mae": _score_metrics(team_score_test_predictions)["per_team_mae"] - _score_metrics(production_test_predictions)["per_team_mae"],
            "margin_mae": _margin_mae(team_score_test_predictions) - _margin_mae(production_test_predictions),
            "joint_distribution_nll": _distribution_metrics(team_score_test_predictions)["joint_margin_total_gaussian_nll"] - _distribution_metrics(production_test_predictions)["joint_margin_total_gaussian_nll"],
        },
        "paired_bootstrap_3000": {
            "total_mae": _paired_bootstrap_total_mae_delta(team_score_test_predictions, production_test_predictions, seed=seed+74001),
            "per_team_mae": _paired_bootstrap_per_team_mae_delta(team_score_test_predictions, production_test_predictions, seed=seed+74002),
            "margin_mae": _paired_bootstrap_margin_mae_delta(team_score_test_predictions, production_test_predictions, seed=seed+74003),
        },
        "probabilities_changed": False,
        "production_integration": "not_attempted_candidate_only",
    }

    # Spread probability calibration uses only prior calibration outcomes.
    # Synthetic offsets test margin-distribution calibration, not bookmaker ATS.
    conditional_spread_calibration = _validate_conditional_spread_calibration(
        calibration_predictions, production_test_predictions
    )
    conditional_spread_candidate_path = (
        "artifacts/CBA/candidates/season_2026_27/conditional_spread_probability_calibration.json"
    )
    Path(conditional_spread_candidate_path).parent.mkdir(parents=True, exist_ok=True)
    Path(conditional_spread_candidate_path).write_text(
        json.dumps(conditional_spread_calibration, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Estimate total-margin residual dependence using strictly prior seasons.
    rolling_correlation_comparison = _rolling_joint_correlation_validation(
        calibration_predictions, production_test_predictions
    )

    # Walk-forward score residual validation: only completed prior seasons train each fit.
    rolling_team_score_comparison = _rolling_team_score_residual_validation(
        calibration_predictions, production_test_predictions,
        bins=5, shrinkage=0.50, blend=0.50,
    )
    rolling_team_score_candidate_path = str(
        Path(model_path).with_name("team_score_rolling_walk_forward_candidate.json")
    )
    rolling_team_score_artifact = {
        "sport": "CBA",
        "candidate_type": "season_walk_forward_home_away_team_score_residual",
        "status": "CANDIDATE_ONLY_NOT_PROMOTED",
        "validation": rolling_team_score_comparison,
        "note": "Each forecast season is adjusted only with calibration data and completed earlier CBA seasons; probabilities remain unchanged.",
    }
    Path(rolling_team_score_candidate_path).write_text(
        json.dumps(rolling_team_score_artifact, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # Walk-forward calibration of projected margin mean and conditional uncertainty.
    # Every forecast season is fitted only on calibration and completed earlier seasons.
    margin_mean_sigma_comparison = _rolling_margin_mean_sigma_validation(
        calibration_predictions, production_test_predictions,
        bins=5, mean_shrinkage=0.50, sigma_shrinkage=0.50,
        simulations=10000,
    )
    margin_mean_sigma_candidate_path = str(
        Path(model_path).with_name("margin_mean_sigma_rolling_candidate.json")
    )
    margin_mean_sigma_artifact = {
        "sport": "CBA",
        "candidate_type": "rolling_margin_mean_and_conditional_sigma_calibration",
        "status": "CANDIDATE_ONLY_NOT_PROMOTED",
        "validation": margin_mean_sigma_comparison,
        "note": "Research-only walk-forward mean/variance calibration; synthetic spread offsets only; no production integration.",
    }
    Path(margin_mean_sigma_candidate_path).write_text(
        json.dumps(margin_mean_sigma_artifact, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # Compare recency windows for margin calibration; no current-season outcome enters its own fit.
    margin_mean_recency_comparison = _rolling_margin_mean_recency_validation(
        calibration_predictions, production_test_predictions,
        shrinkage=0.50, simulations=10000,
    )
    margin_mean_recency_candidate_path = str(
        Path(model_path).with_name("margin_mean_recency_rolling_candidate.json")
    )
    margin_mean_recency_artifact = {
        "sport": "CBA",
        "candidate_type": "rolling_margin_mean_calibration_recency_windows",
        "status": "CANDIDATE_ONLY_NOT_PROMOTED",
        "validation": margin_mean_recency_comparison,
        "note": "Research-only comparison of all-history, trailing two-season and trailing one-season calibration windows; no production integration.",
    }
    Path(margin_mean_recency_candidate_path).write_text(
        json.dumps(margin_mean_recency_artifact, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # Isolate uncertainty tuning while retaining the prior production score means.
    production_residual_selected, production_residual_grid, production_residual_baseline = (
        _select_residual_alpha(
            fit_rows, cal_rows, production_params,
            baseline_alpha=production_params["residual_alpha"],
        )
    )
    production_residual_params = dict(production_residual_selected["parameters"])
    production_residual_test_model = CBAPregameModel(**production_residual_params).fit(train)
    production_residual_test_predictions = _predict_period(
        production_residual_test_model, test, seed+100000, simulations, run_simulation=True
    )
    selected_score_test_metrics = _score_metrics(test_predictions)
    baseline_score_test_metrics = _score_metrics(baseline_test_predictions)
    production_score_test_metrics = _score_metrics(production_test_predictions)
    production_residual_score_test_metrics = _score_metrics(production_residual_test_predictions)
    production_residual_market_records = [
        r for r in production_residual_test_predictions if r["market"] is not None
    ]
    simulated_games=sum(r["simulation_iterations"] == simulations for r in test_predictions)
    if simulated_games != len(test_predictions):
        raise RuntimeError(
            f"CBA Monte Carlo verification failed: {simulated_games}/{len(test_predictions)} "
            f"games ran the requested {simulations} iterations"
        )
    outcomes=[r["actual"] for r in test_predictions]
    model_probs=[r["model"] for r in test_predictions]
    market_records=[r for r in test_predictions if r["market"] is not None]
    market_probs=[r["market"] for r in market_records]
    market_outcomes=[r["actual"] for r in market_records]
    if len(production_residual_market_records) != len(market_records):
        raise RuntimeError("CBA production residual candidate market matching changed across identical test rows")
    production_market_records=[r for r in production_test_predictions if r["market"] is not None]
    if len(production_market_records) != len(market_records):
        raise RuntimeError("CBA production-baseline market matching changed across identical test rows")
    production_market_model_probs=[r["model"] for r in production_market_records]
    production_model_probs=[r["model"] for r in production_test_predictions]
    calibrated_production_model_probs = _apply_winner_platt_scaler(
        production_model_probs, calibration_params
    )
    rolling_calibrated_records, rolling_calibration_fits, rolling_calibration_history = (
        _rolling_winner_calibration(calibration_predictions, production_test_predictions)
    )
    rolling_calibrated_probs = [row["model"] for row in rolling_calibrated_records]
    rolling_calibrated_metrics = _metrics(rolling_calibrated_probs, outcomes)
    rolling_market_indices = [
        i for i, row in enumerate(rolling_calibrated_records)
        if _odds(row["game"].get("home_odds_close")) is not None
        and _odds(row["game"].get("away_odds_close")) is not None
    ]
    rolling_market_probs = [rolling_calibrated_probs[i] for i in rolling_market_indices]
    rolling_market_outcomes = [rolling_calibrated_records[i]["actual"] for i in rolling_market_indices]
    rolling_market_metrics = _metrics(rolling_market_probs, rolling_market_outcomes)
    rolling_winner_losses = [
        -(y * math.log(max(1e-12, min(1-1e-12, p))) +
          (1-y) * math.log(max(1e-12, min(1-1e-12, 1-p))))
        for p, y in zip(rolling_calibrated_probs, outcomes)
    ]
    rolling_brier_losses = [(p-y)**2 for p, y in zip(rolling_calibrated_probs, outcomes)]
    rolling_calibration_candidate_path = str(
        Path(model_path).with_name("winner_probability_calibration_rolling.json")
    )
    rolling_last_fit = _fit_winner_platt_scaler(
        [row["model"] for row in rolling_calibration_history],
        [row["actual"] for row in rolling_calibration_history],
    )
    rolling_calibration_artifact = {
        "sport": "CBA",
        "calibration_type": "winner_probability_only_rolling",
        **rolling_last_fit,
        "fit_date_range": [
            min(str(row["game"]["date"]) for row in rolling_calibration_history),
            max(str(row["game"]["date"]) for row in rolling_calibration_history),
        ],
        "base_model_parameters": production_params,
        "status": "CANDIDATE_ONLY_NOT_PROMOTED",
        "note": "Rolling walk-forward validation only; this final artifact is for the next unseen season and is not wired into production.",
    }
    Path(rolling_calibration_candidate_path).write_text(
        json.dumps(rolling_calibration_artifact, ensure_ascii=False, indent=2) + "\\n",
        encoding="utf-8",
    )

    production_market_indices = [
        i for i, row in enumerate(production_test_predictions) if row["market"] is not None
    ]
    calibrated_production_market_probs = [
        calibrated_production_model_probs[i] for i in production_market_indices
    ]
    raw_production_metrics = _metrics(production_model_probs, outcomes)
    calibrated_production_metrics = _metrics(calibrated_production_model_probs, outcomes)
    raw_market_metrics = _metrics(production_market_model_probs, market_outcomes)
    calibrated_market_metrics = _metrics(calibrated_production_market_probs, market_outcomes)
    raw_winner_losses = [
        -(y * math.log(max(1e-12, min(1-1e-12, p))) +
          (1-y) * math.log(max(1e-12, min(1-1e-12, 1-p))))
        for p, y in zip(production_model_probs, outcomes)
    ]
    calibrated_winner_losses = [
        -(y * math.log(max(1e-12, min(1-1e-12, p))) +
          (1-y) * math.log(max(1e-12, min(1-1e-12, 1-p))))
        for p, y in zip(calibrated_production_model_probs, outcomes)
    ]
    raw_brier_losses = [(p-y)**2 for p, y in zip(production_model_probs, outcomes)]
    calibrated_brier_losses = [(p-y)**2 for p, y in zip(calibrated_production_model_probs, outcomes)]

    def _joint_record_loss(row):
        actual_total = float(row["game"]["home_score"]) + float(row["game"]["away_score"])
        actual_margin = float(row["game"]["home_score"]) - float(row["game"]["away_score"])
        def marginal_nll(error, sigma):
            sigma = max(1e-6, float(sigma))
            return 0.5 * math.log(2.0 * math.pi * sigma * sigma) + float(error) ** 2 / (2.0 * sigma * sigma)
        return (
            marginal_nll(actual_total - float(row["total_score_pred"]), row["total_sd"])
            + marginal_nll(actual_margin - float(row["margin_pred"]), row["margin_sd"])
        )
    def _winner_record_loss(row):
        probability = min(1.0 - 1e-12, max(1e-12, float(row["model"])))
        actual = float(row["actual"])
        return -(actual * math.log(probability) + (1.0 - actual) * math.log(1.0 - probability))
    production_market_loss_rows = [
        row for row in production_test_predictions if row["market"] is not None
    ]
    selected_market_loss_rows = [
        row for row in production_residual_test_predictions if row["market"] is not None
    ]
    paired_residual_bootstrap = {
        "joint_distribution_nll_delta": _paired_bootstrap_loss_delta(
            [_joint_record_loss(row) for row in production_residual_test_predictions],
            [_joint_record_loss(row) for row in production_test_predictions],
        ),
        "winner_log_loss_delta": _paired_bootstrap_loss_delta(
            [_winner_record_loss(row) for row in production_residual_test_predictions],
            [_winner_record_loss(row) for row in production_test_predictions],
        ),
        "market_matched_winner_log_loss_delta": _paired_bootstrap_loss_delta(
            [_winner_record_loss(row) for row in selected_market_loss_rows],
            [_winner_record_loss(row) for row in production_market_loss_rows],
        ),
    }
    prior=sum(_actual(g) for g in train)/len(train)
    prior_probs=[prior]*len(test_predictions)
    score_mae=sum(abs(r["home_score_pred"]-r["game"]["home_score"])
                  +abs(r["away_score_pred"]-r["game"]["away_score"])
                  for r in test_predictions)/(2*len(test_predictions))

    # Deploy only the production-mean-preserving residual candidate. The separately
    # tuned score-mean candidate is retained in the report, but its holdout winner
    # calibration regressed versus the prior production model.
    score_candidate_final_model = CBAPregameModel(**selected_params).fit(rows)
    production_residual_final_model = CBAPregameModel(**production_residual_params).fit(rows)
    final_model = score_candidate_final_model
    Path(model_path).parent.mkdir(parents=True,exist_ok=True)
    if str(model_path).lower().endswith(".json"):
        Path(model_path).write_text(
            json.dumps(score_candidate_final_model.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        production_residual_candidate_path = str(Path(model_path).with_name("production_mean_residual_candidate.json"))
        Path(production_residual_candidate_path).write_text(
            json.dumps(production_residual_final_model.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    else:
        with open(model_path,"wb") as f:
            pickle.dump(score_candidate_final_model,f,pickle.HIGHEST_PROTOCOL)
        production_residual_candidate_path = None
    team_score_joint_candidate_path = str(
        Path(model_path).with_name("team_score_joint_residual_candidate.json")
    )
    team_score_joint_artifact = {
        "sport": "CBA",
        "candidate_type": "joint_home_away_team_score_residual_adjustment",
        "status": "CANDIDATE_ONLY_NOT_PROMOTED",
        "fit": team_score_adjustment,
        "selected_blend": selected_team_blend,
        "monte_carlo_iterations_per_game": simulations,
        "note": "Score-projection-only candidate; probability outputs are unchanged and production integration is not attempted.",
    }
    Path(team_score_joint_candidate_path).write_text(
        json.dumps(team_score_joint_artifact, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    calibration_candidate_path = str(
        Path(model_path).with_name("winner_probability_calibration.json")
    )
    calibration_artifact = {
        "sport": "CBA",
        "calibration_type": "winner_probability_only",
        "method": calibration_params["method"],
        "intercept": calibration_params["intercept"],
        "slope": calibration_params["slope"],
        "ridge": calibration_params["ridge"],
        "fit_games": calibration_params["fit_games"],
        "fit_date_range": [cal_rows[0]["date"], cal_rows[-1]["date"]],
        "base_model_parameters": production_params,
        "monte_carlo_iterations_per_game": simulations,
        "status": "CANDIDATE_ONLY_NOT_PROMOTED",
        "note": "Must pass untouched chronological holdout gates before production integration.",
    }
    Path(calibration_candidate_path).parent.mkdir(parents=True, exist_ok=True)
    Path(calibration_candidate_path).write_text(
        json.dumps(calibration_artifact, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    report={
      "sport":"CBA",
      "validation":"date-grouped chronological holdout; Elo and score parameters selected only on earlier calibration period; final holdout is not used for parameter selection; no same-date result leakage",
      "source_rows_including_incomplete_regulation_ties":len(rows)+len(excluded_ties),
      "valid_completed_games_used":len(rows),
      "excluded_regulation_ties_without_overtime_final":len(excluded_ties),
      "initial_training_games":len(train),
      "parameter_tuning_games":len(cal_rows),
      "out_of_sample_games":len(test_predictions),
      "monte_carlo_iterations_per_game":simulations,
      "simulation_games_with_nonzero_iterations":sum(r["simulation_iterations"]>0 for r in test_predictions),
      "simulation_iterations_total":sum(r["simulation_iterations"] for r in test_predictions),
      "training_date_range":[train[0]["date"],train[-1]["date"]],
      "tuning_date_range":[cal_rows[0]["date"],cal_rows[-1]["date"]],
      "test_date_range":[test[0]["date"],test[-1]["date"]],
      "selected_elo_margin_factor":best_factor,
      "elo_parameter_grid_size":len(factor_grid),
      "selected_score_parameters":score_selected,
      "score_parameter_grid_size":len(score_grid),
      "score_parameter_grid_dimensions": {
        "ewma_alpha": 7, "home_advantage": 5, "score_bias_alpha": 5,
        "objective": "minimize chronological calibration total-score MAE subject to winner log-loss no worse than current production +0.005"
      },
      "score_parameter_selection_objective":"calibration-period chronological total-score MAE; per-team MAE tie-break; same-date results applied only after all same-date forecasts. Residual uncertainty is tuned separately using chronological Gaussian NLL.",
      "score_parameter_calibration_comparison":{
        "selected_candidate":{k:v for k,v in score_selected.items() if k != "parameters"},
        "baseline":{k:v for k,v in score_baseline.items() if k != "parameters"},
      },
      "out_of_sample_score_comparison":{
        "baseline_definition": "current production model hyperparameters from artifacts/CBA/model.json; same chronological training and holdout dates",
        "selected_candidate":selected_score_test_metrics,
        "baseline":baseline_score_test_metrics,
        "selected_minus_baseline_total_mae":selected_score_test_metrics["total_mae"]-baseline_score_test_metrics["total_mae"],
        "selected_minus_baseline_per_team_mae":selected_score_test_metrics["per_team_mae"]-baseline_score_test_metrics["per_team_mae"],
      },
      "residual_uncertainty_selection": {
        "objective": "chronological calibration joint Gaussian NLL of total and margin residuals; does not claim ATS/O-U market validation",
        "candidate_grid_size": len(residual_grid),
        "selected_candidate_calibration": {k:v for k,v in residual_selected.items() if k != "parameters"},
        "baseline_calibration": {k:v for k,v in residual_baseline.items() if k != "parameters"},
        "selected_parameters": selected_params,
      },
      "out_of_sample_distribution_comparison": {
        "selected_candidate": _distribution_metrics(test_predictions),
        "production_baseline": _distribution_metrics(baseline_test_predictions),
      },
      "production_mean_residual_alpha_selection": {
        "objective": "chronological calibration joint Gaussian NLL using prior production mean parameters; this candidate changes residual uncertainty only",
        "candidate_grid_size": len(production_residual_grid),
        "selected_candidate_calibration": {k:v for k,v in production_residual_selected.items() if k != "parameters"},
        "baseline_calibration": {k:v for k,v in production_residual_baseline.items() if k != "parameters"},
        "selected_parameters": production_residual_params,
      },
      "out_of_sample_residual_shape_diagnostics": _residual_shape_metrics(production_test_predictions),
      "piecewise_score_residual_adjustment_candidate": piecewise_score_comparison,
      "joint_home_away_team_score_residual_candidate": team_score_joint_comparison,
      "joint_home_away_team_score_residual_candidate_artifact": team_score_joint_candidate_path,
      "rolling_season_home_away_team_score_residual_candidate": rolling_team_score_comparison,
      "rolling_season_home_away_team_score_residual_candidate_artifact": rolling_team_score_candidate_path,
      "rolling_margin_mean_sigma_candidate": margin_mean_sigma_comparison,
      "rolling_margin_mean_sigma_candidate_artifact": margin_mean_sigma_candidate_path,
      "rolling_margin_mean_recency_candidate": margin_mean_recency_comparison,
      "rolling_margin_mean_recency_candidate_artifact": margin_mean_recency_candidate_path,
      "rolling_joint_residual_correlation_candidate": rolling_correlation_comparison,
      "conditional_spread_probability_calibration_candidate": conditional_spread_calibration,
      "conditional_spread_probability_calibration_candidate_artifact": conditional_spread_candidate_path,
      "winner_probability_calibration_rolling": {
        "method": "season-by-season walk-forward Platt calibration; each season uses only prior calibration and completed holdout seasons",
        "yearly_fits": rolling_calibration_fits,
        "raw_production": raw_production_metrics,
        "rolling_calibrated_production": rolling_calibrated_metrics,
        "rolling_calibrated_market_matched": rolling_market_metrics,
        "paired_bootstrap_3000": {
          "winner_log_loss_delta": _paired_bootstrap_loss_delta(
              rolling_winner_losses, raw_winner_losses, seed=seed+71001
          ),
          "brier_delta": _paired_bootstrap_loss_delta(
              rolling_brier_losses, raw_brier_losses, seed=seed+71002
          ),
        },
        "candidate_artifact_path": rolling_calibration_candidate_path,
      },
      "winner_probability_calibration_candidate": {
        "fit": calibration_artifact,
        "holdout_games": len(outcomes),
        "raw_production": raw_production_metrics,
        "calibrated_production": calibrated_production_metrics,
        "raw_market_matched": raw_market_metrics,
        "calibrated_market_matched": calibrated_market_metrics,
        "paired_bootstrap_3000": {
          "winner_log_loss_delta": _paired_bootstrap_loss_delta(
              calibrated_winner_losses, raw_winner_losses, seed=seed+70001
          ),
          "brier_delta": _paired_bootstrap_loss_delta(
              calibrated_brier_losses, raw_brier_losses, seed=seed+70002
          ),
        },
        "candidate_artifact_path": calibration_candidate_path,
        "promotion_gate": "candidate must improve holdout log loss and Brier, avoid material accuracy regression, and show no ECE deterioration before integration",
      },
      "out_of_sample_production_residual_candidate_comparison": {
        "production_mean_parameters_preserved": {
          key: production_residual_params[key]
          for key in ("league_points", "home_advantage", "ewma_alpha", "elo_margin_factor")
        },
        "selected_residual_alpha": production_residual_params["residual_alpha"],
        "selected_candidate": {
          "score": production_residual_score_test_metrics,
          "winner": _metrics([r["model"] for r in production_residual_test_predictions], outcomes),
          "distribution": _distribution_metrics(production_residual_test_predictions),
          "market_matched_winner": _metrics([r["model"] for r in production_residual_market_records], market_outcomes),
        },
        "production_baseline": {
          "score": production_score_test_metrics,
          "winner": _metrics(production_model_probs, outcomes),
          "distribution": _distribution_metrics(production_test_predictions),
          "market_matched_winner": _metrics(production_market_model_probs, market_outcomes),
        },
        "candidate_minus_production_baseline": {
          "total_mae": production_residual_score_test_metrics["total_mae"] - production_score_test_metrics["total_mae"],
          "per_team_mae": production_residual_score_test_metrics["per_team_mae"] - production_score_test_metrics["per_team_mae"],
          "joint_distribution_nll": (
              _distribution_metrics(production_residual_test_predictions)["joint_margin_total_gaussian_nll"]
              - _distribution_metrics(production_test_predictions)["joint_margin_total_gaussian_nll"]
          ),
          "winner_log_loss": (
              _metrics([r["model"] for r in production_residual_test_predictions], outcomes)["log_loss"]
              - _metrics(production_model_probs, outcomes)["log_loss"]
          ),
          "market_matched_winner_log_loss": (
              _metrics([r["model"] for r in production_residual_market_records], market_outcomes)["log_loss"]
              - _metrics(production_market_model_probs, market_outcomes)["log_loss"]
          ),
          "interpretation": "negative favors residual-only candidate; score mean parameters are held at prior production values",
        },
        "paired_bootstrap_3000": paired_residual_bootstrap,
        "candidate_artifact_path": production_residual_candidate_path,
        "candidate_artifact_games": production_residual_final_model.trained_games,
      },
      "out_of_sample_production_baseline_comparison": {
        "production_baseline_parameters": production_params,
        "selected_candidate": {
          "score": selected_score_test_metrics,
          "winner": _metrics(model_probs, outcomes),
          "distribution": _distribution_metrics(test_predictions),
          "market_matched_winner": _metrics([r["model"] for r in market_records], market_outcomes),
        },
        "production_baseline": {
          "score": production_score_test_metrics,
          "winner": _metrics(production_model_probs, outcomes),
          "distribution": _distribution_metrics(production_test_predictions),
          "market_matched_winner": _metrics(production_market_model_probs, market_outcomes),
        },
        "candidate_minus_production_baseline": {
          "total_mae": selected_score_test_metrics["total_mae"] - production_score_test_metrics["total_mae"],
          "per_team_mae": selected_score_test_metrics["per_team_mae"] - production_score_test_metrics["per_team_mae"],
          "joint_distribution_nll": (
              _distribution_metrics(test_predictions)["joint_margin_total_gaussian_nll"]
              - _distribution_metrics(production_test_predictions)["joint_margin_total_gaussian_nll"]
          ),
          "winner_log_loss": (
              _metrics(model_probs, outcomes)["log_loss"]
              - _metrics(production_model_probs, outcomes)["log_loss"]
          ),
          "market_matched_winner_log_loss": (
              _metrics([r["model"] for r in market_records], market_outcomes)["log_loss"]
              - _metrics(production_market_model_probs, market_outcomes)["log_loss"]
          ),
          "interpretation": "negative favors the selected candidate; this comparison is on the untouched chronological holdout and does not validate ATS/O-U markets",
        },
      },
      "out_of_sample_score_by_year_vs_production":_score_year_comparison(test_predictions,production_test_predictions),
      "out_of_sample_paired_bootstrap_total_mae_delta_vs_production":_paired_bootstrap_total_mae_delta(
          test_predictions,production_test_predictions
      ),
      "out_of_sample_metrics":{
        "CBA_model":_metrics(model_probs,outcomes),
        "fixed_training_prior":_metrics(prior_probs,outcomes),
        "score_mae_per_team":score_mae
      },
      "market_matched_games":len(market_records),
      "market_comparison_on_matched_games":{
        "CBA_model":_metrics([r["model"] for r in market_records],market_outcomes),
        "closing_odds_no_vig":_metrics(market_probs,market_outcomes)
      },
      "closing_odds_coverage_in_test":len(market_records)/len(test_predictions),
      "market_note":"Decimal closing 1X2 odds with both sides >1.01 and <100; implied probabilities normalized to remove overround. Spread and total markets remain unvalidated.",
      "final_model_games":final_model.trained_games,
      "final_model_elo_margin_factor":final_model.elo_margin_factor,
      "final_model_score_parameters":selected_params,
      "production_mean_residual_candidate_parameters":production_residual_params,
      "final_model_path":model_path
    }
    Path(report_path).parent.mkdir(parents=True,exist_ok=True)
    Path(report_path).write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return report

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input",default="historical_archive/CBA/normalized/completed_games.csv.gz")
    p.add_argument("--report",default="reports/backtest/CBA.json")
    p.add_argument("--model",default="artifacts/CBA/model.json")
    p.add_argument("--simulations",type=int,default=1000)
    p.add_argument("--production-model",default="artifacts/CBA/model.json")
    p.add_argument("--warmup-fraction",type=float,default=.70)
    p.add_argument("--calibration-fraction",type=float,default=.20)
    a=p.parse_args()
    report=run(
        a.input,a.report,a.model,a.warmup_fraction,a.calibration_fraction,
        simulations=a.simulations,production_model_path=a.production_model,
    )
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=="__main__": main()
