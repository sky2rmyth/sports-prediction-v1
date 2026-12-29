import unittest

from SHARED.market_line_selection import select_market_lines
from SHARED.page_capture_adapter import build_bookmaker_market_snapshots


class ExistingCaptureFieldCompatibilityTests(unittest.TestCase):
    def test_nba_normalized_spread_and_total_odds_aliases_are_selectable(self):
        rows = []
        for company in ("BookA", "BookB", "BookC"):
            for timing, line in (("opening", 4.5), ("live", 5.5)):
                rows.append({
                    "market": "spread", "source_company": company, "timing": timing,
                    "line": -line, "raw_line": line, "direction_verified": True,
                    "home_odds": 1.91, "away_odds": 1.91,
                })
                rows.append({
                    "market": "total", "source_company": company, "timing": timing,
                    "line": 220.5, "over_odds": 1.91, "under_odds": 1.91,
                })
        adapted = build_bookmaker_market_snapshots({"markets": rows})
        selection = select_market_lines(adapted)
        self.assertEqual(selection["asian_handicap"]["line"], -5.5)
        self.assertEqual(selection["total"]["line"], 220.5)


if __name__ == "__main__":
    unittest.main()
