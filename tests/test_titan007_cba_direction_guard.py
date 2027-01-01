import unittest
from pathlib import Path

from SHARED.titan007_cba_page_parser import parse_titan007_cba_page_capture


class Titan007CBADirectionTests(unittest.TestCase):
    def test_parser_converts_provider_signed_line_to_home_perspective(self):
        fixture = Path(__file__).parent / "fixtures" / "titan007_cba_743765_movement.html"
        parsed = parse_titan007_cba_page_capture({
            "raw_excerpt": fixture.read_text(encoding="utf-8"),
            "markets": [],
        })
        spread = next(row for row in parsed["markets"]
                      if row["market"] == "asian_handicap"
                      and row["source_company"] == "Crow*"
                      and row["timing"] == "opening")
        self.assertEqual(spread["raw_line"], "11.5")
        self.assertEqual(spread["line"], -11.5)
        self.assertTrue(spread["direction_verified"])

    def test_negative_provider_line_means_away_favorite(self):
        html = (
            '<table><tr><td>公司</td><td></td><td>主队</td><td>让分</td>'
            '<td>客队</td><td>大分</td><td>总分</td><td>小分</td></tr>'
            '<tr><td>Crow*</td><td>初</td><td>0.98</td><td>-4.5</td>'
            '<td>0.82</td><td>0.88</td><td>171.5</td><td>0.88</td></tr>'
            '<tr><td>即时</td><td>0.98</td><td>-4.5</td><td>0.82</td>'
            '<td>0.88</td><td>171.5</td><td>0.88</td></tr></table>'
        )
        parsed = parse_titan007_cba_page_capture({
            "raw_excerpt": html, "markets": [],
            "source_url": "https://nba.titan007.com/analysis/743820.htm",
        })
        spread = next(row for row in parsed["markets"]
                      if row["market"] == "asian_handicap"
                      and row["source_company"] == "Crow*"
                      and row["timing"] == "opening")
        self.assertEqual(spread["line"], 4.5)
        self.assertTrue(spread["direction_verified"])

    def test_parser_uses_same_company_and_timing_corroboration(self):
        fixture = Path(__file__).parent / "fixtures" / "titan007_cba_743765_movement.html"
        parsed = parse_titan007_cba_page_capture({
            "raw_excerpt": fixture.read_text(encoding="utf-8"),
            "markets": [{
                "market": "spread", "source_company": "Crow*", "timing": "opening",
                "raw_line": 11.5, "line": -11.5, "direction_verified": True,
            }],
        })
        spread = next(row for row in parsed["markets"]
                      if row["market"] == "asian_handicap"
                      and row["source_company"] == "Crow*"
                      and row["timing"] == "opening")
        self.assertEqual(spread["line"], -11.5)
        self.assertTrue(spread["direction_verified"])


if __name__ == "__main__":
    unittest.main()
