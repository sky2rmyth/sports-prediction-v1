"""football-data.org adapter for fixtures/results/standings, not odds."""
from __future__ import annotations

import os
from typing import Any

import requests


class FootballDataOrgClient:
    BASE_URL = "https://api.football-data.org/v4"
    SUPPORTS_ODDS = False

    def __init__(self, token: str | None = None, timeout: int = 20,
                 session: requests.Session | None = None):
        self.token = token or os.getenv("FOOTBALL_DATA_TOKEN")
        self.timeout = timeout
        self.session = session or requests.Session()

    def _get(self, endpoint: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.token:
            raise RuntimeError("FOOTBALL_DATA_TOKEN is not configured")
        response = self.session.get(
            f"{self.BASE_URL}/{endpoint.lstrip('/')}",
            params=params or {},
            headers={"X-Auth-Token": self.token},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("football-data.org response schema mismatch")
        return payload

    def competitions(self) -> dict[str, Any]:
        return self._get("competitions")

    def matches(self, competition_code: str, season: int | None = None) -> dict[str, Any]:
        params = {"season": season} if season is not None else {}
        return self._get(f"competitions/{competition_code}/matches", params)


class ESPNFootballClient:
    """Public ESPN soccer scoreboard adapter; use as a secondary result cross-check."""

    BASE_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer"

    def __init__(self, timeout: int = 12, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.timeout = timeout

    def scoreboard(self, league_code: str, game_date) -> dict[str, Any]:
        if not league_code or "/" in league_code:
            raise ValueError("league_code must be a non-empty ESPN competition code")
        response = self.session.get(
            f"{self.BASE_URL}/{league_code}/scoreboard",
            params={"dates": game_date.strftime("%Y%m%d")},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("events"), list):
            raise ValueError("ESPN football scoreboard schema mismatch")
        return payload
