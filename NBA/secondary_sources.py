"""Free public NBA scoreboard mirrors for cross-checking, not a replacement for NBA Stats."""
from __future__ import annotations

from datetime import date
from typing import Any

import requests


class NBACDNClient:
    URL = "https://cdn.nba.com/static/json/liveData/scoreboard/todaysScoreboard_00.json"
    SUPPORTS_HISTORICAL = False

    def __init__(self, timeout: int = 12, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.timeout = timeout

    def scoreboard_today(self) -> dict[str, Any]:
        response = self.session.get(self.URL, timeout=self.timeout)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or "scoreboard" not in payload:
            raise ValueError("NBA CDN scoreboard schema mismatch")
        return payload


class ESPNNBAClient:
    BASE_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
    SCOREBOARD_PATH = "/scoreboard"
    SUPPORTS_HISTORICAL = "date-filtered scoreboard; coverage must be measured"

    def __init__(self, timeout: int = 12, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.timeout = timeout

    def scoreboard(self, game_date: date) -> dict[str, Any]:
        response = self.session.get(
            f"{self.BASE_URL}{self.SCOREBOARD_PATH}",
            params={"dates": game_date.strftime("%Y%m%d")},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("events"), list):
            raise ValueError("ESPN NBA scoreboard schema mismatch")
        return payload
