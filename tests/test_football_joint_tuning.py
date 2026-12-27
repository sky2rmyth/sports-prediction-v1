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
