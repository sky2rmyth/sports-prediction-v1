import json
import tempfile
import unittest
from pathlib import Path

from SHARED.run_prediction_request import run_request
from FOOTBALL.predict import DEFAULT_MODEL, load_model
from FOOTBALL.team_aliases import resolve_team


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "titan007_3041417_capture.json"


class FootballCaptureToModelEndToEndTests(unittest.TestCase):
    def test_real_historical_capture_reaches_football_model_simulation_and_archive(self):
        capture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        model = load_model(DEFAULT_MODEL)
        self.assertEqual(resolve_team(model, capture['home_team']), 'Adelaide United')
        self.assertEqual(resolve_team(model, capture['away_team']), 'Newcastle United Jets')
        request = {
            "sport": "FOOTBALL",
            "competition": capture["competition"],
            "event_id": "TEST-3041417-E2E",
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

            self.assertEqual(result["sport"], "FOOTBALL")
            self.assertEqual(result["model_status"], "CANDIDATE")
            self.assertEqual(result["simulation"]["iterations"], 1000)
            self.assertEqual(result["simulation"]["seed"], 20261229)
            self.assertEqual(result["automatic_market_selection"]["total"]["status"], "SELECTED_MEDIAN")
            self.assertEqual(result["automatic_market_selection"]["total"]["line"], 3.5)
            self.assertEqual(result["automatic_market_selection"]["total"]["company_count"], 15)
            self.assertEqual(result["automatic_market_selection"]["asian_handicap"]["status"], "SELECTED_MEDIAN")
            self.assertEqual(result["automatic_market_selection"]["asian_handicap"]["line"], -0.25)
            self.assertEqual(result["automatic_market_selection"]["asian_handicap"]["company_count"], 15)
            self.assertEqual(result["model_input_lines"]["asian_handicap_home"], -0.25)
            self.assertTrue(result["model_input_lines"]["total"] == 3.5)
            self.assertEqual(
                result["page_markets"]["page_capture_metadata"]["company_count"], 15
            )
            self.assertTrue(result["archive"]["canonical_id"].startswith("FOOTBALL-"))
            self.assertTrue((temp_root / "reports" / "predictions").exists())
            self.assertTrue((temp_root / "historical_archive" / "predictions").exists())


if __name__ == "__main__":
    unittest.main()
