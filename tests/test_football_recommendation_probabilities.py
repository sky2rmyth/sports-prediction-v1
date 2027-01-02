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


def test_football_recommendation_integrity_blocks_unified_pick_but_keeps_distinct_market_leans():
    from FOOTBALL.predict import _validate_recommendation_market_integrity

    result = {
        "markets": {
            "asian_handicap_home": {
                "full_win": 0.40, "half_win": 0.0, "push": 0.0,
                "half_loss": 0.0, "full_loss": 0.60,
            },
            "total": {
                "full_win": 0.60, "half_win": 0.0, "push": 0.0,
                "half_loss": 0.0, "full_loss": 0.40,
            },
        },
        "cross_market_direction_diagnostics": {
            "status": "CROSS_MARKET_DIRECTION_DIVERGENCE",
        },
    }
    recommendations = {
        "asian_handicap": "AWAY",
        "asian_handicap_model_lean": "AWAY",
        "total_goals": "OVER",
        "total_goals_model_lean": "OVER",
    }

    gate = _validate_recommendation_market_integrity(result, recommendations)
    assert gate["status"] == "PASS"
    assert gate["markets"]["asian_handicap"]["direction"] == "AWAY"
    assert gate["markets"]["total_goals"]["direction"] == "OVER"
    assert gate["unified_recommendation_status"] == "BLOCKED_NOT_UNIFIED"


def test_football_recommendation_integrity_rejects_direction_not_supported_by_buckets():
    import pytest
    from FOOTBALL.predict import _validate_recommendation_market_integrity

    result = {
        "markets": {
            "total": {
                "full_win": 0.20, "half_win": 0.0, "push": 0.0,
                "half_loss": 0.0, "full_loss": 0.80,
            },
        },
    }
    recommendations = {
        "total_goals": "OVER",
        "total_goals_model_lean": "OVER",
    }
    with pytest.raises(ValueError, match="FOOTBALL_TOTAL_GOALS_RECOMMENDATION_BUCKET_MISMATCH"):
        _validate_recommendation_market_integrity(result, recommendations)


def test_football_modal_score_audits_both_handicap_and_total_settlement():
    from FOOTBALL.model import FootballPregameModel

    result = FootballPregameModel().predict(
        "Home", "Away", asian_handicap_home=-0.5,
        total_line=2.5, simulations=2000, seed=20270102,
    )
    output = add_recommendations(result)
    audit = output["scoreline_handicap_consistency"]
    assert audit["total_goals_line"] == 2.5
    assert audit["most_likely_score_total_goals"] == sum(
        audit["most_likely_score_home_away"]
    )
    assert audit["modal_score_over_settlement"] in {
        "full_win", "half_win", "push", "half_loss", "full_loss"
    }
    assert audit["modal_score_under_settlement"] in {
        "full_win", "half_win", "push", "half_loss", "full_loss"
    }
    assert output["recommendation_integrity_gate"]["status"] == "PASS"


def test_market_movement_reports_each_1x2_outcome_no_vig_probability_change():
    from FOOTBALL.predict import _market_movement_diagnostics

    page = {"bookmakers": [{
        "market": "1x2", "source_company": "Book A",
        "opening": {"odds": {"home": 2.0, "draw": 3.5, "away": 4.0, "odds_format": "decimal"}},
        "current": {"odds": {"home": 1.8, "draw": 3.6, "away": 4.5, "odds_format": "decimal"}},
    }]}
    report = _market_movement_diagnostics(page)["markets"]["1x2"]
    assert report["status"] == "PAIRED_BOOKMAKER_MOVEMENT_AVAILABLE"
    assert report["sides"]["HOME_WIN"]["median_odds_change"] < 0
    assert report["sides"]["HOME_WIN"]["median_no_vig_probability_change_pp"] > 0
    assert report["sides"]["DRAW"]["median_odds_change"] > 0
    assert report["sides"]["DRAW"]["median_no_vig_probability_change_pp"] < 0
    assert report["sides"]["AWAY_WIN"]["median_odds_change"] > 0
    assert report["price_sentiment"]["most_strengthened_side"] == "HOME_WIN"


def test_market_movement_identifies_handicap_line_and_price_support_separately():
    from FOOTBALL.predict import _market_movement_diagnostics

    page = {"bookmakers": [{
        "market": "asian_handicap", "source_company": "Book A",
        "opening": {"home_signed_line": -0.5, "odds": {
            "home_handicap_odds": 1.95, "away_handicap_odds": 1.95, "odds_format": "decimal"}},
        "current": {"home_signed_line": -0.75, "odds": {
            "home_handicap_odds": 1.85, "away_handicap_odds": 2.05, "odds_format": "decimal"}},
    }]}
    report = _market_movement_diagnostics(page)["markets"]["asian_handicap"]
    assert report["line_sentiment"]["direction"] == "HOME"
    assert report["price_sentiment"]["most_strengthened_side"] == "HOME"
    assert report["combined_market_sentiment"] == "LINE_AND_PRICE_ALIGNED"


def test_market_movement_identifies_total_line_rise_and_over_price_support():
    from FOOTBALL.predict import _market_movement_diagnostics

    page = {"bookmakers": [{
        "market": "total", "source_company": "Book A",
        "opening": {"total_line": 2.5, "odds": {
            "over_odds": 1.95, "under_odds": 1.95, "odds_format": "decimal"}},
        "current": {"total_line": 2.75, "odds": {
            "over_odds": 1.85, "under_odds": 2.05, "odds_format": "decimal"}},
    }]}
    report = _market_movement_diagnostics(page)["markets"]["total"]
    assert report["line_sentiment"]["direction"] == "OVER"
    assert report["price_sentiment"]["most_strengthened_side"] == "OVER"
    assert report["combined_market_sentiment"] == "LINE_AND_PRICE_ALIGNED"


def test_market_movement_exposes_market_first_summary_and_current_no_vig_favourite():
    from FOOTBALL.predict import _market_movement_diagnostics

    page = {"bookmakers": [{
        "market": "1x2", "source_company": "Book A",
        "opening": {"odds": {"home": 2.2, "draw": 3.2, "away": 3.4, "odds_format": "decimal"}},
        "current": {"odds": {"home": 1.9, "draw": 3.4, "away": 4.0, "odds_format": "decimal"}},
    }]}
    result = _market_movement_diagnostics(page)
    assert result["market_first_summary"]["1x2"]["current_market_favourite"] == "HOME_WIN"
    assert result["markets"]["1x2"]["sides"]["HOME_WIN"]["median_current_no_vig_probability"] > (
        result["markets"]["1x2"]["sides"]["DRAW"]["median_current_no_vig_probability"]
    )
