"""One-time CBA historical games bootstrap from BALLDONTLIE's free Games endpoint.

Requires BALLDONTLIE_CBA_API_KEY. Respects the documented Free-tier 5 requests/minute
limit. The output is an internal research dataset pending provider terms review.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import requests

from CBA.data_source import CBABallDontLieClient

SOURCE = "BALLDONTLIE CBA API"
SOURCE_URL = "https://cba.balldontlie.io/"
SHANGHAI = ZoneInfo("Asia/Shanghai")
FIELDS = [
    "source", "source_url", "provider_game_id", "season", "season_type",
    "date", "datetime_utc", "home_team", "away_team",
    "home_score", "away_score", "home_odds_close", "away_odds_close",
]


def normalise_game(game: dict[str, Any]) -> dict[str, Any] | None:
    """Return a completed game row; scheduled, live, and incomplete games are skipped."""
    status = str(game.get("status") or "").strip().lower()
    home_score, away_score = game.get("home_team_score"), game.get("visitor_team_score")
    home, away = game.get("home_team") or {}, game.get("visitor_team") or {}
    if status not in {"final", "completed"} or home_score is None or away_score is None:
        return None
    if not home.get("name") or not away.get("name") or home["name"] == away["name"]:
        raise ValueError(f"game {game.get('id')}: missing or conflicting team identity")
    try:
        timestamp = datetime.fromisoformat(str(game["datetime"]).replace("Z", "+00:00"))
    except (KeyError, ValueError) as exc:
        raise ValueError(f"game {game.get('id')}: invalid UTC datetime") from exc
    if timestamp.tzinfo is None:
        raise ValueError(f"game {game.get('id')}: datetime must include timezone")
    hs, aws = int(home_score), int(away_score)
    if hs < 0 or aws < 0:
        raise ValueError(f"game {game.get('id')}: negative score")
    return {
        "source": SOURCE,
        "source_url": SOURCE_URL,
        "provider_game_id": str(game.get("id") or ""),
        "season": game.get("season"),
        "season_type": game.get("season_type"),
        "date": timestamp.astimezone(SHANGHAI).date().isoformat(),
        "datetime_utc": timestamp.astimezone(timezone.utc).isoformat(),
        "home_team": str(home["name"]).strip(),
        "away_team": str(away["name"]).strip(),
        "home_score": hs,
        "away_score": aws,
        "home_odds_close": "",
        "away_odds_close": "",
    }


def collect_season(client: CBABallDontLieClient, season: int, *,
                   request_interval: float = 12.2, sleep=time.sleep) -> tuple[list[dict], int]:
    rows: list[dict] = []
    cursor = None
    seen_cursors: set[int] = set()
    requests_made = 0
    while True:
        if requests_made:
            sleep(request_interval)
        try:
            payload = client.games(season=season, per_page=100, cursor=cursor)
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 429:
                retry_after = exc.response.headers.get("Retry-After", "15")
                sleep(max(15.0, float(retry_after)))
                payload = client.games(season=season, per_page=100, cursor=cursor)
            else:
                raise
        requests_made += 1
        data = payload.get("data")
        meta = payload.get("meta")
        if not isinstance(data, list) or not isinstance(meta, dict):
            raise ValueError(f"season {season}: API pagination schema mismatch")
        for item in data:
            row = normalise_game(item)
            if row is not None:
                rows.append(row)
        next_cursor = meta.get("next_cursor")
        if next_cursor is None:
            break
        next_cursor = int(next_cursor)
        if next_cursor in seen_cursors or next_cursor == cursor:
            raise ValueError(f"season {season}: pagination cursor loop at {next_cursor}")
        seen_cursors.add(next_cursor)
        cursor = next_cursor
    return rows, requests_made


def write_dataset(rows: list[dict], output: Path, manifest_path: Path,
                  season_counts: dict[str, dict[str, int]], total_requests: int) -> dict:
    unique: dict[str, dict] = {}
    for row in rows:
        game_id = row["provider_game_id"]
        if not game_id:
            raise ValueError("provider game ID is missing")
        if game_id in unique and unique[game_id] != row:
            raise ValueError(f"conflicting duplicate provider game ID: {game_id}")
        unique[game_id] = row
    ordered = sorted(unique.values(), key=lambda x: (x["datetime_utc"], x["provider_game_id"]))
    output.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(output, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(ordered)
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    manifest = {
        "source": SOURCE,
        "source_url": SOURCE_URL,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "coverage_requested": sorted(season_counts),
        "season_counts": season_counts,
        "api_requests": total_requests,
        "completed_games": len(ordered),
        "dataset": {"path": str(output), "bytes": output.stat().st_size, "sha256": digest},
        "terms_note": "The provider documents the Games endpoint as available on its Free tier. This export does not establish an open redistribution licence; keep the corpus internal pending terms review.",
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-season", type=int, default=2015)
    parser.add_argument("--end-season", type=int, default=2025)
    parser.add_argument("--request-interval", type=float, default=12.2)
    parser.add_argument("--output", default="historical_archive/CBA/normalized/completed_games.csv.gz")
    parser.add_argument("--manifest", default="historical_archive/CBA/bootstrap_manifest.json")
    args = parser.parse_args()
    if args.start_season > args.end_season:
        raise ValueError("start season must be <= end season")
    if not os.getenv("BALLDONTLIE_CBA_API_KEY"):
        raise RuntimeError("Set BALLDONTLIE_CBA_API_KEY; no API key is embedded in code.")
    client = CBABallDontLieClient()
    all_rows: list[dict] = []
    counts: dict[str, dict[str, int]] = {}
    total_requests = 0
    for season in range(args.start_season, args.end_season + 1):
        if season > args.start_season:
            time.sleep(args.request_interval)
        rows, requests_made = collect_season(
            client, season, request_interval=args.request_interval
        )
        counts[str(season)] = {"completed_games": len(rows), "api_requests": requests_made}
        total_requests += requests_made
        all_rows.extend(rows)
    if len(all_rows) < 500:
        raise RuntimeError(f"Only {len(all_rows)} completed games retrieved; refusing to train on a thin corpus.")
    manifest = write_dataset(all_rows, Path(args.output), Path(args.manifest), counts, total_requests)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
