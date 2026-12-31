"""Normalize archived Titan007 opening/live observations into model page-market rows.

Only pairs same event, team identity, bookmaker and market. The archive's "live"
label means current snapshot, not necessarily in-play: both captures must precede
kickoff. AH rows are excluded unless direction_verified is explicitly true.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Iterable


def _dt(value):
    if not value:
        return None
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def normalize_observations(observations: Iterable[dict],
                           snapshots: Iterable[dict],
                           event_id: str | None = None) -> dict:
    snaps = {str(s.get("snapshot_id")): s for s in snapshots
             if s.get("snapshot_id")}
    groups = defaultdict(dict)
    rejected = defaultdict(int)
    for row in observations:
        if event_id and str(row.get("event_id")) != str(event_id):
            continue
        market = str(row.get("market", "")).lower()
        timing = str(row.get("timing", "")).lower()
        if market not in {"1x2", "asian_handicap", "total"} or timing not in {"opening", "live"}:
            continue
        snap = snaps.get(str(row.get("snapshot_id")), {})
        # A snapshot without kickoff metadata cannot establish pre-match timing.
        kickoff = _dt(snap.get("event_time"))
        captured = _dt(row.get("captured_at") or snap.get("captured_at"))
        if kickoff is None or captured is None or captured >= kickoff:
            rejected["missing_or_not_pregame_timestamp"] += 1
            continue
        if str(row.get("period", "full_match")) != "full_match":
            rejected["non_full_match_market"] += 1
            continue
        if market == "asian_handicap" and row.get("direction_verified") is not True:
            rejected["unverified_ah_direction"] += 1
            continue
        event = str(row.get("event_id"))
        home, away = str(row.get("home_team", "")), str(row.get("away_team", ""))
        book = str(row.get("source_company", ""))
        if not event or not home or not away or not book:
            rejected["missing_event_team_or_bookmaker"] += 1
            continue
        if (str(snap.get("home_team", home)) != home or
                str(snap.get("away_team", away)) != away):
            rejected["snapshot_team_mismatch"] += 1
            continue
        key = (event, home, away, book, market)
        if timing in groups[key]:
            # Keep the latest timestamp within a timing bucket, never mix books.
            old = groups[key][timing]
            old_dt = _dt(old.get("captured_at"))
            if old_dt and captured <= old_dt:
                continue
        groups[key][timing] = row

    bookmakers = []
    for (event, home, away, book, market), pair in groups.items():
        if "opening" not in pair or "live" not in pair:
            rejected["unpaired_opening_current"] += 1
            continue
        opening, current = pair["opening"], pair["live"]
        def price_map(r):
            if market == "1x2":
                return {"home": r.get("odds_home"), "draw": r.get("odds_draw"),
                        "away": r.get("odds_away"), "odds_format": "decimal"}
            if market == "asian_handicap":
                return {"home_handicap_odds": r.get("odds_home"),
                        "away_handicap_odds": r.get("odds_away"),
                        "odds_format": "decimal"}
            return {"over_odds": r.get("odds_over"), "under_odds": r.get("odds_under"),
                    "odds_format": "decimal"}
        op, cp = price_map(opening), price_map(current)
        price_keys = (("home", "draw", "away") if market == "1x2" else
                      ("home_handicap_odds", "away_handicap_odds") if market == "asian_handicap" else
                      ("over_odds", "under_odds"))
        if not all(isinstance(x, (int, float)) and x > 1 for x in
                   [op.get(k) for k in price_keys] + [cp.get(k) for k in price_keys]):
            rejected["invalid_or_missing_prices"] += 1
            continue
        opening_row = {"odds": op}
        current_row = {"odds": cp}
        if market == "asian_handicap":
            opening_row["home_signed_line"] = opening.get("line")
            current_row["home_signed_line"] = current.get("line")
        elif market == "total":
            opening_row["total_line"] = opening.get("line")
            current_row["total_line"] = current.get("line")
        if market != "1x2" and not all(isinstance(x, (int, float)) for x in (
                opening_row.get("home_signed_line", opening_row.get("total_line")),
                current_row.get("home_signed_line", current_row.get("total_line")))):
            rejected["missing_market_line"] += 1
            continue
        bookmakers.append({
            "event_id": event, "home_team": home, "away_team": away,
            "source_company": book, "market": market,
            "opening": opening_row, "current": current_row,
            "opening_captured_at": opening.get("captured_at"),
            "current_captured_at": current.get("captured_at"),
            "direction_verified": (True if market == "asian_handicap" else None),
        })
    return {
        "event_id": str(event_id) if event_id else None,
        "bookmakers": bookmakers,
        "audit": {
            "paired_book_market_rows": len(bookmakers),
            "rejected": dict(rejected),
            "policy": "same_event_same_teams_same_book_same_market; pre_kickoff_only; "
                      "asian_handicap_requires_verified_home_signed_direction",
        },
    }
