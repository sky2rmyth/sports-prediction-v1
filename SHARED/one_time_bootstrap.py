"""One-time historical bootstrap for NBA and football; no scheduled polling.\nBootstrap revision: 2026-12-20 initial execution.

Outputs are immutable source snapshots plus normalized game-level training candidates.
CBA is deliberately not fabricated: its bulk structured source is not yet verified.
"""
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
UA = "sports-prediction-v1-historical-bootstrap/1.0"
NBA_URL = "https://basketball-data.billmill.org/nba/nba.duckdb"
FOOTBALL_API = "https://api.github.com/repos/openfootball/football.json/git/trees/master?recursive=1"
FOOTBALL_RAW = "https://raw.githubusercontent.com/openfootball/football.json/master/"


def fetch(url: str, timeout: int = 60) -> bytes:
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
    metadata = con.execute("SELECT * FROM source.metadata").fetchall()
    metadata_cols = [x[0] for x in con.description]
    datasets = [{k: (v.isoformat() if hasattr(v, "isoformat") else v)
                 for k, v in zip(metadata_cols, row)} for row in metadata]

    exported = {}
    # Export the complete available game-level history from the provider's catalog.
    for table in ("games", "team_game_logs"):
        desc = con.execute(f"DESCRIBE SELECT * FROM source.{table}").fetchall()
        columns = [row[0] for row in desc]
        if "season" not in columns:
            raise RuntimeError(f"source.{table} has no season column; refusing an unbounded export")
        target = raw / f"{table}.parquet"
        con.execute(f"COPY (SELECT * FROM source.{table} WHERE season >= 2010) TO '{target.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)")
        count = con.execute(f"SELECT COUNT(*) FROM source.{table} WHERE season >= 2010").fetchone()[0]
        exported[table] = {"rows": count, "columns": columns, "path": str(target)}
    # Preserve metadata as a source manifest.
    (raw / "provider_metadata.json").write_text(json.dumps(datasets, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")

    # Build a stable game-level candidate file only if the upstream schema has the expected fields.
    game_cols = exported["games"]["columns"]
    if {"game_date", "home_team_id", "away_team_id", "home_score", "away_score"}.issubset(set(game_cols)):
        target = clean / "games.csv.gz"
        con.execute(f"COPY (SELECT * FROM source.games WHERE season >= 2010 ORDER BY game_date) TO '{target.as_posix()}' (HEADER, DELIMITER ',', COMPRESSION GZIP)")
        exported["normalized_games"] = {"rows": exported["games"]["rows"], "path": str(target)}
    else:
        exported["normalized_games"] = {
            "status": "deferred_schema_mapping",
            "note": "Source games schema exported intact; canonical team/score mapping requires verified column names."
        }
    con.close()
    return {"status": "ok", "source": NBA_URL, "datasets": datasets, "exports": exported}


def normalize_football_match(match: dict, competition: str, source_path: str) -> dict | None:
    score = match.get("score") or {}
    ft = score.get("ft")
    if not isinstance(ft, list) or len(ft) != 2 or ft[0] is None or ft[1] is None:
        return None
    return {
        "source": "openfootball/football.json",
        "source_path": source_path,
        "competition": competition,
        "date": match.get("date"),
        "home_team": match.get("team1"),
        "away_team": match.get("team2"),
        "home_score": ft[0],
        "away_score": ft[1],
        "status": match.get("status") or "finished_score_present",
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
            competition = payload.get("name") or path.split("/")[-1]
            for match in payload.get("matches", []):
                row = normalize_football_match(match, competition, path)
                if row:
                    rows.append(row)
            if index and index % 30 == 0:
                time.sleep(0.2)

    # Deduplicate exact source duplicates without collapsing distinct competitions.
    seen = set()
    unique = []
    for row in rows:
        key = (row["source_path"], row["date"], row["home_team"], row["away_team"])
        if key not in seen:
            seen.add(key)
            unique.append(row)

    csv_path = clean / "completed_matches.csv.gz"
    fieldnames = ["source", "source_path", "competition", "date", "home_team", "away_team", "home_score", "away_score", "status"]
    with gzip.open(csv_path, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(unique)

    return {
        "status": "ok",
        "source": "https://github.com/openfootball/football.json",
        "license": "CC0",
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

    # Hash every produced file and record exact sizes for integrity verification.
    files = []
    for path in sorted(ROOT.rglob("*")):
        if path.is_file() and path.name != "bootstrap_manifest.json":
            files.append({"path": str(path), "bytes": path.stat().st_size, "sha256": sha256(path)})
    report["files"] = files
    report["CBA"] = {
        "status": "blocked_pending_verified_structured_source",
        "note": "Official site reachability is not proof of bulk historical data access; no invented or fabricated rows."
    }
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "bootstrap_manifest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if any(v.get("status") == "error" for v in report["sports"].values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
