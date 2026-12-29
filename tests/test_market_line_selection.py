import unittest

from SHARED.market_line_selection import select_market_lines


def book(company, ah_line, total_line=2.5, verified=True):
    ah = {
        "home_signed_line": ah_line, "direction_verified": verified,
        "raw_line": str(ah_line),
        "odds": {"odds_format": "decimal", "home_handicap_odds": 1.91, "away_handicap_odds": 1.91},
    }
    total = {
        "total_line": total_line,
        "odds": {"odds_format": "decimal", "over_odds": 1.91, "under_odds": 1.91},
    }
    return [
        {"company": company, "market": "asian_handicap", "opening": dict(ah), "current": dict(ah)},
        {"company": company, "market": "total", "opening": dict(total), "current": dict(total)},
    ]


class MarketLineSelectionTests(unittest.TestCase):
    def test_selects_median_only_from_three_distinct_verified_books(self):
        books = book("A", -2.5) + book("B", -2.5) + book("C", -3.0)
        result = select_market_lines({"bookmakers": books})
        self.assertEqual(result["asian_handicap"]["status"], "SELECTED_MEDIAN")
        self.assertEqual(result["asian_handicap"]["line"], -2.5)
        self.assertEqual(result["total"]["line"], 2.5)

    def test_selects_titan007_hong_kong_price_pairs(self):
        books = []
        for company in ("A", "B", "C"):
            total = {
                "total_line": 3.5,
                "odds": {"odds_format": "hong_kong", "over_odds": 0.87, "under_odds": 0.91},
            }
            books.append({"company": company, "market": "total",
                          "opening": dict(total), "current": dict(total)})
        result = select_market_lines({"bookmakers": books})
        self.assertEqual(result["total"]["status"], "SELECTED_MEDIAN")
        self.assertEqual(result["total"]["line"], 3.5)

    def test_blocks_unverified_handicap_even_when_numeric_line_exists(self):
        books = book("A", -2.5, verified=False) + book("B", -2.5) + book("C", -2.5)
        result = select_market_lines({"bookmakers": books})
        self.assertIsNone(result["asian_handicap"]["line"])
        self.assertEqual(result["asian_handicap"]["status"], "PASS_INSUFFICIENT_VERIFIED_BOOKMAKERS")

    def test_blocks_sign_conflict_and_large_divergence(self):
        books = book("A", -2.5) + book("B", -1.5) + book("C", 2.0)
        result = select_market_lines({"bookmakers": books})
        self.assertIsNone(result["asian_handicap"]["line"])
        self.assertEqual(result["asian_handicap"]["status"], "PASS_DIRECTION_CONFLICT")

    def test_requires_opening_and_current_paired_quotes(self):
        books = book("A", -2.5) + book("B", -2.5) + book("C", -2.5)
        books[0]["opening"] = {}
        result = select_market_lines({"bookmakers": books})
        self.assertEqual(result["asian_handicap"]["company_count"], 2)
        self.assertIsNone(result["asian_handicap"]["line"])

    def test_duplicate_company_does_not_count_twice(self):
        books = book("A", -2.5) + book("A", -2.5) + book("B", -2.5)
        result = select_market_lines({"bookmakers": books})
        self.assertEqual(result["asian_handicap"]["company_count"], 2)
        self.assertIsNone(result["asian_handicap"]["line"])


if __name__ == "__main__":
    unittest.main()
