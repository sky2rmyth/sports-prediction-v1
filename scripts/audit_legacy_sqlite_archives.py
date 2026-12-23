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
    if isinstance(value, str) and len(value) > 2500:
        return value[:2500] + "…"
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
        coverage = {}
        table_names = {t["name"] for t in tables}
        if "predictions" in table_names:
            cols = {x["name"] for x in conn.execute("PRAGMA table_info(predictions)")}
            group_cols = [x for x in ("market", "model_version", "decision") if x in cols]
            coverage["prediction_table"] = {
                "rows": conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0],
                "non_null_model_probability": conn.execute("SELECT COUNT(*) FROM predictions WHERE model_probability IS NOT NULL").fetchone()[0] if "model_probability" in cols else None,
                "non_null_odds": conn.execute("SELECT COUNT(*) FROM predictions WHERE odds IS NOT NULL").fetchone()[0] if "odds" in cols else None,
                "non_null_line": conn.execute("SELECT COUNT(*) FROM predictions WHERE line IS NOT NULL").fetchone()[0] if "line" in cols else None,
                "unique_snapshots": conn.execute("SELECT COUNT(DISTINCT snapshot_id) FROM predictions WHERE snapshot_id IS NOT NULL").fetchone()[0] if "snapshot_id" in cols else None,
                "simulation_run_counts": list(conn.execute("SELECT MIN(simulation_runs), MAX(simulation_runs), SUM(CASE WHEN simulation_runs > 0 THEN 1 ELSE 0 END) FROM predictions").fetchone()) if "simulation_runs" in cols else None,
            }
            for col in group_cols:
                q = '"' + col + '"'
                coverage["prediction_table"]["counts_by_" + col] = [
                    {"value": row[0], "rows": row[1]}
                    for row in conn.execute("SELECT " + q + ", COUNT(*) FROM predictions GROUP BY " + q + " ORDER BY " + q)
                ]
            if "prediction_json" in cols:
                json_runs = []
                baseline_holds = 0
                json_parse_errors = 0
                top_level_keys = set()
                simulation_paths = []
                def walk_payload(value, prefix="$"):
                    if isinstance(value, dict):
                        for key, child in value.items():
                            path_key = prefix + "." + str(key)
                            if str(key).casefold() in ("runs", "iterations", "simulation_runs", "num_simulations", "n_simulations") and isinstance(child, (int, float)):
                                simulation_paths.append({"path": path_key, "value": child})
                                json_runs.append(child)
                            walk_payload(child, path_key)
                    elif isinstance(value, list):
                        for index, child in enumerate(value[:20]):
                            walk_payload(child, prefix + "[" + str(index) + "]")
                for row in conn.execute("SELECT prediction_json FROM predictions WHERE prediction_json IS NOT NULL"):
                    try:
                        payload = json.loads(row[0])
                        if isinstance(payload, dict):
                            top_level_keys.update(payload.keys())
                        reason = str(payload.get("decision_reason", ""))
                        if "BASELINE_HOLD" in reason:
                            baseline_holds += 1
                        walk_payload(payload)
                    except Exception:
                        json_parse_errors += 1
                coverage["prediction_table"]["prediction_json_audit"] = {
                    "rows_with_json_parse_errors": json_parse_errors,
                    "baseline_hold_rows": baseline_holds,
                    "prediction_json_top_level_keys": sorted(top_level_keys),
                    "rows_with_simulation_run_fields": len(json_runs),
                    "distinct_simulation_run_values": sorted(set(json_runs)),
                    "simulation_field_path_examples": simulation_paths[:20],
                }
        if "market_observations" in table_names:
            cols = {x["name"] for x in conn.execute("PRAGMA table_info(market_observations)")}
            if {"market", "timing", "direction_verified"}.issubset(cols):
                coverage["market_observations"] = [
                    {"market": row[0], "timing": row[1], "direction_verified": row[2], "rows": row[3], "snapshots": row[4]}
                    for row in conn.execute("SELECT market, timing, direction_verified, COUNT(*), COUNT(DISTINCT snapshot_id) FROM market_observations GROUP BY market, timing, direction_verified ORDER BY market, timing, direction_verified")
                ]
        if "settlements" in table_names:
            coverage["settlement_rows"] = conn.execute("SELECT COUNT(*) FROM settlements").fetchone()[0]
        if "historical_results" in table_names:
            coverage["historical_result_rows"] = conn.execute("SELECT COUNT(*) FROM historical_results").fetchone()[0]
        return {
            "sport": sport,
            "path": path.as_posix(),
            "coverage_summary": coverage,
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
