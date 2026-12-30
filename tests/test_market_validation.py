"""Regression tests for source handicap sign and forecast quality gates."""
import unittest

from SHARED.build_review_dataset import validate_review_ledger_date
from SHARED.market_validation import (
    forecast_quality_gate,
    normalize_home_handicap,
    validate_consensus_direction,
    validate_home_handicap,
    validate_probability_pair,
    validate_football_score_matrix_consistency,
    validate_football_monte_carlo_integrity,
    validate_basketball_probability_consistency,
    validate_archived_basketball_simulation,
    inspect_archived_basketball_simulation,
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


    def test_basketball_probability_pairs_and_simulation_are_required(self):
        result = {
            "sport": "NBA",
            "probabilities": {"home_win": 0.55, "away_win": 0.45},
            "markets": {
                "home_handicap": {"home_cover": 0.40, "away_cover": 0.60},
                "total": {"over": 0.48, "under": 0.52},
            },
            "simulation": {
                "iterations": 20000, "seed": 42, "probability_source": "analytic_normal_marginals",
                "counts": {"home_win": 11000, "away_win": 9000,
                           "home_cover": 8000, "away_cover": 12000,
                           "over": 9600, "under": 10400},
                "monte_carlo_empirical": {"home_win": 0.55, "away_win": 0.45,
                                          "home_cover": 0.4, "away_cover": 0.6,
                                          "over": 0.48, "under": 0.52},
            },
        }
        self.assertEqual(validate_basketball_probability_consistency(result)["status"], "VALID")
        result["markets"]["home_handicap"]["away_cover"] = 0.50
        with self.assertRaisesRegex(ValueError, "must sum to 1"):
            validate_basketball_probability_consistency(result)

    def test_basketball_rejects_inconsistent_monte_carlo_counts(self):
        result = {
            "sport": "CBA",
            "probabilities": {"home_win": 0.55, "away_win": 0.45},
            "markets": {"home_handicap": {"home_cover": 0.6, "away_cover": 0.4}},
            "simulation": {
                "iterations": 1000, "seed": 7, "probability_source": "monte_carlo_empirical",
                "counts": {"home_win": 550, "away_win": 450,
                           "home_cover": 620, "away_cover": 370},
                "monte_carlo_empirical": {"home_win": 0.55, "away_win": 0.45,
                                          "home_cover": 0.62, "away_cover": 0.38},
            },
        }
        with self.assertRaisesRegex(ValueError, "MC_COUNTS_INVALID"):
            validate_basketball_probability_consistency(result)

    def test_basketball_rejects_count_frequency_mismatch(self):
        result = {
            "sport": "CBA",
            "probabilities": {"home_win": 0.55, "away_win": 0.45},
            "simulation": {
                "iterations": 1000, "seed": 7,
                "counts": {"home_win": 550, "away_win": 450},
                "monte_carlo_empirical": {"home_win": 0.54, "away_win": 0.46},
            },
        }
        with self.assertRaisesRegex(ValueError, "MC_COUNT_FREQUENCY_MISMATCH"):
            validate_basketball_probability_consistency(result)

    def test_basketball_rejects_final_probability_not_matching_empirical_mc(self):
        result = {
            "sport": "CBA",
            "probabilities": {"home_win": 0.56, "away_win": 0.44},
            "markets": {"home_handicap": {"home_cover": 0.6, "away_cover": 0.4}},
            "simulation": {
                "iterations": 1000, "seed": 7, "probability_source": "monte_carlo_empirical",
                "counts": {"home_win": 550, "away_win": 450,
                           "home_cover": 600, "away_cover": 400},
                "monte_carlo_empirical": {"home_win": 0.55, "away_win": 0.45,
                                          "home_cover": 0.6, "away_cover": 0.4},
            },
        }
        with self.assertRaisesRegex(ValueError, "FINAL_PROBABILITY_NOT_MONTE_CARLO"):
            validate_basketball_probability_consistency(result)

    def test_basketball_accepts_consistent_empirical_counts_and_probabilities(self):
        result = {
            "sport": "CBA",
            "probabilities": {"home_win": 0.55, "away_win": 0.45},
            "markets": {
                "home_handicap": {"home_cover": 0.6, "away_cover": 0.4},
                "total": {"over": 0.52, "under": 0.48},
            },
            "simulation": {
                "iterations": 1000, "seed": 7, "probability_source": "monte_carlo_empirical",
                "counts": {"home_win": 550, "away_win": 450,
                           "home_cover": 600, "away_cover": 400,
                           "over": 520, "under": 480},
                "monte_carlo_empirical": {"home_win": 0.55, "away_win": 0.45,
                                          "home_cover": 0.6, "away_cover": 0.4,
                                          "over": 0.52, "under": 0.48},
            },
        }
        report = validate_basketball_probability_consistency(result)
        self.assertEqual(report["status"], "VALID")
        self.assertEqual(set(report["monte_carlo_pairs_checked"]), {"winner", "handicap", "total"})

    def test_actual_archived_cba_0017_is_rejected_by_legacy_frequency_validator(self):
        import json
        from pathlib import Path
        archive = Path(__file__).resolve().parents[1] / "historical_archive" / "predictions" / "CBA" / "records" / "CBA-0017.json"
        record = json.loads(archive.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ValueError, "must sum to 1"):
            validate_archived_basketball_simulation(record)

    def test_legacy_cba_archive_rejects_non_complementary_half_point_cover_frequencies(self):
        record = {
            "decision": {"handicap": "HOME_PLUS_6_5", "handicap_line": 6.5},
            "simulation": {
                "iterations": 200000,
                "home_plus_6_5_cover_frequency": 0.62074,
                "away_minus_6_5_cover_frequency": 0.292475,
            },
        }
        with self.assertRaisesRegex(ValueError, "must sum to 1"):
            validate_archived_basketball_simulation(record)

    def test_legacy_cba_archive_uses_explicit_home_plus_schema_with_negative_signed_line(self):
        record = {
            "decision": {"handicap": "HOME_PLUS_6_5", "handicap_line": -6.5},
            "simulation": {
                "iterations": 200000,
                "home_plus_6_5_cover_frequency": 0.62074,
                "away_minus_6_5_cover_frequency": 0.292475,
            },
        }
        with self.assertRaisesRegex(ValueError, "must sum to 1"):
            validate_archived_basketball_simulation(record)

    def test_legacy_cba_archive_accepts_complementary_half_point_cover_frequencies(self):
        record = {
            "decision": {"handicap": "HOME_PLUS_6_5", "handicap_line": 6.5},
            "simulation": {
                "iterations": 200000,
                "home_plus_6_5_cover_frequency": 0.62074,
                "away_minus_6_5_cover_frequency": 0.37926,
            },
        }
        self.assertEqual(validate_archived_basketball_simulation(record)["status"], "VALID")
    def test_football_joint_score_matrix_rejects_cross_market_probability_conflict(self):
        matrix = [[0.10, 0.30], [0.50, 0.10]]
        result = {
            "probabilities": {"home_win": 0.50, "draw": 0.20, "away_win": 0.30},
            "score_matrix": matrix,
            "simulation": {"iterations": 20000, "seed": 20261227},
            "score_matrix_calibration": {"applied_before_all_market_marginals": True},
        }
        report = validate_football_score_matrix_consistency(result)
        self.assertEqual(report["status"], "VALID")
        result["probabilities"]["home_win"] = 0.40
        with self.assertRaisesRegex(ValueError, "FOOTBALL_CROSS_MARKET_MISMATCH"):
            validate_football_score_matrix_consistency(result)

    def test_football_joint_score_matrix_requires_monte_carlo(self):
        result = {
            "probabilities": {"home_win": 0.60, "draw": 0.30, "away_win": 0.10},
            "score_matrix": [[0.10, 0.10], [0.60, 0.20]],
            "simulation": {"iterations": 0, "seed": 1},
        }
        with self.assertRaisesRegex(ValueError, "FOOTBALL_MONTE_CARLO_REQUIRED"):
            validate_football_score_matrix_consistency(result)


    def test_full_historical_nba_cba_archive_integrity_scan(self):
        import json
        from collections import Counter
        from pathlib import Path

        root = Path(__file__).resolve().parents[1] / "historical_archive" / "predictions"
        statuses = Counter()
        invalid_ids = []
        unverifiable_ids = []
        partially_verifiable_ids = []
        scanned = 0
        excluded = 0
        for sport in ("NBA", "CBA"):
            for archive in sorted((root / sport / "records").glob("*.json")):
                record = json.loads(archive.read_text(encoding="utf-8"))
                if record.get("record_type") == "post_match_training_only":
                    excluded += 1
                    continue
                scanned += 1
                report = inspect_archived_basketball_simulation(record)
                statuses[report["status"]] += 1
                canonical_id = record.get("canonical_id", archive.stem)
                if report["status"] == "INVALID":
                    invalid_ids.append(canonical_id)
                elif report["status"] == "UNVERIFIABLE":
                    unverifiable_ids.append(canonical_id)
                elif report["status"] == "PARTIALLY_VERIFIABLE":
                    partially_verifiable_ids.append(canonical_id)

        summary = {
            "scanned": scanned,
            "excluded": excluded,
            "statuses": dict(sorted(statuses.items())),
            "invalid_ids": sorted(invalid_ids),
            "unverifiable_ids": sorted(unverifiable_ids),
            "partially_verifiable_ids": sorted(partially_verifiable_ids),
        }
        # This assertion deliberately pins the complete archive population so
        # newly added files cannot silently escape the audit.
        self.assertEqual(scanned + excluded, 117, msg=str(summary))
        self.assertEqual(dict(sorted(statuses.items())), {"INVALID": 1, "PARTIALLY_VERIFIABLE": 17, "UNVERIFIABLE": 30, "VALID": 63}, msg=str(summary))
        self.assertEqual(partially_verifiable_ids, [f"NBA-{i:04d}" for i in range(230, 247)], msg=str(summary))
        self.assertEqual(sorted(invalid_ids), ["CBA-0017"], msg=str(summary))
        self.assertIn("CBA-0017", invalid_ids, msg=str(summary))
        nba_0242 = json.loads((root / "NBA" / "records" / "NBA-0242.json").read_text(encoding="utf-8"))
        self.assertEqual(inspect_archived_basketball_simulation(nba_0242)["status"], "PARTIALLY_VERIFIABLE")
        self.assertEqual(statuses["INVALID"], 1, msg=str(summary))

    def _football_mc_fixture(self):
        one = {"home_win": 500, "draw": 250, "away_win": 250}
        ah = {"full_win": 200, "half_win": 50, "push": 100, "half_loss": 50, "full_loss": 600}
        over = {"full_win": 200, "half_win": 100, "push": 50, "half_loss": 100, "full_loss": 550}
        under = {"full_win": 550, "half_win": 100, "push": 50, "half_loss": 100, "full_loss": 200}
        def freq(values):
            return {key: value / 1000 for key, value in values.items()}
        return {
            "sport": "FOOTBALL",
            "markets": {
                "asian_handicap_home": {"home_line": -0.25},
                "total": {"line": 2.75},
            },
            "simulation": {
                "iterations": 1000,
                "seed": 17,
                "one_x_two_counts": one,
                "asian_handicap_home_counts": ah,
                "total_over_counts": over,
                "total_under_counts": under,
                "monte_carlo_empirical": {
                    "one_x_two": freq(one),
                    "asian_handicap_home": freq(ah),
                    "total_over": freq(over),
                    "total_under": freq(under),
                },
            },
        }

    def test_football_monte_carlo_all_market_counts_and_frequencies_pass(self):
        result = self._football_mc_fixture()
        audit = validate_football_monte_carlo_integrity(result)
        self.assertEqual(audit["status"], "VALID")
        self.assertEqual(audit["count_pairs_checked"], ["1X2", "asian_handicap", "totals"])

    def test_football_monte_carlo_rejects_count_frequency_mismatch(self):
        result = self._football_mc_fixture()
        result["simulation"]["monte_carlo_empirical"]["total_over"]["full_win"] = 0.201
        with self.assertRaisesRegex(ValueError, "COUNT_FREQUENCY_MISMATCH"):
            validate_football_monte_carlo_integrity(result)

    def test_football_monte_carlo_rejects_over_under_settlement_mismatch(self):
        result = self._football_mc_fixture()
        result["simulation"]["total_under_counts"]["full_win"] = 549
        result["simulation"]["total_under_counts"]["full_loss"] = 201
        result["simulation"]["monte_carlo_empirical"]["total_under"]["full_win"] = 0.549
        result["simulation"]["monte_carlo_empirical"]["total_under"]["full_loss"] = 0.201
        with self.assertRaisesRegex(ValueError, "TOTAL_OVER_UNDER_COUNT_MISMATCH"):
            validate_football_monte_carlo_integrity(result)


if __name__ == "__main__":
    unittest.main()
