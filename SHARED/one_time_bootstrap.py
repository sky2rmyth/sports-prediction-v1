"""One-time historical bootstrap for NBA and football; no scheduled polling."""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import tarfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

import duckdb

ROOT = Path("historical_archive")
UA = "sports-prediction-v1-historical-bootstrap/1.1"
NBA_URL = "https://basketball-data.billmill.org/nba/nba.duckdb"
FOOTBALL_API = "https://api.github.com/repos/openfootball/football.json/git/trees/master?recursive=1"
FOOTBALL_RAW = "https://raw.githubusercontent.com/openfootball/football.json/master/"


def fetch(url: str, timeout: int = 90) -> bytes:
    req = Request(url, headers={"User-Agent": UA, "Accept": "application/vnd.github+json, application/json"})
    with urlopen(req, timeout=timeout) as response:
        return response.read()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def bootstrap_nba() -> dict:
    out = ROOT / "NBA"
    raw = out / "source_snapshot"
    clean = out / "normalized"
    raw.mkdir(parents=True, exist_ok=True)
    clean.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    con.execute("INSTALL httpfs")
    con.execute("LOAD httpfs")
    con.execute(f"ATTACH '{NBA_URL}' AS source (READ_ONLY)")
    metadata_cursor = con.execute("SELECT * FROM source.metadata")
    metadata_cols = [x[0] for x in metadata_cursor.description]
    metadata = metadata_cursor.fetchall()
    datasets = [{k: (v.isoformat() if hasattr(v, "isoformat") else v)
                 for k, v in zip(metadata_cols, row)} for row in metadata]

    exported = {}
    for table in ("games", "team_game_logs"):
        desc = con.execute(f"DESCRIBE SELECT * FROM source.{table}").fetchall()
        columns = [row[0] for row in desc]
        if "season" not in columns:
            raise RuntimeError(f"source.{table} has no season column")
        target = raw / f"{table}.parquet"
        con.execute(f"COPY (SELECT * FROM source.{table} WHERE season >= 2010) TO '{target.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)")
        count = con.execute(f"SELECT COUNT(*) FROM source.{table} WHERE season >= 2010").fetchone()[0]
        exported[table] = {"rows": count, "columns": columns, "path": str(target)}

    (raw / "provider_metadata.json").write_text(
        json.dumps(datasets, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")

    log_cols = set(exported["team_game_logs"]["columns"])
    required = {"game_id", "game_date", "team_id", "home", "pts", "season"}
    if not required.issubset(log_cols):
        raise RuntimeError(f"team_game_logs missing required fields: {sorted(required - log_cols)}")

    # Join each game's home and away team logs to create pregame-safe game-level labels.
    normalized = clean / "completed_games.csv.gz"
    con.execute(f"""
        COPY (
          SELECT h.season, h.game_id, CAST(h.game_date AS VARCHAR) AS date,
                 CAST(h.team_id AS VARCHAR) AS home_team_id,
                 CAST(a.team_id AS VARCHAR) AS away_team_id,
                 CAST(h.pts AS DOUBLE) AS home_score,
                 CAST(a.pts AS DOUBLE) AS away_score,
                 CAST(h.pts - a.pts AS DOUBLE) AS point_margin,
                 CAST(h.pts + a.pts AS DOUBLE) AS total_points
          FROM source.team_game_logs h
          JOIN source.team_game_logs a ON h.game_id = a.game_id
          WHERE h.season >= 2010 AND h.home = TRUE AND a.home = FALSE
            AND h.pts IS NOT NULL AND a.pts IS NOT NULL
          ORDER BY h.game_date, h.game_id
        ) TO '{normalized.as_posix()}' (HEADER, DELIMITER ',', COMPRESSION GZIP)
    """)
    row_count = con.execute("""
        SELECT COUNT(*) FROM source.team_game_logs h
        JOIN source.team_game_logs a ON h.game_id = a.game_id
        WHERE h.season >= 2010 AND h.home = TRUE AND a.home = FALSE
          AND h.pts IS NOT NULL AND a.pts IS NOT NULL
    """).fetchone()[0]
    duplicate_count = con.execute("""
        SELECT COUNT(*) FROM (
          SELECT h.game_id FROM source.team_game_logs h
          JOIN source.team_game_logs a ON h.game_id = a.game_id
          WHERE h.season >= 2010 AND h.home = TRUE AND a.home = FALSE
            AND h.pts IS NOT NULL AND a.pts IS NOT NULL
          GROUP BY h.game_id HAVING COUNT(*) > 1
        )
    """).fetchone()[0]
    con.close()
    if row_count == 0 or duplicate_count:
        raise RuntimeError(f"NBA normalized quality gate failed: rows={row_count}, duplicate_game_ids={duplicate_count}")
    exported["normalized_games"] = {"rows": row_count, "duplicate_game_ids": duplicate_count, "path": str(normalized)}
    return {"status": "ok", "source": NBA_URL, "datasets": datasets, "exports": exported}


def iter_match_objects(payload):
    """Accept both documented object schema and legacy list/nested-round variants."""
    if isinstance(payload, dict):
        if isinstance(payload.get("matches"), list):
            for item in payload["matches"]:
                if isinstance(item, dict):
                    yield item
        else:
            for value in payload.values():
                if isinstance(value, (dict, list)):
                    yield from iter_match_objects(value)
    elif isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict) and ("team1" in item or "team2" in item):
                yield item
            elif isinstance(item, (dict, list)):
                yield from iter_match_objects(item)


def normalize_football_match(match: dict, competition: str, source_path: str) -> dict | None:
    score = match.get("score") or {}
    ft = score.get("ft") if isinstance(score, dict) else None
    if not isinstance(ft, list) or len(ft) != 2 or ft[0] is None or ft[1] is None:
        return None
    try:
        home_score, away_score = int(ft[0]), int(ft[1])
    except (TypeError, ValueError):
        return None
    if not match.get("date") or not match.get("team1") or not match.get("team2"):
        return None
    return {
        "source": "openfootball/football.json",
        "source_path": source_path,
        "competition": competition,
        "round": match.get("round") or match.get("matchday"),
        "date": match.get("date"),
        "home_team": match.get("team1"),
        "away_team": match.get("team2"),
        "home_score": home_score,
        "away_score": away_score,
        "status": "finished_score_present",
    }


def bootstrap_football() -> dict:
    out = ROOT / "FOOTBALL"
    raw_dir = out / "raw"
    clean = out / "normalized"
    raw_dir.mkdir(parents=True, exist_ok=True)
    clean.mkdir(parents=True, exist_ok=True)

    tree = json.loads(fetch(FOOTBALL_API).decode("utf-8"))
    paths = sorted(x["path"] for x in tree.get("tree", [])
                   if x.get("type") == "blob" and x["path"].endswith(".json")
                   and len(x["path"].split("/")) == 2
                   and x["path"].split("/")[0][:4].isdigit())
    if not paths:
        raise RuntimeError("OpenFootball tree returned no season JSON paths")

    rows = []
    downloaded = []
    archive_path = raw_dir / "openfootball-json-snapshot.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        for index, path in enumerate(paths):
            body = fetch(FOOTBALL_RAW + path)
            payload = json.loads(body.decode("utf-8"))
            info = tarfile.TarInfo(path)
            info.size = len(body)
            archive.addfile(info, io.BytesIO(body))
            downloaded.append(path)
            competition = payload.get("name") if isinstance(payload, dict) else None
            competition = competition or path.split("/")[-1]
            for match in iter_match_objects(payload):
                row = normalize_football_match(match, competition, path)
                if row:
                    rows.append(row)
            if index and index % 30 == 0:
                time.sleep(0.2)

    seen = set()
    unique = []
    for row in rows:
        key = (row["source_path"], row["date"], row["home_team"], row["away_team"])
        if key not in seen:
            seen.add(key)
            unique.append(row)
    if not unique:
        raise RuntimeError("OpenFootball download completed but no completed matches with FT scores were normalized")

    csv_path = clean / "completed_matches.csv.gz"
    fields = ["source", "source_path", "competition", "round", "date", "home_team", "away_team", "home_score", "away_score", "status"]
    with gzip.open(csv_path, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(unique)

    return {
        "status": "ok",
        "source": "https://github.com/openfootball/football.json",
        "license": "CC0-1.0",
        "source_files": len(downloaded),
        "finished_matches_with_ft_score": len(unique),
        "raw_archive": str(archive_path),
        "normalized_file": str(csv_path),
    }


def main() -> None:
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "policy": "one-time historical bootstrap; no scheduled source polling",
        "sports": {},
    }
    for sport, fn in (("NBA", bootstrap_nba), ("FOOTBALL", bootstrap_football)):
        try:
            report["sports"][sport] = fn()
        except Exception as exc:
            report["sports"][sport] = {"status": "error", "error": f"{type(exc).__name__}: {str(exc)[:600]}"}

    files = []
    for path in sorted(ROOT.rglob("*")):
        if path.is_file() and path.name != "bootstrap_manifest.json":
            files.append({"path": str(path), "bytes": path.stat().st_size, "sha256": sha256(path)})
    report["files"] = files
    report["CBA"] = {
        "status": "blocked_pending_verified_structured_source",
        "note": "Official site reachability is not proof of bulk historical data access; no invented rows."
    }
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "bootstrap_manifest.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if any(v.get("status") == "error" for v in report["sports"].values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
