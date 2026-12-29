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
    assert "conflict" in result["markets"]["handicap"]
    assert result["markets"]["total"]["market_movement_direction"] == "UNDER"
    assert result["markets"]["total"]["conflict"] is True


def test_legacy_football_consensus_and_main_total_aliases_are_compared():
    result = _check("FOOTBALL",
                    {"actual_asian_handicap_home_consensus": -1.25, "main_total": 3},
                    {"actual_asian_handicap_home_consensus": -1.75, "main_total": 3},
                    {"asian_handicap": "AWAY", "total_goals": "UNDER"})
    assert result["markets"]["handicap"]["market_movement_direction"] == "HOME"
    assert result["markets"]["handicap"]["conflict"] is True
    assert "conflict" in result["markets"]["total"]


def test_legacy_football_total_goals_alias_detects_rising_total():
    result = _check("FOOTBALL", {"asian_handicap_home": -1.25, "total_goals": 3},
                    {"asian_handicap_home": -1.5, "total_goals": 3.25},
                    {"asian_handicap": "AWAY", "total_goals": "UNDER"})
    assert result["markets"]["total"]["market_movement_direction"] == "OVER"
    assert result["markets"]["total"]["conflict"] is True


def test_cba_legacy_consensus_field_names_are_compared():
    result = _check("CBA",
                    {"opening_spread_consensus_home": -9.5, "opening_total_consensus": 185.5},
                    {"current_spread_consensus_home": -13.5, "current_total_consensus": 192.5},
                    {"handicap": "HOME", "total": "UNDER"})
    assert result["markets"]["handicap"]["market_movement_direction"] == "HOME"
    assert result["markets"]["handicap"]["conflict"] is False
    assert result["markets"]["total"]["market_movement_direction"] == "OVER"
    assert result["markets"]["total"]["conflict"] is True


def test_cba_legacy_company_line_maps_use_median():
    result = _check("CBA",
                    {"spread_home_signed": -6.5,
                     "total_by_book": {"a": 193.5, "b": 192.5, "c": 193.5}},
                    {"spread_home_signed_by_book": {"a": -5.5, "b": -4.5, "c": -5.0},
                     "total_by_book": {"a": 195.5, "b": 194.5, "c": 195.5}},
                    {"handicap": "AWAY", "total": "UNDER"})
    assert result["markets"]["handicap"]["market_movement_direction"] == "AWAY"
    assert result["markets"]["total"]["market_movement_direction"] == "OVER"


def test_cba_legacy_consensus_home_spread_and_total_median_aliases():
    result = _check("CBA",
                    {"opening_consensus_home_spread": -19.5, "opening_total_median": 178},
                    {"current_consensus_home_spread": -18.5, "current_total_median": 175.5},
                    {"handicap": "HOME", "total": "UNDER"})
    assert result["markets"]["handicap"]["market_movement_direction"] == "AWAY"
    assert result["markets"]["handicap"]["conflict"] is True
    assert result["markets"]["total"]["market_movement_direction"] == "UNDER"
    assert result["markets"]["total"]["conflict"] is False


def test_cba_flat_root_consensus_snapshots_are_normalized():
    result = build_market_movement_diagnostics(
        "CBA",
        {
            "opening_spread_consensus_home": -18.5,
            "current_spread_consensus_home": -16.5,
            "opening_total_consensus": 172.5,
            "current_total_consensus": 176.5,
        },
        {"handicap": "HOME", "total": "OVER"},
    )
    assert result["markets"]["handicap"]["market_movement_direction"] == "AWAY"
    assert result["markets"]["handicap"]["conflict"] is True
    assert result["markets"]["total"]["market_movement_direction"] == "OVER"
    assert result["markets"]["total"]["conflict"] is False


def test_per_bookmaker_paired_prices_are_compared_without_cross_book_mixing():
    markets = {
        "bookmakers": [
            {
                "company": "Crown",
                "market": "handicap",
                "opening": {"odds": {"odds_format": "decimal",
                                      "home_handicap_odds": 2.00,
                                      "away_handicap_odds": 1.80}},
                "current": {"odds": {"odds_format": "decimal",
                                     "home_handicap_odds": 1.80,
                                     "away_handicap_odds": 2.00}},
            },
            {
                "company": "Macau",
                "market": "handicap",
                "opening": {"odds": {"odds_format": "decimal",
                                      "home_handicap_odds": 1.80,
                                      "away_handicap_odds": 2.00}},
                "current": {"odds": {"odds_format": "decimal",
                                     "home_handicap_odds": 2.00,
                                     "away_handicap_odds": 1.80}},
            },
        ]
    }
    result = build_market_movement_diagnostics(
        "FOOTBALL", markets, {"asian_handicap": "HOME"}
    )
    evidence = result["markets"]["handicap"]["move_quality"]["book_paired_price_evidence"]
    assert len(evidence) == 2
    assert {x["company"] for x in evidence} == {"Crown", "Macau"}
    assert {x["price_direction"] for x in evidence} == {"HOME", "AWAY"}


def test_per_bookmaker_prices_require_paired_opening_and_current_in_same_company():
    markets = {
        "bookmakers": [
            {"company": "Crown", "market": "handicap",
             "opening": {"odds": {"odds_format": "decimal",
                                   "home_handicap_odds": 2.0,
                                   "away_handicap_odds": 1.8}},
             "current": {}},
            {"company": "Macau", "market": "handicap",
             "opening": {},
             "current": {"odds": {"odds_format": "decimal",
                                   "home_handicap_odds": 1.8,
                                   "away_handicap_odds": 2.0}}},
        ]
    }
    result = build_market_movement_diagnostics(
        "FOOTBALL", markets, {"asian_handicap": "HOME"}
    )
    assert result["markets"]["handicap"]["move_quality"]["book_paired_price_sample_size"] == 0
