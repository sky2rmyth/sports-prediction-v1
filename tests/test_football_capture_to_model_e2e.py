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

            self.assertEqual(result["sport"], "FOOTBALL")
            self.assertEqual(result["model_status"], "CANDIDATE")
            self.assertEqual(result["simulation"]["iterations"], 20000)
            self.assertEqual(result["simulation"]["seed"], 20261229)
            self.assertEqual(result["monte_carlo_integrity"]["status"], "VALID")
            self.assertEqual(result["monte_carlo_integrity"]["iterations"], 20000)
            simulation = result["simulation"]
            self.assertEqual(sum(simulation["one_x_two_counts"].values()), 20000)
            for market_key in ("asian_handicap_home_counts", "total_over_counts", "total_under_counts"):
                self.assertEqual(sum(simulation[market_key].values()), 20000)
            for count_key, frequency_key in (
                ("one_x_two_counts", "one_x_two"),
                ("asian_handicap_home_counts", "asian_handicap_home"),
                ("total_over_counts", "total_over"),
                ("total_under_counts", "total_under"),
            ):
                for outcome, count in simulation[count_key].items():
                    self.assertAlmostEqual(simulation["monte_carlo_empirical"][frequency_key][outcome], count / 20000, places=12)
            archived = json.loads((temp_root / "historical_archive" / "predictions" / "FOOTBALL" / "records" / f'{result["archive"]["canonical_id"]}.json').read_text(encoding="utf-8"))
            self.assertEqual(archived["simulation"]["one_x_two_counts"], simulation["one_x_two_counts"])
            self.assertEqual(archived["simulation"]["asian_handicap_home_counts"], simulation["asian_handicap_home_counts"])
            self.assertEqual(archived["simulation"]["total_over_counts"], simulation["total_over_counts"])
            self.assertEqual(archived["simulation"]["total_under_counts"], simulation["total_under_counts"])
            self.assertEqual(archived["simulation"]["integrity_validation"]["status"], "VALID")
            self.assertEqual(result["automatic_market_selection"]["total"]["status"], "SELECTED_MEDIAN")
            self.assertEqual(result["automatic_market_selection"]["total"]["line"], 3.5)
            self.assertEqual(result["automatic_market_selection"]["total"]["company_count"], 15)
            self.assertEqual(result["automatic_market_selection"]["asian_handicap"]["status"], "SELECTED_MEDIAN")
            self.assertEqual(result["automatic_market_selection"]["asian_handicap"]["line"], -0.25)
            self.assertEqual(result["automatic_market_selection"]["asian_handicap"]["company_count"], 15)
            self.assertEqual(result["model_input_lines"]["home_handicap"], -0.25)
            self.assertTrue(result["model_input_lines"]["total"] == 3.5)
            self.assertEqual(
                result["page_markets"]["page_capture_metadata"]["company_count"], 15
            )
            self.assertTrue(result["archive"]["canonical_id"].startswith("FOOTBALL-"))
            self.assertTrue((temp_root / "reports" / "predictions").exists())
            self.assertTrue((temp_root / "historical_archive" / "predictions").exists())


if __name__ == "__main__":
    unittest.main()
