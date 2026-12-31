"""Fit research calibrators on past reviews and validate on the newest review date.

This is a forward-only diagnostic. A candidate is eligible for provisional
application only when it improves both Brier score and log loss on a later,
date-separated holdout. It never overwrites the production calibration artifact.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OUT = ROOT / "artifacts" / "research_market_calibration_2026-12-24.json"
MARKETS = ("handicap", "total")
SPORTS = ("NBA", "CBA", "FOOTBALL")
CANDIDATES = [round(0.80 + i * 0.01, 2) for i in range(41)]
MIN_FIT_SAMPLES = 8
MIN_VALIDATION_SAMPLES = 5


def clamp(p):
    return min(1 - 1e-6, max(1e-6, float(p)))


def transform(p, t):
    p = clamp(p)
    z = math.log(p / (1 - p)) / t
    return 1 / (1 + math.exp(-max(-30, min(30, z))))


def brier(rows, t=1.0):
    return sum((transform(p, t) - y) ** 2 for p, y, _ in rows) / len(rows) if rows else None


def logloss(rows, t=1.0):
    if not rows:
        return None
    return -sum(
        y * math.log(clamp(transform(p, t)))
        + (1 - y) * math.log(clamp(1 - transform(p, t)))
        for p, y, _ in rows
    ) / len(rows)


def fit_binary(train, validation):
    if len(train) < MIN_FIT_SAMPLES:
        return {
            "samples": len(train), "validation_samples": len(validation),
            "temperature": 1.0, "status": "INSUFFICIENT_FIT_SAMPLES",
            "validation_status": "NOT_VALIDATED",
        }
    if len(validation) < MIN_VALIDATION_SAMPLES:
        return {
            "samples": len(train), "validation_samples": len(validation),
            "temperature": 1.0, "status": "IDENTITY_FALLBACK",
            "validation_status": "INSUFFICIENT_VALIDATION_SAMPLES",
            "baseline_brier": None, "candidate_brier": None,
            "baseline_log_loss": None, "candidate_log_loss": None,
            "fit_canonical_ids": [x[2] for x in train],
            "validation_canonical_ids": [x[2] for x in validation],
        }
    best_t, best_loss = 1.0, float("inf")
    for t in CANDIDATES:
        objective = logloss(train, t) + 0.08 * (math.log(t) ** 2) / (0.20 ** 2)
        if objective < best_loss:
            best_t, best_loss = t, objective
    baseline_brier = brier(validation, 1.0)
    candidate_brier = brier(validation, best_t)
    baseline_ll = logloss(validation, 1.0)
    candidate_ll = logloss(validation, best_t)
    passed = (
        len(validation) >= MIN_VALIDATION_SAMPLES
        and candidate_brier <= baseline_brier + 1e-12
        and candidate_ll <= baseline_ll + 1e-12
        and (candidate_brier < baseline_brier - 1e-12
             or candidate_ll < baseline_ll - 1e-12)
    )
    return {
        "samples": len(train), "validation_samples": len(validation),
        "temperature": best_t if passed else 1.0,
        "status": "FORWARD_VALIDATED_CANDIDATE" if passed else "IDENTITY_FALLBACK",
        "validation_status": "PASSED" if passed else (
            "INSUFFICIENT_VALIDATION_SAMPLES" if len(validation) < MIN_VALIDATION_SAMPLES
            else "NO_HOLDOUT_IMPROVEMENT"
        ),
        "baseline_brier": round(baseline_brier, 6),
        "candidate_brier": round(candidate_brier, 6),
        "baseline_log_loss": round(baseline_ll, 6),
        "candidate_log_loss": round(candidate_ll, 6),
        "fit_objective": round(best_loss, 6),
        "fit_canonical_ids": [x[2] for x in train],
        "validation_canonical_ids": [x[2] for x in validation],
    }


def softmax_temp(vec, t):
    logits = {k: math.log(clamp(v)) / t for k, v in vec.items()}
    peak = max(logits.values())
    ex = {k: math.exp(v - peak) for k, v in logits.items()}
    den = sum(ex.values())
    return {k: v / den for k, v in ex.items()}


def multiclass_metrics(rows, temperature):
    if not rows:
        return None, None
    brier_total, loss_total = 0.0, 0.0
    for vec, target, _ in rows:
        q = softmax_temp(vec, temperature)
        brier_total += sum(
            (q[k] - (1.0 if k == target else 0.0)) ** 2
            for k in ("home_win", "draw", "away_win")
        )
        loss_total -= math.log(clamp(q[target]))
    return brier_total / len(rows), loss_total / len(rows)


def fit_multiclass(train, validation):
    if len(train) < MIN_FIT_SAMPLES:
        return {
            "samples": len(train), "validation_samples": len(validation),
            "temperature": 1.0, "status": "INSUFFICIENT_FIT_SAMPLES",
            "validation_status": "NOT_VALIDATED",
        }
    if len(validation) < MIN_VALIDATION_SAMPLES:
        return {
            "samples": len(train), "validation_samples": len(validation),
            "temperature": 1.0, "status": "IDENTITY_FALLBACK",
            "validation_status": "INSUFFICIENT_VALIDATION_SAMPLES",
            "baseline_brier": None, "candidate_brier": None,
            "baseline_log_loss": None, "candidate_log_loss": None,
            "fit_canonical_ids": [x[2] for x in train],
            "validation_canonical_ids": [x[2] for x in validation],
        }
    def objective(t):
        _, ll = multiclass_metrics(train, t)
        return ll + 0.08 * (math.log(t) ** 2) / (0.20 ** 2)
    best_t = min(CANDIDATES, key=objective)
    baseline_brier, baseline_ll = multiclass_metrics(validation, 1.0)
    candidate_brier, candidate_ll = multiclass_metrics(validation, best_t)
    passed = (
        len(validation) >= MIN_VALIDATION_SAMPLES
        and candidate_brier <= baseline_brier + 1e-12
        and candidate_ll <= baseline_ll + 1e-12
        and (candidate_brier < baseline_brier - 1e-12
             or candidate_ll < baseline_ll - 1e-12)
    )
    return {
        "samples": len(train), "validation_samples": len(validation),
        "temperature": best_t if passed else 1.0,
        "status": "FORWARD_VALIDATED_CANDIDATE" if passed else "IDENTITY_FALLBACK",
        "validation_status": "PASSED" if passed else (
            "INSUFFICIENT_VALIDATION_SAMPLES" if len(validation) < MIN_VALIDATION_SAMPLES
            else "NO_HOLDOUT_IMPROVEMENT"
        ),
        "baseline_brier": round(baseline_brier, 6),
        "candidate_brier": round(candidate_brier, 6),
        "baseline_log_loss": round(baseline_ll, 6),
        "candidate_log_loss": round(candidate_ll, 6),
        "fit_objective": round(objective(best_t), 6),
        "fit_canonical_ids": [x[2] for x in train],
        "validation_canonical_ids": [x[2] for x in validation],
    }


def collect_rows(samples):
    binary = {(s, m): [] for s in SPORTS for m in MARKETS}
    winners = {s: [] for s in ("NBA", "CBA")}
    football_1x2 = []
    for sample in samples:
        if sample.get("pregame_verified") is not True:
            continue
        sport = sample.get("sport")
        if sport not in SPORTS:
            continue
        pred = sample.get("prediction", {})
        settled = sample.get("settlement", {})
        if sport in ("NBA", "CBA"):
            p = pred.get("winner_probability")
            side, actual = pred.get("winner"), sample.get("actual", {}).get("winner")
            if p is not None and side in ("HOME", "AWAY") and actual in ("HOME", "AWAY"):
                winners[sport].append((float(p), float(side == actual), sample["canonical_id"]))
        if sport == "FOOTBALL":
            vec = pred.get("probabilities") or {}
            actual = sample.get("actual", {}).get("winner")
            target = {"HOME": "home_win", "DRAW": "draw", "AWAY": "away_win",
                      "HOME_WIN": "home_win", "AWAY_WIN": "away_win"}.get(actual)
            if target and all(k in vec for k in ("home_win", "draw", "away_win")):
                football_1x2.append((
                    {k: float(vec[k]) for k in ("home_win", "draw", "away_win")},
                    target, sample["canonical_id"]
                ))
        lines = sample.get("market_lines", {})
        for market, pkey, rkey in (
            ("handicap", "handicap_probability", "handicap_result"),
            ("total", "total_probability", "total_result"),
        ):
            p, outcome = pred.get(pkey), settled.get(rkey)
            if p is None or lines.get(market) is None:
                continue
            if outcome not in ("full_win", "half_win", "full_loss", "half_loss"):
                continue
            binary[(sport, market)].append((
                float(p), 1.0 if outcome in ("full_win", "half_win") else 0.0,
                sample["canonical_id"]
            ))
    return binary, winners, football_1x2


def main():
    # Aggregate rebuild reports are diagnostic snapshots, not chronological
    # daily batches. Exclude them so the holdout is the newest dated daily report.
    paths = sorted(
        path for path in REPORTS.glob("review_samples_*.json")
        if path.stem.removeprefix("review_samples_").count("-") == 2
    )
    if len(paths) < 2:
        raise SystemExit("Need at least two dated daily review reports for a forward holdout")
    reports = [(path, json.loads(path.read_text(encoding="utf-8"))) for path in paths]
    latest_path, latest_report = reports[-1]
    # One canonical fixture appears only once in either partition. The latest
    # report is a date-separated holdout; all earlier reports are the fit set.
    train_by_id, validation_by_id = {}, {}
    for path, report in reports[:-1]:
        for sample in report.get("samples", []):
            cid = sample.get("canonical_id")
            if cid:
                train_by_id[cid] = sample
    for sample in latest_report.get("samples", []):
        cid = sample.get("canonical_id")
        if cid:
            validation_by_id[cid] = sample
    overlap = set(train_by_id) & set(validation_by_id)
    for cid in overlap:
        train_by_id.pop(cid, None)
    train_rows = collect_rows(list(train_by_id.values()))
    validation_rows = collect_rows(list(validation_by_id.values()))

    binary = {
        sport: {
            market: fit_binary(train_rows[0][(sport, market)],
                               validation_rows[0][(sport, market)])
            for market in MARKETS
        } for sport in SPORTS
    }
    winner = {
        sport: fit_binary(train_rows[1][sport], validation_rows[1][sport])
        for sport in ("NBA", "CBA")
    }
    football_1x2 = fit_multiclass(train_rows[2], validation_rows[2])
    result = {
        "schema_version": 2,
        "status": "FORWARD_VALIDATED_RESEARCH_ONLY",
        "fit_reports": [path.name for path, _ in reports[:-1]],
        "holdout_report": latest_path.name,
        "fit_unique_fixtures": len(train_by_id),
        "holdout_unique_fixtures": len(validation_by_id),
        "markets": binary,
        "winner": winner,
        "football_1x2": football_1x2,
        "guardrails": {
            "date_separated_holdout": True,
            "holdout_not_used_for_fitting": True,
            "both_brier_and_log_loss_must_not_regress": True,
            "minimum_fit_samples": MIN_FIT_SAMPLES,
            "minimum_validation_samples": MIN_VALIDATION_SAMPLES,
            "failed_or_underpowered_candidates_use_identity": True,
            "not_a_claim_of_production_parameter_improvement": True,
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(OUT), "fit_unique_fixtures": len(train_by_id),
        "holdout_unique_fixtures": len(validation_by_id),
        "holdout_report": latest_path.name, "markets": binary,
        "winner": winner, "football_1x2": football_1x2,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
