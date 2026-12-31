from FOOTBALL.predict import _bookmaker_no_vig_consensus


def test_company_level_no_vig_probabilities_are_averaged_after_each_book_is_normalized():
    books = [
        {'company': 'A', 'market': '1x2', 'current': {'odds': {'odds_format': 'decimal', 'home': 2.0, 'draw': 3.0, 'away': 4.0}}},
        {'company': 'B', 'market': '1x2', 'current': {'odds': {'odds_format': 'decimal', 'home': 3.0, 'draw': 3.0, 'away': 2.0}}},
        {'company': 'A', 'market': 'asian_handicap', 'current': {'home_signed_line': -0.5, 'odds': {'odds_format': 'hong_kong', 'home_handicap_odds': 0.9, 'away_handicap_odds': 1.0}}},
        {'company': 'B', 'market': 'asian_handicap', 'current': {'home_signed_line': -0.25, 'odds': {'odds_format': 'hong_kong', 'home_handicap_odds': 0.8, 'away_handicap_odds': 1.1}}},
        {'company': 'A', 'market': 'total', 'current': {'total_line': 2.5, 'odds': {'odds_format': 'hong_kong', 'over_odds': 0.9, 'under_odds': 1.0}}},
    ]
    out = _bookmaker_no_vig_consensus({'bookmakers': books, 'automatic_line_selection': {'asian_handicap': {'line': -0.5}, 'total': {'line': 2.5}}})
    one = out['markets']['1X2']
    assert one['book_count'] == 2
    assert len(one['companies']) == 2
    assert abs(sum(one['mean_no_vig_probabilities'].values()) - 1.0) < 1e-9
    ah = out['markets']['asian_handicap']
    assert ah['book_count'] == 1
    assert ah['companies'][0]['company'] == 'A'
    total = out['markets']['total_goals']
    assert total['book_count'] == 1
    assert total['selected_line'] == 2.5