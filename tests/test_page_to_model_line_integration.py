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
        self.assertEqual(selection["asian_handicap"]["status"], "SELECTED_MEDIAN")
        self.assertEqual(selection["asian_handicap"]["line"], -15.5)
        resolved = resolve_model_input_lines(
            "CBA", {"home_spread": 99.5, "total_line": 250.5}, capture, selection
        )
        self.assertEqual(resolved["handicap"], -15.5)
        self.assertNotEqual(resolved["handicap"], 99.5)
        self.assertEqual(resolved["source"], "verified_page_capture_selection")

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
