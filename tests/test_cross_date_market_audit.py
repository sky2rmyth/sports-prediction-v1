from SHARED.build_cross_date_market_audit import build_audit


def _row(canonical_id, sport, handicap_probability, handicap_result,
         total_probability, total_result, movement, verified=True):
    return {
        "canonical_id": canonical_id,
        "sport": sport,
        "pregame_verified": verified,
        "prediction": {
            "handicap_probability": handicap_probability,
            "total_probability": total_probability,
        },
        "settlement": {
            "handicap_result": handicap_result,
            "total_result": total_result,
        },
        "market_movement_diagnostics": {
            "markets": {
                "handicap": movement,
                "total": movement,
            }
        },
    }


def test_cross_date_audit_groups_and_scores_once_per_supplied_sample():
    rows = [
        _row("NBA-1", "NBA", 0.8, "full_loss", 0.7, "full_win",
             {"market_movement_direction": "UNDER", "conflict": True}),
        _row("NBA-2", "NBA", 0.6, "full_win", 0.6, "push",
             {"market_movement_direction": "OVER", "conflict": False}),
    ]
    result = build_audit(rows, {"unique_canonical_ids": 2})
    handicap = result["by_sport"]["NBA"]["handicap"]
    assert handicap["settled_forecasts"] == 2
    assert handicap["movement_groups"]["CONFLICT"]["decisive_samples"] == 1
    assert handicap["movement_groups"]["CONFLICT"]["brier"] == 0.64
    assert handicap["movement_groups"]["ALIGNED"]["decisive_win_rate"] == 1.0
    total = result["by_sport"]["NBA"]["total"]
    assert total["movement_groups"]["ALIGNED"]["pushes"] == 1
    assert total["movement_groups"]["ALIGNED"]["probability_samples"] == 0


def test_cross_date_audit_reports_pregame_verified_subset_separately():
    rows = [
        _row("CBA-1", "CBA", 0.7, "full_win", 0.7, "full_loss",
             {"market_movement_direction": "NO_MATERIAL_MOVE", "conflict": False}, True),
        _row("CBA-2", "CBA", 0.7, "full_loss", 0.7, "full_win",
             {"status": "NOT_COMPARABLE"}, False),
    ]
    result = build_audit(rows, {})
    handicap = result["by_sport"]["CBA"]["handicap"]
    assert handicap["settled_forecasts"] == 2
    assert handicap["pregame_verified_settled_forecasts"] == 1
    assert handicap["pregame_verified_scores"]["observed_win_rate"] == 1.0


def test_pregame_verified_movement_groups_exclude_unverified_records():
    rows = [
        _row("FOOTBALL-1", "FOOTBALL", 0.85, "full_loss", 0.7, "full_win",
             {"market_movement_direction": "HOME", "conflict": True}, True),
        _row("FOOTBALL-2", "FOOTBALL", 0.55, "full_win", 0.6, "full_loss",
             {"market_movement_direction": "AWAY", "conflict": False}, False),
    ]
    result = build_audit(rows, {})
    market = result["by_sport"]["FOOTBALL"]["handicap"]
    assert market["movement_groups"]["CONFLICT"]["settled_samples"] == 1
    assert market["movement_groups"]["ALIGNED"]["settled_samples"] == 1
    assert market["pregame_verified_movement_groups"]["CONFLICT"]["settled_samples"] == 1
    assert market["pregame_verified_movement_groups"]["ALIGNED"]["settled_samples"] == 0
    assert market["pregame_verified_confidence_bands"]["80-90%"]["settled_samples"] == 1
