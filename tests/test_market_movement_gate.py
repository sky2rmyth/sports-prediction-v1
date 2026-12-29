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

    def test_line_move_with_price_and_three_book_confirmation_is_confirmed(self):
        rec = {"handicap": "NO_PRICE_EVALUATION", "handicap_lean": "AWAY"}
        markets = {
            "opening": {"home_spread": -2.5, "odds_format": "hong_kong", "odds": {"home": 0.80, "away": 1.00}},
            "current": {"home_spread": -1.0, "odds_format": "hong_kong", "odds": {"home": 1.05, "away": 0.75}},
            "bookmakers": [
                {"opening": {"home_signed_line": -2.5}, "current": {"home_signed_line": -1.0}},
                {"opening": {"home_signed_line": -2.0}, "current": {"home_signed_line": -1.0}},
                {"opening": {"home_signed_line": -2.5}, "current": {"home_signed_line": -1.5}},
            ],
        }
        diag = build_market_movement_diagnostics("NBA", markets, rec)
        quality = diag["markets"]["handicap"]["move_quality"]
        self.assertEqual(quality["status"], "BROADLY_CONFIRMED_MOVE")
        self.assertEqual(quality["line_direction"], "AWAY")
        self.assertEqual(quality["odds_direction"], "AWAY")
        self.assertFalse(quality["possible_trap_warning"])

    def test_line_and_price_disagree_flags_possible_trap_not_fact(self):
        rec = {"handicap": "NO_PRICE_EVALUATION", "handicap_lean": "AWAY"}
        markets = {
            "opening": {"home_spread": -2.5, "odds_format": "hong_kong", "odds": {"home": 0.90, "away": 0.90}},
            "current": {"home_spread": -1.0, "odds_format": "hong_kong", "odds": {"home": 0.70, "away": 1.15}},
        }
        diag = build_market_movement_diagnostics("NBA", markets, rec)
        quality = diag["markets"]["handicap"]["move_quality"]
        self.assertEqual(quality["status"], "POSSIBLE_TRAP_OR_PRICE_RESISTANCE")
        self.assertTrue(quality["possible_trap_warning"])
        self.assertIn("不能仅凭此认定诱盘", quality["interpretation"])

    def test_line_move_without_prices_is_unconfirmed(self):
        diag = build_market_movement_diagnostics("CBA", {"opening": {"home_spread": -3.5}, "current": {"home_spread": -2.5}}, {"handicap": "NO_PRICE_EVALUATION", "handicap_lean": "AWAY"})
        quality = diag["markets"]["handicap"]["move_quality"]
        self.assertEqual(quality["status"], "LINE_MOVE_UNCONFIRMED")
        self.assertFalse(quality["possible_trap_warning"])
    def test_root_level_opening_current_odds_are_used(self):
        diag = build_market_movement_diagnostics(
            "NBA",
            {"opening": {"home_spread": -2.5}, "current": {"home_spread": -1.0},
             "odds": {"odds_format": "hong_kong",
                      "opening_asian_handicap_hk": {"home": 0.80, "away": 1.00},
                      "current_asian_handicap_hk": {"home": 1.05, "away": 0.75}}},
            {"handicap": "NO_PRICE_EVALUATION", "handicap_lean": "AWAY"},
        )
        quality = diag["markets"]["handicap"]["move_quality"]
        self.assertEqual(quality["line_direction"], "AWAY")
        self.assertEqual(quality["odds_direction"], "AWAY")
        self.assertEqual(quality["status"], "PRICE_CONFIRMED_BUT_BOOK_CONSENSUS_MISSING")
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
