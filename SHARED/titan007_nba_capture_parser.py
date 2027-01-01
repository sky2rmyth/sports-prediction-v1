"""Validate and normalize Titan007 NBA browser-extracted bookmaker rows.

This is a structured-capture adapter, not an HTML parser: the archived NBA
samples contain browser text plus normalized source_row arrays, not raw HTML.
It derives the sign from the audited favorite identity for each timing bucket.
The source's raw sign is not a reliable home/away indicator; only its magnitude
is used. Opening direction requires its own explicit audit.
"""
from __future__ import annotations

from typing import Any


_EXPECTED_CONVENTION = (
    "home_spread added to home score; negative means home team gives points"
)
_EXPECTED_HEADER = "公司 / 主队 / 让分 / 客队"


def _number(value: Any) -> float | None:
    try:
        result = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return result if result == result and abs(result) != float("inf") else None


def _close(a: Any, b: Any, tolerance: float = 0.011) -> bool:
    left, right = _number(a), _number(b)
    return left is not None and right is not None and abs(left - right) <= tolerance


def _timing(value: Any) -> str | None:
    return {"初": "opening", "opening": "opening",
            "即时": "live", "current": "live", "live": "live"}.get(str(value).strip())


def _decimal_from_hk(value: Any) -> float | None:
    number = _number(value)
    return None if number is None else round(number + 1.0, 6)


def parse_titan007_nba_page_capture(capture: dict[str, Any]) -> dict[str, Any]:
    """Normalize verified Titan007 NBA structured rows; never infer raw HTML."""
    source_url = str(capture.get("source_url", "")).lower()
    if "nba.titan007.com" not in source_url:
        raise ValueError("TITAN007_NBA_SOURCE_UNSUPPORTED")
    if str(capture.get("sport", "")).lower() != "nba":
        raise ValueError("TITAN007_NBA_SPORT_MISMATCH")

    rows = capture.get("markets")
    if not isinstance(rows, list):
        raise ValueError("TITAN007_NBA_STRUCTURED_MARKETS_REQUIRED")

    audit = capture.get("direction_audit")
    # A direction audit is valid only for this exact event orientation.
    # A stale/copied audit from another fixture must never authorize a sign.
    home = str(capture.get("home_team") or "").strip()
    away = str(capture.get("away_team") or "").strip()
    audit_home_favorite = (
        str(audit.get("verified_live_home_favorite") or "").strip() == home
        and str(audit.get("verified_live_away_underdog") or "").strip() == away
    ) if isinstance(audit, dict) else False
    audit_home_underdog = (
        str(audit.get("verified_live_home_underdog") or "").strip() == home
        and str(audit.get("verified_live_away_favorite") or "").strip() == away
    ) if isinstance(audit, dict) else False
    audit_opening_home_favorite = (
        str(audit.get("verified_opening_home_favorite") or "").strip() == home
        and str(audit.get("verified_opening_away_underdog") or "").strip() == away
    ) if isinstance(audit, dict) else False
    audit_opening_home_underdog = (
        str(audit.get("verified_opening_home_underdog") or "").strip() == home
        and str(audit.get("verified_opening_away_favorite") or "").strip() == away
    ) if isinstance(audit, dict) else False
    audit_valid = (
        isinstance(audit, dict)
        and audit.get("convention") == _EXPECTED_CONVENTION
        and audit.get("page_header") == _EXPECTED_HEADER
        and (audit_home_favorite or audit_home_underdog)
    )

    normalized = []
    seen: set[tuple[str, str]] = set()
    companies: set[str] = set()
    verified_spreads = 0
    rejected_spreads = 0

    for row in rows:
        if not isinstance(row, dict) or row.get("market") not in {"spread", "total"}:
            continue
        source_row = row.get("source_row")
        if not isinstance(source_row, list) or len(source_row) < 8:
            continue
        company = str(row.get("source_company") or "").strip()
        timing = _timing(row.get("timing"))
        if not company or timing is None:
            continue
        if str(source_row[0]).strip() != company or _timing(source_row[1]) != timing:
            continue
        key = (company, timing)
        if key in seen:
            continue
        seen.add(key)
        companies.add(company)

        raw_handicap = _number(source_row[3])
        total_line = _number(source_row[6])
        home_odds = _decimal_from_hk(source_row[2])
        away_odds = _decimal_from_hk(source_row[4])
        over_odds = _decimal_from_hk(source_row[5])
        under_odds = _decimal_from_hk(source_row[7])

        if raw_handicap is not None and home_odds is not None and away_odds is not None:
            # The raw sign is NOT a favorite indicator. The audited team-side
            # identity determines the canonical sign: home favorite => negative;
            # home underdog => positive. Opening and live are audited separately;
            # never project today's live favorite backward onto opening quotes.
            if timing == "live":
                home_favorite = audit_home_favorite
                home_underdog = audit_home_underdog
            else:
                home_favorite = audit_opening_home_favorite
                home_underdog = audit_opening_home_underdog
            signed_line = (
                -abs(raw_handicap) if home_favorite else
                abs(raw_handicap) if home_underdog else None
            ) if audit_valid and row.get("direction_verified") is True else None
            source_line = _number(row.get("line"))
            source_raw = _number(row.get("raw_line"))
            evidence_valid = (
                signed_line is not None
                and _close(source_raw, raw_handicap)
                and _close(source_line, signed_line)
                and _close(row.get("home_odds"), home_odds)
                and _close(row.get("away_odds"), away_odds)
            )
            if evidence_valid:
                verified_spreads += 1
            else:
                rejected_spreads += 1
                signed_line = None
            normalized.append({
                "market": "spread",
                "source_company": company,
                "timing": timing,
                "raw_line": raw_handicap,
                "line": signed_line,
                "direction_verified": evidence_valid,
                "odds_home": home_odds,
                "odds_away": away_odds,
                "odds_format": "decimal",
                "odds_format": "decimal",
                "source_odds_format": "hong_kong",
                "source_row": source_row,
            })

        if total_line is not None and over_odds is not None and under_odds is not None:
            normalized.append({
                "market": "total",
                "source_company": company,
                "timing": timing,
                "raw_line": total_line,
                "line": total_line,
                "odds_over": over_odds,
                "odds_under": under_odds,
                "source_odds_format": "hong_kong",
                "source_row": source_row,
            })

    if not normalized:
        raise ValueError("TITAN007_NBA_NO_VALID_MARKET_ROWS")

    result = {key: value for key, value in capture.items()
              if key not in {"raw_excerpt", "markets"}}
    result["markets"] = normalized
    result["parser_provenance"] = {
        "parser": "titan007_nba_structured_capture_v1",
        "raw_html_available": False,
        "source_row_count": len(seen),
        "company_count": len(companies),
        "verified_spread_rows": verified_spreads,
        "rejected_spread_rows": rejected_spreads,
        "direction_rule": "signed magnitude from event-and-timing-specific audited favorite identity; raw sign ignored",
        "direction_audit_valid": audit_valid,
    }
    return result
