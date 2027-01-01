from __future__ import annotations

from FOOTBALL.model import FootballPregameModel


def _marginals(matrix):
    n = len(matrix)
    return {
        "home_win": sum(matrix[i][j] for i in range(n) for j in range(n) if i > j),
        "draw": sum(matrix[i][i] for i in range(n)),
        "away_win": sum(matrix[i][j] for i in range(n) for j in range(n) if i < j),
    }


def test_all_football_markets_share_the_calibrated_joint_score_matrix():
    model = FootballPregameModel(probability_temperature=1.18)
    result = model.predict(
        "Home FC", "Away FC", asian_handicap_home=-0.75,
        total_line=3.25, simulations=2000, seed=20261227,
    )
    matrix = result["score_matrix"]
    assert abs(sum(map(sum, matrix)) - 1.0) < 1e-12
    marginal = _marginals(matrix)
    diagnostics = result["probability_diagnostics"]
    empirical = diagnostics["monte_carlo_empirical"]
    for key, value in marginal.items():
        assert abs(result["probabilities"][key] - empirical["one_x_two"][key]) < 1e-12
        assert abs(result["probabilities_exact_score_matrix"][key] - value) < 1e-12
        assert abs(diagnostics["analytic_reference"]["one_x_two"][key] - value) < 1e-12
    assert result["score_matrix_calibration"]["applied_before_all_market_marginals"] is True
    assert abs(sum(result["markets"]["asian_handicap_home"][k] for k in (
        "full_win", "half_win", "push", "half_loss", "full_loss"
    )) - 1.0) < 1e-12
    over = result["markets"]["total"]["over"]
    under = result["markets"]["total"]["under"]
    assert abs(sum(over.values()) - 1.0) < 1e-12
    assert abs(sum(under.values()) - 1.0) < 1e-12
    assert under["full_win"] == over["full_loss"]
    assert under["half_win"] == over["half_loss"]
    assert under["push"] == over["push"]
    assert under["half_loss"] == over["half_win"]
    assert under["full_loss"] == over["full_win"]
    assert diagnostics["final_probability_source"] == "monte_carlo_empirical"
    for key, value in empirical["asian_handicap_home"].items():
        assert result["markets"]["asian_handicap_home"][key] == value
    for key, value in empirical["total_over"].items():
        assert result["markets"]["total"][key] == value
    assert abs(sum(empirical["one_x_two"].values()) - 1.0) < 1e-12
    assert abs(sum(empirical["asian_handicap_home"].values()) - 1.0) < 1e-12
    assert abs(sum(empirical["total_over"].values()) - 1.0) < 1e-12
    assert abs(sum(empirical["total_under"].values()) - 1.0) < 1e-12
    assert set(diagnostics["absolute_delta"]["one_x_two"]) == {"home_win", "draw", "away_win"}
    assert all(value >= 0.0 for value in diagnostics["absolute_delta"]["total_over"].values())


def test_identity_temperature_preserves_score_matrix_probabilities():
    model = FootballPregameModel(probability_temperature=1.0)
    result = model.predict(
        "Home FC", "Away FC", asian_handicap_home=-0.5,
        total_line=2.5, simulations=1000, seed=17,
    )
    assert result["score_matrix_calibration"]["temperature"] == 1.0
    assert result["probability_diagnostics"]["monte_carlo_empirical"] is not None
    assert abs(sum(map(sum, result["score_matrix"])) - 1.0) < 1e-12
    for key, value in _marginals(result["score_matrix"]).items():
        assert abs(result["probability_diagnostics"]["analytic_reference"]["one_x_two"][key] - value) < 1e-12


def test_predict_loader_uses_eligible_1x2_temperature_for_joint_matrix(tmp_path, monkeypatch):
    import json
    import pickle
    import FOOTBALL.predict as runner

    model_path = tmp_path / "football.pkl"
    model = FootballPregameModel(trained_games=120)
    with model_path.open("wb") as stream:
        pickle.dump(model, stream)
    production = tmp_path / "production.json"
    research = tmp_path / "research.json"
    production.write_text(json.dumps({
        "schema_version": 3,
        "football_1x2": {"temperature": 1.12, "samples": 40},
    }), encoding="utf-8")
    research.write_text(json.dumps({
        "schema_version": 2,
        "football_1x2": {"temperature": 1.08, "samples": 10,
                         "validation_samples": 6, "validation_status": "PASSED",
                         "baseline_brier": 0.60, "candidate_brier": 0.59,
                         "baseline_log_loss": 1.00, "candidate_log_loss": 0.99},
    }), encoding="utf-8")
    monkeypatch.setattr(runner, "DEFAULT_ARTIFACT", production)
    monkeypatch.setattr(runner, "RESEARCH_ARTIFACT", research)

    loaded = runner.load_model(model_path)
    expected = 1.0 + (1.08 - 1.0) * 10 / 30
    assert abs(loaded.probability_temperature - expected) < 1e-12



def test_outcome_region_bias_reweights_one_joint_matrix_for_all_markets():
    baseline = FootballPregameModel(probability_temperature=1.0)
    candidate = FootballPregameModel(
        probability_temperature=1.0,
        result_home_bias=0.08,
        result_draw_bias=0.12,
    )
    base = baseline.predict(
        "Home FC", "Away FC", asian_handicap_home=-0.25,
        total_line=2.5, simulations=1000, seed=23,
    )
    adjusted = candidate.predict(
        "Home FC", "Away FC", asian_handicap_home=-0.25,
        total_line=2.5, simulations=1000, seed=23,
    )
    assert adjusted["probabilities"]["home_win"] > base["probabilities"]["home_win"]
    assert adjusted["probabilities"]["draw"] > base["probabilities"]["draw"]
    assert abs(sum(map(sum, adjusted["score_matrix"])) - 1.0) < 1e-12
    matrix = adjusted["score_matrix"]
    home = sum(matrix[i][j] for i in range(len(matrix)) for j in range(len(matrix)) if i > j)
    draw = sum(matrix[i][i] for i in range(len(matrix)))
    away = sum(matrix[i][j] for i in range(len(matrix)) for j in range(len(matrix)) if i < j)
    reference = adjusted["probability_diagnostics"]["analytic_reference"]["one_x_two"]
    assert abs(reference["home_win"] - home) < 1e-12
    assert abs(reference["draw"] - draw) < 1e-12
    assert abs(reference["away_win"] - away) < 1e-12
    assert abs(sum(adjusted["markets"]["asian_handicap_home"][k] for k in (
        "full_win", "half_win", "push", "half_loss", "full_loss"
    )) - 1.0) < 1e-12
    assert abs(sum(adjusted["markets"]["total"][k] for k in (
        "full_win", "half_win", "push", "half_loss", "full_loss"
    )) - 1.0) < 1e-12
    assert adjusted["score_matrix_calibration"]["outcome_region_log_weights"] == {
        "home_win": 0.08, "draw": 0.12, "away_win": 0.0
    }
