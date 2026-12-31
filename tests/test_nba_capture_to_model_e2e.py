import json
import tempfile
import unittest
from pathlib import Path

from SHARED.run_prediction_request import run_request


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "titan007_nba_729031_capture.json"


class NBACaptureToModelEndToEndTests(unittest.TestCase):
    def test_real_historical_capture_reaches_nba_model_simulation_and_archive(self):
        capture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        request = {
            "sport": "NBA",
            "competition": "NBA",
            "event_id": "TEST-729031-E2E",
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

            self.assertEqual(result["sport"], "NBA")
            # Both exact source capture and normalized parsed capture must survive into the report/archive.
            self.assertEqual(result["page_capture_raw"], capture)
            self.assertIsInstance(result["page_capture"], dict)
            self.assertEqual(result["page_capture"]["parser_provenance"]["parser"],
                             "titan007_nba_structured_capture_v1")
            self.assertEqual(result["model_status"], "CANDIDATE")
            self.assertEqual(result["model_input_lines"]["home_handicap"], -2.5)
            self.assertEqual(result["model_input_lines"]["total"], 225.0)
            self.assertEqual(result["model_input_lines"]["source"],
                             "verified_page_capture_selection")
            self.assertEqual(result["simulation"]["iterations"], 1000)
            self.assertEqual(result["simulation"]["seed"], 20261229)
            diagnostics = result["probability_diagnostics"]
            self.assertEqual(diagnostics["final_probability_source"], "monte_carlo_empirical")
            self.assertEqual(diagnostics["monte_carlo_empirical"]["home_win"],
                             result["simulation"]["monte_carlo_empirical"]["home_win"])
            # Final probabilities are Monte Carlo frequencies followed by the
            # independently validated market-temperature calibration.
            self.assertAlmostEqual(result["probabilities"]["home_win"],
                                   result["simulation"]["monte_carlo_empirical"]["home_win"],
                                   delta=0.01)
            self.assertAlmostEqual(result["markets"]["home_handicap"]["home_cover"],
                                   result["simulation"]["monte_carlo_empirical"]["home_cover"],
                                   delta=0.01)
            self.assertAlmostEqual(result["markets"]["total"]["over"],
                                   result["simulation"]["monte_carlo_empirical"]["over"],
                                   delta=0.01)
            self.assertAlmostEqual(
                diagnostics["monte_carlo_empirical"]["home_win"]
                + diagnostics["monte_carlo_empirical"]["away_win"], 1.0
            )
            self.assertAlmostEqual(
                diagnostics["monte_carlo_empirical"]["home_cover"]
                + diagnostics["monte_carlo_empirical"]["away_cover"], 1.0
            )
            self.assertAlmostEqual(
                diagnostics["monte_carlo_empirical"]["over"]
                + diagnostics["monte_carlo_empirical"]["under"], 1.0
            )
            self.assertGreaterEqual(diagnostics["absolute_delta"]["home_win"], 0.0)
            self.assertEqual(
                result["automatic_market_selection"]["asian_handicap"]["company_count"],
                11,
            )
            self.assertEqual(
                result["automatic_market_selection"]["total"]["company_count"],
                11,
            )
            self.assertTrue(result["archive"]["canonical_id"].startswith("NBA-"))
            self.assertTrue((temp_root / "reports" / "predictions").exists())
            self.assertTrue((temp_root / "historical_archive" / "predictions").exists())


if __name__ == "__main__":
    unittest.main()
