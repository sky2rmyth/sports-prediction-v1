import unittest
from pathlib import Path

from SHARED.titan007_cba_page_parser import parse_titan007_cba_page_capture


class Titan007CBADirectionTests(unittest.TestCase):
    def test_parser_does_not_guess_home_side_sign_without_corroboration(self):
        fixture = Path(__file__).parent / "fixtures" / "titan007_cba_743765_movement.html"
        parsed = parse_titan007_cba_page_capture({
            "raw_excerpt": fixture.read_text(encoding="utf-8"),
            "markets": [],
        })
        spread = next(row for row in parsed["markets"] if row["market"] == "asian_handicap")
        self.assertIsNone(spread["line"])
        self.assertFalse(spread["direction_verified"])

    def test_parser_rejects_corroboration_with_reversed_home_sign(self):
        fixture = Path(__file__).parent / "fixtures" / "titan007_cba_743765_movement.html"
        parsed = parse_titan007_cba_page_capture({
            "raw_excerpt": fixture.read_text(encoding="utf-8"),
            "markets": [{
                "market": "spread", "source_company": "Crow*", "timing": "opening",
                "raw_line": 11.5, "line": 11.5, "direction_verified": True,
            }],
        })
        spread = next(row for row in parsed["markets"]
                      if row["market"] == "asian_handicap"
                      and row["source_company"] == "Crow*"
                      and row["timing"] == "opening")
        self.assertIsNone(spread["line"])
        self.assertFalse(spread["direction_verified"])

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
