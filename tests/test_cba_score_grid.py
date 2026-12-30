from CBA.backtest import (
    _score_metrics,
    _score_year_comparison,
    _paired_bootstrap_total_mae_delta,
    _score_parameter_grid,
    _select_score_parameters,
    _production_baseline_parameters,
    _paired_bootstrap_loss_delta,
)


def _game(date, home, away, hs, aws):
    return {
        "date": date,
        "home_team": home,
        "away_team": away,
        "home_score": float(hs),
        "away_score": float(aws),
    }


def test_score_parameter_grid_has_real_competition_and_includes_baseline():
    grid = list(_score_parameter_grid())
    assert len(grid) == 175
    assert all(
        isinstance(row[key], float)
        for row in grid
        for key in ("ewma_alpha", "home_advantage", "score_bias_alpha")
    )


def test_score_metrics_measure_total_bias_and_per_team_mae():
    records = [
        {
            "home_score_pred": 100.0,
            "away_score_pred": 90.0,
            "game": {"home_score": 95.0, "away_score": 85.0},
        },
        {
            "home_score_pred": 90.0,
            "away_score_pred": 80.0,
            "game": {"home_score": 100.0, "away_score": 90.0},
        },
    ]
    metrics = _score_metrics(records)
    assert metrics["games"] == 2
    assert metrics["total_mae"] == 15.0
    assert metrics["total_bias_predicted_minus_actual"] == -5.0
    assert metrics["per_team_mae"] == 7.5


def test_score_parameter_search_selects_only_from_chronological_calibration():
    fit_rows = [
        _game("2020-01-01", "A", "B", 101, 95),
        _game("2020-01-02", "B", "C", 88, 91),
        _game("2020-01-03", "C", "A", 97, 103),
        _game("2020-01-04", "A", "C", 105, 99),
    ]
    calibration_rows = [
        _game("2020-02-01", "A", "B", 99, 92),
        _game("2020-02-02", "B", "C", 94, 96),
    ]
    best, results, baseline = _select_score_parameters(
        fit_rows, calibration_rows, elo_factor=0.021
    )
    assert len(results) == 175
    assert best["total_mae"] == min(row["total_mae"] for row in results)
    assert baseline["parameters"]["league_points"] == 101.0
    assert best["parameters"]["elo_margin_factor"] == 0.021

def test_score_year_and_paired_bootstrap_compare_same_games():
    selected = [
        {"game": {"date": "2024-01-01", "home_team": "A", "away_team": "B",
                  "home_score": 100.0, "away_score": 90.0},
         "home_score_pred": 99.0, "away_score_pred": 89.0},
        {"game": {"date": "2025-01-01", "home_team": "B", "away_team": "A",
                  "home_score": 90.0, "away_score": 80.0},
         "home_score_pred": 95.0, "away_score_pred": 85.0},
    ]
    baseline = [
        {"game": selected[0]["game"], "home_score_pred": 105.0, "away_score_pred": 95.0},
        {"game": selected[1]["game"], "home_score_pred": 90.0, "away_score_pred": 80.0},
    ]
    years = _score_year_comparison(selected, baseline)
    assert years["2024"]["delta_total_mae"] == -8.0
    assert years["2025"]["delta_total_mae"] == 10.0
    boot = _paired_bootstrap_total_mae_delta(selected, baseline, iterations=200)
    assert boot["mean_delta"] == 1.0
    assert len(boot["ci_95"]) == 2

def test_league_points_is_redundant_after_team_state_warmup():
    from CBA.model import CBAPregameModel

    games = [
        _game(f"2020-01-{(i % 28) + 1:02d}", "A", "B",
              98 + (i % 5), 94 + (i % 7))
        for i in range(60)
    ]
    baseline = CBAPregameModel(league_points=101.0).fit(games)
    shifted = CBAPregameModel(league_points=90.0).fit(games)
    base_scores = baseline._means("A", "B")
    shifted_scores = shifted._means("A", "B")
    assert abs(base_scores[0] - shifted_scores[0]) < 0.03
    assert abs(base_scores[1] - shifted_scores[1]) < 0.03



def test_production_baseline_parameters_match_current_cba_artifact(tmp_path):
    import json

    artifact = tmp_path / "model.json"
    artifact.write_text(json.dumps({
        "model_class": "CBAPregameModel",
        "league_points": 101.0,
        "home_advantage": 2.8,
        "ewma_alpha": 0.22,
        "elo_k": 20.0,
        "residual_alpha": 0.02,
        "score_bias_alpha": 0.10,
        "total_probability_shrinkage": 0.50,
        "elo_margin_factor": 0.023,
        "trained_games": 4539,
        "teams": {},
    }), encoding="utf-8")
    params = _production_baseline_parameters(0.021, str(artifact))
    assert params == {
        "league_points": 101.0,
        "home_advantage": 2.8,
        "ewma_alpha": 0.22,
        "elo_k": 20.0,
        "residual_alpha": 0.02,
        "score_bias_alpha": 0.10,
        "total_probability_shrinkage": 0.50,
        "elo_margin_factor": 0.023,
    }



def test_paired_bootstrap_loss_delta_preserves_paired_improvement():
    result = _paired_bootstrap_loss_delta(
        [0.10, 0.20, 0.30, 0.40],
        [0.20, 0.30, 0.40, 0.50],
        iterations=200,
        seed=7,
    )
    assert result["games"] == 4
    assert abs(result["mean_delta"] + 0.1) < 1e-12
    assert all(abs(value + 0.1) < 1e-12 for value in result["ci_95"])



def test_conditional_spread_calibration_fits_only_margin_bins_and_applies_frozen_map():
    from CBA.backtest import (
        _fit_conditional_spread_calibration,
        _apply_conditional_spread_calibration,
        _conditional_residual_diagnostics,
    )

    def records(start, count):
        rows = []
        for i in range(count):
            margin_pred = -24.0 + (i % 500) * 0.096
            residual = ((i * 17) % 31 - 15) * 0.8
            actual_margin = margin_pred + residual
            rows.append({
                "game": {
                    "date": f"2025-01-{(i % 28) + 1:02d}",
                    "home_team": f"H{i % 20}",
                    "away_team": f"A{i % 17}",
                    "home_score": 100.0 + actual_margin / 2.0,
                    "away_score": 100.0 - actual_margin / 2.0,
                },
                "margin_pred": margin_pred,
                "margin_sd": 12.0 + (i % 3),
                "home_score_pred": 100.0 + margin_pred / 2.0,
                "away_score_pred": 100.0 - margin_pred / 2.0,
                "elo_diff": -400.0 + (i % 500) * 1.6,
            })
        # Keep unique match keys for cluster bootstrap / calibration grouping.
        for index, row in enumerate(rows):
            row["game"]["date"] = f"{2020 + start // 500}-{(index // 28) % 12 + 1:02d}-{index % 28 + 1:02d}"
            row["game"]["home_team"] = f"HOME-{start + index}"
            row["game"]["away_team"] = f"AWAY-{start + index}"
        return rows

    calibration = records(0, 500)
    holdout = records(500, 500)
    fitted = _fit_conditional_spread_calibration(calibration)
    calibrated = _apply_conditional_spread_calibration(holdout, fitted)

    assert fitted["fit_games"] == 500
    assert fitted["expanded_threshold_observations"] == 2500
    assert len(fitted["margin_bin_fits"]) == 5
    assert len(calibrated) == 2500
    assert all(0.0 < row["calibrated_probability"] < 1.0 for row in calibrated)
    assert {row["margin_bin"] for row in calibrated} == {0, 1, 2, 3, 4}
    diagnostics = _conditional_residual_diagnostics(holdout)
    assert len(diagnostics["by_predicted_margin_quintile"]["bins"]) == 5
    assert len(diagnostics["by_pregame_elo_difference_quintile"]["bins"]) == 5



def test_margin_mean_calibration_shrinks_affine_fit_toward_identity():
    from CBA.backtest import _fit_margin_mean_calibration, _apply_margin_mean_calibration

    records = []
    for i in range(500):
        predicted = -25.0 + i * 0.1
        actual = 3.0 + 0.8 * predicted + ((i % 5) - 2) * 0.05
        records.append({
            "game": {"date": "2022-08-01", "home_team": f"H{i}",
                     "away_team": f"A{i}", "home_score": 100 + actual / 2,
                     "away_score": 100 - actual / 2},
            "margin_pred": predicted,
        })
    fit = _fit_margin_mean_calibration(records, shrinkage=0.50)
    assert abs(fit["slope"] - 0.90) < 0.01
    assert abs(fit["intercept"] - 1.50) < 0.02
    applied = _apply_margin_mean_calibration(records[:2], fit)
    assert applied[0]["margin_pred"] != records[0]["margin_pred"]
    assert records[0]["margin_pred"] == -25.0


def test_conditional_margin_sigma_fit_tracks_larger_residuals_in_high_margin_bins():
    from CBA.backtest import (
        _fit_conditional_margin_sigma,
        _apply_conditional_margin_sigma,
    )

    records = []
    for i in range(500):
        predicted = float(i) / 10.0
        bucket = i // 100
        residual = (1.0 if i % 2 else -1.0) * (3.0 + bucket * 2.0)
        actual = predicted + residual
        records.append({
            "game": {"date": "2022-08-01", "home_team": f"H{i}",
                     "away_team": f"A{i}", "home_score": 100 + actual / 2,
                     "away_score": 100 - actual / 2},
            "margin_pred": predicted,
            "margin_sd": 5.0,
        })
    fit = _fit_conditional_margin_sigma(records, bins=5, shrinkage=0.50)
    assert fit["bin_factors"]["4"]["sigma_multiplier"] > fit["bin_factors"]["0"]["sigma_multiplier"]
    applied = _apply_conditional_margin_sigma(records[-20:], fit)
    assert all(row["margin_sd"] > 5.0 for row in applied)


def test_rolling_margin_mean_sigma_validation_keeps_current_season_out_of_fit():
    from CBA.backtest import _rolling_margin_mean_sigma_validation

    def make_records(start, count, date):
        records = []
        for i in range(count):
            predicted = -20.0 + (i % 400) * 0.1
            residual = 2.0 - 0.15 * predicted + ((i * 7) % 9 - 4) * 0.4
            actual = predicted + residual
            records.append({
                "game": {"date": date, "home_team": f"H{start+i}",
                         "away_team": f"A{start+i}", "home_score": 100 + actual / 2,
                         "away_score": 100 - actual / 2},
                "margin_pred": predicted,
                "margin_sd": 12.0,
                "total_score_pred": 200.0,
                "total_sd": 20.0,
                "home_score_pred": 100 + predicted / 2,
                "away_score_pred": 100 - predicted / 2,
                "elo_diff": predicted * 10,
            })
        return records

    calibration = make_records(0, 500, "2022-08-01")
    holdout = make_records(500, 120, "2023-08-01")
    result = _rolling_margin_mean_sigma_validation(
        calibration, holdout, bins=5, mean_shrinkage=0.50,
        sigma_shrinkage=0.50, simulations=500,
    )
    assert result["aggregate"]["baseline"]["games"] == 120
    assert result["aggregate"]["joint"]["games"] == 120
    assert result["seasons"][0]["fit_games"] == 500
    assert result["seasons"][0]["forecast_games"] == 120
    assert result["market_ats_validation"] == "not_evaluated"
    assert result["production_integration"] == "not_attempted_candidate_only"



def test_margin_mean_recency_validation_uses_prior_season_windows_only():
    from CBA.backtest import _rolling_margin_mean_recency_validation

    def make_records(start, count, date, bias):
        rows = []
        for i in range(count):
            predicted = -20.0 + (i % 300) * 0.12
            actual = bias + 0.88 * predicted + ((i * 11) % 7 - 3) * 0.5
            rows.append({
                "game": {"date": date, "home_team": f"H{start+i}",
                         "away_team": f"A{start+i}", "home_score": 100 + actual / 2,
                         "away_score": 100 - actual / 2},
                "margin_pred": predicted,
                "margin_sd": 12.0,
                "total_score_pred": 200.0,
                "total_sd": 20.0,
                "home_score_pred": 100 + predicted / 2,
                "away_score_pred": 100 - predicted / 2,
            })
        return rows

    calibration = (
        make_records(0, 300, "2021-08-01", -2.0)
        + make_records(300, 300, "2022-08-01", 1.0)
    )
    holdout = (
        make_records(600, 120, "2023-08-01", 2.0)
        + make_records(720, 120, "2024-08-01", -1.0)
    )
    result = _rolling_margin_mean_recency_validation(
        calibration, holdout, shrinkage=0.50, simulations=300
    )
    windows = result["seasons"][0]["fit_windows"]
    assert windows["all_history"]["fit_games"] == 600
    assert windows["last_two_seasons"]["fit_games"] == 600
    assert windows["last_one_season"]["fit_games"] == 300
    assert result["aggregate"]["last_one_season"]["games"] == 240
    assert result["paired_bootstrap_3000"]["last_two_seasons"]["margin_mae_delta"]["games"] == 240
    policy = result["adaptive_prior_season_selection_policy"]["seasons"]
    assert policy[0]["selected_window"] == "baseline"
    prior_metrics = result["seasons"][0]["metrics"]
    expected = min(
        ("baseline", "all_history", "last_two_seasons", "last_one_season"),
        key=lambda name: prior_metrics[name]["margin_gaussian_nll"],
    )
    if expected == "last_one_season" and result["seasons"][1]["fit_windows"]["last_one_season"]["fallback_to_all_history"]:
        expected = "last_two_seasons"
    assert policy[1]["selected_window"] == expected
    assert policy[1]["selection_based_on_previous_season"] == "2023-24"
    assert result["market_ats_validation"] == "not_evaluated"
