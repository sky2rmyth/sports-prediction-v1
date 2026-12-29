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

    comparable = [v for v in checks.values() if "conflict" in v]
    conflicts = [v for v in comparable if v["conflict"]]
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
