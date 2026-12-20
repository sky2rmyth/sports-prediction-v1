"""One-time CBA game-results bootstrap using the free BALLDONTLIE games endpoint.

No API key is stored in source. Requests are paced for the documented free limit.
Raw API pages and normalized completed games are kept as workflow outputs.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import os
import tarfile
import time
from datetime import datetime
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

import requests

BASE = "https://api.balldontlie.io/cba/v1"
RAW = Path("historical_archive/CBA/raw")
NORMALIZED = Path("historical_archive/CBA/normalized")
UA = "sports-prediction-v1-cba-bootstrap/1.0"
PACE_SECONDS = 13.0


def fetch_page(session: requests.Session, api_key: str, season: int, cursor: int | None):
    params = {"seasons[]": season, "per_page": 100}
    if cursor is not None:
        params["cursor"] = cursor
    response = session.get(
        f"{BASE}/games", params=params,
        headers={"Authorization": api_key, "User-Agent": UA},
        timeout=30,
    )
    if response.status_code == 429:
        wait = int(response.headers.get("Retry-After", "15"))
        time.sleep(max(15, wait))
        response = session.get(
            f"{BASE}/games", params=params,
            headers={"Authorization": api_key, "User-Agent": UA},
            timeout=30,
        )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError(f"CBA season {season}: unexpected response schema")
    return payload


def to_row(game: dict) -> dict | None:
    status = str(game.get("status") or "").strip().lower()
    hs, aws = game.get("home_team_score"), game.get("visitor_team_score")
    if not status.startswith("final") or hs is None or aws is None:
        return None
    home, away = game.get("home_team") or {}, game.get("visitor_team") or {}
    if home.get("id") is None or away.get("id") is None:
        return None
    stamp = game.get("datetime")
    if not stamp:
        return None
    dt = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(ZoneInfo("Asia/Shanghai"))
    return {
        "source": "BALLDONTLIE CBA API",
        "game_id": game.get("id"),
        "season": game.get("season"),
        "season_type": game.get("season_type"),
        "date": dt.date().isoformat(),
        "datetime_utc": stamp,
        "home_team": str(home["id"]),
        "away_team": str(away["id"]),
        "home_team_name": home.get("name"),
        "away_team_name": away.get("name"),
        "home_score": int(hs),
        "away_score": int(aws),
        "status": game.get("status"),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-season", type=int, default=2015)
    parser.add_argument("--end-season", type=int, default=2026)
    parser.add_argument("--output-dir", default="historical_archive/CBA")
    args = parser.parse_args()
    api_key = os.getenv("BALLDONTLIE_CBA_API_KEY")
    if not api_key:
        raise RuntimeError("Missing BALLDONTLIE_CBA_API_KEY; add it as a GitHub Actions secret")
    if args.end_season < args.start_season:
        raise ValueError("end-season must be >= start-season")

    root = Path(args.output_dir)
    raw_dir, normalized_dir = root / "raw", root / "normalized"
    raw_dir.mkdir(parents=True, exist_ok=True)
    normalized_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    all_rows, raw_files, per_season = [], [], {}
    for season in range(args.start_season, args.end_season + 1):
        cursor = None
        page_no = 0
        season_rows = []
        seen_cursors = set()
        while True:
            payload = fetch_page(session, api_key, season, cursor)
            raw_path = raw_dir / f"season_{season}_page_{page_no:03d}.json"
            raw_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            raw_files.append(raw_path)
            for game in payload["data"]:
                row = to_row(game)
                if row:
                    season_rows.append(row)
            meta = payload.get("meta") or {}
            next_cursor = meta.get("next_cursor")
            if next_cursor is None or next_cursor in seen_cursors:
                break
            seen_cursors.add(next_cursor)
            cursor = int(next_cursor)
            page_no += 1
            time.sleep(PACE_SECONDS)
        per_season[str(season)] = {"pages": page_no + 1, "finished_games": len(season_rows)}
        all_rows.extend(season_rows)
        # Respect the free tier even between season requests.
        time.sleep(PACE_SECONDS)

    unique = {}
    for row in all_rows:
        unique[row["game_id"]] = row
    rows = sorted(unique.values(), key=lambda x: (x["date"], x["game_id"]))
    if not rows:
        raise RuntimeError("No completed CBA games returned for requested seasons; inspect API coverage/account tier")
    csv_path = normalized_dir / "completed_games.csv.gz"
    fields = ["source","game_id","season","season_type","date","datetime_utc","home_team","away_team","home_team_name","away_team_name","home_score","away_score","status"]
    with gzip.open(csv_path, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    raw_tar = raw_dir / "balldontlie-cba-raw-pages.tar.gz"
    with tarfile.open(raw_tar, "w:gz") as archive:
        for path in raw_files:
            archive.add(path, arcname=path.name)

    def digest(path):
        h = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(block)
        return h.hexdigest()

    manifest = {
        "source": "https://cba.balldontlie.io/",
        "terms": "Use subject to BALLDONTLIE account/API terms; not represented as an open data license.",
        "retrieved_at_utc": datetime.utcnow().isoformat() + "Z",
        "requested_seasons": [args.start_season, args.end_season],
        "season_counts": per_season,
        "completed_games": len(rows),
        "raw_pages": len(raw_files),
        "files": [
            {"path": str(csv_path), "bytes": csv_path.stat().st_size, "sha256": digest(csv_path)},
            {"path": str(raw_tar), "bytes": raw_tar.stat().st_size, "sha256": digest(raw_tar)},
        ],
    }
    (root / "bootstrap_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
