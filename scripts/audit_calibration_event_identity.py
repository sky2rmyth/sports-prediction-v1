#!/usr/bin/env python3
"""Cross-reference legacy V11 calibration IDs and exact kickoff candidates."""
from __future__ import annotations
import csv
import json
import sqlite3
from collections import defaultdict, Counter
from datetime import datetime, timezone
from pathlib import Path

ROOTS = [Path("historical_archive/LEGACY_MIGRATION/payloads"), Path("historical_archive/LEGACY_MIGRATION/branch_payloads")]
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
                    nested = json.loads(value)
                except Exception:
                    continue
                if isinstance(nested, (dict, list)):
                    yield from records(nested)
    elif isinstance(obj, list):
        for value in obj:
            if isinstance(value, (dict, list)):
                yield from records(value)
            elif isinstance(value, str) and value[:1] in ("{", "["):
                try:
                    nested = json.loads(value)
                except Exception:
                    continue
                if isinstance(nested, (dict, list)):
                    yield from records(nested)

def load_rows(path):
    suffix = path.suffix.lower()
    if suffix == ".jsonl":
        for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            if line.strip():
                try:
                    for row in records(json.loads(line)):
                        yield n, row
                except Exception:
                    pass
    elif suffix == ".json":
        try:
            for row in records(json.loads(path.read_text(encoding="utf-8-sig"))):
                yield 1, row
        except Exception:
            pass
    elif suffix == ".csv":
        try:
            with path.open(encoding="utf-8-sig", newline="") as handle:
                for n, row in enumerate(csv.DictReader(handle), 2):
                    yield n, row
        except Exception:
            pass
    elif suffix in (".sqlite3", ".sqlite", ".db"):
        try:
            uri = "file:" + path.resolve().as_posix() + "?mode=ro"
            conn = sqlite3.connect(uri, uri=True)
            conn.row_factory = sqlite3.Row
            try:
                for table in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
                    name = table["name"]
                    quoted = '"' + name.replace('"', '""') + '"'
                    for n, row in enumerate(conn.execute("SELECT * FROM " + quoted), 1):
                        for item in records(dict(row)):
                            yield f"{name}:{n}", item
            finally:
                conn.close()
        except sqlite3.Error:
            pass

def event_key(row):
    for key in EVENT_ID_KEYS:
        value = row.get(key)
        if value not in (None, ""):
            return str(value)
    return None

def time_key(value):
    if value in (None, ""):
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return None
        return dt.astimezone(timezone.utc).isoformat()
    except ValueError:
        return None

def main():
    event_index = defaultdict(list)
    time_index = defaultdict(list)
    scanned_files, scanned_ids, scanned_times = Counter(), Counter(), Counter()
    allowed = (".json", ".jsonl", ".csv", ".sqlite3", ".sqlite", ".db")
    for root in ROOTS:
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in allowed or path in CALIBRATION.values():
                continue
            sport = "NBA" if "nba" in path.as_posix().lower() else "CBA" if "cba" in path.as_posix().lower() else "FOOTBALL" if "football" in path.as_posix().lower() else "UNKNOWN"
            scanned_files[sport] += 1
            for row_no, row in load_rows(path):
                event_id = event_key(row)
                event_time = row.get("event_time") or row.get("kickoff") or row.get("match_time") or row.get("date") or row.get("match_date")
                candidate = {
                    "source_path": path.as_posix(), "source_line_or_table_row": row_no, "sport": sport,
                    "event_id": event_id, "home_team": row.get("home_team") or row.get("home"),
                    "away_team": row.get("away_team") or row.get("away"),
                    "competition": row.get("competition") or row.get("league"),
                    "event_time": event_time, "match_id": row.get("match_id") or row.get("canonical_id") or row.get("match_number"),
                    "prediction_id": row.get("prediction_id"), "snapshot_id": row.get("snapshot_id"),
                    "record_type": row.get("record_type"),
                }
                if event_id:
                    event_index[(sport, event_id)].append(candidate)
                    scanned_ids[sport] += 1
                normalized_time = time_key(event_time)
                if normalized_time and candidate["home_team"] and candidate["away_team"]:
                    time_index[(sport, normalized_time)].append(candidate)
                    scanned_times[sport] += 1

    summary = {
        "schema_version": "calibration_event_identity_recovery_v3",
        "purpose": "identity_cross_reference_only_no_training_or_calibration",
        "scan_formats": ["json", "jsonl", "csv", "read_only_sqlite", "nested_json_text"],
        "scanned_files_by_sport": dict(scanned_files),
        "scanned_event_id_records": dict(scanned_ids),
        "scanned_timezone_aware_fixture_time_records": dict(scanned_times),
        "sports": {},
    }
    details = {}
    for sport, path in CALIBRATION.items():
        rows = list(load_rows(path))
        status_counts, time_counts, output_rows = Counter(), Counter(), []
        for line_no, row in rows:
            event_id = str(row.get("event_id") or "")
            exact_id = event_index.get((sport, event_id), [])
            normalized_time = time_key(row.get("event_time"))
            exact_time = time_index.get((sport, normalized_time), []) if normalized_time else []
            identities = {(x.get("home_team"), x.get("away_team"), x.get("event_time")) for x in exact_id if x.get("home_team") and x.get("away_team")}
            if len(identities) == 1:
                status = "unique_team_pair_candidate"
            elif len(identities) > 1:
                status = "conflicting_identity_candidates"
            elif exact_id:
                status = "event_id_match_without_team_pair"
            else:
                status = "no_event_id_match"
            status_counts[status] += 1
            time_counts["rows_with_exact_kickoff_candidate"] += int(bool(exact_time))
            time_counts["exact_kickoff_candidate_rows"] += len(exact_time)
            output_rows.append({
                "calibration_source_line": line_no, "event_id": event_id,
                "event_time": row.get("event_time"), "market": row.get("market"),
                "selection": row.get("selection"), "probability": row.get("probability"),
                "line": row.get("line"), "status": status, "candidate_records": exact_id,
                "exact_kickoff_candidates": exact_time, "identity_recovered": False,
                "production_eligible": False,
            })
        details[sport] = output_rows
        summary["sports"][sport] = {
            "calibration_rows": len(rows), "identity_status_counts": dict(status_counts),
            "exact_kickoff_candidate_counts": dict(time_counts),
            "unique_fixture_rows": 0, "production_eligible_rows": 0,
        }

    out = Path("reports/legacy-join")
    out.mkdir(parents=True, exist_ok=True)
    (out / "calibration_event_identity_matches.json").write_text(json.dumps(details, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "calibration_event_identity_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Calibration event-ID identity recovery — 2026-12-23", "",
        "**Identity cross-reference only. No records are promoted to training or calibration.**", "",
        "Scans JSON/JSONL, CSV, read-only SQLite tables and nested JSON text. Exact timezone-normalized kickoff matches are listed as candidates separately from event-ID matches; time-only matches do not establish fixture identity.", "",
        "| Sport | Input rows | Unique ID/team candidates | Conflicting ID candidates | Rows with exact kickoff candidate | Total exact kickoff candidates | No ID match | Production eligible |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for sport, stats in summary["sports"].items():
        ids, times = stats["identity_status_counts"], stats["exact_kickoff_candidate_counts"]
        lines.append(f"| {sport} | {stats['calibration_rows']} | {ids.get('unique_team_pair_candidate', 0)} | {ids.get('conflicting_identity_candidates', 0)} | {times.get('rows_with_exact_kickoff_candidate', 0)} | {times.get('exact_kickoff_candidate_rows', 0)} | {ids.get('no_event_id_match', 0)} | 0 |")
    lines += ["", "Detailed provenance: calibration_event_identity_matches.json. No candidate is promoted without independent source, competition, kickoff, exact line, prediction timestamp, model-version and settlement checks.", ""]
    (out / "CALIBRATION_EVENT_IDENTITY_RECOVERY.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))

if __name__ == "__main__":
    main()
