from SHARED.build_cross_date_market_audit import build_audit


def test_cross_date_audit_includes_score_bias_and_market_line_baseline():
    rows = [
        {
            "canonical_id": "CBA-1", "sport": "CBA", "pregame_verified": True,
            "prediction": {"handicap_probability": 0.6, "total_probability": 0.7,
                           "score_projection": {"home_score": 95, "away_score": 85, "total": 180}},
            "actual": {"home_score": 90, "away_score": 80, "total": 170},
            "market_lines": {"total": 175},
            "settlement": {"handicap_result": "full_win", "total_result": "full_loss"},
            "market_movement_diagnostics": {"markets": {
                "handicap": {"market_movement_direction": "NO_MATERIAL_MOVE", "conflict": False},
                "total": {"market_movement_direction": "NO_MATERIAL_MOVE", "conflict": False},
            }},
        },
        {
            "canonical_id": "CBA-2", "sport": "CBA", "pregame_verified": False,
            "prediction": {"handicap_probability": 0.6, "total_probability": 0.7,
                           "score_projection": {"home_score": 95, "away_score": 90, "total": 185}},
            "actual": {"home_score": 100, "away_score": 90, "total": 190},
            "market_lines": {"total": 180},
            "settlement": {"handicap_result": "full_win", "total_result": "full_win"},
            "market_movement_diagnostics": {"markets": {
                "handicap": {"market_movement_direction": "NO_MATERIAL_MOVE", "conflict": False},
                "total": {"market_movement_direction": "NO_MATERIAL_MOVE", "conflict": False},
            }},
        },
    ]
    result = build_audit(rows, {"unique_canonical_ids": 2})
    score = result["by_sport"]["CBA"]["score_projection"]
    assert score["all_evaluable"]["samples"] == 2
    assert score["all_evaluable"]["mean_predicted_minus_actual_total"] == 2.5
    assert score["all_evaluable"]["model_total_mae"] == 7.5
    assert score["all_evaluable"]["market_line_mae"] == 7.5
    assert score["pregame_verified"]["samples"] == 1
