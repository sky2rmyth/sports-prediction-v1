from NBA.score_residual_shadow import CANDIDATE, forecast_pair, validate_pair
from NBA.model import NBAPregameModel


def test_shadow_pair_recomputes_all_probabilities_and_keeps_mc_paired():
    model = NBAPregameModel().fit([
        {"date": f"2026-01-{day:02d}", "home_team": "A", "away_team": "B",
         "home_score": 112 + day % 3, "away_score": 108 + day % 4}
        for day in range(1, 20)
    ])
    result = forecast_pair(model, "A", "B", home_spread=-2.5, total_line=220.5,
                           simulations=1000, seed=42, offsets=CANDIDATE)
    validate_pair(result, 1000)
    assert result["baseline"]["simulation"]["iterations"] == 1000
    assert result["candidate"]["simulation"]["iterations"] == 1000
    assert result["candidate"]["projected_home_score"] < result["baseline"]["projected_home_score"]
    assert result["candidate"]["projected_away_score"] < result["baseline"]["projected_away_score"]
    assert result["candidate"]["markets"]["total"]["over"] < result["baseline"]["markets"]["total"]["over"]



def test_predict_entrypoint_can_select_candidate_only_for_isolated_validation():
    from NBA.predict import apply_score_residual_candidate, add_recommendations

    baseline = {
        "sport": "NBA",
        "projected_home_score": 110.0,
        "projected_away_score": 108.0,
        "projected_total": 218.0,
        "projected_home_margin": 2.0,
        "probabilities": {"home_win": 0.56, "away_win": 0.44, "tie": 0.0},
        "markets": {
            "home_handicap": {"home_line": -2.5, "home_cover": 0.48, "away_cover": 0.52},
            "total": {"line": 220.5, "over": 0.43, "under": 0.57},
        },
        "simulation": {"iterations": 1000, "seed": 42},
    }
    pair = {
        "candidate": {
            "projected_home_score": 109.5,
            "projected_away_score": 107.0,
            "projected_total": 216.5,
            "projected_home_margin": 2.5,
            "probabilities": {"home_win": 0.58, "away_win": 0.42, "tie": 0.0},
            "markets": {
                "home_handicap": {"home_line": -2.5, "home_cover": 0.50, "away_cover": 0.50},
                "total": {"line": 220.5, "over": 0.40, "under": 0.60},
            },
            "simulation": {"iterations": 1000, "seed": 43},
        }
    }
    out = apply_score_residual_candidate(baseline, {
        "forecasts": pair, "candidate_offsets": {"home": -0.5, "away": -1.0}
    })
    out = add_recommendations(out)
    assert out["model_status"] == "CANDIDATE_VALIDATION_ONLY"
    # Production calibration may slightly transform the candidate's raw 0.58.
    assert 0.57 < out["probabilities"]["home_win"] < 0.59
    assert out["probabilities"]["home_win"] > baseline["probabilities"]["home_win"]
    assert abs(out["markets"]["total"]["over"] - 0.40) < 0.001
    assert out["simulation"]["iterations"] == 1000
    assert out["probability_diagnostics"]["final_probability_source"] == "candidate_adjusted_analytic_normal_marginals_after_market_calibration"
    assert out["probability_diagnostics"]["analytic_reference"]["home_win"] == out["probabilities"]["home_win"]
    assert out["recommendations"]["winner"] == "HOME"



def test_nba_winner_probability_metrics_use_adjusted_margin_and_market_validation_boundary():
    from NBA.score_residual_rolling import winner_probability_stats

    rows = [{
        "date": "2026-01-01",
        "actual_home": 115.0,
        "actual_away": 110.0,
        "pred_home": 110.0,
        "pred_away": 109.0,
        "margin_sd": 12.5,
    }]
    baseline = winner_probability_stats(rows)
    adjusted = winner_probability_stats(rows, (-0.5, -1.0))
    assert baseline["games"] == adjusted["games"] == 1
    assert adjusted["log_loss"] < baseline["log_loss"]
    assert adjusted["brier"] < baseline["brier"]
