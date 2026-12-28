"""Regression tests for mandatory pregame handicap-line provenance."""
import unittest

from SHARED.run_prediction_request import _validate_request_handicap_provenance


class PredictionRequestProvenanceTests(unittest.TestCase):
    def test_favorite_signed_source_is_normalized_before_model_input(self):
        request = {
            "sport": "NBA",
            "home_team": "Lakers",
            "away_team": "Grizzlies",
            "home_spread": -2.5,
            "markets": {
                "current": {"home_spread": -2.5},
                "line_provenance": {
                    "home_spread": {
                        "raw": 2.5,
                        "source_convention": "favorite_signed",
                        "normalized_home_signed": -2.5,
                    }
                },
            },
        }
        report = _validate_request_handicap_provenance(request)
        self.assertEqual(report["status"], "VALID")
        self.assertTrue(report["conversion"]["validated"])

    def test_mismatched_line_direction_is_rejected(self):
        request = {
            "sport": "CBA",
            "home_team": "Jiangsu",
            "away_team": "Guangzhou",
            "home_spread": 3.5,
            "markets": {
                "current": {"home_spread": 3.5},
                "line_provenance": {
                    "home_spread": {
                        "raw": 3.5,
                        "source_convention": "favorite_signed",
                        "normalized_home_signed": 3.5,
                    }
                },
            },
        }
        with self.assertRaisesRegex(ValueError, "HOME_HANDICAP_DIRECTION_MISMATCH"):
            _validate_request_handicap_provenance(request)

    def test_missing_provenance_fails_closed(self):
        request = {
            "sport": "FOOTBALL",
            "home_team": "Home",
            "away_team": "Away",
            "asian_handicap_home": -0.25,
            "markets": {"current": {"asian_handicap_home": -0.25}},
        }
        with self.assertRaisesRegex(ValueError, "HANDICAP_LINE_PROVENANCE_REQUIRED"):
            _validate_request_handicap_provenance(request)


if __name__ == "__main__":
    unittest.main()
