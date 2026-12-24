from SHARED.market_movement import build_market_movement_diagnostics


def _check(sport, opening, current, recommendations):
    return build_market_movement_diagnostics(
        sport, {"opening": opening, "current": current}, recommendations
    )


def test_cba_total_drop_flags_over_model_conflict():
    result = _check("CBA", {"total": 175.5}, {"total": 168.5},
                    {"handicap": "AWAY", "total": "OVER"})
    assert result["status"] == "MARKET_MOVEMENT_CONFLICT"
    assert result["markets"]["total"]["market_movement_direction"] == "UNDER"
    assert result["markets"]["total"]["conflict"] is True
    assert result["probabilities_adjusted"] is False


def test_cba_spread_retreat_flags_home_handicap_conflict():
    result = _check("CBA", {"home_spread": -19.5}, {"home_spread": -18.5},
                    {"handicap": "HOME", "total": "UNDER"})
    assert result["markets"]["handicap"]["market_movement_direction"] == "AWAY"
    assert result["markets"]["handicap"]["conflict"] is True


def test_football_favourite_line_deepening_flags_away_handicap_conflict():
    result = _check("FOOTBALL", {"asian_handicap_home": -1.25},
                    {"asian_handicap_home": -1.75},
                    {"asian_handicap": "AWAY", "total_goals": "UNDER"})
    assert result["markets"]["handicap"]["market_movement_direction"] == "HOME"
    assert result["markets"]["handicap"]["conflict"] is True


def test_football_home_receiving_more_points_flags_home_handicap_conflict():
    result = _check("FOOTBALL", {"asian_handicap_home": 1.5},
                    {"asian_handicap_home": 2.0},
                    {"asian_handicap": "HOME", "total_goals": "UNDER"})
    assert result["markets"]["handicap"]["market_movement_direction"] == "AWAY"
    assert result["markets"]["handicap"]["conflict"] is True


def test_rising_football_total_flags_under_conflict():
    result = _check("FOOTBALL", {"total": 3.0}, {"total": 3.25},
                    {"asian_handicap": "AWAY", "total_goals": "UNDER"})
    assert result["markets"]["total"]["market_movement_direction"] == "OVER"
    assert result["markets"]["total"]["conflict"] is True


def test_aligned_market_moves_are_not_conflicts():
    result = _check("NBA", {"home_spread": -3.5, "total": 220.5},
                    {"home_spread": -4.5, "total": 219.5},
                    {"handicap": "HOME", "total": "UNDER"})
    assert result["status"] == "NO_DIRECTIONAL_CONFLICT"
    assert result["conflict_markets"] == 0


def test_missing_opening_lines_are_not_fabricated():
    result = build_market_movement_diagnostics(
        "CBA", {"current": {"home_spread": -4.5, "total": 220.5}},
        {"handicap": "HOME", "total": "OVER"}
    )
    assert result["status"] == "NO_COMPARABLE_OPENING_LINES"
    assert result["markets"]["handicap"]["status"] == "NOT_COMPARABLE"
    assert result["markets"]["total"]["status"] == "NOT_COMPARABLE"


def test_legacy_cba_signed_spread_and_total_aliases_are_compared():
    result = _check("CBA", {"home_signed_spread": -16.5, "total": 175.5},
                    {"home_signed_spread": -16.5, "total": 168.5},
                    {"handicap": "AWAY", "total": "OVER"})
    assert result["markets"]["handicap"]["status"] != "NOT_COMPARABLE"
    assert result["markets"]["total"]["market_movement_direction"] == "UNDER"
    assert result["markets"]["total"]["conflict"] is True


def test_legacy_football_consensus_and_main_total_aliases_are_compared():
    result = _check("FOOTBALL",
                    {"actual_asian_handicap_home_consensus": -1.25, "main_total": 3},
                    {"actual_asian_handicap_home_consensus": -1.75, "main_total": 3},
                    {"asian_handicap": "AWAY", "total_goals": "UNDER"})
    assert result["markets"]["handicap"]["market_movement_direction"] == "HOME"
    assert result["markets"]["handicap"]["conflict"] is True
    assert result["markets"]["total"]["status"] != "NOT_COMPARABLE"


def test_legacy_football_total_goals_alias_detects_rising_total():
    result = _check("FOOTBALL", {"asian_handicap_home": -1.25, "total_goals": 3},
                    {"asian_handicap_home": -1.5, "total_goals": 3.25},
                    {"asian_handicap": "AWAY", "total_goals": "UNDER"})
    assert result["markets"]["total"]["market_movement_direction"] == "OVER"
    assert result["markets"]["total"]["conflict"] is True
