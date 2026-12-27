"""Regression tests for source handicap sign and forecast quality gates."""
import unittest

from SHARED.build_review_dataset import validate_review_ledger_date
from SHARED.market_validation import (
    forecast_quality_gate,
    normalize_home_handicap,
    validate_consensus_direction,
    validate_home_handicap,
    validate_probability_pair,
)


class MarketValidationTests(unittest.TestCase):
    def test_canonical_home_signed_is_not_flipped(self):
        self.assertEqual(normalize_home_handicap(-4.5, "home_signed"), -4.5)
        self.assertEqual(normalize_home_handicap(4.5, "home_signed"), 4.5)

    def test_favorite_signed_source_is_converted(self):
        # Positive source value means home is favorite; canonical home line is negative.
        self.assertEqual(normalize_home_handicap(5.5, "favorite_signed"), -5.5)
        self.assertEqual(normalize_home_handicap(-5.5, "favorite_signed"), 5.5)

    def test_unknown_convention_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unknown handicap convention"):
            normalize_home_handicap(4.5, "guess")

    def test_mismatched_normalized_line_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "HOME_HANDICAP_DIRECTION_MISMATCH"):
            validate_home_handicap(5.5, 5.5, "favorite_signed")

    def test_company_consensus_sign_flip_blocks_publish(self):
        report = validate_consensus_direction(4.5, [-4.5, -5.0, -4.5])
        self.assertEqual(report["status"], "DIRECTION_CONFLICT")
        self.assertTrue(report["publish_blocked"])

    def test_company_consensus_close_lines_pass(self):
        report = validate_consensus_direction(-4.5, [-4.5, -5.0, -4.0])
        self.assertEqual(report["status"], "VALID")
        self.assertFalse(report["publish_blocked"])

    def test_fixture_identity_rejects_same_team(self):
        with self.assertRaisesRegex(ValueError, "must be different"):
            forecast_quality_gate(home_team="A", away_team="a")

    def test_probability_complement_is_checked(self):
        validate_probability_pair(0.4, 0.6, name="handicap")
        with self.assertRaisesRegex(ValueError, "must sum to 1"):
            validate_probability_pair(0.4, 0.5, name="handicap")

    def test_review_ledger_accepts_next_day_fixture_in_same_review_batch(self):
        record = {
            "canonical_id": "CBA-0033",
            "identity": {"kickoff": "2026-12-25T20:00:00+08:00"},
        }
        # review_date is a batch label; it need not equal the local kickoff date.
        validate_review_ledger_date(record, "2026-12-26")

    def test_review_ledger_accepts_matching_local_day(self):
        record = {
            "canonical_id": "NBA-0221",
            "identity": {"kickoff": "2026-12-26T11:30:00+08:00"},
        }
        validate_review_ledger_date(record, "2026-12-26")


if __name__ == "__main__":
    unittest.main()
