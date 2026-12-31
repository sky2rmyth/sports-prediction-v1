from FOOTBALL.context_analysis import build_match_context_analysis


def test_context_analysis_uses_rank_form_venue_and_absence_evidence_without_changing_probabilities():
    context = {
        "home_team": "Home FC", "away_team": "Away FC",
        "availability": {"standings": True, "recent_results": True, "absences": True},
        "feature_vector": {
            "home_league_points": 20, "away_league_points": 12,
            "home_league_rank": 3, "away_league_rank": 8,
            "home_venue_avg_goals_for": 1.8, "away_venue_avg_goals_for": 1.1,
            "home_rest_days": 6, "away_rest_days": 3,
        },
        "recent_form": {
            "Home FC": {"played": 5, "points": 10, "goals_for": 9, "goals_against": 3},
            "Away FC": {"played": 5, "points": 4, "goals_for": 4, "goals_against": 8},
        },
        "absences": [{"team": "Away FC", "player": "Player X", "status_or_reason": "injury"}],
    }
    result = build_match_context_analysis(context)
    assert result["status"] == "CONTEXT_ANALYZED"
    assert result["domains"]["league_strength"]["points"]["edge"] == "HOME"
    assert result["domains"]["league_strength"]["rank"]["edge"] == "HOME"
    assert result["domains"]["recent_form"]["points"]["edge"] == "HOME"
    assert result["domains"]["rest_and_schedule"]["rest_days"]["edge"] == "HOME"
    assert result["domains"]["squad_availability"]["away_absence_records"] == 1
    assert result["probability_effect"] == "NOT_APPLIED_PENDING_CHRONOLOGICAL_WALK_FORWARD_VALIDATION"


def test_missing_context_does_not_invent_an_edge():
    result = build_match_context_analysis({"home_team": "H", "away_team": "A"})
    assert result["status"] == "CONTEXT_CAPTURED_NO_USABLE_FEATURES"
    assert result["domains"]["league_strength"]["points"]["edge"] is None
