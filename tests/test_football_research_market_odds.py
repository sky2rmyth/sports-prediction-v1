from FOOTBALL.research_market_odds import filter_line_matched_bookmaker_odds


def test_only_prices_at_selected_ah_and_total_lines_are_aggregated():
    page = {
        "automatic_line_selection": {
            "asian_handicap": {"line": -0.5},
            "total": {"line": 2.25},
        },
        "bookmakers": [
            {"market":"asian_handicap","company":"Book A","current":{"home_signed_line":-0.5,"odds":{"home_handicap_odds":1.0,"away_handicap_odds":0.9,"odds_format":"hong_kong"}}},
            {"market":"asian_handicap","company":"Book B","current":{"home_signed_line":-0.5,"odds":{"home_handicap_odds":1.2,"away_handicap_odds":0.8,"odds_format":"hong_kong"}}},
            {"market":"asian_handicap","current":{"home_signed_line":-0.75,"odds":{"home_handicap_odds":9.0,"away_handicap_odds":9.0,"odds_format":"hong_kong"}}},
            {"market":"total","company":"Book A","current":{"total_line":2.25,"odds":{"over_odds":0.8,"under_odds":1.0,"odds_format":"hong_kong"}}},
            {"market":"total","company":"Book B","current":{"total_line":2.25,"odds":{"over_odds":1.0,"under_odds":0.8,"odds_format":"hong_kong"}}},
            {"market":"total","current":{"total_line":2.5,"odds":{"over_odds":9.0,"under_odds":9.0,"odds_format":"hong_kong"}}},
        ],
    }
    out = filter_line_matched_bookmaker_odds(page, {
        "home_handicap": 5.0, "away_handicap": 5.0,
        "over": 5.0, "under": 5.0, "odds_format": "auto",
    })
    assert abs(out["home_handicap"] - 1.1) < 1e-12
    assert abs(out["away_handicap"] - 0.85) < 1e-12
    assert abs(out["over"] - 0.9) < 1e-12
    assert abs(out["under"] - 0.9) < 1e-12
    assert out["asian_handicap_odds_book_count"] == 2
    assert out["total_odds_book_count"] == 2
    assert out["asian_handicap_best_home_handicap"] == 1.2
    assert out["asian_handicap_best_home_handicap_company"] == "Book B"
    assert out["total_best_over"] == 1.0
    assert out["total_best_over_company"] == "Book B"
    assert out["asian_handicap_odds_status"] == "LINE_MATCHED"
    assert out["total_odds_status"] == "LINE_MATCHED"


def test_missing_selected_line_fails_closed_for_market_prices():
    page = {"bookmakers":[
        {"market":"total","current":{"total_line":2.5,"odds":{"over_odds":0.9,"under_odds":0.9,"odds_format":"hong_kong"}}}
    ]}
    out = filter_line_matched_bookmaker_odds(page, {"over":0.9,"under":0.9})
    assert "over" not in out and "under" not in out
    assert out["total_odds_status"] == "REJECTED_SELECTED_LINE_MISSING"


def test_legacy_normalized_schema_is_unchanged():
    odds={"over":0.9,"under":0.95}
    assert filter_line_matched_bookmaker_odds({"current":{"over":0.9}},odds)==odds
