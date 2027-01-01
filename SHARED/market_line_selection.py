"""Fail-closed market-line selection from paired bookmaker page snapshots.

The selector never guesses handicap orientation. It requires at least three
distinct bookmakers with verified current quotes. Opening quotes are retained
for movement analysis when their direction is independently verified, but an
unverified opening row cannot invalidate a correctly audited current line.
"""
from __future__ import annotations

import math
from statistics import median
from typing import Any


MIN_BOOKMAKERS = 3


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _valid_price_pair(odds: Any, first: str, second: str) -> bool:
    if not isinstance(odds, dict):
        return False
    odds_format = str(odds.get("odds_format", "")).lower()
    a, b = _number(odds.get(first)), _number(odds.get(second))
    if a is None or b is None:
        return False
    if odds_format == "decimal":
        return a > 1.0 and b > 1.0
    if odds_format == "hong_kong":
        return a > 0.0 and b > 0.0
    return False


def select_market_lines(page_markets: dict[str, Any], *, minimum_bookmakers: int = MIN_BOOKMAKERS,
                        max_handicap_gap: float = 1.5, max_total_gap: float = 1.0) -> dict[str, Any]:
    """Select median current line only from distinct paired, valid bookmaker quotes.

    Returns independent handicap/total decisions. A blocked market has no line.
    """
    books = page_markets.get("bookmakers", [])
    if not isinstance(books, list):
        raise ValueError("MARKET_SELECTION_BOOKMAKERS_INVALID")

    result: dict[str, Any] = {"asian_handicap": None, "total": None}
    for market in ("asian_handicap", "total"):
        candidates = []
        seen = set()
        for book in books:
            if not isinstance(book, dict) or book.get("market") != market:
                continue
            company = str(book.get("company") or "").strip()
            opening = book.get("opening")
            current = book.get("current")
            # Compare movement only from a genuinely paired opening/current quote.
            if (not company or company in seen or not isinstance(opening, dict)
                    or not opening or not isinstance(current, dict) or not current):
                continue
            if market == "asian_handicap":
                if current.get("direction_verified") is not True:
                    continue
                current_line = _number(current.get("home_signed_line"))
                if current_line is None:
                    continue
                if not _valid_price_pair(current.get("odds"), "home_handicap_odds", "away_handicap_odds"):
                    continue
                opening_line = (
                    _number(opening.get("home_signed_line"))
                    if opening.get("direction_verified") is True else None
                )
                if (opening_line is None or
                        not _valid_price_pair(opening.get("odds"),
                                              "home_handicap_odds", "away_handicap_odds")):
                    continue
            else:
                current_line = _number(current.get("total_line"))
                if current_line is None:
                    continue
                if not _valid_price_pair(current.get("odds"), "over_odds", "under_odds"):
                    continue
                opening_line = _number(opening.get("total_line"))
                if (opening_line is None or
                        not _valid_price_pair(opening.get("odds"), "over_odds", "under_odds")):
                    continue
            line = current_line
            seen.add(company)
            candidates.append({
                "company": company, "opening_line": opening_line, "current_line": line,
                "opening_raw_line": opening.get("raw_line"),
                "current_raw_line": current.get("raw_line"),
                "opening_direction_verified": (
                    opening.get("direction_verified") is True
                    if market == "asian_handicap" else opening_line is not None
                ),
            })

        if len(candidates) < minimum_bookmakers:
            result[market] = {
                "status": "PASS_INSUFFICIENT_VERIFIED_BOOKMAKERS",
                "line": None, "company_count": len(candidates),
                "required_company_count": minimum_bookmakers,
                "publish_blocked": True, "evidence": candidates,
            }
            continue

        values = [item["current_line"] for item in candidates]
        center = float(median(values))
        gap = max(abs(value - center) for value in values)
        sign_conflict = market == "asian_handicap" and min(values) < 0 < max(values)
        limit = max_handicap_gap if market == "asian_handicap" else max_total_gap
        blocked = sign_conflict or gap > limit
        result[market] = {
            "status": ("PASS_DIRECTION_CONFLICT" if sign_conflict else
                       "PASS_BOOKMAKER_DIVERGENCE" if gap > limit else "SELECTED_MEDIAN"),
            "line": None if blocked else center,
            "company_count": len(candidates),
            "median_line": center,
            "max_gap_from_median": round(gap, 4),
            "publish_blocked": blocked,
            "selection_method": "median_of_distinct_verified_current_bookmakers",
            "opening_direction_verified_company_count": sum(
                1 for item in candidates if item.get("opening_direction_verified")
            ),
            "evidence": candidates,
        }
    return result
