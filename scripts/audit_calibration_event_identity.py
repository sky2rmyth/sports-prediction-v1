#!/usr/bin/env python3
"""Cross-reference legacy V11 calibration event IDs across preserved payloads.

Identity recovery only: never invents fixture identity or promotes records to
training/calibration. Scans JSON/JSONL, CSV and read-only SQLite tables, including
JSON serialized inside SQLite text columns.
"""
from __future__ import annotations
import csv
import json
import sqlite3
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
EVENT_ID_KEYS = ("event_id", "source_match_id", "historical_event_id", "fixture_id", "game_id")

def records(obj):
    if isinstance(obj, dict):
        yield obj
        for value in obj.values():
            if isinstance(value, (dict, list)):
                yield from records(value)
            elif isinstance(value, str) and value[:1] in ("{", "["):
                try:
                    parsed = json.loads(value)
                except Exception:
                    continue
                if isinstance(parsed, (dict, list)):
                    yield from records(parsed)
    elif isinstance(obj, list):
        for value in obj:
            if isinstance(value, (dict, list)):
                yield from records(value)
            elif isinstance(value, str) and value[:1] in ("{", "["):
                try:
                    parsed = json.loads(value)
                except Exception:
                    continue
                if isinstance(parsed, (dict, list)):
                    yield from records(parsed)

def load_rows(path):
    if path.suffix.lower() == ".jsonl":
        for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            for row in records(obj):
                yield n, row
    elif path.suffix.lower() == ".json":
        try:
            obj = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception:
            return
        for row in records(obj):
            yield 1, row
    elif path.suffix.lower() == ".csv":
        try:
            with path.open(encoding="utf-8-sig", newline="") as handle:
                for n, row in enumerate(csv.DictReader(handle), 2):
                    yield n, row
        except Exception:
            return
    elif path.suffix.lower() in (".sqlite3", ".sqlite", ".db"):
        uri = "file:" + path.resolve().as_posix() + "?mode=ro"
        try:
            conn = sqlite3.connect(uri, uri=True)
            conn.row_factory = sqlite3.Row
            try:
                tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
                for table in tables:
                    name = table["name"]
                    quoted = '"' + name.replace('"', '""') + '"'
                    for n, row in enumerate(conn.execute("SELECT * FROM " + quoted), 1):
                        payload = dict(row)
                        for item in records(payload):
                            yield f"{name}:{n}", item
            finally:
                conn.close()
        except sqlite3.Error:
            return

def event_key(row):
    for key in EVENT_ID_KEYS:
        value = row.get(key)
        if value not in (None, ""):
            return str(value)
    return None

def main():
    index = defaultdict(list)
    scanned = Counter()
    scanned_files = Counter()
    for root in ROOTS:
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in (".json", ".jsonl", ".csv", ".sqlite3", ".sqlite", ".db"):
                continue
            if path in CALIBRATION.values():
                continue
            sport = "NBA" if "nba" in path.as_posix().lower() else "CBA" if "cba" in path.as_posix().lower() else "FOOTBALL" if "football" in path.as_posix().lower() else "UNKNOWN"
            scanned_files[sport] += 1
            for line_no, row in load_rows(path):
                event_id = event_key(row)
                if event_id is None:
                    continue
                scanned[sport] += 1
                index[(sport, event_id)].append({
                    "source_path": path.as_posix(),
                    "source_line_or_table_row": line_no,
                    "sport": sport,
                    "event_id": event_id,
                    "home_team": row.get("home_team") or row.get("home"),
                    "away_team": row.get("away_team") or row.get("away"),
                    "competition": row.get("competition") or row.get("league"),
                    "event_time": row.get("event_time") or row.get("kickoff") or row.get("match_time") or row.get("date") or row.get("match_date"),
                    "match_id": row.get("match_id") or row.get("canonical_id") or row.get("match_number"),
                    "prediction_id": row.get("prediction_id"),
                    "snapshot_id": row.get("snapshot_id"),
                    "record_type": row.get("record_type"),
                })
    summary = {
        "schema_version": "calibration_event_identity_recovery_v2",
        "purpose": "identity_cross_reference_only_no_training_or_calibration",
        "scan_formats": ["json", "jsonl", "csv", "sqlite3/sqlite/db_read_only"],
        "scanned_files_by_sport": dict(scanned_files),
        "scanned_event_id_records": dict(scanned),
        "sports": {},
    }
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
        summary["sports"][sport] = {
            "calibration_rows": len(rows),
            "identity_status_counts": dict(counts),
            "unique_fixture_rows": 0,
            "production_eligible_rows": 0,
        }
        details[sport] = sport_details
    detail_path.write_text(json.dumps(details, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = [
        "# Calibration event-ID identity recovery — 2026-12-23",
        "",
        "**Identity cross-reference only. No records are promoted to training or calibration.**",
        "",
        "The audit compares event IDs from the two legacy V11 calibration-input JSONL files against preserved main and branch payloads. Version 2 scans JSON/JSONL, CSV and read-only SQLite tables, including nested JSON serialized in SQLite text columns. A unique team-pair candidate remains unverified until competition, kickoff, provenance and settlement are independently reconciled.",
        "",
        "| Sport | Input rows | Unique team-pair candidates | Conflicting candidates | Event ID only | No event-ID match | Production eligible |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for sport, stats in summary["sports"].items():
        c = stats["identity_status_counts"]
        report.append(f"| {sport} | {stats['calibration_rows']} | {c.get('unique_team_pair_candidate', 0)} | {c.get('conflicting_identity_candidates', 0)} | {c.get('event_id_match_without_team_pair', 0)} | {c.get('no_event_id_match', 0)} | 0 |")
    report += [
        "",
        "Detailed candidate provenance: `reports/legacy-join/calibration_event_identity_matches.json`.",
        "",
        "No team names, competition, kickoff, exact frozen line, decision timestamp, model version or eligibility flag is inferred from a calibration row. Candidate matches remain unverified until source-page and settlement checks pass.",
        "",
    ]
    Path("reports/legacy-join/CALIBRATION_EVENT_IDENTITY_RECOVERY.md").write_text("\n".join(report), encoding="utf-8")
    Path("reports/legacy-join/calibration_event_identity_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))

if __name__ == "__main__":
    main()
