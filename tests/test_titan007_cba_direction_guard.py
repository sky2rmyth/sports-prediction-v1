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

    def test_structured_capture_rejects_reversed_sign_and_missing_raw_line(self):
        from SHARED.titan007_cba_page_parser import validate_normalized_cba_capture

        with self.assertRaisesRegex(ValueError, "SIGN_CONVENTION_MISMATCH"):
            validate_normalized_cba_capture({"markets": [{
                "market": "asian_handicap", "raw_line": 4, "line": 4,
                "direction_verified": True,
            }]})
        with self.assertRaisesRegex(ValueError, "SIGN_CONVENTION_MISMATCH"):
            validate_normalized_cba_capture({"markets": [{
                "market": "asian_handicap", "line": -4,
                "direction_verified": True,
            }]})

    def test_structured_capture_accepts_home_favorite_and_away_favorite(self):
        from SHARED.titan007_cba_page_parser import validate_normalized_cba_capture

        capture = {"markets": [
            {"market": "asian_handicap", "raw_line": 4, "line": -4,
             "direction_verified": True},
            {"market": "asian_handicap", "raw_line": -9, "line": 9,
             "direction_verified": True},
        ]}
        self.assertIs(validate_normalized_cba_capture(capture), capture)

    def test_runner_structured_capture_path_enforces_titan007_sign_convention(self):
        from SHARED.run_prediction_request import normalize_page_capture_for_sport

        valid = {
            "source_url": "https://nba.titan007.com/analysis/743816.htm",
            "markets": [{
                "market": "asian_handicap", "source_company": "Book A",
                "timing": "current", "raw_line": 3.5, "line": -3.5,
                "direction_verified": True,
            }],
        }
        self.assertIs(normalize_page_capture_for_sport("CBA", valid), valid)

        reversed_sign = {
            "source_url": "https://nba.titan007.com/analysis/743816.htm",
            "markets": [{
                "market": "asian_handicap", "source_company": "Book A",
                "timing": "current", "raw_line": 3.5, "line": 3.5,
                "direction_verified": True,
            }],
        }
        with self.assertRaisesRegex(ValueError, "SIGN_CONVENTION_MISMATCH"):
            normalize_page_capture_for_sport("CBA", reversed_sign)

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
