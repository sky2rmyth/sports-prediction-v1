import json
import tempfile
import unittest
from pathlib import Path

from SHARED.run_prediction_request import run_request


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
            "simulations": 20000,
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
            self.assertEqual(result["simulation"]["iterations"], 20000)
            self.assertEqual(result["simulation"]["seed"], 20261229)
            counts = result["simulation"]["counts"]
            self.assertEqual(counts["home_win"] + counts["away_win"], 20000)
            self.assertEqual(counts["over"] + counts["under"], 20000)
            self.assertIsNone(counts["home_cover"])
            self.assertEqual(result["market_integrity"]["status"], "VALID")
            archived = json.loads((temp_root / "historical_archive" / "predictions" / "CBA" / "records" / f'{result["archive"]["canonical_id"]}.json').read_text(encoding="utf-8"))
            self.assertEqual(archived["simulation"]["counts"], counts)
            self.assertEqual(archived["simulation"]["monte_carlo_empirical"], result["simulation"]["monte_carlo_empirical"])
            self.assertTrue(result["archive"]["canonical_id"].startswith("CBA-"))
            self.assertTrue((temp_root / "reports" / "predictions").exists())
            self.assertTrue((temp_root / "historical_archive" / "predictions").exists())


if __name__ == "__main__":
    unittest.main()
