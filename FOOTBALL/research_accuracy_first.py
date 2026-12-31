"""Research-only, accuracy-first direction extraction for football markets.

This module separates forecast direction from price/EV decisions. It never
claims a direction is a profitable bet; every direction remains measurable
even when paired bookmaker prices are unavailable.
"""
from __future__ import annotations


def _conditional(a: float, b: float) -> tuple[float | None, float | None]:
    total = float(a) + float(b)
    if total <= 0:
        return None, None
    return float(a) / total, float(b) / total


def accuracy_first_directions(forecast: dict) -> dict:
    """Return highest-probability directions without using odds or expected ROI."""
    probabilities = forecast.get("probabilities") or {}
    valid = {k: float(v) for k, v in probabilities.items()
             if k in ("home_win", "draw", "away_win") and v is not None}
    if len(valid) != 3:
        one_x_two = {"direction": None, "probability": None,
                     "status": "MISSING_OR_INVALID_1X2_PROBABILITIES"}
    else:
        side = max(valid, key=valid.get)
        one_x_two = {"direction": side.upper(), "probability": valid[side],
                     "status": "DIRECTION_ONLY_NOT_A_BET_RECOMMENDATION"}

    markets = forecast.get("markets") or {}
    ah = markets.get("asian_handicap_home")
    if isinstance(ah, dict):
        home_p, away_p = _conditional(
            float(ah.get("full_win", 0.0)) + float(ah.get("half_win", 0.0)),
            float(ah.get("full_loss", 0.0)) + float(ah.get("half_loss", 0.0)),
        )
        if home_p is None:
            asian = {"direction": None, "probability": None,
                     "status": "NO_DECISIVE_SETTLEMENT_MASS"}
        else:
            side = "HOME" if home_p >= away_p else "AWAY"
            asian = {"direction": side,
                     "probability": max(home_p, away_p),
                     "home_conditional_win_probability": home_p,
                     "away_conditional_win_probability": away_p,
                     "push_probability": float(ah.get("push", 0.0)),
                     "status": "DIRECTION_ONLY_NOT_A_BET_RECOMMENDATION"}
    else:
        asian = {"direction": None, "probability": None, "status": "MARKET_NOT_EVALUATED"}

    total = markets.get("total")
    if isinstance(total, dict):
        over_p, under_p = _conditional(
            float(total.get("full_win", 0.0)) + float(total.get("half_win", 0.0)),
            float(total.get("full_loss", 0.0)) + float(total.get("half_loss", 0.0)),
        )
        if over_p is None:
            totals = {"direction": None, "probability": None,
                      "status": "NO_DECISIVE_SETTLEMENT_MASS"}
        else:
            side = "OVER" if over_p >= under_p else "UNDER"
            totals = {"direction": side,
                      "probability": max(over_p, under_p),
                      "over_conditional_win_probability": over_p,
                      "under_conditional_win_probability": under_p,
                      "push_probability": float(total.get("push", 0.0)),
                      "status": "DIRECTION_ONLY_NOT_A_BET_RECOMMENDATION"}
    else:
        totals = {"direction": None, "probability": None, "status": "MARKET_NOT_EVALUATED"}

    return {
        "policy": "accuracy_first_highest_conditional_direction_no_odds_no_ev",
        "one_x_two": one_x_two,
        "asian_handicap": asian,
        "total_goals": totals,
        "ev_used_for_direction": False,
    }
