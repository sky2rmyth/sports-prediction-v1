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
def test_recommendation_judgement_uses_company_consensus_and_best_line_matched_prices():
    from FOOTBALL.model import FootballPregameModel
    from FOOTBALL.predict import add_recommendations

    books = [
        {'company': 'A', 'market': '1x2', 'current': {'odds': {'odds_format': 'decimal', 'home': 2.0, 'draw': 3.2, 'away': 4.0}}},
        {'company': 'B', 'market': '1x2', 'current': {'odds': {'odds_format': 'decimal', 'home': 2.2, 'draw': 3.1, 'away': 3.8}}},
        {'company': 'A', 'market': 'asian_handicap', 'current': {'home_signed_line': -0.25, 'odds': {'odds_format': 'hong_kong', 'home_handicap_odds': 0.95, 'away_handicap_odds': 0.90}}},
        {'company': 'B', 'market': 'asian_handicap', 'current': {'home_signed_line': -0.25, 'odds': {'odds_format': 'hong_kong', 'home_handicap_odds': 1.02, 'away_handicap_odds': 0.82}}},
        {'company': 'A', 'market': 'total', 'current': {'total_line': 2.5, 'odds': {'odds_format': 'hong_kong', 'over_odds': 0.90, 'under_odds': 0.95}}},
        {'company': 'B', 'market': 'total', 'current': {'total_line': 2.5, 'odds': {'odds_format': 'hong_kong', 'over_odds': 1.00, 'under_odds': 0.85}}},
    ]
    page = {'bookmakers': books, 'automatic_line_selection': {
        'asian_handicap': {'line': -0.25}, 'total': {'line': 2.5}}}
    forecast = FootballPregameModel().predict(
        'Home FC', 'Away FC', asian_handicap_home=-0.25, total_line=2.5,
        simulations=1000, seed=11)
    result = add_recommendations(forecast, page_markets=page)
    consensus = result['bookmaker_consensus']['markets']
    assert result['independent_judgement']['1X2']['market_probabilities'] == [
        consensus['1X2']['mean_no_vig_probabilities']['HOME_WIN'],
        consensus['1X2']['mean_no_vig_probabilities']['DRAW'],
        consensus['1X2']['mean_no_vig_probabilities']['AWAY_WIN'],
    ]
    assert result['market_odds_validation']['asian_handicap_best_home_handicap'] == 1.02
    assert result['market_odds_validation']['asian_handicap_best_home_handicap_company'] == 'B'
    assert result['market_odds_validation']['total_best_over'] == 1.0
    assert result['market_odds_validation']['total_best_over_company'] == 'B'
