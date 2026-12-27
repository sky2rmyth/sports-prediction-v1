import pytest

from FOOTBALL.predict import add_recommendations


def _forecast():
    return {
        "sport": "FOOTBALL",
        "probabilities": {"home_win": 0.40, "draw": 0.30, "away_win": 0.30},
        "markets": {
            "asian_handicap_home": {
                "full_win": 0.52, "half_win": 0.0, "push": 0.0,
                "half_loss": 0.0, "full_loss": 0.48,
            },
            "total": {
                "full_win": 0.52, "half_win": 0.0, "push": 0.0,
                "half_loss": 0.0, "full_loss": 0.48,
            },
        },
    }


def test_football_does_not_force_a_side_without_current_paired_odds(monkeypatch):
    monkeypatch.setattr("FOOTBALL.predict.apply_market_calibration", lambda result: result)
    out = add_recommendations(_forecast())
    assert out["recommendations"]["total_goals"] == "NO_ODDS"
    assert out["recommendations"]["asian_handicap"] == "NO_ODDS"
    assert out["recommendations"]["value_checks"]["total_goals"]["status"] == (
        "MISSING_PAIRED_CURRENT_ODDS"
    )


def test_football_selects_positive_ev_not_merely_higher_probability(monkeypatch):
    monkeypatch.setattr("FOOTBALL.predict.apply_market_calibration", lambda result: result)
    page = {
        "current": {
            "home_handicap_odds": 1.0,
            "away_handicap_odds": 0.85,
            "over_odds": 1.0,
            "under_odds": 0.85,
            "odds_format": "hong_kong",
        }
    }
    out = add_recommendations(_forecast(), page_markets=page, min_expected_roi=0.02)
    rec = out["recommendations"]
    assert rec["total_goals"] == "OVER"
    assert rec["total_goals_expected_roi"] == pytest.approx(0.04)
    assert rec["asian_handicap"] == "HOME"
    assert rec["asian_handicap_expected_roi"] == pytest.approx(0.04)


def test_football_returns_no_value_when_both_sides_fail_roi_threshold(monkeypatch):
    monkeypatch.setattr("FOOTBALL.predict.apply_market_calibration", lambda result: result)
    page = {
        "current": {
            "home_handicap_odds": 0.70,
            "away_handicap_odds": 0.70,
            "over_odds": 0.70,
            "under_odds": 0.70,
            "odds_format": "hong_kong",
        }
    }
    out = add_recommendations(_forecast(), page_markets=page, min_expected_roi=0.02)
    assert out["recommendations"]["total_goals"] == "NO_VALUE"
    assert out["recommendations"]["asian_handicap"] == "NO_VALUE"


def test_titan007_current_hk_odds_schema_is_used(monkeypatch):
    monkeypatch.setattr("FOOTBALL.predict.apply_market_calibration", lambda result: result)
    page = {
        "opening": {"asian_handicap_home": 0.75, "total": 3.25},
        "current": {"asian_handicap_home": 0.5, "total": 3.0},
        "odds": {
            "current_asian_handicap_hk": {"home": 1.0, "away": 0.85},
            "current_total_hk": {"over": 1.0, "under": 0.85},
        },
    }
    out = add_recommendations(_forecast(), page_markets=page, min_expected_roi=0.02)
    rec = out["recommendations"]
    assert rec["total_goals"] == "OVER"
    assert rec["asian_handicap"] == "HOME"
    assert rec["value_checks"]["total_goals"]["odds_format"] == "hong_kong"
