from __future__ import annotations

from SHARED.market_calibration import (
    apply_market_calibration, apply_temperature, build_calibration,
)


def test_regularized_calibration_is_sport_and_market_isolated():
    samples = []
    for i, target in enumerate((0, 0, 0, 1, 0, 1)):
        samples.append({
            "canonical_id": f"NBA-{i:04d}", "sport": "NBA",
            "prediction": {"handicap_probability": 0.80, "total_probability": 0.55},
            "settlement": {
                "handicap_result": "full_win" if target else "full_loss",
                "total_result": "full_win" if target else "full_loss",
            },
        })
    artifact = build_calibration(samples)
    assert artifact["sports"]["NBA"]["handicap"]["samples"] == 6
    assert artifact["sports"]["CBA"]["handicap"]["temperature"] == 1.0
    assert artifact["sports"]["FOOTBALL"]["total"]["temperature"] == 1.0
    assert 0.80 <= artifact["sports"]["NBA"]["handicap"]["temperature"] <= 1.20


def test_basketball_market_calibration_changes_only_market_probabilities(tmp_path):
    artifact = {
        "schema_version": 1, "sample_count": 10, "method": "test",
        "sports": {"NBA": {
            "handicap": {"temperature": 1.2},
            "total": {"temperature": 0.9},
        }},
    }
    path = tmp_path / "calibration.json"
    import json
    path.write_text(json.dumps(artifact), encoding="utf-8")
    result = {
        "sport": "NBA",
        "probabilities": {"home_win": 0.7, "away_win": 0.3, "tie": 0.0},
        "markets": {
            "home_handicap": {"home_line": -4.5, "home_cover": 0.7, "away_cover": 0.3},
            "total": {"line": 220.5, "over": 0.6, "under": 0.4},
        },
    }
    apply_market_calibration(result, path)
    assert result["probabilities"]["home_win"] == 0.7
    assert result["markets"]["home_handicap"]["home_cover"] == apply_temperature(0.7, 1.2)
    assert abs(result["markets"]["total"]["over"] + result["markets"]["total"]["under"] - 1) < 1e-12
    assert result["market_calibration"]["status"] == "APPLIED"


def test_football_asian_bucket_calibration_preserves_push_and_probability_mass(tmp_path):
    import json
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps({
        "schema_version": 1, "sample_count": 9, "method": "test",
        "sports": {"FOOTBALL": {
            "handicap": {"temperature": 1.1},
            "total": {"temperature": 0.9},
        }},
    }), encoding="utf-8")
    result = {
        "sport": "FOOTBALL", "markets": {
            "asian_handicap_home": {
                "full_win": 0.30, "half_win": 0.10, "push": 0.10,
                "half_loss": 0.10, "full_loss": 0.40,
            },
            "total": {
                "full_win": 0.35, "half_win": 0.05, "push": 0.10,
                "half_loss": 0.10, "full_loss": 0.40,
            },
        },
    }
    apply_market_calibration(result, path)
    for market in result["markets"].values():
        assert abs(sum(market[k] for k in (
            "full_win", "half_win", "push", "half_loss", "full_loss"
        )) - 1.0) < 1e-12
        assert market["push"] == 0.10
    assert result["market_calibration"]["status"] == "APPLIED"
