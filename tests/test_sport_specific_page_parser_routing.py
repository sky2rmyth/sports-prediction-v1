import unittest
from pathlib import Path

from SHARED.run_prediction_request import normalize_page_capture_for_sport


class SportSpecificPageParserRoutingTests(unittest.TestCase):
    def test_nba_raw_html_is_rejected_instead_of_using_football_parser(self):
        with self.assertRaisesRegex(ValueError, "NBA raw HTML parser is not implemented"):
            normalize_page_capture_for_sport("NBA", {
                "source_url": "https://nba.titan007.com/analysis/729031.htm",
                "raw_excerpt": "<html>basketball market page</html>",
            })

    def test_nba_normalized_market_capture_uses_nba_direction_validator(self):
        capture = {
            "sport": "nba",
            "source_url": "https://nba.titan007.com/analysis/729031.htm",
            "raw_excerpt": "browser text capture; raw HTML unavailable",
            "direction_audit": {
                "convention": "home_spread added to home score; negative means home team gives points",
                "page_header": "公司 / 主队 / 让分 / 客队",
            },
            "markets": [{
                "market": "spread", "source_company": "BookA",
                "timing": "live", "line": -2.5, "raw_line": 2.5,
                "home_odds": 1.91, "away_odds": 1.91,
                "direction_verified": True,
                "source_row": ["BookA", "即时", "0.91", "2.5", "0.91",
                               "0.90", "220.5", "0.90"],
            }],
        }
        normalized = normalize_page_capture_for_sport("NBA", capture)
        spread = next(row for row in normalized["markets"] if row["market"] == "spread")
        self.assertTrue(spread["direction_verified"])
        self.assertEqual(spread["line"], -2.5)
        self.assertEqual(normalized["parser_provenance"]["parser"],
                         "titan007_nba_structured_capture_v1")

    def test_football_raw_html_uses_football_parser_even_with_corroboration_rows(self):
        fixture = Path(__file__).parent / "fixtures" / "titan007_3041417_movement.html"
        capture = {
            "source_url": "https://zq.titan007.com/analysis/3041417.htm",
            "raw_excerpt": fixture.read_text(encoding="utf-8"),
            "markets": [{
                "market": "spread", "source_company": "Crow*",
                "timing": "opening", "raw_line": "平/半",
                "line": -0.25, "direction_verified": True,
            }],
        }
        normalized = normalize_page_capture_for_sport("FOOTBALL", capture)
        self.assertTrue(any(row["market"] == "asian_handicap"
                            for row in normalized["markets"]))
        corroborated = [row for row in normalized["markets"]
                        if row["market"] == "asian_handicap"
                        and row["source_company"] == "Crow*"
                        and row["timing"] == "opening"]
        self.assertTrue(corroborated)
        self.assertTrue(corroborated[0]["direction_verified"])
        self.assertEqual(corroborated[0]["line"], -0.25)


if __name__ == "__main__":
    unittest.main()
