import json
import tempfile
import unittest
from pathlib import Path

from SHARED.run_prediction_request import resolve_model_input_lines, run_request


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "titan007_cba_743765_capture.json"


class CBACaptureToModelEndToEndTests(unittest.TestCase):
    def test_real_historical_capture_reaches_cba_model_simulation_and_archive(self):
        capture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        request = {
            "sport": "CBA",
            "competition": "CBA",
            "event_id": "TEST-743765-E2E",
            "home_team": capture["home_team"],
            "away_team": capture["away_team"],
            "source_url": capture["source_url"],
            "kickoff": capture["event_time"],
            "source_captured_at": capture["captured_at"],
            "simulations": 1000,
            "seed": 20261229,
            "page_capture": capture,
        }

        with tempfile.TemporaryDirectory() as directory:
            temp_root = Path(directory)
            request_path = temp_root / "request.json"
            request_path.write_text(
                json.dumps(request, ensure_ascii=False), encoding="utf-8"
            )

            result = run_request(request_path, root=temp_root)

            self.assertEqual(result["sport"], "CBA")
            # Both exact source capture and normalized parsed capture must survive into the report/archive.
            self.assertEqual(result["page_capture_raw"], capture)
            self.assertIsInstance(result["page_capture"], dict)
            self.assertEqual(result["page_capture"]["parser_provenance"]["parser"],
                             "titan007_cba_visible_odds_table_v1")
            self.assertEqual(result["model_status"], "CANDIDATE")
            self.assertEqual(result["model_input_lines"]["source"],
                             "verified_page_capture_selection")
            # This real capture has a 4.5-point bookmaker spread dispersion.
            # Correct behavior is to block AH selection rather than invent a line.
            self.assertIsNone(result["model_input_lines"]["home_handicap"])
            self.assertEqual(
                result["automatic_market_selection"]["asian_handicap"]["status"],
                "PASS_BOOKMAKER_DIVERGENCE",
            )
            self.assertTrue(
                result["automatic_market_selection"]["asian_handicap"]["publish_blocked"]
            )
            self.assertEqual(result["model_input_lines"]["total"], 194.5)
            self.assertGreaterEqual(
                result["automatic_market_selection"]["asian_handicap"]["company_count"],
                3,
            )
            self.assertGreaterEqual(
                result["automatic_market_selection"]["total"]["company_count"],
                3,
            )
            self.assertEqual(result["simulation"]["iterations"], 1000)
            self.assertEqual(result["simulation"]["seed"], 20261229)
            self.assertTrue(result["archive"]["canonical_id"].startswith("CBA-"))
            self.assertTrue((temp_root / "reports" / "predictions").exists())
            self.assertTrue((temp_root / "historical_archive" / "predictions").exists())


    def test_diagnostic_medians_are_explicitly_labelled_in_line_provenance(self):
        request = {"allow_divergent_market_medians_for_diagnostic_simulation": True}
        selection = {
            "asian_handicap": {"line": None, "median_line": -6.5},
            "total": {"line": None, "median_line": 181.5},
        }
        resolved = resolve_model_input_lines("CBA", request, {"markets": []}, selection)
        self.assertEqual(resolved["handicap"], -6.5)
        self.assertEqual(resolved["total"], 181.5)
        self.assertEqual(resolved["source"], "observed_bookmaker_median_diagnostic")
        self.assertEqual(resolved["handicap_source"], "observed_bookmaker_median_diagnostic")
        self.assertEqual(resolved["total_source"], "observed_bookmaker_median_diagnostic")

    def test_verified_lines_keep_verified_provenance(self):
        selection = {
            "asian_handicap": {"line": -4.5, "median_line": -4.5},
            "total": {"line": 182.5, "median_line": 182.5},
        }
        resolved = resolve_model_input_lines("CBA", {}, {"markets": []}, selection)
        self.assertEqual(resolved["source"], "verified_page_capture_selection")
        self.assertEqual(resolved["handicap_source"], "verified_page_capture_selection")
        self.assertEqual(resolved["total_source"], "verified_page_capture_selection")

    def test_actual_743820_xinjiang_away_favorite_is_home_signed_plus_5_5(self):
        request_path = ROOT / "requests" / "predictions" / "CBA-743820.json"
        with tempfile.TemporaryDirectory() as directory:
            result = run_request(request_path, root=Path(directory))

        self.assertEqual(result["home_team"], "Ningbo Rockets")
        self.assertEqual(result["away_team"], "Xinjiang Flying Tigers")
        self.assertEqual(
            result["automatic_market_selection"]["asian_handicap"]["status"],
            "SELECTED_MEDIAN",
        )
        # Xinjiang is the away favorite; on the home-team signed convention,
        # Ningbo receives +5.5 and Xinjiang gives -5.5.
        self.assertEqual(result["model_input_lines"]["home_handicap"], 5.5)
        self.assertEqual(result["simulation"]["iterations"], 20000)

    def test_actual_743821_divergent_capture_never_feeds_blocked_medians_to_model(self):
        request_path = ROOT / "requests" / "predictions" / "CBA-743821.json"
        request = json.loads(request_path.read_text(encoding="utf-8"))
        self.assertIsNot(
            request.get("allow_divergent_market_medians_for_diagnostic_simulation"),
            True,
        )

        with tempfile.TemporaryDirectory() as directory:
            result = run_request(request_path, root=Path(directory))

        # This actual Jan 1 page has conflicting current bookmaker spreads and
        # totals. A blocked median is evidence for review, not a model input.
        self.assertEqual(
            result["automatic_market_selection"]["asian_handicap"]["status"],
            "PASS_BOOKMAKER_DIVERGENCE",
        )
        self.assertEqual(
            result["automatic_market_selection"]["total"]["status"],
            "PASS_BOOKMAKER_DIVERGENCE",
        )
        self.assertTrue(
            result["automatic_market_selection"]["asian_handicap"]["publish_blocked"]
        )
        self.assertTrue(
            result["automatic_market_selection"]["total"]["publish_blocked"]
        )
        self.assertIsNone(result["model_input_lines"]["home_handicap"])
        self.assertIsNone(result["model_input_lines"]["total"])
        self.assertNotIn("home_handicap", result.get("markets", {}))
        self.assertNotIn("total", result.get("markets", {}))
        self.assertEqual(result["simulation"]["iterations"], 20000)


if __name__ == "__main__":
    unittest.main()
