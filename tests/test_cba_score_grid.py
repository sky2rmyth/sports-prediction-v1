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
