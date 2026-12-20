"""BALLDONTLIE CBA adapter. API key is required; no credential is embedded."""
from __future__ import annotations

import os
from typing import Any

import requests


class CBABallDontLieClient:
    BASE_URL = "https://api.balldontlie.io/cba/v1"

    def __init__(self, api_key: str | None = None, timeout: int = 20,
                 session: requests.Session | None = None):
        self.api_key = api_key or os.getenv("BALLDONTLIE_CBA_API_KEY")
        self.timeout = timeout
        self.session = session or requests.Session()

    def _get(self, endpoint: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.api_key:
            raise RuntimeError("BALLDONTLIE_CBA_API_KEY is not configured")
        response = self.session.get(
            f"{self.BASE_URL}/{endpoint.lstrip('/')}",
            params=params or {},
            headers={"Authorization": self.api_key},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or "data" not in payload:
            raise ValueError("BALLDONTLIE CBA response schema mismatch: data missing")
        return payload

    def teams(self, per_page: int = 100) -> dict[str, Any]:
        return self._get("teams", {"per_page": min(max(per_page, 1), 100)})

    def games(self, season: int, per_page: int = 100, cursor: int | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {"seasons[]": season, "per_page": min(max(per_page, 1), 100)}
        if cursor is not None:
            params["cursor"] = cursor
        return self._get("games", params)
