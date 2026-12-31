import math

from SHARED.fit_research_market_calibration import fit_binary, fit_multiclass


def test_binary_calibration_falls_back_when_latest_holdout_has_no_samples():
    train = [(0.6, 1.0, f"NBA-{i:04d}") for i in range(8)]
    result = fit_binary(train, [])

    assert result["status"] == "IDENTITY_FALLBACK"
    assert result["validation_status"] == "INSUFFICIENT_VALIDATION_SAMPLES"
    assert result["temperature"] == 1.0
    assert result["baseline_brier"] is None
    assert result["candidate_log_loss"] is None


def test_multiclass_calibration_falls_back_when_latest_holdout_is_underpowered():
    train = [
        ({"home_win": 0.5, "draw": 0.2, "away_win": 0.3}, "home_win", f"F-{i}")
        for i in range(8)
    ]
    result = fit_multiclass(train, train[:2])

    assert result["status"] == "IDENTITY_FALLBACK"
    assert result["validation_status"] == "INSUFFICIENT_VALIDATION_SAMPLES"
    assert result["temperature"] == 1.0
    assert result["baseline_brier"] is None
    assert result["candidate_log_loss"] is None
