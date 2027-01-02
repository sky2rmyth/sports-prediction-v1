import json
import unittest
from pathlib import Path

from SHARED.market_line_selection import select_market_lines
from SHARED.page_capture_adapter import build_bookmaker_market_snapshots
from SHARED.run_prediction_request import normalize_page_capture_for_sport
from SHARED.titan007_nba_capture_parser import parse_titan007_nba_page_capture


FIXTURES = Path(__file__).parent / "fixtures"


def load_capture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class Titan007NBACaptureParserTests(unittest.TestCase):
    def test_real_capture_preserves_opening_live_and_verified_home_sign(self):
        capture = load_capture("titan007_nba_729031_capture.json")
        parsed = parse_titan007_nba_page_capture(capture)
        spreads = [row for row in parsed["markets"] if row["market"] == "spread"]
        totals = [row for row in parsed["markets"] if row["market"] == "total"]

        self.assertEqual(parsed["parser_provenance"]["company_count"], 11)
        self.assertEqual(parsed["parser_provenance"]["source_row_count"], 22)
        self.assertEqual(len(spreads), 22)
        self.assertEqual(len(totals), 22)
        # Only live rows have an event-specific favorite audit in this fixture.
        # Opening favorite identity is not independently captured, so fail closed.
        self.assertEqual(parsed["parser_provenance"]["verified_spread_rows"], 11)
        self.assertEqual(parsed["parser_provenance"]["rejected_spread_rows"], 11)
        self.assertEqual(sum(row["direction_verified"] for row in spreads), 11)
        self.assertTrue(all(row["direction_verified"] for row in spreads
                            if row["timing"] == "live"))
        self.assertTrue(all(not row["direction_verified"] and row["line"] is None
                            for row in spreads if row["timing"] == "opening"))

        crow_open = next(row for row in spreads
                         if row["source_company"] == "Crow*" and row["timing"] == "opening")
        crow_live = next(row for row in spreads
                         if row["source_company"] == "Crow*" and row["timing"] == "live")
        self.assertEqual(crow_open["raw_line"], 2.0)
        self.assertIsNone(crow_open["line"])
        self.assertFalse(crow_open["direction_verified"])
        self.assertEqual(crow_live["raw_line"], 2.5)
        self.assertEqual(crow_live["line"], -2.5)
        self.assertAlmostEqual(crow_live["odds_home"], 1.96)
        self.assertAlmostEqual(crow_live["odds_away"], 1.90)

    def test_real_capture_flows_through_adapter_and_auto_selector(self):
        capture = load_capture("titan007_nba_729031_capture.json")
        parsed = normalize_page_capture_for_sport("NBA", capture)
        page_markets = build_bookmaker_market_snapshots(parsed)
        selected = select_market_lines(page_markets)
        self.assertEqual(selected["asian_handicap"]["status"], "SELECTED_MEDIAN")
        self.assertEqual(selected["asian_handicap"]["line"], -2.5)
        self.assertEqual(selected["asian_handicap"]["company_count"], 11)
        self.assertEqual(selected["total"]["status"], "SELECTED_MEDIAN")
        self.assertEqual(selected["total"]["company_count"], 11)

    def test_capture_without_direction_audit_cannot_select_spread(self):
        capture = load_capture("titan007_nba_728433_unverified_capture.json")
        parsed = parse_titan007_nba_page_capture(capture)
        spreads = [row for row in parsed["markets"] if row["market"] == "spread"]
        self.assertTrue(spreads)
        self.assertTrue(all(row["line"] is None for row in spreads))
        self.assertTrue(all(row["direction_verified"] is False for row in spreads))
        selected = select_market_lines(build_bookmaker_market_snapshots(parsed))
        self.assertIsNone(selected["asian_handicap"]["line"])
        self.assertEqual(selected["asian_handicap"]["status"],
                         "PASS_INSUFFICIENT_VERIFIED_BOOKMAKERS")

    def test_direction_audit_from_different_home_away_teams_is_rejected(self):
        capture = load_capture("titan007_nba_729031_capture.json")
        altered = json.loads(json.dumps(capture))
        altered["direction_audit"]["verified_live_home_favorite"] = "洛杉矶湖人"
        altered["direction_audit"]["verified_live_away_underdog"] = "明尼苏达森林狼"

        parsed = parse_titan007_nba_page_capture(altered)

        self.assertFalse(parsed["parser_provenance"]["direction_audit_valid"])
        self.assertEqual(parsed["parser_provenance"]["verified_spread_rows"], 0)
        self.assertTrue(all(
            row["line"] is None and row["direction_verified"] is False
            for row in parsed["markets"] if row["market"] == "spread"
        ))

    def test_direction_audit_requires_both_event_team_identities(self):
        capture = load_capture("titan007_nba_729031_capture.json")
        altered = json.loads(json.dumps(capture))
        altered["direction_audit"].pop("verified_live_home_favorite")

        parsed = parse_titan007_nba_page_capture(altered)

        self.assertFalse(parsed["parser_provenance"]["direction_audit_valid"])
        self.assertEqual(parsed["parser_provenance"]["verified_spread_rows"], 0)

    def test_direction_audit_cannot_override_inconsistent_source_row(self):
        capture = load_capture("titan007_nba_729031_capture.json")
        altered = json.loads(json.dumps(capture))
        spread = next(row for row in altered["markets"] if row["market"] == "spread")
        spread["line"] = 2.0
        parsed = parse_titan007_nba_page_capture(altered)
        matching = next(row for row in parsed["markets"]
                        if row["market"] == "spread"
                        and row["source_company"] == spread["source_company"]
                        and row["timing"] == spread["timing"])
        self.assertIsNone(matching["line"])
        self.assertFalse(matching["direction_verified"])


    def test_away_favorite_is_positive_from_home_team_perspective_even_if_raw_sign_is_negative(self):
        capture = load_capture("titan007_nba_729031_capture.json")
        altered = json.loads(json.dumps(capture))
        audit = altered["direction_audit"]
        audit.pop("verified_live_home_favorite", None)
        audit.pop("verified_live_away_underdog", None)
        audit["verified_live_home_underdog"] = altered["home_team"]
        audit["verified_live_away_favorite"] = altered["away_team"]

        spread = next(
            row for row in altered["markets"]
            if row["market"] == "spread"
            and row["timing"] == "live"
            and row["source_company"] == "Crow*"
        )
        # Provider raw sign is deliberately negative; audited favorite identity
        # is authoritative for the canonical home-team signed line.
        spread["raw_line"] = -2.5
        spread["line"] = 2.5
        spread["source_row"][3] = "-2.5"

        parsed = parse_titan007_nba_page_capture(altered)
        matching = next(
            row for row in parsed["markets"]
            if row["market"] == "spread"
            and row["timing"] == "live"
            and row["source_company"] == "Crow*"
        )

        self.assertTrue(parsed["parser_provenance"]["direction_audit_valid"])
        self.assertTrue(matching["direction_verified"])
        self.assertEqual(matching["line"], 2.5)


if __name__ == "__main__":
    unittest.main()
