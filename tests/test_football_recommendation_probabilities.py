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

    # The production-path calibration is expected to change directional
    # settlement masses. Recommendations must be calculated from the
    # calibrated buckets, not stale pre-calibration fixture constants.
    ah = output["markets"]["asian_handicap_home"]
    ah_home = ah["full_win"] + ah["half_win"]
    ah_away = ah["full_loss"] + ah["half_loss"]
    assert rec["asian_handicap"] == "AWAY"
    assert abs(rec["asian_handicap_home_conditional_win_probability"] - ah_home / (ah_home + ah_away)) < 1e-12
    assert abs(rec["asian_handicap_away_conditional_win_probability"] - ah_away / (ah_home + ah_away)) < 1e-12
    assert rec["asian_handicap_push_probability"] == ah["push"]

    total = output["markets"]["total"]
    over = total["full_win"] + total["half_win"]
    under = total["full_loss"] + total["half_loss"]
    assert rec["total_goals"] == "OVER"
    assert abs(rec["total_over_conditional_win_probability"] - over / (over + under)) < 1e-12
    assert abs(rec["total_under_conditional_win_probability"] - under / (over + under)) < 1e-12
    assert rec["total_push_probability"] == total["push"]
    assert output["market_calibration"]["candidate_sources"]["handicap"] == "PROVISIONAL_SHRUNK_FORWARD_VALIDATION"
    assert output["market_calibration"]["candidate_sources"]["total"] == "PROVISIONAL_SHRUNK_FORWARD_VALIDATION"
    assert output["market_calibration"]["candidate_fit_samples"]["handicap"] == 12
    assert output["market_calibration"]["candidate_fit_samples"]["total"] == 12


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



def test_football_recommendation_reports_modal_score_handicap_settlement():
    from FOOTBALL.model import FootballPregameModel

    model = FootballPregameModel()
    result = model.predict(
        "Team A", "Team B", asian_handicap_home=-0.5,
        total_line=2.5, simulations=2000, seed=17,
    )
    output = add_recommendations(result)
    audit = output["scoreline_handicap_consistency"]

    modal_home, modal_away = audit["most_likely_score_home_away"]
    assert audit["asian_handicap_home_signed_line"] == -0.5
    expected_home = "full_win" if modal_home > modal_away else "full_loss"
    expected_away = "full_loss" if modal_home > modal_away else "full_win"
    assert audit["modal_score_home_handicap_settlement"] == expected_home
    assert audit["modal_score_away_handicap_settlement"] == expected_away
    assert audit["scoreline_is_modal_not_a_certain_result"] is True
