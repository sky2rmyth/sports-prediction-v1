"""Settle source-verified legacy total predictions for diagnostic review only.

This module intentionally excludes spreads/Asian handicaps because the archived
home/away line-sign convention has not yet been independently verified.
"""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "reports/legacy-join/sqlite_fixture_diagnostics.json"
OUTPUT = ROOT / "reports/legacy-join/total_settlement_audit.json"
OUTCOMES = ("FULL_WIN", "HALF_WIN", "PUSH", "HALF_LOSS", "FULL_LOSS", "MIXED_SPLIT")


def _one_leg(total: float, line: float, selection: str) -> str:
    if total == line:
        return "PUSH"
    won = total > line if selection == "OVER" else total < line
    return "WIN" if won else "LOSS"


def settle_total(total: float, line: float, selection: str) -> str:
    """Return Asian total settlement including quarter-line half outcomes."""
    side = str(selection).upper()
    if side not in ("OVER", "UNDER"):
        raise ValueError(f"Unsupported total selection: {selection}")
    quarter_units = round(float(line) * 4)
    if abs(quarter_units / 4 - float(line)) > 1e-7:
        raise ValueError(f"Total line is not a quarter increment: {line}")
    if quarter_units % 2:
        legs = ((quarter_units - 1) / 4, (quarter_units + 1) / 4)
    else:
        legs = (float(line),)
    results = [_one_leg(float(total), float(leg), side) for leg in legs]
    wins, losses = results.count("WIN"), results.count("LOSS")
    pushes = results.count("PUSH")
    if wins == len(results):
        return "FULL_WIN"
    if losses == len(results):
        return "FULL_LOSS"
    if pushes == len(results):
        return "PUSH"
    if wins and pushes:
        return "HALF_WIN"
    if losses and pushes:
        return "HALF_LOSS"
    return "MIXED_SPLIT"


def _fixture_primary_forecast(rows: list[dict], groups: list[dict]) -> dict:
    valid = [r for r in rows if str(r.get("selection") or "").upper() in ("OVER", "UNDER")
             and r.get("line") is not None]
    if not valid:
        return {"status": "NO_PREDICTION_ROWS"}
    side_counts = Counter(str(r["selection"]).upper() for r in valid)
    max_side = max(side_counts.values())
    modal_sides = sorted(side for side, count in side_counts.items() if count == max_side)
    if len(modal_sides) != 1:
        return {"status": "AMBIGUOUS_MODAL_DIRECTION", "direction_counts": dict(side_counts)}
    side = modal_sides[0]
    side_rows = [r for r in valid if str(r["selection"]).upper() == side]
    line_counts = Counter(round(float(r["line"]), 4) for r in side_rows)
    max_line = max(line_counts.values())
    modal_lines = sorted(line for line, count in line_counts.items() if count == max_line)
    selected_groups = [g for g in groups if g["selection"] == side and g["line"] in modal_lines]
    outcomes = sorted({g["outcome"] for g in selected_groups})
    probabilities = [g["model_probability"] for g in selected_groups
                     if g.get("model_probability") is not None]
    outcome = outcomes[0] if len(outcomes) == 1 else "AMBIGUOUS_MODAL_LINE_OUTCOME"
    return {
        "status": "UNIQUE_MODAL_LINE" if len(modal_lines) == 1 else "TIED_MODAL_LINES",
        "selection": side,
        "direction_counts": dict(side_counts),
        "modal_lines": modal_lines,
        "modal_line_counts": {str(line): line_counts[line] for line in modal_lines},
        "modal_line_outcomes": outcomes,
        "outcome": outcome,
        "model_probability_min": min(probabilities) if probabilities else None,
        "model_probability_max": max(probabilities) if probabilities else None,
        "source_rows_for_modal_line": sum(line_counts[line] for line in modal_lines),
    }


def _probability_metrics(groups: list[dict]) -> dict:
    decisive = [g for g in groups if g["outcome"] not in ("PUSH",)]
    scored = [g for g in decisive if g.get("model_probability") is not None
              and 0 <= g["model_probability"] <= 1]
    targets = [1.0 if g["outcome"] in ("FULL_WIN", "HALF_WIN") else 0.0 for g in scored]
    probs = [g["model_probability"] for g in scored]
    eps = 1e-12
    n = len(scored)
    return {
        "probability_samples": n,
        "mean_predicted_probability": round(sum(probs) / n, 6) if n else None,
        "observed_win_rate": round(sum(targets) / n, 6) if n else None,
        "brier": round(sum((p-y)**2 for p, y in zip(probs, targets)) / n, 6) if n else None,
        "log_loss": round(-sum(y*math.log(max(eps,p)) + (1-y)*math.log(max(eps,1-p))
                               for p, y in zip(probs, targets)) / n, 6) if n else None,
        "sample_unit": "unique line+probability groups; repeated bookmaker rows collapsed",
        "independence_warning": "Groups from the same fixture are correlated and must not be treated as independent games or production calibration samples.",
    }


def _group_predictions(rows: list[dict], actual_total: float) -> list[dict]:
    grouped: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        side = str(row.get("selection") or "").upper()
        line = row.get("line")
        probability = row.get("model_probability")
        if side not in ("OVER", "UNDER") or line is None:
            continue
        try:
            line_value = round(float(line), 4)
            probability_value = round(float(probability), 8) if probability is not None else None
        except (TypeError, ValueError):
            continue
        grouped[(side, line_value, probability_value)].append(row)

    output = []
    for (side, line, probability), duplicates in sorted(grouped.items()):
        decisions = Counter(str(r.get("decision") or "MISSING") for r in duplicates)
        output.append({
            "selection": side,
            "line": line,
            "model_probability": probability,
            "outcome": settle_total(actual_total, line, side),
            "source_prediction_rows": len(duplicates),
            "decision_counts": dict(sorted(decisions.items())),
            "odds_min": min((float(r["odds"]) for r in duplicates if r.get("odds") is not None), default=None),
            "odds_max": max((float(r["odds"]) for r in duplicates if r.get("odds") is not None), default=None),
        })
    return output


def build_audit(diagnostics: dict) -> dict:
    output = {
        "schema_version": "legacy_total_settlement_audit_v1",
        "status": "SOURCE_VERIFIED_TOTALS_DIAGNOSTIC_ONLY",
        "guardrails": {
            "production_parameters_modified": False,
            "training_data_modified": False,
            "canonical_prediction_archives_modified": False,
            "duplicate_bookmaker_rows_collapsed_for_probability_metrics": True,
            "spread_and_asian_handicap_settled": False,
            "spread_exclusion_reason": "Archived handicap line sign/side convention is not independently verified.",
            "forecast_rows_are_production_bets": False,
        },
        "by_sport": {},
    }
    all_groups = defaultdict(list)
    for db in diagnostics.get("databases", []):
        sport = db.get("sport")
        sport_groups = []
        fixtures = []
        for fixture in db.get("fixtures", []):
            result = fixture.get("source_verified_result")
            market = fixture.get("markets", {}).get("total", {})
            rows = market.get("prediction_details", [])
            if not result:
                fixtures.append({"event_id": fixture.get("event_id"), "status": "NO_SOURCE_VERIFIED_RESULT"})
                continue
            actual_total = float(result["home_score"]) + float(result["away_score"])
            groups = _group_predictions(rows, actual_total)
            counts = Counter(g["outcome"] for g in groups)
            primary = _fixture_primary_forecast(rows, groups)
            fixture_result = {
                "event_id": str(fixture.get("event_id")),
                "home_team": fixture.get("home_team"),
                "away_team": fixture.get("away_team"),
                "final_score": f'{result["home_score"]}-{result["away_score"]}',
                "actual_total": actual_total,
                "source_verified": str(result.get("result_verification") or "").startswith("VERIFIED"),
                "source_urls": result.get("source_urls", []),
                "source_prediction_rows": len(rows),
                "unique_line_probability_groups": len(groups),
                "outcome_counts": {name: counts.get(name, 0) for name in OUTCOMES},
                "line_group_probability_metrics_non_independent": _probability_metrics(groups),
                "fixture_level_primary_forecast": primary,
                "unique_forecasts": groups,
                "status": "SETTLED_DIAGNOSTIC" if groups else "NO_PREDICTION_ROWS",
            }
            fixtures.append(fixture_result)
            sport_groups.extend(groups)
        counts = Counter(g["outcome"] for g in sport_groups)
        primary_groups = [f["fixture_level_primary_forecast"] for f in fixtures
                          if f.get("fixture_level_primary_forecast", {}).get("outcome") in OUTCOMES]
        primary_counts = Counter(x["outcome"] for x in primary_groups)
        output["by_sport"][sport] = {
            "fixture_count_with_source_results": sum(
                1 for f in fixtures if f.get("source_verified") is True
            ),
            "unique_line_probability_groups": len(sport_groups),
            "line_group_outcome_counts_non_independent": {name: counts.get(name, 0) for name in OUTCOMES},
            "line_group_probability_metrics_non_independent": _probability_metrics(sport_groups),
            "fixture_level_primary_forecast_count": len(primary_groups),
            "fixture_level_primary_outcome_counts": {name: primary_counts.get(name, 0) for name in OUTCOMES},
            "fixtures": fixtures,
        }
        all_groups[sport].extend(sport_groups)
    return output


def main() -> None:
    diagnostics = json.loads(INPUT.read_text(encoding="utf-8"))
    report = build_audit(diagnostics)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "by_sport": {
            sport: {
                "unique_line_probability_groups": data["unique_line_probability_groups"],
                "fixture_level_primary_forecast_count": data["fixture_level_primary_forecast_count"],
                "fixture_level_primary_outcome_counts": data["fixture_level_primary_outcome_counts"],
                "line_group_outcome_counts_non_independent": data["line_group_outcome_counts_non_independent"],
            } for sport, data in report["by_sport"].items()
        },
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
