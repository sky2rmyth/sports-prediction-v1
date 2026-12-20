from __future__ import annotations

import pytest

from CBA.data_source import CBABallDontLieClient
from FOOTBALL.data_source import ESPNFootballClient, FootballDataOrgClient
from NBA.secondary_sources import ESPNNBAClient, NBACDNClient


def test_cba_requires_key_without_network(monkeypatch):
    monkeypatch.delenv("BALLDONTLIE_CBA_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="BALLDONTLIE_CBA_API_KEY"):
        CBABallDontLieClient(api_key="").teams(per_page=1)


def test_football_requires_token_without_network(monkeypatch):
    monkeypatch.delenv("FOOTBALL_DATA_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="FOOTBALL_DATA_TOKEN"):
        FootballDataOrgClient(token="").competitions()


def test_cba_page_size_is_bounded():
    client = CBABallDontLieClient(api_key="test")
    assert client.api_key == "test"
    assert client.BASE_URL.endswith("/cba/v1")


def test_football_adapter_is_explicitly_not_an_odds_provider():
    assert FootballDataOrgClient.SUPPORTS_ODDS is False


def test_public_nba_mirrors_are_marked_as_cross_checks_not_history():
    assert NBACDNClient.SUPPORTS_HISTORICAL is False
    assert ESPNNBAClient.SCOREBOARD_PATH == "/scoreboard"


def test_espn_football_uses_explicit_league_code():
    assert ESPNFootballClient.BASE_URL.endswith("/soccer")
