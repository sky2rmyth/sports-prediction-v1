from FOOTBALL.predict import add_recommendations


def test_football_recommendations_expose_both_conditional_market_probabilities():
    result = {
        "sport": "FOOTBALL",
        "probabilities": {"home_win": 0.45, "draw": 0.25, "away_win": 0.30},
        "markets": {
            "asian_handicap_home": {
                "full_win": 0.30, "half_win": 0.10, "push": 0.10,
                "half_loss": 0.10, "full_loss": 0.40,
            },
            "total": {
                "full_win": 0.40, "half_win": 0.20, "push": 0.10,
                "half_loss": 0.10, "full_loss": 0.20,
            },
        },
    }

    output = add_recommendations(result)
    rec = output["recommendations"]

    assert rec["asian_handicap"] == "AWAY"
    assert abs(rec["asian_handicap_home_conditional_win_probability"] - (0.4 / 0.9)) < 1e-12
    assert abs(rec["asian_handicap_away_conditional_win_probability"] - (0.5 / 0.9)) < 1e-12
    assert rec["asian_handicap_push_probability"] == 0.10

    assert rec["total_goals"] == "OVER"
    assert abs(rec["total_over_conditional_win_probability"] - (0.6 / 0.9)) < 1e-12
    assert abs(rec["total_under_conditional_win_probability"] - (0.3 / 0.9)) < 1e-12
    assert rec["total_push_probability"] == 0.10


def test_football_recommendations_do_not_invent_direction_when_market_has_no_decisive_mass():
    result = {
        "sport": "FOOTBALL",
        "probabilities": {"home_win": 0.4, "draw": 0.3, "away_win": 0.3},
        "markets": {
            "asian_handicap_home": {
                "full_win": 0.0, "half_win": 0.0, "push": 1.0,
                "half_loss": 0.0, "full_loss": 0.0,
            },
            "total": {
                "full_win": 0.0, "half_win": 0.0, "push": 1.0,
                "half_loss": 0.0, "full_loss": 0.0,
            },
        },
    }

    rec = add_recommendations(result)["recommendations"]
    assert rec["asian_handicap"] == "UNAVAILABLE"
    assert rec["asian_handicap_home_conditional_win_probability"] is None
    assert rec["asian_handicap_away_conditional_win_probability"] is None
    assert rec["total_goals"] == "UNAVAILABLE"
    assert rec["total_over_conditional_win_probability"] is None
    assert rec["total_under_conditional_win_probability"] is None
