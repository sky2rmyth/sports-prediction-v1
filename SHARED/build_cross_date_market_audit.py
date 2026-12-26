"""Build a deduplicated, cross-date market calibration audit.

This is diagnostic only. It never writes production parameters or model artifacts.
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT_DIR = ROOT / "reports"
OUTPUT = REPORT_DIR / "cross_date_market_audit.json"
SPORTS = ("NBA", "CBA", "FOOTBALL")
MARKETS = {
    "handicap": ("handicap_probability", "handicap_result"),
    "total": ("total_probability", "total_result"),
}
CONFIDENCE_BINS = (
    (0.50, 0.60, "50-60%"),
    (0.60, 0.70, "60-70%"),
    (0.70, 0.80, "70-80%"),
    (0.80, 0.90, "80-90%"),
    (0.90, 1.0000001, "90-100%"),
)


def _score(rows: list[tuple[float, float]]) -> dict:
    n = len(rows)
    if not n:
        return {
            "probability_samples": 0, "brier": None, "log_loss": None,
            "mean_predicted_probability": None, "observed_win_rate": None,
        }
    eps = 1e-12
    return {
        "probability_samples": n,
        "brier": round(sum((p - y) ** 2 for p, y in rows) / n, 6),
        "log_loss": round(-sum(
            y * math.log(max(eps, p)) + (1 - y) * math.log(max(eps, 1 - p))
            for p, y in rows
        ) / n, 6),
        "mean_predicted_probability": round(sum(p for p, _ in rows) / n, 6),
        "observed_win_rate": round(sum(y for _, y in rows) / n, 6),
    }


def _movement_group(diagnostic: dict) -> str:
    if not isinstance(diagnostic, dict) or "conflict" not in diagnostic:
        return "NOT_COMPARABLE"
    if diagnostic.get("market_movement_direction") == "NO_MATERIAL_MOVE":
        return "NEUTRAL"
    return "CONFLICT" if diagnostic.get("conflict") else "ALIGNED"


def _new_bucket() -> dict:
    return {"rows": [], "wins": 0, "losses": 0, "half_wins": 0,
            "half_losses": 0, "pushes": 0, "ids": []}


def _add(bucket: dict, canonical_id: str, outcome: str, probability: float | None) -> None:
    bucket["ids"].append(canonical_id)
    if outcome == "push":
        bucket["pushes"] += 1
        return
    if outcome not in ("full_win", "half_win", "half_loss", "full_loss"):
        return
    if outcome in ("full_win", "half_win"):
        bucket["wins"] += 1
        if outcome == "half_win":
            bucket["half_wins"] += 1
        target = 1.0
    else:
        bucket["losses"] += 1
        if outcome == "half_loss":
            bucket["half_losses"] += 1
        target = 0.0
    if probability is not None and math.isfinite(probability) and 0 <= probability <= 1:
        bucket["rows"].append((probability, target))


def _finish(bucket: dict) -> dict:
    rows = bucket.pop("rows")
    ids = sorted(set(bucket.pop("ids")))
    n_decisive = bucket["wins"] + bucket["losses"]
    return {
        "settled_samples": n_decisive + bucket["pushes"],
        "decisive_samples": n_decisive,
        "wins_including_half": bucket["wins"],
        "losses_including_half": bucket["losses"],
        "half_wins": bucket["half_wins"],
        "half_losses": bucket["half_losses"],
        "pushes": bucket["pushes"],
        "decisive_win_rate": round(bucket["wins"] / n_decisive, 4) if n_decisive else None,
        "canonical_ids": ids,
        **_score(rows),
    }


def load_unique_samples() -> tuple[list[dict], dict]:
    samples_by_id: dict[str, dict] = {}
    reports = []
    for path in sorted(REPORT_DIR.glob("review_samples_*.json")):
        report = json.loads(path.read_text(encoding="utf-8"))
        reports.append({"report": path.name, "review_date": report.get("review_date"),
                        "sample_count": report.get("sample_count", 0)})
        for row in report.get("samples", []):
            canonical_id = row.get("canonical_id")
            if not canonical_id:
                continue
            previous = samples_by_id.get(canonical_id)
            if previous is None:
                samples_by_id[canonical_id] = row
            elif previous != row:
                # Preserve the version with more complete forecast/market evidence.
                old_score = sum(v is not None for v in (
                    previous.get("prediction", {}).get("handicap_probability"),
                    previous.get("prediction", {}).get("total_probability"),
                    previous.get("market_movement_diagnostics", {}).get("markets", {}).get("handicap", {}).get("conflict"),
                    previous.get("market_movement_diagnostics", {}).get("markets", {}).get("total", {}).get("conflict"),
                ))
                new_score = sum(v is not None for v in (
                    row.get("prediction", {}).get("handicap_probability"),
                    row.get("prediction", {}).get("total_probability"),
                    row.get("market_movement_diagnostics", {}).get("markets", {}).get("handicap", {}).get("conflict"),
                    row.get("market_movement_diagnostics", {}).get("markets", {}).get("total", {}).get("conflict"),
                ))
                if new_score > old_score:
                    samples_by_id[canonical_id] = row
    return list(samples_by_id.values()), {"source_reports": reports,
        "source_report_entries": sum(x["sample_count"] for x in reports),
        "unique_canonical_ids": len(samples_by_id)}


def build_audit(samples: list[dict], provenance: dict) -> dict:
    output = {
        "status": "CROSS_DATE_DIAGNOSTIC_ONLY_NO_PRODUCTION_PARAMETER_CHANGES",
        "provenance": provenance,
        "guardrails": {
            "production_parameters_modified": False,
            "candidate_parameters_modified": False,
            "forecasts_modified": False,
            "duplicate_canonical_ids_counted_once": True,
            "pushes_excluded_from_binary_probability_scores": True,
            "half_win_and_half_loss_counted_as_decisive_binary_outcomes": True,
        },
        "by_sport": {},
    }
    for sport in SPORTS:
        output["by_sport"][sport] = {}
        sport_rows = [r for r in samples if r.get("sport") == sport]
        score_rows = []
        for row in sport_rows:
            actual = row.get("actual", {}) or {}
            projection = row.get("prediction", {}).get("score_projection") or {}
            try:
                actual_home = float(actual["home_score"])
                actual_away = float(actual["away_score"])
                predicted_home = float(projection["home_score"])
                predicted_away = float(projection["away_score"])
            except (KeyError, TypeError, ValueError):
                continue
            actual_total = float(actual.get("total", actual_home + actual_away))
            predicted_total = float(projection.get("total", predicted_home + predicted_away))
            try:
                market_total = float(row.get("market_lines", {}).get("total"))
            except (TypeError, ValueError):
                market_total = None
            score_rows.append({
                "canonical_id": row.get("canonical_id"),
                "pregame_verified": row.get("pregame_verified") is True,
                "actual_home": actual_home, "actual_away": actual_away,
                "actual_total": actual_total,
                "predicted_home": predicted_home, "predicted_away": predicted_away,
                "predicted_total": predicted_total, "market_total": market_total,
            })
        def score_summary(items):
            n = len(items)
            market_items = [item for item in items if item["market_total"] is not None]
            if not n:
                return {"samples": 0, "pregame_verified_samples": 0,
                        "mean_actual_minus_predicted_total": None,
                        "mean_predicted_minus_actual_total": None,
                        "model_total_mae": None, "model_per_team_mae": None,
                        "market_line_samples": 0, "market_line_mae": None,
                        "market_line_bias": None, "games": []}
            return {
                "samples": n,
                "pregame_verified_samples": sum(item["pregame_verified"] for item in items),
                "mean_actual_minus_predicted_total": round(sum(item["actual_total"] - item["predicted_total"] for item in items) / n, 4),
                "mean_predicted_minus_actual_total": round(sum(item["predicted_total"] - item["actual_total"] for item in items) / n, 4),
                "model_total_mae": round(sum(abs(item["predicted_total"] - item["actual_total"]) for item in items) / n, 4),
                "model_per_team_mae": round(sum(abs(item["predicted_home"] - item["actual_home"]) + abs(item["predicted_away"] - item["actual_away"]) for item in items) / (2 * n), 4),
                "market_line_samples": len(market_items),
                "market_line_mae": round(sum(abs(item["market_total"] - item["actual_total"]) for item in market_items) / len(market_items), 4) if market_items else None,
                "market_line_bias": round(sum(item["market_total"] - item["actual_total"] for item in market_items) / len(market_items), 4) if market_items else None,
                "games": [{
                    "canonical_id": item["canonical_id"],
                    "actual_total": item["actual_total"],
                    "predicted_total": item["predicted_total"],
                    "actual_minus_predicted": round(item["actual_total"] - item["predicted_total"], 4),
                    "market_total": item["market_total"],
                } for item in items],
            }
        output["by_sport"][sport]["score_projection"] = {
            "all_evaluable": score_summary(score_rows),
            "pregame_verified": score_summary([item for item in score_rows if item["pregame_verified"]]),
        }
        for market, (prob_key, result_key) in MARKETS.items():
            groups = {name: _new_bucket() for name in
                      ("ALIGNED", "CONFLICT", "NEUTRAL", "NOT_COMPARABLE")}
            confidence = {name: _new_bucket() for _, _, name in CONFIDENCE_BINS}
            verified = _new_bucket()
            verified_groups = {name: _new_bucket() for name in
                               ("ALIGNED", "CONFLICT", "NEUTRAL", "NOT_COMPARABLE")}
            verified_confidence = {name: _new_bucket() for _, _, name in CONFIDENCE_BINS}
            eligible_rows = 0
            for row in sport_rows:
                outcome = row.get("settlement", {}).get(result_key)
                if outcome not in ("full_win", "half_win", "push", "half_loss", "full_loss"):
                    continue
                pred = row.get("prediction", {})
                raw_probability = pred.get(prob_key)
                try:
                    probability = float(raw_probability) if raw_probability is not None else None
                except (TypeError, ValueError):
                    probability = None
                group = _movement_group(
                    row.get("market_movement_diagnostics", {}).get("markets", {}).get(market)
                )
                _add(groups[group], row["canonical_id"], outcome, probability)
                if probability is not None:
                    for low, high, label in CONFIDENCE_BINS:
                        if low <= probability < high:
                            _add(confidence[label], row["canonical_id"], outcome, probability)
                            break
                if row.get("pregame_verified") is True:
                    eligible_rows += 1
                    _add(verified, row["canonical_id"], outcome, probability)
                    _add(verified_groups[group], row["canonical_id"], outcome, probability)
                    if probability is not None:
                        for low, high, label in CONFIDENCE_BINS:
                            if low <= probability < high:
                                _add(verified_confidence[label], row["canonical_id"], outcome, probability)
                                break
            output["by_sport"][sport][market] = {
                "settled_forecasts": sum(x["wins"] + x["losses"] + x["pushes"] for x in groups.values()),
                "movement_groups": {name: _finish(value) for name, value in groups.items()},
                "confidence_bands": {name: _finish(value) for name, value in confidence.items()},
                "pregame_verified_settled_forecasts": eligible_rows,
                "pregame_verified_scores": _finish(verified),
                "pregame_verified_movement_groups": {
                    name: _finish(value) for name, value in verified_groups.items()
                },
                "pregame_verified_confidence_bands": {
                    name: _finish(value) for name, value in verified_confidence.items()
                },
            }
    return output


def main() -> None:
    samples, provenance = load_unique_samples()
    report = build_audit(samples, provenance)
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
