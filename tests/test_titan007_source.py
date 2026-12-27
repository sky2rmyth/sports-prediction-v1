import unittest

from SHARED.titan007_source import (
    build_match_urls,
    extract_analysis_links,
    match_id_from_url,
    parse_football_home_handicap,
)


class Titan007SourceTests(unittest.TestCase):
    def test_basketball_urls_for_nba_and_cba(self):
        nba = build_match_urls("NBA", 729058)
        cba = build_match_urls("CBA", "729058")
        self.assertEqual(nba, cba)
        self.assertEqual(nba["spread"], "https://nba.titan007.com/odds/AsianOdds_n.aspx?id=729058")
        self.assertEqual(nba["total"], "https://nba.titan007.com/odds/OverDown_n.aspx?id=729058")

    def test_football_url(self):
        self.assertEqual(
            build_match_urls("FOOTBALL", 3004015)["analysis"],
            "https://zq.titan007.com/analysis/3004015cn.htm",
        )

    def test_rejects_bad_sport_and_id(self):
        with self.assertRaises(ValueError):
            build_match_urls("HOCKEY", 123)
        with self.assertRaises(ValueError):
            build_match_urls("NBA", "12x")

    def test_match_id_from_analysis_and_odds(self):
        self.assertEqual(match_id_from_url("https://nba.titan007.com/analysis/729058.htm"), "729058")
        self.assertEqual(match_id_from_url("https://nba.titan007.com/odds/AsianOdds_n.aspx?id=729058"), "729058")
        self.assertEqual(match_id_from_url("https://zq.titan007.com/analysis/3004015cn.htm"), "3004015")

    def test_rejects_untrusted_host(self):
        with self.assertRaises(ValueError):
            match_id_from_url("https://example.com/analysis/729058.htm")

    def test_extracts_only_recognized_fixture_links(self):
        html = '''
        <a href="https://nba.titan007.com/analysis/729058.htm">析</a>
        <a href="/analysis/729059.htm">析</a>
        <a href="https://evil.example/analysis/729060.htm">bad</a>
        '''
        self.assertEqual(
            extract_analysis_links(html, "NBA"),
            [
                {"match_id": "729058", "analysis_url": "https://nba.titan007.com/analysis/729058.htm"},
                {"match_id": "729059", "analysis_url": "https://nba.titan007.com/analysis/729059.htm"},
            ],
        )

    def test_extracts_football_ids_from_europe_odds_handler(self):
        html = '<a href="javascript:EuropeOdds(3004015)">欧</a>'
        self.assertEqual(
            extract_analysis_links(html, "FOOTBALL"),
            [{"match_id": "3004015", "analysis_url": "https://zq.titan007.com/analysis/3004015cn.htm"}],
        )

    def test_home_side_handicap_notation(self):
        cases = {
            "*半球": -0.5, "平/半": -0.25, "半/一": -0.75,
            "一球": -1.0, "受平/半": 0.25, "受半球": 0.5,
            "受半/一": 0.75, "受一球": 1.0, "平手": 0.0,
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(parse_football_home_handicap(raw, perspective="home"), expected)

    def test_away_perspective_is_inverted_only_when_explicit(self):
        self.assertEqual(parse_football_home_handicap("半球", perspective="away"), 0.5)
        with self.assertRaises(ValueError):
            parse_football_home_handicap("*半球", perspective="away")
        with self.assertRaises(ValueError):
            parse_football_home_handicap("半球", perspective="unknown")

    def test_unknown_notation_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "UNRECOGNIZED_ASIAN_HANDICAP"):
            parse_football_home_handicap("三/四球", perspective="home")


if __name__ == "__main__":
    unittest.main()
