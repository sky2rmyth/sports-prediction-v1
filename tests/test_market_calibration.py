from __future__ import annotations

from SHARED.market_calibration import (
    apply_market_calibration, apply_temperature, build_calibration,
)


def test_regularized_calibration_is_sport_and_market_isolated():
    samples = []
    for i, target in enumerate((0, 0, 0, 1, 0, 1)):
        samples.append({
            "canonical_id": f"NBA-{i:04d}", "sport": "NBA",
            "production_calibration_eligible": True, "pregame_verified": True,
            "market_calibration_eligibility": {"handicap": True, "total": True},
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
        "schema_version": 2, "sample_count": 40, "method": "test",
        "sports": {"NBA": {
            "handicap": {"temperature": 1.2, "samples": 40},
            "total": {"temperature": 0.9, "samples": 40},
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
        "schema_version": 2, "sample_count": 40, "method": "test",
        "sports": {"FOOTBALL": {
            "handicap": {"temperature": 1.1, "samples": 40},
            "total": {"temperature": 0.9, "samples": 40},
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



def test_small_samples_are_not_allowed_to_change_live_probabilities(tmp_path):
    import json
    path = tmp_path / "small.json"
    path.write_text(json.dumps({
        "schema_version": 2, "sample_count": 12, "method": "test",
        "sports": {"NBA": {
            "winner": {"temperature": 1.2, "samples": 7},
            "handicap": {"temperature": 1.2, "samples": 7},
            "total": {"temperature": 1.2, "samples": 7},
        }},
    }), encoding="utf-8")
    result = {
        "sport": "NBA",
        "probabilities": {"home_win": 0.70, "away_win": 0.30, "tie": 0.0},
        "markets": {
            "home_handicap": {"home_line": -4.5, "home_cover": 0.70, "away_cover": 0.30},
            "total": {"line": 220.5, "over": 0.60, "under": 0.40},
        },
    }
    apply_market_calibration(result, path)
    assert result["probabilities"]["home_win"] == 0.70
    assert abs(result["probabilities"]["home_win"] + result["probabilities"]["away_win"] - 1.0) < 1e-12
    assert result["markets"]["home_handicap"]["home_cover"] == 0.70
    assert result["markets"]["total"]["over"] == 0.60
    assert result["market_calibration"]["minimum_samples_per_market"] == 30


def test_football_multiclass_1x2_calibration_uses_full_vector_only(tmp_path):
    import json
    path = tmp_path / "football.json"
    path.write_text(json.dumps({
        "schema_version": 2, "sample_count": 40, "method": "test",
        "sports": {"FOOTBALL": {}},
        "football_1x2": {"temperature": 1.1, "samples": 40},
    }), encoding="utf-8")
    result = {
        "sport": "FOOTBALL",
        "probabilities": {"home_win": 0.50, "draw": 0.25, "away_win": 0.25},
        "markets": {},
    }
    apply_market_calibration(result, path)
    assert abs(sum(result["probabilities"].values()) - 1.0) < 1e-12
    assert result["probabilities"]["home_win"] < 0.50
    assert result["market_calibration"]["temperatures"]["1x2"] == 1.1


def test_build_calibration_does_not_invent_missing_football_class_probabilities():
    samples = [{
        "canonical_id": "FOOTBALL-0001", "sport": "FOOTBALL",
        "prediction": {"winner": "HOME_WIN", "winner_probability": 0.7},
        "actual": {"winner": "HOME"},
        "settlement": {"handicap_result": "full_win", "total_result": "full_loss"},
    }]
    artifact = build_calibration(samples)
    assert artifact["football_1x2"]["samples"] == 0
    assert artifact["football_1x2"]["status"] == "INSUFFICIENT_SAMPLES"


def test_build_calibration_fits_winner_and_multiclass_only_after_minimum_sample_count():
    samples = []
    for i in range(30):
        samples.append({
            "canonical_id": f"NBA-{i:04d}", "sport": "NBA",
            "production_calibration_eligible": True, "pregame_verified": True,
            "market_calibration_eligibility": {"winner": True, "handicap": True, "total": True},
            "prediction": {"winner": "HOME", "winner_probability": 0.70,
                           "handicap_probability": 0.60, "total_probability": 0.55},
            "actual": {"winner": "HOME" if i < 21 else "AWAY"},
            "settlement": {"handicap_result": "full_win" if i < 18 else "full_loss",
                           "total_result": "full_win" if i < 15 else "full_loss"},
        })
    for i in range(30):
        samples.append({
            "canonical_id": f"FOOTBALL-{i:04d}", "sport": "FOOTBALL",
            "production_calibration_eligible": True, "pregame_verified": True,
            "market_calibration_eligibility": {"football_1x2": True, "handicap": True, "total": True},
            "prediction": {"probabilities": {
                "home_win": 0.55, "draw": 0.25, "away_win": 0.20
            }, "handicap_probability": 0.60, "total_probability": 0.55},
            "actual": {"winner": "HOME" if i < 16 else "AWAY"},
            "settlement": {"handicap_result": "full_win" if i < 18 else "full_loss",
                           "total_result": "full_win" if i < 15 else "full_loss"},
        })
    artifact = build_calibration(samples)
    assert artifact["sports"]["NBA"]["winner"]["samples"] == 30
    assert artifact["sports"]["NBA"]["winner"]["status"] == "REGULARIZED_FIT"
    assert artifact["football_1x2"]["samples"] == 30
    assert artifact["football_1x2"]["status"] == "REGULARIZED_FIT"


def test_calibration_fails_closed_without_explicit_production_and_pregame_gates():
    samples = [{
        "canonical_id": "CBA-0099", "sport": "CBA",
        "prediction": {"winner": "HOME", "winner_probability": 0.9,
                       "handicap_probability": 0.8, "total_probability": 0.7},
        "actual": {"winner": "HOME"},
        "settlement": {"handicap_result": "full_win", "total_result": "full_win"},
    }, {
        "canonical_id": "CBA-0100", "sport": "CBA",
        "production_calibration_eligible": True,
        "pregame_verified": False,
        "market_calibration_eligibility": {"winner": True, "handicap": True, "total": True},
        "prediction": {"winner": "HOME", "winner_probability": 0.9,
                       "handicap_probability": 0.8, "total_probability": 0.7},
        "actual": {"winner": "HOME"},
        "settlement": {"handicap_result": "full_win", "total_result": "full_win"},
    }]
    artifact = build_calibration(samples)
    assert artifact["sample_count"] == 2
    assert artifact["eligible_fixture_count"] == 0
    assert artifact["excluded_or_ineligible_fixture_count"] == 2
    assert artifact["sports"]["CBA"]["winner"]["samples"] == 0
    assert artifact["sports"]["CBA"]["handicap"]["samples"] == 0
    assert artifact["sports"]["CBA"]["total"]["samples"] == 0
    assert artifact["guardrails"]["explicit_production_eligibility_required"] is True


def test_small_sample_research_fit_is_shrunk_and_applied_to_football_markets(tmp_path, monkeypatch):
    import json
    import SHARED.market_calibration as mc

    production = tmp_path / "production.json"
    research = tmp_path / "research.json"
    production.write_text(json.dumps({
        "schema_version": 3, "sports": {"FOOTBALL": {}},
        "football_1x2": {"temperature": 1.0, "samples": 0},
    }), encoding="utf-8")
    research.write_text(json.dumps({
        "schema_version": 2,
        "markets": {"FOOTBALL": {
            "handicap": {"samples": 10, "validation_samples": 6, "temperature": 1.10,
                         "validation_status": "PASSED", "baseline_brier": 0.25,
                         "candidate_brier": 0.24, "baseline_log_loss": 0.70,
                         "candidate_log_loss": 0.68},
            "total": {"samples": 10, "validation_samples": 6, "temperature": 1.05,
                      "validation_status": "PASSED", "baseline_brier": 0.25,
                      "candidate_brier": 0.24, "baseline_log_loss": 0.70,
                      "candidate_log_loss": 0.68},
        }},
        "football_1x2": {"samples": 11, "validation_samples": 6, "temperature": 0.98,
                         "validation_status": "PASSED", "baseline_brier": 0.60,
                         "candidate_brier": 0.59, "baseline_log_loss": 1.00,
                         "candidate_log_loss": 0.99},
    }), encoding="utf-8")
    monkeypatch.setattr(mc, "DEFAULT_ARTIFACT", production)
    monkeypatch.setattr(mc, "RESEARCH_ARTIFACT", research)

    result = {
        "sport": "FOOTBALL",
        "probabilities": {"home_win": 0.50, "draw": 0.25, "away_win": 0.25},
        "probabilities_calibrated": {"home_win": 0.50, "draw": 0.25, "away_win": 0.25},
        "markets": {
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
    mc.apply_market_calibration(result, production)

    assert result["probabilities_calibrated"] == result["probabilities"]
    assert abs(sum(result["probabilities_calibrated"].values()) - 1.0) < 1e-12
    assert result["market_calibration"]["candidate_sources"]["handicap"] == "PROVISIONAL_SHRUNK_FORWARD_VALIDATION"
    assert result["market_calibration"]["candidate_sources"]["total"] == "PROVISIONAL_SHRUNK_FORWARD_VALIDATION"
    assert result["market_calibration"]["temperatures"]["handicap"] == 1.033333
    assert result["market_calibration"]["temperatures"]["total"] == 1.016667
    assert result["market_calibration"]["candidate_fit_samples"]["handicap"] == 10
    assert result["market_calibration"]["candidate_fit_samples"]["total"] == 10
    assert result["markets"]["asian_handicap_home"]["push"] == 0.10
    assert result["markets"]["total"]["push"] == 0.10
    assert abs(sum(result["markets"]["asian_handicap_home"][k] for k in (
        "full_win", "half_win", "push", "half_loss", "full_loss"
    )) - 1.0) < 1e-12
    assert abs(sum(result["markets"]["total"][k] for k in (
        "full_win", "half_win", "push", "half_loss", "full_loss"
    )) - 1.0) < 1e-12


def test_forward_candidate_temperature_shrinks_small_samples_toward_identity():
    from SHARED.market_calibration import _forward_candidate_temperature

    research = {"markets": {"NBA": {
        "handicap": {"samples": 10, "validation_samples": 6, "temperature": 1.02,
                     "validation_status": "PASSED", "baseline_brier": 0.25,
                     "candidate_brier": 0.24, "baseline_log_loss": 0.70,
                     "candidate_log_loss": 0.68}
    }}}
    temperature, status, samples = _forward_candidate_temperature(
        research, "NBA", "handicap", 1.0
    )
    assert temperature == 1.006667
    assert status == "PROVISIONAL_SHRUNK_FORWARD_VALIDATION"
    assert samples == 10


def test_in_sample_only_research_calibration_is_rejected():
    from SHARED.market_calibration import _forward_candidate_temperature

    research = {"markets": {"CBA": {
        "total": {"samples": 20, "temperature": 1.10,
                  "status": "RESEARCH_ONLY_IN_SAMPLE_FIT"}
    }}}
    temperature, status, samples = _forward_candidate_temperature(
        research, "CBA", "total", 1.0
    )
    assert temperature == 1.0
    assert status == "PRODUCTION_OR_IDENTITY_FALLBACK"
    assert samples == 20


def test_forward_candidate_rejected_if_either_holdout_metric_regresses():
    from SHARED.market_calibration import _forward_candidate_temperature

    research = {"markets": {"NBA": {
        "total": {"samples": 20, "validation_samples": 8, "temperature": 1.08,
                  "validation_status": "PASSED", "baseline_brier": 0.20,
                  "candidate_brier": 0.19, "baseline_log_loss": 0.60,
                  "candidate_log_loss": 0.61}
    }}}
    temperature, status, _ = _forward_candidate_temperature(
        research, "NBA", "total", 1.0
    )
    assert temperature == 1.0
    assert status == "PRODUCTION_OR_IDENTITY_FALLBACK"
