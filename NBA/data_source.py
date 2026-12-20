"""NBA Stats read-only adapter. Never silently substitutes another provider."""
from __future__ import annotations

from datetime import date
from typing import Any

import requests


class NBAStatsClient:
    BASE_URL = "https://stats.nba.com/stats"

    def __init__(self, timeout: int = 25, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.timeout = timeout
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (compatible; SportsPredictionResearch/1.0)",
            "Referer": "https://www.nba.com/",
            "Origin": "https://www.nba.com",
            "Accept": "application/json, text/plain, */*",
        })

    def scoreboard(self, game_date: date) -> dict[str, Any]:
        response = self.session.get(
            f"{self.BASE_URL}/scoreboardv2",
            params={"GameDate": game_date.isoformat(), "LeagueID": "00", "DayOffset": "0"},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or "resultSets" not in payload:
            raise ValueError("NBA Stats response schema mismatch: resultSets missing")
        return payload
