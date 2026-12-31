import json
from pathlib import Path

import pytest

from SHARED.prediction_archive import archive_forecast


def _page_evidence():
    return {
        "page_snapshot": "Captured fixture page with opening/current lines and odds.",
        "page_markets": {
            "opening": {"home_spread": -2.5, "total": 220.5},
            "current": {"home_spread": -3.5, "total": 221.5},
            "odds": {"home_spread": 1.91, "away_spread": 1.91, "over": 1.90, "under": 1.92},
        },
    }


def test_complete_verified_nba_forecast_is_marked_eligible_by_market(tmp_path: Path):
    result = {
        **_page_evidence(),
        "sport": "NBA",
        "probabilities": {"home_win": 0.56, "away_win": 0.44},
        "markets": {
            "home_handicap": {"home_cover": 0.53, "away_cover": 0.47},
            "total": {"over": 0.52, "under": 0.48},
        },
        "recommendations": {
            "winner": "HOME", "winner_probability": 0.56,
            "handicap": "HOME", "handicap_probability": 0.53,
            "total": "OVER", "total_probability": 0.52,
        },
    }
    archive = archive_forecast(
        tmp_path, sport="NBA", competition="NBA", home_team="Home", away_team="Away",
        result=result, event_id="nba-eligibility-test", source_url="https://example.test/match",
        kickoff="2030-01-01T00:00:00+00:00", source_captured_at="2026-12-24T10:00:00+00:00",
    )
    record = json.loads((tmp_path / archive["path"]).read_text(encoding="utf-8"))

    assert record["production_calibration_eligible"] is True
    assert record["market_calibration_eligibility"] == {
        "winner": True, "football_1x2": False, "handicap": True, "total": True,
    }


def test_complete_verified_football_forecast_is_marked_eligible_by_market(tmp_path: Path):
    page = _page_evidence()
    page["page_markets"]["opening"] = {"asian_handicap_home": -0.25, "total": 2.5}
    page["page_markets"]["current"] = {"asian_handicap_home": -0.5, "total": 2.75}
    page["page_markets"]["odds"] = {
        "home_handicap": 1.91, "away_handicap": 1.95, "over": 1.90, "under": 1.96,
    }
    result = {
        **page,
        "sport": "FOOTBALL",
        "probabilities": {"home_win": 0.45, "draw": 0.27, "away_win": 0.28},
        "markets": {
            "asian_handicap_home": {
                "full_win": 0.3, "half_win": 0.1, "push": 0.1,
                "half_loss": 0.1, "full_loss": 0.4,
            },
            "total": {
                "full_win": 0.4, "half_win": 0.2, "push": 0.1,
                "half_loss": 0.1, "full_loss": 0.2,
            },
        },
        "recommendations": {
            "1X2": "HOME_WIN", "1X2_probability": 0.45,
            "asian_handicap": "AWAY",
            "asian_handicap_home_conditional_win_probability": 0.4444444444,
            "asian_handicap_away_conditional_win_probability": 0.5555555556,
            "total_goals": "OVER",
            "total_over_conditional_win_probability": 0.6666666667,
            "total_under_conditional_win_probability": 0.3333333333,
        },
    }
    archive = archive_forecast(
        tmp_path, sport="FOOTBALL", competition="League", home_team="Home", away_team="Away",
        result=result, event_id="football-eligibility-test", source_url="https://example.test/match",
        kickoff="2030-01-01T00:00:00+00:00", source_captured_at="2026-12-24T10:00:00+00:00",
    )
    record = json.loads((tmp_path / archive["path"]).read_text(encoding="utf-8"))

    assert record["production_calibration_eligible"] is True
    assert record["market_calibration_eligibility"] == {
        "winner": False, "football_1x2": True, "handicap": True, "total": True,
    }


def test_incomplete_or_timezone_unverified_source_cannot_enter_calibration(tmp_path: Path):
    result = {
        **_page_evidence(),
        "sport": "NBA",
        "probabilities": {"home_win": 0.56, "away_win": 0.44},
        "markets": {"home_handicap": {"home_cover": 0.53, "away_cover": 0.47}},
        "recommendations": {
            "winner": "HOME", "winner_probability": 0.56,
            "handicap": "HOME", "handicap_probability": 0.53,
        },
    }
    with pytest.raises(ValueError, match="explicit timezone offset"):
        archive_forecast(
            tmp_path, sport="NBA", competition="NBA", home_team="Home", away_team="Away",
            result=result, event_id="nba-naive-time-test", source_url="https://example.test/match",
            kickoff="2030-01-01T00:00:00", source_captured_at="2026-12-24T10:00:00",
        )



def test_paired_bookmaker_snapshots_qualify_even_without_legacy_summary_fields(tmp_path: Path):
    bookmakers = []
    for company in ("book-a", "book-b", "book-c"):
        for market, opening, current, odds in (
            ("asian_handicap",
             {"home_signed_line": -3.5, "direction_verified": True,
              "odds": {"home_handicap_odds": 1.91, "away_handicap_odds": 1.91, "odds_format": "decimal"}},
             {"home_signed_line": -4.5, "direction_verified": True,
              "odds": {"home_handicap_odds": 1.90, "away_handicap_odds": 1.92, "odds_format": "decimal"}},
             None),
            ("total",
             {"total_line": 220.5, "odds": {"over_odds": 1.90, "under_odds": 1.92, "odds_format": "decimal"}},
             {"total_line": 221.5, "odds": {"over_odds": 1.91, "under_odds": 1.91, "odds_format": "decimal"}},
             None),
        ):
            bookmakers.append({"company": company, "market": market,
                                "opening": opening, "current": current})
    result = {
        "page_snapshot": {"title": "structured page capture"},
        "page_markets": {"bookmakers": bookmakers},
        "sport": "NBA",
        "probabilities": {"home_win": 0.56, "away_win": 0.44},
        "markets": {
            "home_handicap": {"home_line": -4.5, "home_cover": 0.53, "away_cover": 0.47},
            "total": {"line": 221.5, "over": 0.52, "under": 0.48},
        },
        "recommendations": {
            "winner": "HOME", "winner_probability": 0.56,
            "handicap": "PASS_MARKET_MOVEMENT_CONFLICT",
            "handicap_lean": "HOME", "handicap_lean_probability": 0.53,
            "total": "NO_PRICE_EVALUATION", "total_lean": "OVER",
            "total_lean_probability": 0.52,
        },
    }
    archive = archive_forecast(
        tmp_path, sport="NBA", competition="NBA", home_team="Home", away_team="Away",
        result=result, event_id="nba-bookmaker-only-test", source_url="https://example.test/match",
        kickoff="2030-01-01T00:00:00+00:00", source_captured_at="2026-12-24T10:00:00+00:00",
    )
    record = json.loads((tmp_path / archive["path"]).read_text(encoding="utf-8"))

    assert record["page_extraction"]["extraction_status"] == "VERIFIED_PAGE_INPUT"
    assert record["page_extraction"]["missing_fields"] == []
    assert record["production_calibration_eligible"] is True
    assert record["market_calibration_eligibility"] == {
        "winner": True, "football_1x2": False, "handicap": True, "total": True,
    }



def test_hong_kong_bookmaker_snapshots_are_valid_paired_evidence(tmp_path: Path):
    bookmakers = []
    for company in ("hk-a", "hk-b", "hk-c"):
        bookmakers.extend([
            {"company": company, "market": "asian_handicap",
             "opening": {"home_signed_line": 2.5, "direction_verified": True,
                         "odds": {"home_handicap_odds": 0.91, "away_handicap_odds": 0.93,
                                  "odds_format": "hong_kong"}},
             "current": {"home_signed_line": 3.5, "direction_verified": True,
                         "odds": {"home_handicap_odds": 0.92, "away_handicap_odds": 0.92,
                                  "odds_format": "hong_kong"}}},
            {"company": company, "market": "total",
             "opening": {"total_line": 220.5,
                         "odds": {"over_odds": 0.90, "under_odds": 0.94,
                                  "odds_format": "hong_kong"}},
             "current": {"total_line": 221.5,
                         "odds": {"over_odds": 0.93, "under_odds": 0.91,
                                  "odds_format": "hong_kong"}}},
        ])
    result = {
        "page_snapshot": {"title": "captured page"},
        "page_markets": {"bookmakers": bookmakers},
        "sport": "NBA",
        "probabilities": {"home_win": 0.55, "away_win": 0.45},
        "markets": {
            "home_handicap": {"home_line": 3.5, "home_cover": 0.54, "away_cover": 0.46},
            "total": {"line": 221.5, "over": 0.53, "under": 0.47},
        },
        "recommendations": {
            "winner": "HOME", "winner_probability": 0.55,
            "handicap_lean": "HOME", "handicap_lean_probability": 0.54,
            "total_lean": "OVER", "total_lean_probability": 0.53,
        },
    }
    archive = archive_forecast(
        tmp_path, sport="NBA", competition="NBA", home_team="Home", away_team="Away",
        result=result, event_id="nba-hk-bookmaker-only-test",
        source_url="https://example.test/match",
        kickoff="2030-01-01T00:00:00+00:00",
        source_captured_at="2026-12-24T10:00:00+00:00",
    )
    record = json.loads((tmp_path / archive["path"]).read_text(encoding="utf-8"))
    assert record["page_extraction"]["extraction_status"] == "VERIFIED_PAGE_INPUT"
    assert record["market_calibration_eligibility"]["handicap"] is True
    assert record["market_calibration_eligibility"]["total"] is True
