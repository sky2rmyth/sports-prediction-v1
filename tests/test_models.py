import pytest
from NBA.model import NBAPregameModel
from CBA.model import CBAPregameModel
from FOOTBALL.model import FootballPregameModel, _settlement_bucket


def basketball_games():
    return [
        {"date": f"2026-01-{day:02d}", "home_team": "A", "away_team": "B",
         "home_score": 110 + day % 3, "away_score": 101 + day % 2}
        for day in range(1, 16)
    ]


def football_games():
    scores = [(2, 0), (1, 1), (0, 1), (3, 1), (1, 0), (0, 0),
              (2, 2), (1, 2), (2, 1), (0, 0), (1, 0), (2, 0)]
    return [
        {"date": f"2026-02-{i:02d}", "home_team": "Home", "away_team": "Away",
         "home_score": score[0], "away_score": score[1]}
        for i, score in enumerate(scores, 1)
    ]


def test_nba_probabilities_and_markets_are_bounded():
    model = NBAPregameModel().fit(basketball_games())
    out = model.predict("A", "B", home_spread=-3.5, total_line=220.5, simulations=3000)
    assert abs(sum(out["probabilities"].values()) - 1) < 1e-9
    assert 0 <= out["markets"]["home_handicap"]["home_cover"] <= 1
    assert 0 <= out["markets"]["total"]["over"] <= 1
    assert out["sport"] == "NBA"


def test_cba_engine_is_separately_initialized_and_predicts():
    nba = NBAPregameModel().fit(basketball_games())
    cba = CBAPregameModel().fit(basketball_games())
    assert nba.teams is not cba.teams
    assert cba.league_points != nba.league_points
    out = cba.predict("A", "B", home_spread=2.5, total_line=200.5, simulations=3000)
    assert abs(sum(out["probabilities"].values()) - 1) < 1e-9
    assert out["sport"] == "CBA"


def test_football_score_matrix_and_1x2_sum_to_one():
    model = FootballPregameModel().fit(football_games())
    out = model.predict("Home", "Away", asian_handicap_home=-0.25,
                        total_line=2.25, simulations=5000)
    assert abs(sum(out["probabilities"].values()) - 1) < 1e-9
    assert abs(sum(map(sum, out["score_matrix"])) - 1) < 1e-5
    assert abs(sum(out["markets"]["asian_handicap_home"][k]
                   for k in ("full_win", "half_win", "push", "half_loss", "full_loss")) - 1) < 1e-9
    assert abs(sum(out["markets"]["total"][k]
                   for k in ("full_win", "half_win", "push", "half_loss", "full_loss")) - 1) < 1e-9


def test_asian_quarter_line_settlement():
    assert _settlement_bucket(1, -0.75) == "half_win"
    assert _settlement_bucket(0, -0.25) == "half_loss"
    assert _settlement_bucket(0, 0.0) == "push"
    assert _settlement_bucket(1, 0.0) == "full_win"
    # Over 2.25: exactly two goals loses half and pushes half.
    assert _settlement_bucket(2, -2.25) == "half_loss"
    # Over 2.75: exactly three goals wins half and pushes half.
    assert _settlement_bucket(3, -2.75) == "half_win"


def test_predictions_are_deterministic_for_fixed_seed():
    model = NBAPregameModel().fit(basketball_games())
    a = model.predict("A", "B", simulations=3000, seed=77)
    b = model.predict("A", "B", simulations=3000, seed=77)
    assert a == b


def test_football_league_goal_baseline_does_not_chase_single_match_score():
    model = FootballPregameModel()
    model.fit([{
        "date": "2026-03-01", "home_team": "A", "away_team": "B",
        "home_score": 4, "away_score": 3,
    }])
    assert 1.4 < model.league_home_goals < 1.5
    assert 1.1 < model.league_away_goals < 1.2
    assert model.baseline_games == 101


def test_nba_market_probabilities_are_monte_carlo_empirical_and_seeded():
    model = NBAPregameModel().fit(basketball_games())
    a = model.predict("A", "B", home_spread=-3.5, total_line=220.5,
                      simulations=3000, seed=1)
    b = model.predict("A", "B", home_spread=-3.5, total_line=220.5,
                      simulations=3000, seed=999)
    assert a["simulation"]["iterations"] == 3000
    assert a["simulation"]["method"] == "monte_carlo_scoreline_and_empirical_market_probabilities"
    assert a["simulation"]["probability_source"] == "monte_carlo_empirical"
    assert a["probabilities"]["home_win"] == a["simulation"]["monte_carlo_empirical"]["home_win"]
    assert a["markets"]["home_handicap"]["home_cover"] == a["simulation"]["monte_carlo_empirical"]["home_cover"]
    assert a["markets"]["total"]["over"] == a["simulation"]["monte_carlo_empirical"]["over"]
    assert a["probability_diagnostics"]["final_probability_source"] == "monte_carlo_empirical"
    exact = model.predict("A", "B", home_spread=-3.5, total_line=220.5,
                           exact_probabilities=True)
    assert exact["simulation"]["probability_source"] == "analytic_normal_marginals_exact_backtest"
    assert abs(exact["probabilities"]["home_win"] - a["probabilities"]["home_win"]) < 0.03
    assert abs(exact["markets"]["home_handicap"]["home_cover"] - a["markets"]["home_handicap"]["home_cover"]) < 0.03
    assert abs(exact["markets"]["total"]["over"] - a["markets"]["total"]["over"]) < 0.03
    assert a["simulation"]["monte_carlo_empirical"] != b["simulation"]["monte_carlo_empirical"]
    assert a["simulation"]["seed"] == 1
    assert b["simulation"]["seed"] == 999


def test_football_exact_only_computes_market_settlements_without_sampling():
    model = FootballPregameModel().fit(football_games())
    out = model.predict("Home", "Away", asian_handicap_home=-0.75,
                        total_line=2.25, simulations=1000, exact_only=True)
    buckets = ("full_win", "half_win", "push", "half_loss", "full_loss")
    assert out["simulation"]["iterations"] == 0
    assert abs(sum(out["markets"]["asian_handicap_home"][k] for k in buckets) - 1.0) < 1e-9
    assert abs(sum(out["markets"]["total"][k] for k in buckets) - 1.0) < 1e-9
    assert out["probability_diagnostics"]["final_probability_source"] == "exact_score_matrix_for_temporal_tuning"
    assert out["markets"]["asian_handicap_home"] == model.predict(
        "Home", "Away", asian_handicap_home=-0.75, total_line=2.25,
        simulations=3000, seed=123, exact_only=True
    )["markets"]["asian_handicap_home"]
    assert out["markets"]["total"] == model.predict(
        "Home", "Away", asian_handicap_home=-0.75, total_line=2.25,
        simulations=3000, seed=456, exact_only=True
    )["markets"]["total"]


def test_nba_elo_factor_changes_margin_projection():
    model = NBAPregameModel().fit(basketball_games())
    before = model.predict("A", "B", exact_probabilities=True)["projected_home_margin"]
    model.elo_margin_factor = 0.03
    after = model.predict("A", "B", exact_probabilities=True)["projected_home_margin"]
    assert after > before


def test_cba_market_probabilities_are_monte_carlo_and_seeded():
    model = CBAPregameModel().fit(basketball_games())
    a = model.predict("A", "B", home_spread=-2.5, total_line=205.5,
                      simulations=3000, seed=11)
    b = model.predict("A", "B", home_spread=-2.5, total_line=205.5,
                      simulations=3000, seed=22)
    assert a["simulation"]["iterations"] == 3000
    assert a["simulation"]["method"] == "monte_carlo_joint_normal_margin_total"
    assert a["markets"]["home_handicap"]["home_cover"] == a["simulation"]["monte_carlo_empirical"]["home_cover"]
    assert a["markets"]["total"]["over"] == pytest.approx(
        0.5 + 0.5 * (a["simulation"]["monte_carlo_empirical"]["over"] - 0.5)
    )
    assert a["probabilities"]["home_win"] == a["simulation"]["monte_carlo_empirical"]["home_win"]
    # Different seeds may change empirical frequencies; simulation is authoritative.
    assert a["simulation"]["probability_source"] == "monte_carlo_empirical"
    assert a["simulation"]["monte_carlo_empirical"]["home_win"] == (
        a["simulation"]["counts"]["home_win"] / 3000
    )
    assert a["simulation"]["seed"] == 11
    assert b["simulation"]["seed"] == 22



def test_nba_score_parameter_search_scores_residual_alpha_by_distribution_quality():
    from NBA.backtest import _select_score_parameters

    games = []
    for day in range(1, 41):
        home_score = 104 + (day % 7) * 3 + (8 if day % 5 == 0 else 0)
        away_score = 99 + (day % 6) * 2
        games.append({
            "date": f"2026-03-{day:02d}",
            "home_team": "A" if day % 2 else "B",
            "away_team": "B" if day % 2 else "A",
            "home_score": home_score,
            "away_score": away_score,
        })
    selected, grid = _select_score_parameters(games[:20], games[20:], 0.015)
    assert len(grid) == 27
    assert all("margin_total_marginal_nll" in row for row in grid)
    # residual_alpha must now be evaluated on an uncertainty-sensitive objective;
    # score MAE alone cannot distinguish its three values.
    groups = {}
    for row in grid:
        key = (row["parameters"]["ewma_alpha"], row["parameters"]["home_advantage"])
        groups.setdefault(key, set()).add(row["margin_total_marginal_nll"])
    assert any(len(values) > 1 for values in groups.values())
    assert selected in grid


def test_cba_residual_alpha_selection_uses_chronological_distribution_quality():
    from CBA.backtest import _select_residual_alpha

    games = []
    for day in range(1, 61):
        shock = 16 if day % 9 == 0 else (-11 if day % 7 == 0 else 0)
        games.append({
            "date": f"2026-{1 + (day-1)//28:02d}-{1 + (day-1)%28:02d}",
            "home_team": "A" if day % 2 else "B",
            "away_team": "B" if day % 2 else "A",
            "home_score": 100 + (day % 5) * 3 + shock,
            "away_score": 96 + (day % 4) * 2 - shock // 2,
        })
    mean_params = {
        "league_points": 101.0,
        "ewma_alpha": 0.22,
        "home_advantage": 2.8,
        "elo_margin_factor": 0.021,
    }
    selected, grid, baseline = _select_residual_alpha(
        games[:35], games[35:], mean_params
    )
    assert len(grid) == 9
    assert selected in grid
    assert baseline["parameters"]["residual_alpha"] == 0.10
    assert all("joint_margin_total_gaussian_nll" in row for row in grid)
    assert all("within_1_96_sd" in row["total"] for row in grid)



def test_basketball_global_score_bias_learns_recent_low_scoring_residuals():
    games = [
        {"date": f"2026-12-{day:02d}", "home_team": "A", "away_team": "B",
         "home_score": 90, "away_score": 88}
        for day in range(1, 5)
    ]
    nba = NBAPregameModel(score_bias_alpha=0.10).fit(games)
    cba = CBAPregameModel(score_bias_alpha=0.10).fit(games)
    assert nba.score_bias < 0
    assert cba.score_bias < 0
    nba_out = nba.predict("A", "B", exact_probabilities=True)
    cba_out = cba.predict("A", "B", exact_probabilities=True)
    assert nba_out["projected_total"] < 226.0
    assert cba_out["projected_total"] < 202.0


def test_cba_total_probability_shrinkage_reduces_extreme_confidence():
    raw = CBAPregameModel(total_probability_shrinkage=1.0)
    damped = CBAPregameModel(total_probability_shrinkage=0.5)
    raw_p = raw.predict("A", "B", total_line=180.0,
                        exact_probabilities=True)["markets"]["total"]["over"]
    damped_p = damped.predict("A", "B", total_line=180.0,
                              exact_probabilities=True)["markets"]["total"]["over"]
    assert abs(damped_p - 0.5) < abs(raw_p - 0.5)
    restored = CBAPregameModel.from_dict(damped.to_dict())
    assert restored.total_probability_shrinkage == 0.5
    assert restored.score_bias == damped.score_bias



def test_cba_default_training_parameters_match_validated_production_selection():
    model = CBAPregameModel()
    assert model.residual_alpha == 0.02
    assert model.elo_margin_factor == 0.021


def test_football_default_parameters_match_chronological_tuning_selection():
    model = FootballPregameModel()
    assert model.ewma_alpha == 0.08
    assert model.home_advantage_log == 0.04
    assert model.dc_rho == -0.03
    assert model.goal_dispersion is None
    assert model.probability_temperature == 0.9


def test_cba_winner_platt_calibration_is_monotonic_and_reduces_synthetic_miscalibration():
    from CBA.backtest import _apply_winner_platt_scaler, _fit_winner_platt_scaler

    probabilities = sorted([0.10 + 0.08 * i for i in range(10)] * 20)
    outcomes = [int(p >= 0.45) for p in probabilities]
    calibration = _fit_winner_platt_scaler(probabilities, outcomes)
    adjusted = _apply_winner_platt_scaler(probabilities, calibration)

    assert calibration["method"] == "platt_logit"
    assert calibration["fit_games"] == len(outcomes)
    assert calibration["slope"] > 0
    assert all(0 < p < 1 for p in adjusted)
    assert adjusted == sorted(adjusted)
    assert sum((p-y)**2 for p, y in zip(adjusted, outcomes)) < sum(
        (p-y)**2 for p, y in zip(probabilities, outcomes)
    )


def test_cba_winner_platt_calibration_rejects_invalid_training_data():
    from CBA.backtest import _fit_winner_platt_scaler

    try:
        _fit_winner_platt_scaler([0.5] * 99, [0, 1] * 49 + [0])
    except ValueError as exc:
        assert "at least 100" in str(exc)
    else:
        raise AssertionError("expected minimum sample validation")


def test_cba_rolling_winner_calibration_uses_only_prior_seasons():
    from CBA.backtest import _rolling_winner_calibration

    calibration = [
        {"game": {"date": f"2022-01-{i:03d}", "home_team": "H", "away_team": "A"},
         "model": 0.35 + (i % 10) * 0.03, "actual": int(i % 10 >= 5)}
        for i in range(1, 121)
    ]
    test = []
    for year in ("2023", "2024"):
        for i in range(1, 41):
            test.append({
                "game": {"date": f"{year}-01-{i:03d}", "home_team": "H", "away_team": "A"},
                "model": 0.35 + (i % 10) * 0.03,
                "actual": int(i % 10 >= 5),
            })
    calibrated, fits, history = _rolling_winner_calibration(calibration, test)

    assert len(calibrated) == 80
    assert [row["forecast_year"] for row in fits] == ["2023", "2024"]
    assert fits[0]["history_end_date"] == "2022-01-120"
    assert fits[1]["history_end_date"] == "2023-01-040"
    assert len(history) == 200
    assert all(0 < row["model"] < 1 for row in calibrated)


def test_cba_residual_shape_diagnostics_report_holdout_only_statistics():
    from CBA.backtest import _residual_shape_metrics

    records = []
    for i in range(20):
        actual_total = 190 + i
        actual_margin = i - 10
        records.append({
            "game": {"home_score": (actual_total + actual_margin) / 2,
                     "away_score": (actual_total - actual_margin) / 2},
            "total_score_pred": 190.0,
            "margin_pred": 0.0,
        })
    result = _residual_shape_metrics(records, bucket_count=4)

    assert result["games"] == 20
    assert result["total_residual"]["mean"] == 9.5
    assert result["margin_residual"]["mean"] == -0.5
    assert len(result["by_predicted_total_decile"]) == 4
    assert len(result["by_predicted_margin_decile"]) == 4
    assert "no parameter is fitted" in result["interpretation"]
