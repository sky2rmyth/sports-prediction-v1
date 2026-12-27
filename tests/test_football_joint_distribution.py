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
    for key, value in marginal.items():
        assert abs(result["probabilities"][key] - value) < 1e-12
        assert abs(result["probabilities_exact_score_matrix"][key] - value) < 1e-12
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


def test_identity_temperature_preserves_score_matrix_probabilities():
    model = FootballPregameModel(probability_temperature=1.0)
    result = model.predict(
        "Home FC", "Away FC", asian_handicap_home=-0.5,
        total_line=2.5, simulations=1000, seed=17,
    )
    assert result["score_matrix_calibration"]["temperature"] == 1.0
    assert abs(sum(map(sum, result["score_matrix"])) - 1.0) < 1e-12
    for key, value in _marginals(result["score_matrix"]).items():
        assert abs(result["probabilities"][key] - value) < 1e-12
