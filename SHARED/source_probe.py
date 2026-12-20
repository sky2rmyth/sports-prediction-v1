"""Opt-in, low-volume provider connectivity/schema probes for CI or operators."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any

import requests

from CBA.data_source import CBABallDontLieClient
from FOOTBALL.data_source import ESPNFootballClient, FootballDataOrgClient
from NBA.data_source import NBAStatsClient
from NBA.secondary_sources import ESPNNBAClient, NBACDNClient


def probe_call(name: str, fn) -> dict[str, Any]:
    checked_at = datetime.now(timezone.utc).isoformat()
    try:
        payload = fn()
        if isinstance(payload, dict):
            keys = sorted(payload.keys())
            rows = payload.get("data") or payload.get("resultSets") or payload.get("matches") or payload.get("events")
            if rows is None and isinstance(payload.get("scoreboard"), dict):
                games = payload["scoreboard"].get("games", {})
                rows = games.get("game", []) if isinstance(games, dict) else []
            count = len(rows) if isinstance(rows, list) else None
        else:
            keys, count = [], None
        return {"source": name, "status": "ok", "checked_at_utc": checked_at,
                "top_level_fields": keys, "sample_count": count}
    except RuntimeError as exc:
        return {"source": name, "status": "skipped_missing_credentials",
                "checked_at_utc": checked_at, "detail": str(exc)}
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else None
        return {"source": name, "status": "http_error", "http_status": status,
                "checked_at_utc": checked_at}
    except requests.RequestException as exc:
        return {"source": name, "status": "network_error",
                "checked_at_utc": checked_at, "detail": type(exc).__name__}
    except (ValueError, KeyError, TypeError) as exc:
        return {"source": name, "status": "schema_error",
                "checked_at_utc": checked_at, "detail": str(exc)[:240]}


def main() -> None:
    # One small request per configured provider. No bulk history downloads.
    today = datetime.now(timezone.utc).date()
    yesterday = today.fromordinal(today.toordinal() - 1)
    results = [
        probe_call("NBA_STATS", lambda: NBAStatsClient(timeout=10).scoreboard(today)),
        probe_call("NBA_CDN", lambda: NBACDNClient().scoreboard_today()),
        probe_call("ESPN_NBA_TODAY", lambda: ESPNNBAClient().scoreboard(today)),
        probe_call("ESPN_NBA_1Y", lambda: ESPNNBAClient().scoreboard(
            today.replace(year=today.year - 1))),
        probe_call("ESPN_NBA_2Y", lambda: ESPNNBAClient().scoreboard(
            today.replace(year=today.year - 2))),
        probe_call("ESPN_FOOTBALL_EPL", lambda: ESPNFootballClient().scoreboard("eng.1", yesterday)),
        probe_call("ESPN_FOOTBALL_BUNDESLIGA", lambda: ESPNFootballClient().scoreboard("ger.1", yesterday)),
        probe_call("ESPN_FOOTBALL_ALEAGUE", lambda: ESPNFootballClient().scoreboard("aus.1", yesterday)),
        probe_call("BDL_CBA", lambda: CBABallDontLieClient().teams(per_page=1)),
        probe_call("FOOTBALL_DATA_ORG", lambda: FootballDataOrgClient().competitions()),
    ]
    report = {"generated_at_utc": datetime.now(timezone.utc).isoformat(),
              "probes": results}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    output_path = os.getenv("SOURCE_PROBE_OUTPUT", "reports/source-probe/latest.json")
    from pathlib import Path
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
