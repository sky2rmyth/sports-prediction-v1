from SHARED.market_movement import build_market_movement_diagnostics


def _book(company, market, opening, current):
    return {'company': company, 'market': market, 'opening': opening, 'current': current}


def test_each_bookmaker_is_reported_individually_and_consensus_is_separate():
    books = [
        _book('Book A', '1x2', {'odds': {'odds_format': 'decimal', 'home': 2.2, 'draw': 3.2, 'away': 3.4}}, {'odds': {'odds_format': 'decimal', 'home': 2.0, 'draw': 3.3, 'away': 3.8}}),
        _book('Book B', '1x2', {'odds': {'odds_format': 'decimal', 'home': 2.3, 'draw': 3.1, 'away': 3.3}}, {'odds': {'odds_format': 'decimal', 'home': 2.1, 'draw': 3.2, 'away': 3.7}}),
        _book('Book A', 'asian_handicap', {'home_signed_line': -0.25, 'odds': {'odds_format': 'hong_kong', 'home_handicap_odds': 0.92, 'away_handicap_odds': 0.94}}, {'home_signed_line': -0.5, 'odds': {'odds_format': 'hong_kong', 'home_handicap_odds': 0.98, 'away_handicap_odds': 0.86}}),
        _book('Book B', 'asian_handicap', {'home_signed_line': -0.25, 'odds': {'odds_format': 'hong_kong', 'home_handicap_odds': 0.90, 'away_handicap_odds': 0.96}}, {'home_signed_line': -0.25, 'odds': {'odds_format': 'hong_kong', 'home_handicap_odds': 0.82, 'away_handicap_odds': 1.04}}),
        _book('Book A', 'total', {'total_line': 2.5, 'odds': {'odds_format': 'hong_kong', 'over_odds': 0.92, 'under_odds': 0.94}}, {'total_line': 2.75, 'odds': {'odds_format': 'hong_kong', 'over_odds': 0.98, 'under_odds': 0.86}}),
    ]
    out = build_market_movement_diagnostics('FOOTBALL', {'bookmakers': books}, {'asian_handicap': 'HOME', 'total_goals': 'OVER'})
    ah = out['markets']['handicap_company_audit']
    assert ah['book_count'] == 2
    assert {row['company'] for row in ah['companies']} == {'Book A', 'Book B'}
    assert ah['companies'][0]['opening_line'] == -0.25
    assert ah['companies'][0]['current_line'] == -0.5
    assert ah['companies'][0]['line_movement_direction'] == 'HOME'
    assert 'no_vig_probability_shift' in ah['companies'][0]
    assert out['markets']['1x2_company_audit']['priced_book_count'] == 2
    assert out['markets']['total_company_audit']['companies'][0]['line_movement_direction'] == 'OVER'