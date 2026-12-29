"""Regression tests for market-movement PASS safety gate."""
import unittest

from SHARED.market_movement import (
    apply_market_movement_safety_gate,
    build_market_movement_diagnostics,
)


class MarketMovementSafetyGateTests(unittest.TestCase):
    def test_basketball_conflict_blocks_only_handicap_and_preserves_lean(self):
        rec = {
            "winner": "HOME",
            "handicap": "NO_PRICE_EVALUATION",
            "handicap_lean": "HOME",
            "handicap_lean_probability": 0.61,
            "total_lean": "UNDER",
        }
        markets = {
            "opening": {"home_spread": -2.5, "total": 188.5},
            "current": {"home_spread": 1.5, "total": 188.5},
        }
        diag = build_market_movement_diagnostics("CBA", markets, rec)
        self.assertTrue(diag["markets"]["handicap"]["conflict"])
        out = apply_market_movement_safety_gate("CBA", rec, diag)
        self.assertEqual(out["handicap"], "PASS_MARKET_MOVEMENT_CONFLICT")
        self.assertEqual(out["handicap_lean"], "HOME")
        self.assertEqual(out["handicap_lean_probability"], 0.61)
        self.assertEqual(out["winner"], "HOME")
        self.assertEqual(out["total_lean"], "UNDER")

    def test_football_conditional_probability_supplies_direction_when_no_value(self):
        rec = {
            "asian_handicap": "NO_VALUE",
            "asian_handicap_home_conditional_win_probability": 0.85,
            "asian_handicap_away_conditional_win_probability": 0.15,
            "total_goals": "NO_VALUE",
            "total_over_conditional_win_probability": 0.30,
            "total_under_conditional_win_probability": 0.70,
        }
        markets = {
            "opening": {"asian_handicap_home": -0.25, "total": 2.5},
            "current": {"asian_handicap_home": 0.25, "total": 2.5},
        }
        diag = build_market_movement_diagnostics("FOOTBALL", markets, rec)
        self.assertTrue(diag["markets"]["handicap"]["conflict"])
        out = apply_market_movement_safety_gate("FOOTBALL", rec, diag)
        self.assertEqual(out["asian_handicap"], "PASS_MARKET_MOVEMENT_CONFLICT")
        self.assertEqual(out["total_goals"], "NO_VALUE")
        self.assertEqual(out["market_movement_gate"]["blocked_markets"], ["asian_handicap"])

    def test_no_conflict_leaves_recommendations_unchanged(self):
        rec = {"handicap": "NO_PRICE_EVALUATION", "handicap_lean": "HOME"}
        diag = build_market_movement_diagnostics(
            "NBA",
            {"opening": {"home_spread": -3.5}, "current": {"home_spread": -4.5}},
            rec,
        )
        out = apply_market_movement_safety_gate("NBA", rec, diag)
        self.assertEqual(out["handicap"], "NO_PRICE_EVALUATION")
        self.assertEqual(out["market_movement_gate"]["status"], "CLEAR")


if __name__ == "__main__":
    unittest.main()
