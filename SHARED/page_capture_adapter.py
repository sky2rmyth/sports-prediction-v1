"""Normalize an already-extracted Titan007 page capture into per-book market snapshots.

This module deliberately does not infer bookmaker row positions from arbitrary page text.
The upstream capture must provide normalized market rows with company, timing, line,
prices, and an explicit direction_verified flag for Asian handicap rows.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any


def _finite_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


def build_bookmaker_market_snapshots(capture: dict[str, Any]) -> dict[str, Any]:
    """Return per-book opening/current snapshots and market evidence.

    Accepted market names: 1x2, asian_handicap, total.
    Timing aliases: opening, live/current, closing.
    A handicap line is used only when direction_verified is explicitly true.
    """
    rows = capture.get("markets")
    if not isinstance(rows, list):
        raise ValueError("PAGE_CAPTURE_MARKETS_REQUIRED: markets must be a list")

    grouped: dict[tuple[str, str], dict[str, dict[str, Any]]] = defaultdict(dict)
    companies: set[str] = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"PAGE_CAPTURE_ROW_INVALID: markets[{index}] must be an object")
        market = str(row.get("market", "")).lower()
        company = str(row.get("source_company") or row.get("source_label") or "").strip()
        timing = str(row.get("timing", "")).lower()
        timing = {"current": "live", "即时": "live", "初盘": "opening", "收盘": "closing"}.get(timing, timing)
        if market == "spread":
            market = "asian_handicap"
        if market not in {"1x2", "asian_handicap", "total"}:
            continue
        if not company:
            raise ValueError(f"PAGE_CAPTURE_COMPANY_REQUIRED: markets[{index}]")
        if timing not in {"opening", "live", "closing"}:
            raise ValueError(f"PAGE_CAPTURE_TIMING_INVALID: markets[{index}]")
        snap: dict[str, Any] = {"source_row": row.get("source_row")}
        line = _finite_number(row.get("line"))
        if market == "asian_handicap":
            # Preserve the exact source notation even when its team-side sign
            # convention has not been verified.
            if row.get("raw_line") is not None:
                snap["raw_line"] = row.get("raw_line")
            if row.get("direction_verified") is not True:
                # Preserve the row as evidence but never normalize an unverified sign.
                snap["direction_verified"] = False
            elif line is None:
                raise ValueError(f"PAGE_CAPTURE_HANDICAP_LINE_REQUIRED: markets[{index}]")
            else:
                snap["home_signed_line"] = line
                snap["direction_verified"] = True
                snap["raw_line"] = row.get("raw_line")
            home = _finite_number(row.get("odds_home", row.get("home_odds")))
            away = _finite_number(row.get("odds_away", row.get("away_odds")))
            if home is not None and away is not None:
                snap["odds"] = {"odds_format": str(row.get("odds_format") or "decimal").lower(),
                                "home_handicap_odds": home, "away_handicap_odds": away}
        elif market == "total":
            if line is not None:
                snap["total_line"] = line
            over = _finite_number(row.get("odds_over", row.get("over_odds")))
            under = _finite_number(row.get("odds_under", row.get("under_odds")))
            if over is not None and under is not None:
                snap["odds"] = {"odds_format": str(row.get("odds_format") or "decimal").lower(), "over_odds": over, "under_odds": under}
        else:
            home, draw, away = (_finite_number(row.get(k)) for k in ("odds_home", "odds_draw", "odds_away"))
            if all(v is not None for v in (home, draw, away)):
                snap["odds"] = {"odds_format": "decimal", "home": home, "draw": draw, "away": away}
        grouped[(company, market)][timing] = snap
        companies.add(company)

    bookmakers = []
    market_rows: dict[str, dict[str, Any]] = {"asian_handicap": {}, "total": {}, "1x2": {}}
    for (company, market), times in sorted(grouped.items()):
        opening = times.get("opening")
        current = times.get("live") or times.get("closing")
        if opening is None and current is None:
            continue
        entry = {"company": company, "market": market,
                 "opening": opening or {}, "current": current or {},
                 "closing": times.get("closing")}
        bookmakers.append(entry)
        if opening is not None and current is not None:
            market_rows[market].setdefault("paired_company_count", 0)
            market_rows[market]["paired_company_count"] += 1

    handicap_lines = [
        b["current"]["home_signed_line"] for b in bookmakers
        if b["market"] == "asian_handicap"
        and b["current"].get("direction_verified") is True
        and _finite_number(b["current"].get("home_signed_line")) is not None
    ]
    return {
        "bookmakers": bookmakers,
        "company_home_lines": handicap_lines,
        "company_count": len(companies),
        "paired_company_counts": {
            market: details.get("paired_company_count", 0)
            for market, details in market_rows.items()
        },
        "capture_id": capture.get("snapshot_id"),
        "source_url": capture.get("source_url"),
        "captured_at": capture.get("captured_at"),
    }
