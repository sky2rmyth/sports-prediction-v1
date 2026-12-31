"""Detect disagreement between model direction and opening-to-current line moves.

This is an explainability/risk diagnostic only. It never changes model
probabilities, market recommendations, or production calibration.
"""
from __future__ import annotations

import math
from statistics import median
from typing import Any


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _movement_signal(delta: float, negative: str, positive: str, threshold: float) -> str | None:
    if delta <= -threshold:
        return negative
    if delta >= threshold:
        return positive
    return None


def _first_number(mapping: dict, keys: tuple[str, ...]) -> float | None:
    for key in keys:
        raw = mapping.get(key)
        value = _number(raw)
        if value is not None:
            return value
        if isinstance(raw, dict):
            values = [_number(item) for item in raw.values()]
            values = [item for item in values if item is not None]
            if values:
                return float(median(values))
    return None


def _odds_pair(snapshot: dict, market: str) -> tuple[float, float, str] | None:
    """Read paired prices from an opening/current snapshot without guessing format."""
    odds = snapshot.get("odds") if isinstance(snapshot.get("odds"), dict) else snapshot
    fmt = str(odds.get("odds_format", snapshot.get("odds_format", ""))).lower()
    aliases = {
        "handicap": (("home_handicap_odds", "home_handicap", "home"), ("away_handicap_odds", "away_handicap", "away")),
        "total": (("over_odds", "over", "big"), ("under_odds", "under", "small")),
    }
    if market not in aliases:
        return None
    values = []
    for keys in aliases[market]:
        value = next((_number(odds.get(k)) for k in keys if _number(odds.get(k)) is not None), None)
        if value is None:
            return None
        values.append(value)
    if fmt not in ("decimal", "hong_kong"):
        return None
    if fmt == "decimal" and any(v <= 1 for v in values):
        return None
    if fmt == "hong_kong" and any(v <= 0 for v in values):
        return None
    return values[0], values[1], fmt


def _no_vig_pair(pair: tuple[float, float, str]) -> tuple[float, float]:
    first, second, fmt = pair
    if fmt == "decimal":
        raw = (1.0 / first, 1.0 / second)
    else:
        raw = (1.0 / (1.0 + first), 1.0 / (1.0 + second))
    total = sum(raw)
    return raw[0] / total, raw[1] / total


def _classify_move(
    opening: dict, current: dict, market: str, line_delta: float | None,
    threshold: float, books: list | None = None,
) -> dict:
    """Classify a move conservatively; 'trap' is only a warning, never a fact."""
    direction = None
    if line_delta is not None and abs(line_delta) >= threshold:
        # Signed handicap: more negative favours HOME; more positive favours AWAY.
        # Total: higher favours OVER.
        direction = ("HOME" if line_delta < 0 else "AWAY") if market == "handicap" else ("OVER" if line_delta > 0 else "UNDER")
    op, cp = _odds_pair(opening, market), _odds_pair(current, market)
    odds_direction = None
    probability_shift = None
    if op and cp and op[2] == cp[2]:
        oprob, cprob = _no_vig_pair(op), _no_vig_pair(cp)
        # First side is home / over. Probability rise is support for that side.
        shift = cprob[0] - oprob[0]
        probability_shift = round(shift, 4)
        if abs(shift) >= 0.025:
            odds_direction = ("HOME" if shift > 0 else "AWAY") if market == "handicap" else ("OVER" if shift > 0 else "UNDER")

    book_directions = []
    book_price_evidence = []
    for book in books or []:
        if not isinstance(book, dict):
            continue
        bo = book.get("opening", {}) if isinstance(book.get("opening"), dict) else {}
        bc = book.get("current", {}) if isinstance(book.get("current"), dict) else {}
        company = str(book.get("company") or book.get("source_company") or "UNKNOWN")
        book_market = str(book.get("market") or "").lower()
        accepted_markets = {"handicap", "asian_handicap", "spread"} if market == "handicap" else {"total", "total_goals"}
        if book_market and book_market not in accepted_markets:
            continue
        key = "home_signed_line" if market == "handicap" else "total_line"
        a, b = _number(bo.get(key)), _number(bc.get(key))
        if a is not None and b is not None and abs(b-a) >= threshold:
            book_directions.append(("HOME" if b < a else "AWAY") if market == "handicap" else ("OVER" if b > a else "UNDER"))
        # Compare only the same bookmaker's paired opening/current prices.
        # Do not mix a company's opening price with another company's current price.
        bop, bcp = _odds_pair(bo, market), _odds_pair(bc, market)
        if bop and bcp and bop[2] == bcp[2]:
            before, after = _no_vig_pair(bop), _no_vig_pair(bcp)
            shift = after[0] - before[0]
            price_dir = None
            if abs(shift) >= 0.025:
                price_dir = ("HOME" if shift > 0 else "AWAY") if market == "handicap" else ("OVER" if shift > 0 else "UNDER")
            book_price_evidence.append({
                "company": company,
                "opening_prices": [bop[0], bop[1]],
                "current_prices": [bcp[0], bcp[1]],
                "no_vig_first_side_probability_shift": round(shift, 4),
                "price_direction": price_dir,
            })
    book_consensus = None
    if len(book_directions) >= 3 and direction:
        agreement = sum(x == direction for x in book_directions) / len(book_directions)
        book_consensus = round(agreement, 3)
    else:
        agreement = None

    contradictory = bool(direction and odds_direction and direction != odds_direction)
    if contradictory:
        status = "POSSIBLE_TRAP_OR_PRICE_RESISTANCE"
    elif direction and odds_direction == direction and agreement is not None and agreement >= 0.60:
        status = "BROADLY_CONFIRMED_MOVE"
    elif direction and odds_direction == direction:
        status = "PRICE_CONFIRMED_BUT_BOOK_CONSENSUS_MISSING"
    elif direction:
        status = "LINE_MOVE_UNCONFIRMED"
    elif odds_direction:
        status = "PRICE_ONLY_MOVE"
    else:
        status = "NO_MATERIAL_MOVE_OR_INSUFFICIENT_DATA"
    return {
        "status": status,
        "line_direction": direction,
        "odds_direction": odds_direction,
        "no_vig_first_side_probability_shift": probability_shift,
        "book_line_sample_size": len(book_directions),
        "book_consensus_with_line_direction": book_consensus,
        "book_paired_price_sample_size": len(book_price_evidence),
        "book_paired_price_evidence": book_price_evidence,
        "possible_trap_warning": contradictory,
        "interpretation": (
            "盘口与赔率信号反向，可能存在诱导或价格阻力；不能仅凭此认定诱盘。"
            if contradictory else
            "盘口与赔率及多公司方向一致，属于较强的真实调整证据。"
            if status == "BROADLY_CONFIRMED_MOVE" else
            "证据不足以确认是真实调整还是诱盘。"
        ),
    }


def _implied_probabilities(prices, odds_format):
    if odds_format == 'decimal':
        if any(x <= 1 for x in prices): return None
        raw = [1.0 / x for x in prices]
    elif odds_format == 'hong_kong':
        if any(x <= 0 for x in prices): return None
        raw = [1.0 / (1.0 + x) for x in prices]
    else: return None
    total = sum(raw)
    return [x / total for x in raw] if total > 0 else None

def _per_book_market_audit(books, market, threshold):
    spec = {'1x2': ('1x2', ('home', 'draw', 'away'), None, ('HOME', 'DRAW', 'AWAY')),
            'handicap': ('asian_handicap', ('home_handicap_odds', 'away_handicap_odds'), 'home_signed_line', ('HOME', 'AWAY')),
            'total': ('total', ('over_odds', 'under_odds'), 'total_line', ('OVER', 'UNDER'))}
    market_name, price_keys, line_key, sides = spec[market]
    rows, shifts, line_moves = [], [], []
    for book in books:
        if not isinstance(book, dict) or str(book.get('market', '')).lower() != market_name: continue
        opening = book.get('opening') if isinstance(book.get('opening'), dict) else {}
        current = book.get('current') if isinstance(book.get('current'), dict) else {}
        op = opening.get('odds') if isinstance(opening.get('odds'), dict) else opening
        cp = current.get('odds') if isinstance(current.get('odds'), dict) else current
        company = str(book.get('company') or book.get('source_company') or 'UNKNOWN')
        raw_open = [_number(op.get(k)) for k in price_keys]
        raw_now = [_number(cp.get(k)) for k in price_keys]
        fmt_open = str(op.get('odds_format', opening.get('odds_format', ''))).lower()
        fmt_now = str(cp.get('odds_format', current.get('odds_format', ''))).lower()
        row = {'company': company, 'market': market_name}
        if all(x is not None for x in raw_open + raw_now) and fmt_open == fmt_now:
            p_open, p_now = _implied_probabilities(raw_open, fmt_open), _implied_probabilities(raw_now, fmt_now)
            if p_open is not None and p_now is not None:
                delta = [round(b-a, 5) for a, b in zip(p_open, p_now)]
                row.update({'opening_prices': raw_open, 'current_prices': raw_now, 'odds_format': fmt_now,
                    'opening_no_vig_probabilities': dict(zip(sides, [round(x, 5) for x in p_open])),
                    'current_no_vig_probabilities': dict(zip(sides, [round(x, 5) for x in p_now])),
                    'no_vig_probability_shift': dict(zip(sides, delta)),
                    'price_movement_direction': sides[max(range(len(delta)), key=lambda i: delta[i])] if max(delta) >= 0.015 else sides[min(range(len(delta)), key=lambda i: delta[i])] if min(delta) <= -0.015 else 'NO_MATERIAL_PRICE_SHIFT'})
                shifts.append(delta)
        if line_key:
            ol, cl = _number(opening.get(line_key)), _number(current.get(line_key))
            if ol is not None and cl is not None:
                change = round(cl-ol, 4)
                direction = ('HOME' if change <= -threshold else 'AWAY' if change >= threshold else 'NO_MATERIAL_LINE_MOVE') if market == 'handicap' else ('OVER' if change >= threshold else 'UNDER' if change <= -threshold else 'NO_MATERIAL_LINE_MOVE')
                row.update({'opening_line': ol, 'current_line': cl, 'line_change': change, 'line_movement_direction': direction})
                if direction != 'NO_MATERIAL_LINE_MOVE': line_moves.append(direction)
        rows.append(row)
    if not rows: return {'status': 'NO_BOOK_ROWS', 'companies': []}
    counts = {side: sum(1 for row in rows if row.get('price_movement_direction') == side) for side in sides}
    line_counts = {side: line_moves.count(side) for side in sides}
    medians = {side: round(float(median(x[i] for x in shifts)), 5) for i, side in enumerate(sides)} if shifts else {}
    def consensus(votes, sample_size):
        if not votes or sample_size < 2: return {'direction': 'INSUFFICIENT_COMPANY_SAMPLE', 'agreement': None}
        top = max(votes.values()) if votes else 0
        leaders = [side for side, count in votes.items() if count == top and top > 0]
        if len(leaders) != 1: return {'direction': 'MIXED', 'agreement': round(top/sample_size, 3)}
        ratio = top/sample_size
        return {'direction': leaders[0], 'agreement': round(ratio, 3),
                'strength': 'STRONG' if sample_size >= 3 and ratio >= 0.70 else 'MODERATE' if ratio >= 0.60 else 'WEAK'}
    price_consensus = consensus(counts, len(shifts))
    line_consensus = consensus(line_counts, len(line_moves))
    pdirection, ldirection = price_consensus['direction'], line_consensus['direction']
    if line_key and pdirection in sides and ldirection in sides:
        combined = 'LINE_AND_PRICE_AGREE' if pdirection == ldirection else 'LINE_PRICE_DISAGREE'
    elif pdirection in sides or ldirection in sides:
        combined = 'PARTIAL_MOVEMENT_EVIDENCE'
    else:
        combined = 'NO_CLEAR_COMPANY_CONSENSUS'
    return {'status': 'PER_BOOK_AUDIT_COMPLETE', 'book_count': len(rows), 'priced_book_count': len(shifts), 'line_movement_book_count': len(line_moves), 'price_direction_counts': counts, 'line_direction_counts': line_counts, 'price_consensus': price_consensus, 'line_consensus': line_consensus, 'combined_market_read': combined, 'median_no_vig_probability_shift': medians, 'companies': rows, 'aggregation_rule': 'same bookmaker opening vs current; no-vig per company; consensus separate'}
def build_market_movement_diagnostics(
    sport: str, markets: dict | None, recommendations: dict | None
) -> dict:
    """Compare selected model directions with signed-line movement.

    For a signed home handicap, a move to a more negative number favours HOME;
    a move to a more positive number favours AWAY. A rising total favours OVER.
    """
    sport = str(sport or "").upper()
    markets = markets if isinstance(markets, dict) else {}
    recommendations = recommendations if isinstance(recommendations, dict) else {}
    opening = markets.get("opening") if isinstance(markets.get("opening"), dict) else {}
    current = markets.get("current") if isinstance(markets.get("current"), dict) else {}
    # Normalize root-level opening/current odds without inventing missing prices.
    root_odds = markets.get("odds") if isinstance(markets.get("odds"), dict) else {}
    if root_odds:
        opening, current = dict(opening), dict(current)
        if not isinstance(opening.get("odds"), dict):
            opening["odds"] = {"odds_format": root_odds.get("odds_format"),
                               "handicap": root_odds.get("opening_asian_handicap_hk", root_odds.get("opening_handicap")),
                               "total": root_odds.get("opening_total_hk", root_odds.get("opening_total"))}
        if not isinstance(current.get("odds"), dict):
            current["odds"] = {"odds_format": root_odds.get("odds_format"),
                               "handicap": root_odds.get("current_asian_handicap_hk", root_odds.get("current_handicap")),
                               "total": root_odds.get("current_total_hk", root_odds.get("current_total"))}
        for snap in (opening, current):
            pair_data = snap.get("odds", {})
            if isinstance(pair_data, dict):
                for market in ("handicap", "total"):
                    if isinstance(pair_data.get(market), dict):
                        pair_data.update(pair_data[market])
    # Some archived CBA captures store opening/current consensus fields flat
    # at the page root instead of nesting them under opening/current.
    if sport == "CBA" and not opening and not current:
        opening, current = {}, {}
        for old_key, new_key, target in (
            ("opening_spread_consensus_home", "current_spread_consensus_home", "home_spread"),
            ("opening_consensus_home_spread", "current_consensus_home_spread", "home_spread"),
            ("opening_total_consensus", "current_total_consensus", "total"),
            ("opening_total_median", "current_total_median", "total"),
        ):
            if old_key in markets:
                opening[target] = markets[old_key]
            if new_key in markets:
                current[target] = markets[new_key]

    if sport in ("NBA", "CBA"):
        spread_key, recommendation_key = "home_spread", "handicap"
        threshold = 0.5
    elif sport == "FOOTBALL":
        spread_key, recommendation_key = "asian_handicap_home", "asian_handicap"
        threshold = 0.25
    else:
        return {
            "status": "UNSUPPORTED_SPORT",
            "probabilities_adjusted": False,
            "markets": {},
        }

    checks = {}
    spread_keys = (
        (
            "home_spread", "home_signed_spread", "home_handicap_line",
            "spread_home_signed", "spread_home_signed_by_book",
            "opening_spread_consensus_home", "current_spread_consensus_home",
            "opening_consensus_home_spread", "current_consensus_home_spread",
        )
        if sport in ("NBA", "CBA")
        else ("asian_handicap_home", "actual_asian_handicap_home_consensus", "home_signed_line")
    )
    spread_open = _first_number(opening, spread_keys)
    spread_now = _first_number(current, spread_keys)
    spread_pick = recommendations.get(recommendation_key)
    if spread_pick not in ("HOME", "AWAY"):
        spread_pick = recommendations.get("handicap_lean")
    if spread_pick not in ("HOME", "AWAY") and sport == "FOOTBALL":
        home_p = _number(recommendations.get("asian_handicap_home_conditional_win_probability"))
        away_p = _number(recommendations.get("asian_handicap_away_conditional_win_probability"))
        if home_p is not None and away_p is not None and abs(home_p-away_p) > 1e-12:
            spread_pick = "HOME" if home_p > away_p else "AWAY"
    if spread_open is not None and spread_now is not None and spread_pick in ("HOME", "AWAY"):
        delta = spread_now - spread_open
        signal = _movement_signal(delta, "HOME", "AWAY", threshold)
        checks["handicap"] = {
            "opening_home_signed_line": spread_open,
            "current_home_signed_line": spread_now,
            "line_change": round(delta, 4),
            "market_movement_direction": signal or "NO_MATERIAL_MOVE",
            "model_direction": spread_pick,
            "conflict": bool(signal and signal != spread_pick),
        }
    else:
        checks["handicap"] = {"status": "NOT_COMPARABLE"}

    total_keys = (
        "total", "total_goals", "main_total",
        "opening_total_consensus", "current_total_consensus",
        "opening_total_median", "current_total_median", "total_by_book",
    )
    total_open = _first_number(opening, total_keys)
    total_now = _first_number(current, total_keys)
    total_pick = recommendations.get("total" if sport in ("NBA", "CBA") else "total_goals")
    if sport in ("NBA", "CBA") and total_pick not in ("OVER", "UNDER"):
        total_pick = recommendations.get("total_lean")
    if sport == "FOOTBALL" and total_pick not in ("OVER", "UNDER"):
        over_p = _number(recommendations.get("total_over_conditional_win_probability"))
        under_p = _number(recommendations.get("total_under_conditional_win_probability"))
        if over_p is not None and under_p is not None and abs(over_p-under_p) > 1e-12:
            total_pick = "OVER" if over_p > under_p else "UNDER"
    if total_open is not None and total_now is not None and total_pick in ("OVER", "UNDER"):
        delta = total_now - total_open
        signal = _movement_signal(delta, "UNDER", "OVER", threshold)
        checks["total"] = {
            "opening_line": total_open,
            "current_line": total_now,
            "line_change": round(delta, 4),
            "market_movement_direction": signal or "NO_MATERIAL_MOVE",
            "model_direction": total_pick,
            "conflict": bool(signal and signal != total_pick),
        }
    else:
        checks["total"] = {"status": "NOT_COMPARABLE"}

    books = markets.get("bookmakers") if isinstance(markets.get("bookmakers"), list) else markets.get("company_lines")
    if isinstance(books, list):
        checks["1x2_company_audit"] = _per_book_market_audit(books, "1x2", 0.015)
        checks["handicap_company_audit"] = _per_book_market_audit(books, "handicap", 0.25 if sport == "FOOTBALL" else 0.5)
        checks["total_company_audit"] = _per_book_market_audit(books, "total", 0.25 if sport == "FOOTBALL" else 0.5)
        model_audit_map = (
            ("1x2_company_audit", "1X2", {"HOME_WIN": "HOME", "DRAW": "DRAW", "AWAY_WIN": "AWAY"}),
            ("handicap_company_audit", "asian_handicap" if sport == "FOOTBALL" else "handicap", {}),
            ("total_company_audit", "total_goals" if sport == "FOOTBALL" else "total", {}),
        )
        for audit_key, recommendation_key, aliases in model_audit_map:
            audit = checks[audit_key]
            model_direction = recommendations.get(recommendation_key)
            if audit_key == "1x2_company_audit":
                model_direction = aliases.get(str(model_direction).upper(), model_direction)
            audit["model_direction"] = model_direction
            market_direction = audit.get("price_consensus", {}).get("direction")
            audit["model_vs_company_price_consensus"] = (
                "ALIGNED" if model_direction == market_direction and market_direction in {"HOME", "DRAW", "AWAY", "OVER", "UNDER"}
                else "OPPOSED" if market_direction in {"HOME", "DRAW", "AWAY", "OVER", "UNDER"} and model_direction in {"HOME", "DRAW", "AWAY", "OVER", "UNDER"}
                else "INSUFFICIENT_COMPANY_EVIDENCE"
            )
    for market_key, open_line, now_line, threshold in (
        ("handicap", spread_open, spread_now, threshold),
        ("total", total_open, total_now, threshold),
    ):
        delta = (now_line - open_line) if open_line is not None and now_line is not None else None
        checks.setdefault(market_key, {})
        checks[market_key]["move_quality"] = _classify_move(
            opening, current, market_key, delta, threshold, books
        )

    comparable = [v for v in checks.values() if "conflict" in v]
    conflicts = [v for v in comparable if v["conflict"]]
    move_statuses = [v.get("move_quality", {}).get("status") for v in checks.values()]
    if conflicts:
        status = "MARKET_MOVEMENT_CONFLICT"
    elif comparable:
        status = "NO_DIRECTIONAL_CONFLICT"
    else:
        status = "NO_COMPARABLE_OPENING_LINES"
    return {
        "status": status,
        "comparable_markets": len(comparable),
        "conflict_markets": len(conflicts),
        "markets": checks,
        "policy": "diagnostic_only_no_probability_or_recommendation_adjustment",
        "probabilities_adjusted": False,
        "move_quality_summary": {key: value for key, value in checks.items() if "move_quality" in value},
        "trap_assessment_policy": "possible_trap_is_a_warning_not_a_fact; require paired_prices_and_multi_book_confirmation",
    }



def apply_market_movement_safety_gate(
    sport: str, recommendations: dict, diagnostics: dict
) -> dict:
    """Downgrade only conflicted markets to PASS; retain the model's diagnostic lean.

    A material line move against the model is not proof that the market is right.
    It is, however, a reason not to publish a price-qualified pick without review.
    """
    sport = str(sport or "").upper()
    output = dict(recommendations or {})
    checks = diagnostics.get("markets", {}) if isinstance(diagnostics, dict) else {}
    mapping = (
        {"handicap": "handicap", "total": "total"}
        if sport in ("NBA", "CBA")
        else {"handicap": "asian_handicap", "total": "total_goals"}
        if sport == "FOOTBALL" else {}
    )
    blocked = []
    for diagnostic_key, recommendation_key in mapping.items():
        check = checks.get(diagnostic_key, {})
        if isinstance(check, dict) and check.get("conflict") is True:
            output[recommendation_key] = "PASS_MARKET_MOVEMENT_CONFLICT"
            blocked.append(recommendation_key)
    output["market_movement_gate"] = {
        "status": "PARTIAL_PASS" if blocked else "CLEAR",
        "blocked_markets": blocked,
        "directional_leans_preserved": True,
    }
    return output
