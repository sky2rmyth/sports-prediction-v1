import json
import unittest
from pathlib import Path

from SHARED.market_line_selection import select_market_lines
from SHARED.page_capture_adapter import build_bookmaker_market_snapshots
from SHARED.run_prediction_request import resolve_model_input_lines
from SHARED.titan007_cba_page_parser import parse_titan007_cba_page_capture


class PageToModelLineIntegrationTests(unittest.TestCase):
    def test_cba_capture_to_selected_home_signed_line(self):
        fixture = Path(__file__).parent / "fixtures" / "titan007_cba_743765_movement.html"
        corroboration = []
        for company, opening_raw, opening_signed, live_raw, live_signed in (
            ("Crow*", 11.5, -11.5, 14.5, -14.5),
            ("澳*", 12.5, -12.5, 15.5, -15.5),
            ("易*", 11.5, -11.5, 15.5, -15.5),
        ):
            corroboration.extend([
                {"market": "spread", "source_company": company, "timing": "opening",
                 "raw_line": opening_raw, "line": opening_signed, "direction_verified": True},
                {"market": "spread", "source_company": company, "timing": "live",
                 "raw_line": live_raw, "line": live_signed, "direction_verified": True},
            ])
        capture = {
            "snapshot_id": "cba-743765-fixture",
            "source_url": "https://nba.titan007.com/analysis/743765.htm",
            "captured_at": "2026-12-18T11:08:46+08:00",
            "raw_excerpt": fixture.read_text(encoding="utf-8"),
            "markets": corroboration,
        }
        parsed = parse_titan007_cba_page_capture(capture)
        adapted = build_bookmaker_market_snapshots(parsed)
        selection = select_market_lines(adapted)
        # All provider rows now have a deterministic home-perspective sign.
        # This historical page has a wide cross-book line spread, so the
        # selector must block publication rather than force a median.
        spread_rows = [row for row in parsed["markets"] if row["market"] == "asian_handicap"]
        self.assertTrue(spread_rows)
        self.assertTrue(all(row["direction_verified"] for row in spread_rows))
        self.assertTrue(all(row["line"] < 0 for row in spread_rows))
        self.assertEqual(selection["asian_handicap"]["status"], "PASS_BOOKMAKER_DIVERGENCE")
        resolved = resolve_model_input_lines(
            "CBA", {"home_spread": 99.5, "total_line": 250.5}, capture, selection
        )
        self.assertIsNone(resolved["handicap"])
        self.assertNotEqual(resolved["handicap"], 99.5)
        self.assertEqual(resolved["source"], "verified_page_capture_selection")

    def test_real_743820_page_selects_xinjiang_as_away_favorite(self):
        request_path = Path(__file__).parents[1] / "requests" / "predictions" / "CBA-743820.json"
        request = json.loads(request_path.read_text(encoding="utf-8"))
        capture = request["page_capture"]
        parsed = parse_titan007_cba_page_capture(capture)
        adapted = build_bookmaker_market_snapshots(parsed)
        selection = select_market_lines(adapted)
        resolved = resolve_model_input_lines("CBA", request, capture, selection)
        self.assertEqual(selection["asian_handicap"]["status"], "SELECTED_MEDIAN")
        self.assertEqual(selection["asian_handicap"]["company_count"], 11)
        self.assertEqual(selection["asian_handicap"]["line"], 5.5)
        self.assertEqual(resolved["handicap"], 5.5)
        self.assertEqual(resolved["source"], "verified_page_capture_selection")

    def test_explicit_diagnostic_simulation_uses_divergent_verified_medians(self):
        resolved = resolve_model_input_lines(
            "CBA",
            {"allow_divergent_market_medians_for_diagnostic_simulation": True},
            {"snapshot_id": "capture"},
            {
                "asian_handicap": {"line": None, "median_line": -6.5,
                                   "status": "PASS_BOOKMAKER_DIVERGENCE",
                                   "publish_blocked": True},
                "total": {"line": None, "median_line": 181.5,
                          "status": "PASS_BOOKMAKER_DIVERGENCE",
                          "publish_blocked": True},
            },
        )
        self.assertEqual(resolved["handicap"], -6.5)
        self.assertEqual(resolved["total"], 181.5)
        self.assertEqual(resolved["handicap_source"], "observed_bookmaker_median_diagnostic")
        self.assertEqual(resolved["total_source"], "observed_bookmaker_median_diagnostic")

    def test_failed_page_selection_never_falls_back_to_request_handicap(self):
        resolved = resolve_model_input_lines(
            "NBA", {"home_spread": -6.5, "total_line": 221.5},
            {"snapshot_id": "capture"},
            {"asian_handicap": {"line": None}, "total": {"line": None}},
        )
        self.assertIsNone(resolved["handicap"])
        self.assertIsNone(resolved["total"])

    def test_legacy_requests_without_capture_keep_explicit_lines(self):
        resolved = resolve_model_input_lines(
            "FOOTBALL", {"asian_handicap_home": 0.25, "total_line": 2.75},
            None, None,
        )
        self.assertEqual(resolved["handicap"], 0.25)
        self.assertEqual(resolved["total"], 2.75)
        self.assertEqual(resolved["source"], "request_parameters")


if __name__ == "__main__":
    unittest.main()
