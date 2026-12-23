#!/usr/bin/env python3
"""Cross-reference legacy V11 calibration event IDs against preserved match records.

This is identity recovery only: it never invents teams, kickoff times, lines,
prediction timestamps, or production eligibility.
"""
from __future__ import annotations
import json
from collections import defaultdict, Counter
from pathlib import Path

ROOTS = [
    Path("historical_archive/LEGACY_MIGRATION/payloads"),
    Path("historical_archive/LEGACY_MIGRATION/branch_payloads"),
]
CALIBRATION = {
    "NBA": Path("historical_archive/LEGACY_MIGRATION/payloads/nba-quant-system-v10/data/training/v11-calibration-input.jsonl"),
    "FOOTBALL": Path("historical_archive/LEGACY_MIGRATION/payloads/football-quant-system-v10/data/training/v11-calibration-input.jsonl"),
}

def records(obj):
    if isinstance(obj, dict):
        yield obj
        for value in obj.values():
            if isinstance(value, (dict, list)):
                yield from records(value)
    elif isinstance(obj, list):
        for value in obj:
            if isinstance(value, (dict, list)):
                yield from records(value)

def load_rows(path):
    if path.suffix == ".jsonl":
        for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            for row in records(obj):
                yield n, row
    else:
        try:
            obj = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception:
            return
        for row in records(obj):
            yield 1, row

def main():
    index = defaultdict(list)
    scanned = Counter()
    for root in ROOTS:
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in (".json", ".jsonl"):
                continue
            if path in CALIBRATION.values():
                continue
            sport = "NBA" if "nba" in path.as_posix().lower() else "CBA" if "cba" in path.as_posix().lower() else "FOOTBALL" if "football" in path.as_posix().lower() else "UNKNOWN"
            for line_no, row in load_rows(path):
                event_id = row.get("event_id") or row.get("source_match_id") or row.get("historical_event_id")
                if event_id in (None, ""):
                    continue
                scanned[sport] += 1
                index[(sport, str(event_id))].append({
                    "source_path": path.as_posix(),
                    "source_line": line_no,
                    "sport": sport,
                    "event_id": str(event_id),
                    "home_team": row.get("home_team") or row.get("home"),
                    "away_team": row.get("away_team") or row.get("away"),
                    "competition": row.get("competition") or row.get("league"),
                    "event_time": row.get("event_time") or row.get("kickoff") or row.get("match_time") or row.get("date"),
                    "match_id": row.get("match_id") or row.get("canonical_id") or row.get("match_number"),
                    "prediction_id": row.get("prediction_id"),
                    "snapshot_id": row.get("snapshot_id"),
                    "record_type": row.get("record_type"),
                })
    summary = {"schema_version":"calibration_event_identity_recovery_v1","purpose":"identity_cross_reference_only_no_training_or_calibration","scanned_event_id_records":dict(scanned),"sports":{}}
    detail_path = Path("reports/legacy-join/calibration_event_identity_matches.json")
    detail_path.parent.mkdir(parents=True, exist_ok=True)
    details = {}
    for sport, path in CALIBRATION.items():
        rows = list(load_rows(path))
        sport_details = []
        counts = Counter()
        for line_no, row in rows:
            event_id = str(row.get("event_id") or "")
            candidates = index.get((sport, event_id), [])
            # A candidate is uniquely identity-resolved only if every matching
            # record agrees on the same non-empty fixture identity.
            identities = {(x.get("home_team"), x.get("away_team"), x.get("event_time")) for x in candidates if x.get("home_team") and x.get("away_team")}
            if len(identities) == 1:
                status = "unique_team_pair_candidate"
            elif len(identities) > 1:
                status = "conflicting_identity_candidates"
            elif candidates:
                status = "event_id_match_without_team_pair"
            else:
                status = "no_event_id_match"
            counts[status] += 1
            sport_details.append({
                "calibration_source_line": line_no,
                "event_id": event_id,
                "event_time": row.get("event_time"),
                "market": row.get("market"),
                "selection": row.get("selection"),
                "probability": row.get("probability"),
                "line": row.get("line"),
                "status": status,
                "candidate_records": candidates,
                "identity_recovered": False,
                "production_eligible": False,
            })
        summary["sports"][sport] = {"calibration_rows":len(rows),"identity_status_counts":dict(counts),"unique_fixture_rows":0,"production_eligible_rows":0}
        details[sport] = sport_details
    detail_path.write_text(json.dumps(details, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    report = ["# Calibration event-ID identity recovery — 2026-12-23", "",
              "**Identity cross-reference only. No records are promoted to training or calibration.**", "",
              "The audit compares event IDs from the two legacy V11 calibration-input JSONL files against event IDs in all preserved main and branch JSON/JSONL payloads. A unique team-pair candidate is still not accepted as a verified fixture unless its competition, kickoff, source provenance and settlement are independently reconciled.", "",
              "| Sport | Input rows | Unique team-pair candidates | Conflicting candidates | Event ID only | No event-ID match | Production eligible |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for sport, stats in summary["sports"].items():
        c=stats["identity_status_counts"]
        report.append(f"| {sport} | {stats['calibration_rows']} | {c.get('unique_team_pair_candidate',0)} | {c.get('conflicting_identity_candidates',0)} | {c.get('event_id_match_without_team_pair',0)} | {c.get('no_event_id_match',0)} | 0 |")
    report += ["", "Detailed candidate provenance: `reports/legacy-join/calibration_event_identity_matches.json`.", "",
               "No team names, competition, kickoff, exact frozen line, decision timestamp, model version or eligibility flag is inferred from the calibration row. Candidate matches remain unverified until source-page and settlement checks pass.", ""]
    Path("reports/legacy-join/CALIBRATION_EVENT_IDENTITY_RECOVERY.md").write_text("\n".join(report), encoding="utf-8")
    Path("reports/legacy-join/calibration_event_identity_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")

if __name__ == "__main__":
    main()
