"""Settle legacy NBA spreads and football Asian handicaps using signed-home lines.

The current sport prediction interfaces explicitly define these line fields as
home-team signed handicaps. This diagnostic applies that contract to archived
prediction rows, while keeping results out of production training/calibration.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "reports/legacy-join/sqlite_fixture_diagnostics.json"
OUTPUT = ROOT / "reports/legacy-join/handicap_settlement_audit.json"
OUTCOMES = ("FULL_WIN", "HALF_WIN", "PUSH", "HALF_LOSS", "FULL_LOSS", "MIXED_SPLIT")


def _one_leg(margin: float) -> str:
    if abs(margin) < 1e-9:
        return "PUSH"
    return "WIN" if margin > 0 else "LOSS"


def settle_handicap(home_score: float, away_score: float, home_line: float, selection: str) -> str:
    side = str(selection).upper()
    if side not in ("HOME", "AWAY"):
        raise ValueError(f"Unsupported handicap selection: {selection}")
    quarter_units = round(float(home_line) * 4)
    if abs(quarter_units / 4 - float(home_line)) > 1e-7:
        raise ValueError(f"Handicap line is not a quarter increment: {home_line}")
    if quarter_units % 2:
        legs = ((quarter_units - 1) / 4, (quarter_units + 1) / 4)
    else:
        legs = (float(home_line),)
    home_margin = float(home_score) - float(away_score)
    outcomes = []
    for leg in legs:
        # Signed-home convention: positive home_line gives points to home;
        # negative home_line gives points to away.
        adjusted_home_margin = home_margin + float(leg)
        selected_margin = adjusted_home_margin if side == "HOME" else -adjusted_home_margin
        outcomes.append(_one_leg(selected_margin))
    wins, losses, pushes = outcomes.count("WIN"), outcomes.count("LOSS"), outcomes.count("PUSH")
    if wins == len(outcomes):
        return "FULL_WIN"
    if losses == len(outcomes):
        return "FULL_LOSS"
    if pushes == len(outcomes):
        return "PUSH"
    if wins and pushes:
        return "HALF_WIN"
    if losses and pushes:
        return "HALF_LOSS"
    return "MIXED_SPLIT"


def _group(rows: list[dict], home_score: float, away_score: float) -> list[dict]:
    groups = defaultdict(list)
    for row in rows:
        side = str(row.get("selection") or "").upper()
        if side not in ("HOME", "AWAY") or row.get("line") is None:
            continue
        try:
            line = round(float(row["line"]), 4)
            p = round(float(row["model_probability"]), 8) if row.get("model_probability") is not None else None
        except (TypeError, ValueError):
            continue
        groups[(side, line, p)].append(row)
    result = []
    for (side, line, p), items in sorted(groups.items()):
        result.append({
            "selection": side,
            "home_signed_line": line,
            "model_probability": p,
            "outcome": settle_handicap(home_score, away_score, line, side),
            "source_prediction_rows": len(items),
            "decision_counts": dict(sorted(Counter(str(x.get("decision") or "MISSING") for x in items).items())),
        })
    return result


def _primary(rows: list[dict], groups: list[dict]) -> dict:
    valid = [x for x in rows if str(x.get("selection") or "").upper() in ("HOME", "AWAY") and x.get("line") is not None]
    if not valid:
        return {"status": "NO_PREDICTION_ROWS"}
    side_counts = Counter(str(x["selection"]).upper() for x in valid)
    max_side = max(side_counts.values())
    sides = sorted(k for k, v in side_counts.items() if v == max_side)
    if len(sides) != 1:
        return {"status": "AMBIGUOUS_MODAL_DIRECTION", "direction_counts": dict(side_counts)}
    side = sides[0]
    side_rows = [x for x in valid if str(x["selection"]).upper() == side]
    line_counts = Counter(round(float(x["line"]), 4) for x in side_rows)
    max_line = max(line_counts.values())
    lines = sorted(k for k, v in line_counts.items() if v == max_line)
    selected = [g for g in groups if g["selection"] == side and g["home_signed_line"] in lines]
    outcomes = sorted({g["outcome"] for g in selected})
    probs = [g["model_probability"] for g in selected if g.get("model_probability") is not None]
    return {
        "status": "UNIQUE_MODAL_LINE" if len(lines) == 1 else "TIED_MODAL_LINES",
        "selection": side,
        "direction_counts": dict(side_counts),
        "modal_home_signed_lines": lines,
        "line_counts": {str(x): line_counts[x] for x in lines},
        "outcomes": outcomes,
        "outcome": outcomes[0] if len(outcomes) == 1 else "AMBIGUOUS_MODAL_LINE_OUTCOME",
        "model_probability_min": min(probs) if probs else None,
        "model_probability_max": max(probs) if probs else None,
        "source_rows_for_modal_line": sum(line_counts[x] for x in lines),
    }


def build_audit(diagnostics: dict) -> dict:
    output = {
        "schema_version": "legacy_handicap_settlement_audit_v1",
        "status": "PROVISIONAL_SIGNED_HOME_LINE_DIAGNOSTIC_ONLY",
        "line_contract": {
            "NBA": "NBA/predict.py documents home_spread as the home team's signed handicap line.",
            "FOOTBALL": "FOOTBALL/predict.py documents asian_handicap_home as the home team's signed Asian handicap.",
            "historical_code_provenance": "The archived per-fixture code_commit refs are not present in this repository; current interface documentation is evidence of the convention but does not independently prove every legacy producer used the same serialization.",
            "settlement": "HOME adjusted margin = home_score - away_score + home_signed_line; AWAY receives the exact opposite adjusted margin.",
            "quarter_lines": "Quarter lines are split equally across adjacent half-lines and retain half-win/half-loss/push outcomes.",
        },
        "guardrails": {
            "training_data_modified": False,
            "production_parameters_modified": False,
            "canonical_prediction_archives_modified": False,
            "market_quote_signs_used_for_prediction_line_settlement": False,
            "legacy_signed_line_convention_fully_proven_for_each_archived_commit": False,
            "forecast_rows_are_production_bets": False,
            "same_fixture_line_probability_groups_are_not_independent_games": True,
        },
        "by_sport": {},
    }
    for db in diagnostics.get("databases", []):
        sport = db.get("sport")
        market = "spread" if sport == "NBA" else "asian_handicap"
        fixtures, primary_outcomes = [], Counter()
        for fixture in db.get("fixtures", []):
            result = fixture.get("source_verified_result")
            rows = fixture.get("markets", {}).get(market, {}).get("prediction_details", [])
            if not result:
                fixtures.append({"event_id": fixture.get("event_id"), "status": "NO_SOURCE_VERIFIED_RESULT"})
                continue
            groups = _group(rows, result["home_score"], result["away_score"])
            primary = _primary(rows, groups)
            if primary.get("outcome") in OUTCOMES:
                primary_outcomes[primary["outcome"]] += 1
            counts = Counter(g["outcome"] for g in groups)
            fixtures.append({
                "event_id": str(fixture.get("event_id")),
                "home_team": fixture.get("home_team"),
                "away_team": fixture.get("away_team"),
                "final_score": f'{result["home_score"]}-{result["away_score"]}',
                "source_verified": str(result.get("result_verification") or "").startswith("VERIFIED"),
                "source_prediction_rows": len(rows),
                "unique_line_probability_groups": len(groups),
                "line_group_outcome_counts_non_independent": {x: counts.get(x, 0) for x in OUTCOMES},
                "fixture_level_primary_forecast": primary,
                "unique_forecasts": groups,
            })
        output["by_sport"][sport] = {
            "market": market,
            "fixtures_with_verified_results": sum(bool(x.get("source_verified")) for x in fixtures),
            "fixture_level_primary_forecast_count": sum(
                1 for x in fixtures if x.get("fixture_level_primary_forecast", {}).get("outcome") in OUTCOMES
            ),
            "fixture_level_primary_outcome_counts": {x: primary_outcomes.get(x, 0) for x in OUTCOMES},
            "fixtures": fixtures,
        }
    return output


def main() -> None:
    data = json.loads(INPUT.read_text(encoding="utf-8"))
    report = build_audit(data)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "by_sport": {
            sport: {
                "fixtures_with_verified_results": v["fixtures_with_verified_results"],
                "fixture_level_primary_forecast_count": v["fixture_level_primary_forecast_count"],
                "fixture_level_primary_outcome_counts": v["fixture_level_primary_outcome_counts"],
            } for sport, v in report["by_sport"].items()
        },
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
