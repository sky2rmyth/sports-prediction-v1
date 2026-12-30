"""Titan007 CBA visible handicap/total table parser.

The source table labels columns as home / handicap / away. The raw handicap
magnitude is not assigned a signed home line by assumption: a matching,
direction-verified normalized source row must corroborate it.
"""
from __future__ import annotations

from html.parser import HTMLParser
from typing import Any
import re


class _Rows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = []
        self.cell = None
        self.in_table = False
        self.table_done = False

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag == "table" and not self.table_done:
            self.in_table = True
        elif self.in_table and tag == "tr":
            self.row = []
        elif self.in_table and tag in {"td", "th"}:
            self.cell = []

    def handle_data(self, data):
        if self.in_table and self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if not self.in_table:
            return
        if tag in {"td", "th"} and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr":
            if self.row:
                self.rows.append(self.row)
            self.row = []
        elif tag == "table":
            self.in_table = False
            self.table_done = True


def _number(value):
    try:
        result = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return result if result == result and abs(result) != float("inf") else None


def _decimal_from_hk(value):
    number = _number(value)
    return None if number is None else round(number + 1.0, 6)


def _verified_spread(capture, company, timing, raw_line):
    """Accept only corroboration that follows Titan007 CBA's signed-line rule.

    In this table the handicap column is favorite-signed: positive means the
    home side gives points; negative means the home side receives points.
    Therefore the home-team signed line is always the negative of raw_line.
    """
    target = _number(raw_line)
    if target is None:
        return None
    expected_home_signed = -target
    for row in capture.get("markets", []):
        if not isinstance(row, dict):
            continue
        candidate = _number(row.get("line"))
        if (row.get("market") in {"spread", "asian_handicap"}
                and row.get("source_company") == company
                and row.get("timing") == timing
                and row.get("direction_verified") is True
                and _number(row.get("raw_line")) == target
                and candidate is not None
                and abs(candidate - expected_home_signed) <= 1e-9):
            return candidate
    return None


def validate_normalized_cba_capture(capture: dict[str, Any]) -> dict[str, Any]:
    """Fail closed if a structured Titan007 CBA row contradicts its sign rule."""
    rows = capture.get("markets")
    if not isinstance(rows, list):
        raise ValueError("TITAN007_CBA_MARKETS_REQUIRED")
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or row.get("market") not in {"spread", "asian_handicap"}:
            continue
        if row.get("direction_verified") is not True:
            continue
        raw = _number(row.get("raw_line"))
        line = _number(row.get("line"))
        if raw is None or line is None or abs(line + raw) > 1e-9:
            raise ValueError(
                f"TITAN007_CBA_SIGN_CONVENTION_MISMATCH: markets[{index}] "
                "requires home_signed_line == -raw_line"
            )
    return capture


def parse_titan007_cba_page_capture(capture: dict[str, Any]) -> dict[str, Any]:
    """Parse the first Titan007 CBA odds table and corroborate home-line signs."""
    raw = capture.get("raw_excerpt")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("TITAN007_CBA_RAW_HTML_REQUIRED")
    parser = _Rows()
    parser.feed(raw)
    rows = parser.rows
    if not rows:
        raise ValueError("TITAN007_CBA_TABLE_EMPTY")
    header = [x.strip() for x in rows[0]]
    if header[:8] != ["公司", "", "主队", "让分", "客队", "大分", "总分", "小分"]:
        raise ValueError("TITAN007_CBA_HEADER_UNSUPPORTED")
    markets = []
    current_company = None
    for row in rows[1:]:
        if len(row) >= 8 and row[1] == "初":
            current_company = row[0].strip()
            timing = "opening"
            vals = row[2:8]
        elif len(row) >= 7 and row[0] in {"即时", "滚球"}:
            if not current_company:
                raise ValueError("TITAN007_CBA_LIVE_WITHOUT_COMPANY")
            timing = "live"
            vals = row[1:7]
        else:
            continue
        if len(vals) != 6:
            raise ValueError(f"TITAN007_CBA_ROW_WIDTH_INVALID:{current_company}:{timing}")
        home_hk, raw_spread, away_hk, over_hk, raw_total, under_hk = vals
        home_dec, away_dec = _decimal_from_hk(home_hk), _decimal_from_hk(away_hk)
        over_dec, under_dec = _decimal_from_hk(over_hk), _decimal_from_hk(under_hk)
        spread_mag, total_line = _number(raw_spread), _number(raw_total)
        if spread_mag is not None and home_dec is not None and away_dec is not None:
            signed = _verified_spread(capture, current_company, timing, raw_spread)
            markets.append({
                "market": "asian_handicap", "source_company": current_company,
                "timing": timing, "raw_line": raw_spread,
                "line": signed, "direction_verified": signed is not None,
                "odds_home": home_dec, "odds_away": away_dec,
                "source_odds_format": "hong_kong",
                "source_row": row,
            })
        if total_line is not None and over_dec is not None and under_dec is not None:
            markets.append({
                "market": "total", "source_company": current_company,
                "timing": timing, "line": total_line, "raw_line": raw_total,
                "odds_over": over_dec, "odds_under": under_dec,
                "source_odds_format": "hong_kong",
                "source_row": row,
            })
    if not markets:
        raise ValueError("TITAN007_CBA_NO_MARKET_ROWS")
    result = {key: value for key, value in capture.items() if key != "raw_excerpt"}
    result["markets"] = markets
    result["parser_provenance"] = {
        "parser": "titan007_cba_visible_odds_table_v1",
        "source_header": header[:8],
        "company_labels": sorted({x["source_company"] for x in markets}),
        "market_rows": len(markets),
        "spread_direction_requires_normalized_row_corroboration": True,
    }
    return result
