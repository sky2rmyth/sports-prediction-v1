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

    def test_nba_normalized_market_capture_is_preserved(self):
        capture = {
            "source_url": "https://nba.titan007.com/analysis/729031.htm",
            "raw_excerpt": "descriptive NBA page capture",
            "markets": [{"market": "spread", "source_company": "BookA",
                         "timing": "live", "line": -2.5,
                         "direction_verified": True}],
        }
        self.assertIs(normalize_page_capture_for_sport("NBA", capture), capture)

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
