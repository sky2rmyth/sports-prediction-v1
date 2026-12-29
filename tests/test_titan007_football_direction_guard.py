import unittest
from pathlib import Path

from SHARED.titan007_page_parser import parse_titan007_page_capture


class Titan007FootballDirectionGuardTests(unittest.TestCase):
    def test_parser_does_not_guess_asian_handicap_direction(self):
        fixture = Path(__file__).parent / "fixtures" / "titan007_3041417_movement.html"
        parsed = parse_titan007_page_capture({"raw_excerpt": fixture.read_text(encoding="utf-8")})
        ah = next(row for row in parsed["markets"] if row["market"] == "asian_handicap")
        self.assertIsNone(ah["line"])
        self.assertFalse(ah["direction_verified"])

    def test_parser_accepts_only_matching_company_timing_and_raw_line_evidence(self):
        fixture = Path(__file__).parent / "fixtures" / "titan007_3041417_movement.html"
        raw = fixture.read_text(encoding="utf-8")
        baseline = parse_titan007_page_capture({"raw_excerpt": raw})
        ah = next(row for row in baseline["markets"] if row["market"] == "asian_handicap")
        corroboration = {
            "market": "spread",
            "source_company": ah["source_company"],
            "timing": ah["timing"],
            "raw_line": ah["raw_line"],
            "line": -0.5,
            "direction_verified": True,
        }
        verified = parse_titan007_page_capture({
            "raw_excerpt": raw,
            "markets": [corroboration],
        })
        match = next(row for row in verified["markets"]
                     if row["market"] == "asian_handicap"
                     and row["source_company"] == ah["source_company"]
                     and row["timing"] == ah["timing"])
        self.assertEqual(match["line"], -0.5)
        self.assertTrue(match["direction_verified"])


if __name__ == "__main__":
    unittest.main()
