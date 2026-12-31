from FOOTBALL.model import FootballPregameModel


def test_structured_page_context_is_received_and_archived_with_monte_carlo_forecast():
    model = FootballPregameModel()
    context = {
        'feature_vector': {'home_league_points': 25, 'away_league_points': 18, 'home_rest_days': 3},
        'availability': {'standings': True, 'rest_days': True},
    }
    out = model.predict('Home FC', 'Away FC', asian_handicap_home=-0.25, total_line=2.5,
                        simulations=1000, seed=7, match_context=context)
    assert out['match_context_input'] == context['feature_vector']
    assert out['match_context_availability'] == context['availability']
    assert out['match_context_probability_effect'] == 'NOT_APPLIED_PENDING_TEMPORAL_VALIDATION'
    assert out['simulation']['iterations'] == 1000