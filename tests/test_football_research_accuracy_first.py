from FOOTBALL.research_accuracy_first import accuracy_first_directions


def test_accuracy_first_ignores_odds_and_ev():
    forecast = {
        "probabilities": {"home_win": 0.40, "draw": 0.30, "away_win": 0.30},
        "markets": {
            "asian_handicap_home": {
                "full_win": 0.30, "half_win": 0.0,
                "full_loss": 0.50, "half_loss": 0.0, "push": 0.20,
            },
            "total": {
                "full_win": 0.35, "half_win": 0.0,
                "full_loss": 0.55, "half_loss": 0.0, "push": 0.10,
            },
        },
        "recommendations": {
            "1X2": "HOME_WIN", "asian_handicap": "AWAY",
            "total_goals": "UNDER",
            "asian_handicap_expected_roi": 999999.0,
            "total_goals_expected_roi": -999999.0,
        },
    }
    out = accuracy_first_directions(forecast)
    assert out["one_x_two"]["direction"] == "HOME_WIN"
    assert out["asian_handicap"]["direction"] == "AWAY"
    assert out["total_goals"]["direction"] == "UNDER"
    assert out["ev_used_for_direction"] is False


def test_accuracy_first_reports_draw_covering_handicap_separately():
    forecast = {
        "probabilities": {"home_win": 0.40, "draw": 0.35, "away_win": 0.25},
        "markets": {"asian_handicap_home": {
            "full_win": 0.40, "half_win": 0.0,
            "full_loss": 0.25, "half_loss": 0.0, "push": 0.35,
        }},
    }
    out = accuracy_first_directions(forecast)
    assert out["one_x_two"]["direction"] == "HOME_WIN"
    assert out["asian_handicap"]["direction"] == "HOME"
    assert out["asian_handicap"]["push_probability"] == 0.35


def test_missing_market_is_not_fabricated():
    out = accuracy_first_directions({"probabilities": {}})
    assert out["one_x_two"]["direction"] is None
    assert out["asian_handicap"]["status"] == "MARKET_NOT_EVALUATED"
    assert out["total_goals"]["status"] == "MARKET_NOT_EVALUATED"
