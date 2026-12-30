import unittest

from FOOTBALL.tune import _score_loss


class FootballJointTuningTests(unittest.TestCase):
    def test_exact_score_log_loss_prefers_higher_actual_score_probability(self):
        good = {
            "home_score": 2, "away_score": 1,
            "score_matrix": [[0.1, 0.05, 0.02], [0.1, 0.1, 0.03], [0.05, 0.4, 0.15]],
        }
        bad = {
            "home_score": 2, "away_score": 1,
            "score_matrix": [[0.4, 0.1, 0.05], [0.2, 0.1, 0.05], [0.05, 0.03, 0.02]],
        }
        self.assertLess(_score_loss([good])["log_loss"], _score_loss([bad])["log_loss"])

    def test_reports_coverage_and_skips_scores_outside_matrix(self):
        rows = [
            {"home_score": 1, "away_score": 0, "score_matrix": [[0.2, 0.1], [0.4, 0.3]]},
            {"home_score": 4, "away_score": 0, "score_matrix": [[0.2, 0.1], [0.4, 0.3]]},
        ]
        result = _score_loss(rows)
        self.assertEqual(result["games"], 1)
        self.assertEqual(result["coverage"], 0.5)


if __name__ == "__main__":
    unittest.main()



def test_negative_binomial_candidate_increases_high_score_tail_mass():
    from FOOTBALL.model import FootballPregameModel

    poisson = FootballPregameModel(max_goals=12)
    overdispersed = FootballPregameModel(max_goals=12, goal_dispersion=10.0)
    poisson_matrix = poisson._score_matrix(1.8, 1.5)
    nb_matrix = overdispersed._score_matrix(1.8, 1.5)
    poisson_tail = sum(poisson_matrix[i][j] for i in range(5, 13) for j in range(13))
    nb_tail = sum(nb_matrix[i][j] for i in range(5, 13) for j in range(13))
    assert nb_tail > poisson_tail
    assert abs(sum(map(sum, nb_matrix)) - 1.0) < 1e-9


def test_poisson_default_remains_backward_compatible():
    from FOOTBALL.model import FootballPregameModel

    model = FootballPregameModel()
    assert model.goal_dispersion is None
    matrix = model._score_matrix(1.42, 1.16)
    assert abs(sum(map(sum, matrix)) - 1.0) < 1e-9


def test_total_goals_log_loss_uses_sum_marginal_not_exact_score_probability():
    from FOOTBALL.tune import _total_loss

    # Both rows assign the same probability to the exact score (2-1), but
    # the first matrix assigns much more probability to the actual total of 3.
    good = {
        "home_score": 2, "away_score": 1,
        "score_matrix": [
            [0.01, 0.01, 0.01],
            [0.01, 0.02, 0.01],
            [0.01, 0.01, 0.20],
        ],
    }
    bad = {
        "home_score": 2, "away_score": 1,
        "score_matrix": [
            [0.20, 0.01, 0.01],
            [0.01, 0.02, 0.01],
            [0.01, 0.01, 0.20],
        ],
    }
    # Change only the scoreline allocation at total=2 vs total=3:
    good["score_matrix"][0][2] = 0.20
    good["score_matrix"][2][0] = 0.01
    bad["score_matrix"][0][2] = 0.01
    bad["score_matrix"][2][0] = 0.01
    assert _total_loss([good])["log_loss"] < _total_loss([bad])["log_loss"]


def test_total_goals_log_loss_reports_coverage_for_scores_outside_matrix():
    from FOOTBALL.tune import _total_loss

    rows = [
        {"home_score": 1, "away_score": 1, "score_matrix": [[0.25, 0.25], [0.25, 0.25]]},
        {"home_score": 5, "away_score": 0, "score_matrix": [[0.25, 0.25], [0.25, 0.25]]},
    ]
    result = _total_loss(rows)
    assert result["games"] == 1
    assert result["coverage"] == 0.5
