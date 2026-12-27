"""Tests for handicap provenance on the real prediction-request runner."""
import unittest

from SHARED.run_prediction_request import validate_request_market


def basketball_request():
    return {
        "sport": "NBA",
        "home_team": "Boston Celtics",
        "away_team": "New York Knicks",
        "home_spread": -4.5,
        "source_raw_home_line": -4.5,
        "source_line_convention": "home_signed",
        "company_home_lines": [-4.5, -4.0, -5.0],
        "markets": {"current": {"home_spread": -4.5}},
    }


class PredictionRequestMarketTests(unittest.TestCase):
    def test_real_request_path_requires_source_provenance(self):
        request = basketball_request()
        request.pop("source_raw_home_line")
        with self.assertRaisesRegex(ValueError, "MARKET_PROVENANCE_REQUIRED"):
            validate_request_market(request, "NBA")

    def test_real_request_path_requires_company_consensus(self):
        request = basketball_request()
        request.pop("company_home_lines")
        with self.assertRaisesRegex(ValueError, "COMPANY_CONSENSUS_REQUIRED"):
            validate_request_market(request, "CBA")

    def test_real_request_path_rejects_page_line_mismatch(self):
        request = basketball_request()
        request["markets"]["current"]["home_spread"] = 4.5
        with self.assertRaisesRegex(ValueError, "PAGE_MARKET_LINE_MISMATCH"):
            validate_request_market(request, "NBA")

    def test_real_request_path_rejects_source_sign_mismatch(self):
        request = basketball_request()
        request["source_raw_home_line"] = 4.5
        with self.assertRaisesRegex(ValueError, "HOME_HANDICAP_DIRECTION_MISMATCH"):
            validate_request_market(request, "NBA")

    def test_real_request_path_accepts_canonicalized_football_lines(self):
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
        report = validate_request_market(request, "FOOTBALL")
        self.assertFalse(report["publish_blocked"])
        self.assertEqual(report["market_checks"][0]["normalized_home_signed_line"], -0.5)

    def test_no_handicap_market_does_not_require_handicap_provenance(self):
        request = {
            "sport": "NBA",
            "home_team": "Boston Celtics",
            "away_team": "New York Knicks",
            "total_line": 220.5,
            "markets": {"current": {"total": 220.5}},
        }
        self.assertIsNone(validate_request_market(request, "NBA"))


if __name__ == "__main__":
    unittest.main()
