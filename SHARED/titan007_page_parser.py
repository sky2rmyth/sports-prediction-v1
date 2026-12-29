"""Titan007 match-page HTML snapshot parser.

Parses the visible "即时走势比较" bookmaker table. It intentionally keeps the
Asian-handicap source line unsigned: Titan007's row label alone does not prove
the canonical home-team sign convention.
"""
from __future__ import annotations

from html.parser import HTMLParser
from typing import Any
import re


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables = 0
        self.in_table = False
        self.depth = 0
        self.in_cell = False
        self.cell_depth = 0
        self.cell_parts: list[str] = []
        self.row: list[str] = []
        self.rows: list[list[str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "table":
            if not self.in_table:
                self.in_table = True
                self.depth = 1
                self.tables += 1
            else:
                self.depth += 1
        elif self.in_table and tag.lower() == "tr":
            self.row = []
        elif self.in_table and tag.lower() in {"td", "th"}:
            self.in_cell = True
            self.cell_depth = self.depth
            self.cell_parts = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self.in_table and tag in {"td", "th"} and self.in_cell:
            self.row.append(" ".join("".join(self.cell_parts).split()))
            self.in_cell = False
            self.cell_parts = []
        elif self.in_table and tag == "tr":
            if self.row:
                self.rows.append(self.row)
            self.row = []
        elif self.in_table and tag == "table":
            self.depth -= 1
            if self.depth == 0:
                self.in_table = False

    def handle_data(self, data: str) -> None:
        if self.in_table and self.in_cell:
            self.cell_parts.append(data)


def _num(value: str) -> float | None:
    try:
        result = float(value.strip())
    except (TypeError, ValueError):
        return None
    return result if result == result and abs(result) != float("inf") else None


def _line(value: str) -> float | None:
    """Convert common Asian total line notation; return None for unsupported text."""
    value = value.strip().replace(" ", "")
    if not value:
        return None
    if re.fullmatch(r"-?\d+(?:\.\d+)?", value):
        return float(value)
    parts = value.split("/")
    if len(parts) == 2:
        a, b = (float(x) for x in parts)
        return (a + b) / 2
    return None




def _football_home_handicap(value: str) -> float | None:
    """Parse Titan007's explicitly home-column Asian-handicap notation.

    The visible table contract is checked separately before this conversion is
    trusted. Unknown notation stays unverified; it is never guessed.
    """
    raw = re.sub(r"\s+", "", str(value)).replace("＊", "*")
    # Titan007 prefixes an asterisk when the away team is giving the handicap.
    # Normalize to the home-team perspective: plain 平/半 = -0.25,
    # while *平/半 = +0.25 (home receives a quarter).
    away_gives = raw.startswith("*")
    raw = raw.lstrip("*")
    if not raw:
        return None
    receiving = raw.startswith("受") or raw.startswith("受让")
    if raw.startswith("受让"):
        raw = raw[2:]
    elif raw.startswith("受"):
        raw = raw[1:]
    values = {
        "平手": 0.0, "平盘": 0.0, "平手盘": 0.0,
        "平/半": 0.25, "平半": 0.25, "平手/半球": 0.25,
        "半球": 0.5, "半/一": 0.75, "半一": 0.75,
        "一球": 1.0, "一/球半": 1.25, "一球/球半": 1.25,
        "球半": 1.5, "球半/两球": 1.75, "两球": 2.0,
        "两/两球半": 2.25, "两球半": 2.5,
    }
    magnitude = values.get(raw)
    if magnitude is None:
        return None
    if receiving:
        return magnitude
    return magnitude if away_gives else -magnitude


def _has_home_perspective_ah_columns(rows: list[list[str]]) -> bool:
    """Require the explicit Titan007 group and subcolumn headers."""
    for index, row in enumerate(rows[:-1]):
        if "实际最新亚盘" not in row:
            continue
        subheaders = [re.sub(r"\s+", "", cell) for cell in rows[index + 1]]
        return len(subheaders) >= 9 and subheaders[6:9] == ["主队", "亚让", "客队"]
    return False


def _capture_visible_rows(raw_html: str) -> list[list[str]]:
    marker = "即时走势比较"
    pos = raw_html.find(marker)
    if pos < 0:
        raise ValueError("TITAN007_TABLE_NOT_FOUND: missing 即时走势比较 marker")
    parser = _TableParser()
    parser.feed(raw_html[pos + len(marker):])
    # The first table after the marker is the company movement table.
    rows = parser.rows
    if not rows:
        raise ValueError("TITAN007_TABLE_EMPTY: no rows after movement marker")
    return rows


def _verified_home_line(capture: dict[str, Any], company: str, timing: str,
                        raw_line: str) -> float | None:
    """Use only matching normalized evidence to establish the home-side sign."""
    try:
        target = _line(raw_line)
    except (TypeError, ValueError):
        target = None
    target_text = " ".join(str(raw_line).split())
    for row in capture.get("markets", []):
        if not isinstance(row, dict):
            continue
        source_market = str(row.get("market", "")).lower()
        source_timing = {"current": "live", "即时": "live", "初盘": "opening"}.get(
            str(row.get("timing", "")).lower(), str(row.get("timing", "")).lower()
        )
        source_raw_text = " ".join(str(row.get("raw_line", "")).split())
        try:
            source_raw = _line(str(row.get("raw_line", "")))
        except (TypeError, ValueError):
            source_raw = None
        raw_matches = source_raw_text == target_text or (target is not None and source_raw == target)
        signed = _num(str(row.get("line", "")))
        if (source_market in {"handicap", "spread", "asian_handicap"}
                and row.get("source_company") == company
                and source_timing == timing
                and row.get("direction_verified") is True
                and raw_matches and signed is not None):
            return signed
    return None


def parse_titan007_page_capture(capture: dict[str, Any]) -> dict[str, Any]:
    """Extract per-company opening/current 1X2, AH and totals from raw_excerpt."""
    raw = capture.get("raw_excerpt")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("TITAN007_RAW_HTML_REQUIRED: raw_excerpt is missing")
    rows = _capture_visible_rows(raw)
    home_ah_columns_verified = _has_home_perspective_ah_columns(rows)
    markets: list[dict[str, Any]] = []
    companies: dict[str, dict[str, Any]] = {}
    current_company: str | None = None
    for row in rows:
        if len(row) >= 14 and row[1] in {"初", "即时", "滚球"}:
            # Visible columns: company, timing, 1X2(3), converted AH(3),
            # actual AH(3), totals(3). The actual AH columns are 8..10.
            current_company = row[0].strip()
            if not current_company:
                raise ValueError("TITAN007_COMPANY_LABEL_EMPTY")
            companies.setdefault(current_company, {})
            timing = {"初": "opening", "即时": "live", "滚球": "live"}[row[1]]
            values = row[2:14]
            if len(values) != 12:
                raise ValueError(f"TITAN007_ROW_WIDTH_INVALID: {current_company} {row[1]}")
            h, d, a = (_num(x) for x in values[0:3])
            if all(x is not None for x in (h, d, a)):
                markets.append({"market": "1x2", "source_company": current_company,
                                "timing": timing, "odds_home": h, "odds_draw": d,
                                "odds_away": a, "odds_format": "decimal",
                                "source_row": row[:14]})
            # Actual/latest AH triplet, not the derived "欧转亚盘" triplet.
            ah_home, ah_raw_line, ah_away = values[6:9]
            ahh, aha = _num(ah_home), _num(ah_away)
            if ah_raw_line.strip() and ahh is not None and aha is not None:
                parsed_home_line = _football_home_handicap(ah_raw_line) if home_ah_columns_verified else None
                corroborated_line = _verified_home_line(
                    capture, current_company, timing, ah_raw_line.strip()
                )
                if home_ah_columns_verified and corroborated_line is not None:
                    if parsed_home_line is None or abs(parsed_home_line - corroborated_line) > 1e-6:
                        parsed_home_line = None
                elif not home_ah_columns_verified:
                    parsed_home_line = corroborated_line
                markets.append({"market": "asian_handicap",
                                "source_company": current_company, "timing": timing,
                                "raw_line": ah_raw_line.strip(),
                                "line": parsed_home_line,
                                "odds_home": ahh, "odds_away": aha, "odds_format": "hong_kong",
                                "direction_verified": parsed_home_line is not None,
                                "source_row": row[:14]})
            over, raw_total, under = values[9:12]
            ov, un = _num(over), _num(under)
            total_line = _line(raw_total)
            if total_line is not None and ov is not None and un is not None:
                markets.append({"market": "total", "source_company": current_company,
                                "timing": timing, "line": total_line,
                                "raw_line": raw_total.strip(), "odds_over": ov,
                                "odds_under": un, "odds_format": "hong_kong", "source_row": row[:14]})
        elif len(row) >= 2 and row[0].strip() in {"即时", "滚球"}:
            # Some captures omit the repeated company label on the live row.
            if current_company is None:
                raise ValueError("TITAN007_LIVE_ROW_WITHOUT_COMPANY")
            timing = "live"
            values = row[1:13]
            if len(values) == 12:
                h, d, a = (_num(x) for x in values[0:3])
                if all(x is not None for x in (h, d, a)):
                    markets.append({"market": "1x2", "source_company": current_company,
                                    "timing": timing, "odds_home": h, "odds_draw": d,
                                    "odds_away": a, "odds_format": "decimal",
                                    "source_row": row})
                ahh, ahline, aha = _num(values[6]), values[7], _num(values[8])
                if ahline.strip() and ahh is not None and aha is not None:
                    parsed_home_line = _football_home_handicap(ahline) if home_ah_columns_verified else None
                    corroborated_line = _verified_home_line(
                        capture, current_company, timing, ahline.strip()
                    )
                    if home_ah_columns_verified and corroborated_line is not None:
                        if parsed_home_line is None or abs(parsed_home_line - corroborated_line) > 1e-6:
                            parsed_home_line = None
                    elif not home_ah_columns_verified:
                        parsed_home_line = corroborated_line
                    markets.append({"market": "asian_handicap", "source_company": current_company,
                                    "timing": timing, "raw_line": ahline.strip(),
                                    "line": parsed_home_line,
                                    "odds_home": ahh, "odds_away": aha, "odds_format": "hong_kong",
                                    "direction_verified": parsed_home_line is not None, "source_row": row})
                ov, total_raw, un = _num(values[9]), values[10], _num(values[11])
                total_line = _line(total_raw)
                if total_line is not None and ov is not None and un is not None:
                    markets.append({"market": "total", "source_company": current_company,
                                    "timing": timing, "line": total_line,
                                    "raw_line": total_raw.strip(), "odds_over": ov,
                                    "odds_under": un, "odds_format": "hong_kong", "source_row": row})
    if not markets:
        raise ValueError("TITAN007_NO_MARKET_ROWS_PARSED")
    result = {k: v for k, v in capture.items() if k != "raw_excerpt"}
    result["markets"] = markets
    result["parser_provenance"] = {
        "parser": "titan007_visible_movement_table_v1",
        "source_section": "即时走势比较",
        "company_labels": sorted(companies),
        "market_rows": len(markets),
        "home_perspective_ah_columns_verified": home_ah_columns_verified,
        "asian_handicap_direction_verified": any(x.get("market") == "asian_handicap" and x.get("direction_verified") is True for x in markets),
    }
    return result
