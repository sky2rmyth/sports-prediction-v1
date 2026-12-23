#!/usr/bin/env python3
"""Generate weak, research-only football fixture candidates from date + 1X2 settlement."""
from __future__ import annotations
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

BASE = Path("historical_archive/LEGACY_MIGRATION/payloads/football-quant-system-v10/data")
CALIBRATION = BASE / "training/v11-calibration-input.jsonl"
RESULT_FILES = [
    BASE / "openfootball-results-2020-2022.csv",
    BASE / "openfootball-results-2022-2024.csv",
    BASE / "openfootball-results-2024-2025.csv",
    BASE / "openfootball-results-2025-2026.csv",
]
OUT = Path("reports/legacy-join/football_calibration_fixture_candidates.json")
REPORT = Path("reports/legacy-join/FOOTBALL_CALIBRATION_FIXTURE_CANDIDATE_RECOVERY.md")

def read_calibration():
    rows = []
    with CALIBRATION.open(encoding="utf-8-sig") as handle:
        for line_no, line in enumerate(handle, 1):
            if line.strip():
                row = json.loads(line)
                row["_source_line"] = line_no
                rows.append(row)
    return rows

def date_key(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return str(value)[:10]

def main():
    fixtures_by_date = defaultdict(dict)
    result_fixture_keys = set()
    for path in RESULT_FILES:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                day = date_key(row.get("event_time"))
                if not day:
                    continue
                key = (row.get("event_id"), row.get("home_team"), row.get("away_team"), day)
                fixtures_by_date[day][key] = row
                result_fixture_keys.add(key)

    grouped = defaultdict(list)
    for row in read_calibration():
        grouped[str(row.get("event_id") or "")].append(row)

    counts = Counter()
    output = []
    for event_id, rows in sorted(grouped.items()):
        day = date_key(rows[0].get("event_time"))
        date_candidates = list(fixtures_by_date.get(day, {}).values())
        one_x_two = [r for r in rows if str(r.get("market") or "").lower() == "1x2"]
        counts["event_groups"] += 1
        counts["groups_with_1x2"] += bool(one_x_two)
        counts["groups_with_date_candidates"] += bool(date_candidates)
        candidates = []
        for fixture in date_candidates:
            home, away = int(fixture["home_score"]), int(fixture["away_score"])
            ok = True
            for market_row in one_x_two:
                selection = str(market_row.get("selection") or "").upper()
                settlement = str(market_row.get("settlement") or "").lower()
                if home == away:
                    won = selection == "DRAW"
                elif selection == "HOME":
                    won = home > away
                elif selection == "AWAY":
                    won = away > home
                else:
                    ok = False
                    break
                if (settlement == "win") != won:
                    ok = False
                    break
            if ok and one_x_two:
                candidates.append({
                    "source_id": fixture.get("source_id"),
                    "competition_id": fixture.get("competition_id"),
                    "season": fixture.get("season"),
                    "result_event_id": fixture.get("event_id"),
                    "event_date": day,
                    "home_team": fixture.get("home_team"),
                    "away_team": fixture.get("away_team"),
                    "home_score": home,
                    "away_score": away,
                })
        if len(candidates) == 1:
            status = "unique_date_and_1x2_settlement_candidate"
            counts["unique_1x2_candidates"] += 1
        elif len(candidates) > 1:
            status = "ambiguous_multiple_date_and_1x2_candidates"
            counts["ambiguous_groups"] += 1
        else:
            status = "no_date_and_1x2_candidate"
            counts["no_candidate_groups"] += 1
        complete = {"1x2", "asian_handicap", "total"}.issubset({str(r.get("market") or "").lower() for r in rows})
        counts["complete_three_market_groups" if complete else "incomplete_market_groups"] += 1
        output.append({
            "event_id": event_id,
            "event_time": rows[0].get("event_time"),
            "event_date_utc": day,
            "markets_present": sorted({str(r.get("market") or "").lower() for r in rows}),
            "complete_three_market_set": complete,
            "candidate_status": status,
            "fixture_candidates": candidates,
            "market_rows": rows,
            "identity_recovered": False,
            "production_calibration_eligible": False,
        })

    summary = {
        "schema_version": "football_calibration_fixture_candidate_recovery_v1",
        "purpose": "weak_date_and_1x2_result_candidate_only",
        "calibration_rows": sum(len(v) for v in grouped.values()),
        "unique_event_id_groups": len(grouped),
        "result_files": [str(p) for p in RESULT_FILES],
        "result_fixture_rows": len(result_fixture_keys),
        "counts": dict(counts),
        "production_eligible_groups": 0,
        "candidate_groups": output,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Football legacy calibration fixture candidate recovery — 2026-12-23", "",
        "**Weak research candidates only. No records are promoted to calibration.**", "",
        f"- Calibration rows: {summary['calibration_rows']}",
        f"- Event-ID groups: {len(grouped)}",
        f"- Groups with complete 1X2/AH/total set: {counts['complete_three_market_groups']}",
        f"- Unique date + 1X2 settlement candidates: {counts['unique_1x2_candidates']}",
        f"- Ambiguous candidate groups: {counts['ambiguous_groups']}",
        f"- No candidate groups: {counts['no_candidate_groups']}",
        "- Production eligible: 0",
        "",
        "The legacy calibration rows have no team names and no stored market lines. Candidate generation therefore joins only by UTC calendar date and checks the 1X2 selected-side win/loss outcome against OpenFootball final scores. This is intentionally weak: multiple fixtures on the same date often share the same selected-side result. Asian-handicap and totals cannot be independently checked without their missing exact lines and team identity. No event identity is asserted.",
        "",
        "Machine-readable candidates: football_calibration_fixture_candidates.json.",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "candidate_groups"}, ensure_ascii=False, sort_keys=True))

if __name__ == "__main__":
    main()
