from SHARED.build_review_dataset import market_movement_outcome_summary


def _row(sport, market, direction, conflict, outcome):
    return {
        "sport": sport,
        "market_movement_diagnostics": {
            "markets": {
                market: {
                    "market_movement_direction": direction,
                    "conflict": conflict,
                }
            }
        },
        "prediction": {"handicap_probability": 0.7, "total_probability": 0.7},
        "settlement": {
            "handicap_result" if market == "handicap" else "total_result": outcome
        },
    }


def test_market_movement_summary_separates_conflict_aligned_neutral_and_push():
    rows = [
        _row("NBA", "total", "UNDER", True, "full_loss"),
        _row("NBA", "total", "OVER", False, "full_win"),
        _row("NBA", "total", "NO_MATERIAL_MOVE", False, "half_win"),
        _row("NBA", "total", "NO_MATERIAL_MOVE", False, "push"),
    ]
    result = market_movement_outcome_summary(rows)["NBA"]["total"]
    assert result["CONFLICT"]["samples"] == 1
    assert result["CONFLICT"]["full_losses"] == 1
    assert result["ALIGNED"]["full_wins"] == 1
    assert result["NEUTRAL"]["half_wins"] == 1
    assert result["NEUTRAL"]["pushes"] == 1
    assert result["CONFLICT"]["decisive_win_rate"] == 0.0
    assert result["ALIGNED"]["decisive_win_rate"] == 1.0
    assert result["CONFLICT"]["brier"] == 0.49
    assert result["ALIGNED"]["brier"] == 0.09
    assert result["CONFLICT"]["probability_samples"] == 1


def test_market_movement_summary_does_not_count_missing_diagnostics_as_aligned():
    rows = [{
        "sport": "CBA",
        "market_movement_diagnostics": {"markets": {"handicap": {"status": "NOT_COMPARABLE"}}},
        "settlement": {"handicap_result": "full_win", "total_result": None},
    }]
    result = market_movement_outcome_summary(rows)["CBA"]["handicap"]
    assert result["NOT_COMPARABLE"]["samples"] == 1
    assert result["NOT_COMPARABLE"]["full_wins"] == 1
    assert result["ALIGNED"]["samples"] == 0
