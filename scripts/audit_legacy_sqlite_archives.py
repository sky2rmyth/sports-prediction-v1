#!/usr/bin/env python3
"""Read-only schema and coverage audit for preserved legacy SQLite prediction archives."""
from __future__ import annotations
import json
import sqlite3
from pathlib import Path

DATABASES = {
    "NBA": Path("historical_archive/LEGACY_MIGRATION/payloads/nba-quant-system-v10/data/prediction-archive.sqlite3"),
    "FOOTBALL": Path("historical_archive/LEGACY_MIGRATION/payloads/football-quant-system-v10/data/prediction-archive.sqlite3"),
}
ID_COLUMNS = {"id", "match_id", "match_code", "event_id", "prediction_id", "game_id", "fixture_id", "snapshot_id", "result_id"}

def safe_value(value):
    if isinstance(value, bytes):
        return {"binary_bytes": len(value)}
    if isinstance(value, str) and len(value) > 240:
        return value[:240] + "…"
    return value

def inspect_database(sport, path):
    if not path.exists():
        return {"sport": sport, "path": path.as_posix(), "exists": False}
    uri = "file:" + path.resolve().as_posix() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        tables = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        output = []
        for table in tables:
            name = table["name"]
            columns = [dict(row) for row in conn.execute("PRAGMA table_info(" + '"' + name.replace('"', '""') + '"' + ")")]
            col_names = [c["name"] for c in columns]
            count = conn.execute("SELECT COUNT(*) FROM " + '"' + name.replace('"', '""') + '"').fetchone()[0]
            sample = []
            for row in conn.execute("SELECT * FROM " + '"' + name.replace('"', '""') + '" LIMIT 2'):
                sample.append({k: safe_value(row[k]) for k in row.keys()})
            id_coverage = {}
            for col in col_names:
                if col.casefold() in ID_COLUMNS:
                    q = '"' + col.replace('"', '""') + '"'
                    id_coverage[col] = conn.execute(
                        "SELECT COUNT(DISTINCT " + q + ") FROM " + '"' + name.replace('"', '""') + '"' +
                        " WHERE " + q + " IS NOT NULL"
                    ).fetchone()[0]
            lname = name.casefold()
            if any(x in lname for x in ("prediction", "forecast", "pick")):
                role = "prediction"
            elif any(x in lname for x in ("settlement", "review", "feedback", "grading")):
                role = "settlement_or_review"
            elif any(x in lname for x in ("result", "score", "game")):
                role = "result_or_game"
            elif any(x in lname for x in ("odds", "market", "snapshot", "line")):
                role = "market_snapshot"
            else:
                role = "other"
            output.append({
                "table": name,
                "role_guess_from_table_name_only": role,
                "row_count": count,
                "columns": columns,
                "distinct_id_counts": id_coverage,
                "sample_rows": sample,
            })
        return {
            "sport": sport,
            "path": path.as_posix(),
            "exists": True,
            "file_bytes": path.stat().st_size,
            "tables": output,
            "total_rows": sum(t["row_count"] for t in output),
        }
    finally:
        conn.close()

def main():
    report = {
        "status": "read_only_sqlite_schema_audit",
        "training_eligibility": "not_assessed_by_schema_inventory",
        "databases": [inspect_database(sport, path) for sport, path in DATABASES.items()],
    }
    out = Path("reports/legacy-join/sqlite_archive_audit.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))

if __name__ == "__main__":
    main()
