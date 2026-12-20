from __future__ import annotations

from FOOTBALL.data_source import ESPNFootballClient, FootballDataOrgClient
from NBA.secondary_sources import ESPNNBAClient, NBACDNClient


def test_football_adapter_is_explicitly_not_an_odds_provider():
    assert FootballDataOrgClient.SUPPORTS_ODDS is False


def test_public_nba_mirrors_are_marked_as_cross_checks_not_history():
    assert NBACDNClient.SUPPORTS_HISTORICAL is False
    assert ESPNNBAClient.SCOREBOARD_PATH == "/scoreboard"


def test_espn_football_uses_explicit_league_code():
    assert ESPNFootballClient.BASE_URL.endswith("/soccer")
