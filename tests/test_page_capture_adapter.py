import unittest

from SHARED.page_capture_adapter import build_bookmaker_market_snapshots


class PageCaptureAdapterTests(unittest.TestCase):
    def test_pairs_each_book_opening_and_current_without_collapsing_companies(self):
        capture = {
            "snapshot_id": "fixture-1",
            "source_url": "https://zq.titan007.com/analysis/example.htm",
            "captured_at": "2026-12-29T10:00:00+08:00",
            "markets": [
                {"market": "asian_handicap", "source_company": "Crown", "timing": "opening",
                 "line": 0.5, "odds_home": 1.04, "odds_away": 0.84,
                 "raw_line": "主队受让半球", "direction_verified": True},
                {"market": "asian_handicap", "source_company": "Crown", "timing": "live",
                 "line": 0.75, "odds_home": 1.09, "odds_away": 0.80,
                 "raw_line": "主队受让半/一", "direction_verified": True},
                {"market": "asian_handicap", "source_company": "Macau", "timing": "opening",
                 "line": 0.5, "odds_home": 1.02, "odds_away": 0.86,
                 "raw_line": "主队受让半球", "direction_verified": True},
                {"market": "asian_handicap", "source_company": "Macau", "timing": "live",
                 "line": 0.75, "odds_home": 1.06, "odds_away": 0.82,
                 "raw_line": "主队受让半/一", "direction_verified": True},
                {"market": "total", "source_company": "Crown", "timing": "opening",
                 "line": 3.0, "odds_over": 0.91, "odds_under": 0.95},
                {"market": "total", "source_company": "Crown", "timing": "live",
                 "line": 3.0, "odds_over": 1.03, "odds_under": 0.86},
            ],
        }
        result = build_bookmaker_market_snapshots(capture)
        self.assertEqual(result["company_count"], 2)
        self.assertEqual(len(result["bookmakers"]), 3)
        crown_ah = next(b for b in result["bookmakers"]
                        if b["company"] == "Crown" and b["market"] == "asian_handicap")
        self.assertEqual(crown_ah["opening"]["home_signed_line"], 0.5)
        self.assertEqual(crown_ah["current"]["home_signed_line"], 0.75)
        self.assertEqual(crown_ah["opening"]["odds"]["home_handicap_odds"], 1.04)
        self.assertEqual(result["company_home_lines"], [0.75, 0.75])

    def test_unverified_handicap_is_not_converted_to_home_signed_line(self):
        capture = {"markets": [{
            "market": "asian_handicap", "source_company": "Book",
            "timing": "live", "line": -0.75, "direction_verified": False,
        }]}
        result = build_bookmaker_market_snapshots(capture)
        self.assertNotIn("home_signed_line", result["bookmakers"][0]["current"])
        self.assertEqual(result["company_home_lines"], [])

    def test_missing_company_or_unknown_timing_fails_loudly(self):
        with self.assertRaisesRegex(ValueError, "PAGE_CAPTURE_COMPANY_REQUIRED"):
            build_bookmaker_market_snapshots({"markets": [{"market": "total", "timing": "opening"}]})
        with self.assertRaisesRegex(ValueError, "PAGE_CAPTURE_TIMING_INVALID"):
            build_bookmaker_market_snapshots({"markets": [
                {"market": "total", "source_company": "Crown", "timing": "mystery"}
            ]})

    def test_non_list_markets_is_not_silently_ignored(self):
        with self.assertRaisesRegex(ValueError, "PAGE_CAPTURE_MARKETS_REQUIRED"):
            build_bookmaker_market_snapshots({"markets": {}})


if __name__ == "__main__":
    unittest.main()
