"""Targeted one-time NBA historical backfill for the 1996-97 through 2008-09 seasons.\nThis is a gap-only import; it does not re-fetch 2010 onward or any football data."""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import duckdb

URL = "https://basketball-data.billmill.org/nba/nba.duckdb"
ROOT = Path("historical_archive/NBA")
RAW = ROOT / "source_snapshot"
NORMALIZED = ROOT / "normalized" / "completed_games.csv.gz"


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main():
    if not NORMALIZED.exists():
        raise FileNotFoundError(f"existing normalized archive missing: {NORMALIZED}")
    RAW.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("INSTALL httpfs")
    con.execute("LOAD httpfs")
    con.execute(f"ATTACH '{URL}' AS source (READ_ONLY)")

    games_raw = RAW / "games_seasons_1997_2009.parquet"
    logs_raw = RAW / "team_game_logs_seasons_1997_2009.parquet"
    con.execute(f"COPY (SELECT * FROM source.games WHERE season BETWEEN 1997 AND 2009) TO '{games_raw.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)")
    con.execute(f"COPY (SELECT * FROM source.team_game_logs WHERE season BETWEEN 1997 AND 2009) TO '{logs_raw.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)")

    query = """
      SELECT h.season, h.game_id, CAST(h.game_date AS VARCHAR) AS date,
             CAST(h.team_id AS VARCHAR) AS home_team_id,
             CAST(a.team_id AS VARCHAR) AS away_team_id,
             CAST(h.pts AS DOUBLE) AS home_score,
             CAST(a.pts AS DOUBLE) AS away_score,
             CAST(h.pts - a.pts AS DOUBLE) AS point_margin,
             CAST(h.pts + a.pts AS DOUBLE) AS total_points
      FROM source.team_game_logs h
      JOIN source.team_game_logs a ON h.game_id = a.game_id
      WHERE h.season BETWEEN 1997 AND 2009
        AND h.home = TRUE AND a.home = FALSE
        AND h.pts IS NOT NULL AND a.pts IS NOT NULL
      ORDER BY h.game_date, h.game_id
    """
    cursor = con.execute(query)
    columns = [x[0] for x in cursor.description]
    new_rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
    source_schedule_rows = con.execute(
        "SELECT COUNT(*) FROM source.games WHERE season BETWEEN 1997 AND 2009"
    ).fetchone()[0]
    duplicate_ids = con.execute("""
      SELECT COUNT(*) FROM (
        SELECT h.game_id
        FROM source.team_game_logs h
        JOIN source.team_game_logs a ON h.game_id = a.game_id
        WHERE h.season BETWEEN 1997 AND 2009 AND h.home = TRUE AND a.home = FALSE
          AND h.pts IS NOT NULL AND a.pts IS NOT NULL
        GROUP BY h.game_id HAVING COUNT(*) > 1
      )
    """).fetchone()[0]
    con.close()
    if not new_rows or duplicate_ids:
        raise RuntimeError(f"NBA backfill quality gate failed: rows={len(new_rows)}, duplicate_ids={duplicate_ids}")

    with gzip.open(NORMALIZED, "rt", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        fieldnames = reader.fieldnames
        existing = list(reader)
    by_id = {str(row["game_id"]): row for row in existing}
    for row in new_rows:
        row["game_id"] = str(row["game_id"])
        by_id[row["game_id"]] = {k: str(v) for k, v in row.items()}
    merged = sorted(by_id.values(), key=lambda r: (r["date"], r["game_id"]))
    with gzip.open(NORMALIZED, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(merged)

    manifest_path = Path("historical_archive/bootstrap_manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["NBA_early_backfill"] = {
        "source": URL,
        "seasons": "1996-97 through 2008-09 (season keys 1997-2009)",
        "source_schedule_rows": source_schedule_rows,
        "normalized_new_rows": len(new_rows),
        "duplicate_game_ids_in_source": duplicate_ids,
        "merged_total_normalized_rows": len(merged),
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    for entry in manifest.get("files", []):
        p = Path(entry["path"])
        if p.exists():
            entry["bytes"] = p.stat().st_size
            entry["sha256"] = digest(p)
    for p in (games_raw, logs_raw):
        manifest["files"].append({"path": str(p), "bytes": p.stat().st_size, "sha256": digest(p)})
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["NBA_early_backfill"], ensure_ascii=False, indent=2))
    print(json.dumps({"merged_rows": len(merged), "normalized_sha256": digest(NORMALIZED)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
