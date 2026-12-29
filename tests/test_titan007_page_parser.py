import unittest

from SHARED.titan007_page_parser import parse_titan007_page_capture
from SHARED.page_capture_adapter import build_bookmaker_market_snapshots


HTML = """
即时走势比较
<table>
<tr><td>公司</td><td></td><td>欧洲指数</td><td>欧转亚盘</td><td>实际最新亚盘</td><td>进球数</td></tr>
<tr><td>主胜</td><td>和局</td><td>客胜</td><td>主队</td><td>亚让</td><td>客队</td><td>主队</td><td>亚让</td><td>客队</td><td>大球</td><td>盘口</td><td>小球</td></tr>
<tr><td>Crow*</td><td>初</td><td>2.27</td><td>4.10</td><td>2.72</td><td>0.95</td><td>平/半</td><td>0.90</td><td>0.96</td><td>平手</td><td>0.90</td><td>0.87</td><td>3.5</td><td>1.01</td></tr>
<tr><td>即时</td><td>2.20</td><td>4.00</td><td>2.90</td><td>0.90</td><td>平/半</td><td>0.95</td><td>0.97</td><td>平/半</td><td>0.92</td><td>0.87</td><td>3.5</td><td>1.01</td></tr>
</table>
"""


class Titan007PageParserTests(unittest.TestCase):
    def test_parses_visible_opening_and_live_company_rows(self):
        capture = {
            "snapshot_id": "titan-fixture-1",
            "source_url": "https://zq.titan007.com/analysis/example.htm",
            "captured_at": "2026-12-29T10:00:00+08:00",
            "home_team": "Home FC",
            "away_team": "Away FC",
            "raw_excerpt": HTML,
        }
        parsed = parse_titan007_page_capture(capture)
        self.assertEqual(parsed["parser_provenance"]["company_labels"], ["Crow*"])
        self.assertEqual(len(parsed["markets"]), 6)
        adapted = build_bookmaker_market_snapshots(parsed)
        self.assertEqual(adapted["company_count"], 1)
        self.assertEqual(adapted["paired_company_counts"]["1x2"], 1)
        self.assertEqual(adapted["paired_company_counts"]["total"], 1)
        one_x_two = next(x for x in adapted["bookmakers"] if x["market"] == "1x2")
        self.assertEqual(one_x_two["opening"]["odds"]["home"], 2.27)
        self.assertEqual(one_x_two["current"]["odds"]["away"], 2.90)
        total = next(x for x in adapted["bookmakers"] if x["market"] == "total")
        self.assertEqual(total["opening"]["total_line"], 3.5)
        ah = next(x for x in adapted["bookmakers"] if x["market"] == "asian_handicap")
        self.assertFalse(ah["current"]["direction_verified"])
        self.assertNotIn("home_signed_line", ah["current"])

    def test_missing_movement_table_fails_loudly(self):
        with self.assertRaisesRegex(ValueError, "TITAN007_TABLE_NOT_FOUND"):
            parse_titan007_page_capture({"raw_excerpt": "<html><table></table></html>"})


if __name__ == "__main__":
    unittest.main()
