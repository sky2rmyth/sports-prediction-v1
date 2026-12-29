"""Regression tests for fail-closed handicap provenance in the production runner."""
import unittest

from SHARED.run_prediction_request import _validate_request_handicap_provenance


def basketball_request():
    return {
        "sport": "NBA",
        "home_team": "Lakers",
        "away_team": "Grizzlies",
        "home_spread": -2.5,
        "source_raw_home_line": 2.5,
        "source_line_convention": "favorite_signed",
        "company_home_lines": [-2.5, -2.0, -2.5],
        "markets": {"current": {"home_spread": -2.5}},
    }


class PredictionRequestProvenanceTests(unittest.TestCase):
    def test_favorite_signed_source_is_normalized_before_model_input(self):
        report = _validate_request_handicap_provenance(basketball_request())
        self.assertFalse(report["publish_blocked"])
        self.assertEqual(report["market_checks"][0]["normalized_home_signed_line"], -2.5)
        self.assertEqual(report["market_checks"][1]["company_count"], 3)

    def test_mismatched_source_sign_is_rejected(self):
        request = basketball_request()
        request["home_spread"] = 3.5
        request["markets"]["current"]["home_spread"] = 3.5
        with self.assertRaisesRegex(ValueError, "HOME_HANDICAP_DIRECTION_MISMATCH"):
            _validate_request_handicap_provenance(request)

    def test_missing_provenance_fails_closed(self):
        request = basketball_request()
        request.pop("source_raw_home_line")
        with self.assertRaisesRegex(ValueError, "MARKET_PROVENANCE_REQUIRED"):
            _validate_request_handicap_provenance(request)

    def test_missing_company_consensus_fails_closed(self):
        request = basketball_request()
        request.pop("company_home_lines")
        with self.assertRaisesRegex(ValueError, "COMPANY_CONSENSUS_REQUIRED"):
            _validate_request_handicap_provenance(request)

    def test_page_line_mismatch_is_rejected(self):
        request = basketball_request()
        request["markets"]["current"]["home_spread"] = 4.5
        with self.assertRaisesRegex(ValueError, "PAGE_MARKET_LINE_MISMATCH"):
            _validate_request_handicap_provenance(request)

    def test_quarter_point_page_line_mismatch_is_rejected(self):
        request = basketball_request()
        request["home_spread"] = -2.5
        request["source_raw_home_line"] = 2.5
        request["markets"]["current"]["home_spread"] = -2.25
        with self.assertRaisesRegex(ValueError, "PAGE_MARKET_LINE_MISMATCH"):
            _validate_request_handicap_provenance(request)

    def test_football_favorite_signed_line_is_canonicalized(self):
        request = {
            "sport": "FOOTBALL",
            "home_team": "Arsenal",
            "away_team": "Chelsea",
            "asian_handicap_home": -0.5,
            "source_raw_home_line": 0.5,
            "source_line_convention": "favorite_signed",
            "company_home_lines": [-0.5, -0.25, -0.5],
            "markets": {"current": {"asian_handicap_home": -0.5}},
        }
        report = _validate_request_handicap_provenance(request)
        self.assertFalse(report["publish_blocked"])
        self.assertEqual(report["market_checks"][0]["normalized_home_signed_line"], -0.5)

    def test_no_handicap_market_does_not_require_provenance(self):
        request = {"sport": "NBA", "home_team": "A", "away_team": "B", "total_line": 220.5}
        self.assertIsNone(_validate_request_handicap_provenance(request))


if __name__ == "__main__":
    unittest.main()
