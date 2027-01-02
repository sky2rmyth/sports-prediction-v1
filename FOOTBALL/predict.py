"""Load the trained football candidate and produce a pregame forecast."""
from __future__ import annotations
import argparse
import json
import pickle
from statistics import median
from pathlib import Path
from SHARED.prediction_archive import archive_forecast
from SHARED.market_calibration import (apply_market_calibration, load_calibration,
                                       DEFAULT_ARTIFACT, RESEARCH_ARTIFACT)
from SHARED.market_validation import forecast_quality_gate, validate_football_score_matrix_consistency
from FOOTBALL.model import FootballPregameModel
from FOOTBALL.team_aliases import resolve_team
from FOOTBALL.research_market_odds import filter_line_matched_bookmaker_odds
from FOOTBALL.research_page_market_adapter import normalize_observations

DEFAULT_MODEL = Path(__file__).resolve().parents[1] / "artifacts" / "FOOTBALL" / "model.pkl"


def load_model(path: Path) -> FootballPregameModel:
    with path.open("rb") as stream:
        model = pickle.load(stream)
    if not isinstance(model, FootballPregameModel) or model.trained_games < 100:
        raise ValueError("football model artifact is missing, invalid, or insufficiently trained")
    # Apply the eligible football 1X2 temperature to the JOINT score matrix.
    # All market marginals are then derived from this same calibrated matrix.
    production = load_calibration(DEFAULT_ARTIFACT).get("football_1x2", {})
    temperature = (float(production.get("temperature", 1.0))
                   if int(production.get("samples", 0)) >= 30 else 1.0)
    if RESEARCH_ARTIFACT.is_file():
        research = load_calibration(RESEARCH_ARTIFACT).get("football_1x2", {})
        n = int(research.get("samples", 0) or 0)
        validation_n = int(research.get("validation_samples", 0) or 0)
        candidate = float(research.get("temperature", 1.0))
        forward_validated = (
            research.get("validation_status") == "PASSED"
            and validation_n >= 5
            and research.get("candidate_brier") is not None
            and research.get("baseline_brier") is not None
            and research.get("candidate_log_loss") is not None
            and research.get("baseline_log_loss") is not None
            and float(research["candidate_brier"]) <= float(research["baseline_brier"]) + 1e-12
            and float(research["candidate_log_loss"]) <= float(research["baseline_log_loss"]) + 1e-12
        )
        if forward_validated and n >= 5 and 0.90 <= candidate <= 1.10:
            temperature = 1.0 + (candidate - 1.0) * n / (n + 20.0)
    model.probability_temperature = max(0.5, min(2.0, temperature))
    return model


def _conditional_directional_probabilities(positive: float, negative: float) -> tuple[float | None, float | None]:
    """Return decisive win probabilities, excluding pushes from the denominator."""
    decisive_mass = float(positive) + float(negative)
    if decisive_mass <= 0.0:
        return None, None
    return float(positive) / decisive_mass, float(negative) / decisive_mass


def _cross_market_direction_diagnostics(probabilities: dict, asian: dict | None,
                                               home_p: float | None, away_p: float | None) -> dict:
    """Keep match-outcome and handicap-settlement forecasts distinct and auditable."""
    valid = all(key in probabilities for key in ("home_win", "draw", "away_win"))
    if not valid:
        return {"status": "INSUFFICIENT_1X2_PROBABILITIES"}
    result_side = max(
        ("HOME", "DRAW", "AWAY"),
        key=lambda side: float(probabilities[{
            "HOME": "home_win", "DRAW": "draw", "AWAY": "away_win"
        }[side]])
    )
    if asian is None or home_p is None or away_p is None:
        return {"status": "ASIAN_HANDICAP_NOT_EVALUATED",
                "most_likely_match_outcome": result_side}
    handicap_side = "HOME" if home_p >= away_p else "AWAY"
    line = asian.get("home_line")
    divergence = result_side != handicap_side
    audit = {
        "status": "CROSS_MARKET_DIRECTION_DIVERGENCE" if divergence else "DIRECTIONS_ALIGNED",
        "most_likely_match_outcome": result_side,
        "match_outcome_probability": float(probabilities[{
            "HOME": "home_win", "DRAW": "draw", "AWAY": "away_win"
        }[result_side]]),
        "asian_handicap_settlement_direction": handicap_side,
        "asian_handicap_home_signed_line": float(line) if isinstance(line, (int, float)) else None,
        "asian_handicap_home_conditional_win_probability": float(home_p),
        "asian_handicap_away_conditional_win_probability": float(away_p),
        "is_single_unified_direction": not divergence,
        "interpretation": (
            "These are different prediction targets. Do not present opposing sides as one unified match recommendation."
            if divergence else
            "The most likely match outcome and handicap settlement direction point to the same side."
        ),
    }
    # At a home -0.5 line, home cover is exactly a home win. The same score
    # distribution must therefore produce identical probabilities.
    if isinstance(line, (int, float)) and abs(float(line) + 0.5) <= 1e-9:
        expected_home = float(probabilities["home_win"])
        if abs(float(home_p) - expected_home) > 1e-6:
            raise ValueError("FOOTBALL_AH_MINUS_HALF_1X2_DIRECTION_MISMATCH")
        audit["minus_half_identity_check"] = "PASSED"
    return audit



def _validate_recommendation_market_integrity(result: dict, recommendations: dict) -> dict:
    """Fail closed if published market directions disagree with settlement masses.

    1X2 and AH are different targets: HOME can be the most likely winner while
    AWAY +0.5 has the larger cover probability because draws also cover it.
    """
    import math
    checks = {}
    specs = (
        ("asian_handicap_home", "asian_handicap", "HOME", "asian_handicap"),
        ("total", "total_goals", "OVER", "total_goals"),
    )
    markets = result.get("markets", {})
    for market_key, label, positive_name, rec_key in specs:
        market = markets.get(market_key)
        if market is None:
            continue
        values = {key: float(market.get(key, 0.0)) for key in
                  ("full_win", "half_win", "push", "half_loss", "full_loss")}
        if any(not math.isfinite(v) or v < -1e-9 for v in values.values()):
            raise ValueError(f"FOOTBALL_{label.upper()}_INVALID_SETTLEMENT_MASS")
        mass = sum(values.values())
        if abs(mass - 1.0) > 1e-6:
            raise ValueError(f"FOOTBALL_{label.upper()}_SETTLEMENT_MASS_INVALID: {mass:.8f}")
        positive = values["full_win"] + values["half_win"]
        negative = values["full_loss"] + values["half_loss"]
        expected = (positive_name if positive >= negative else
                    ("AWAY" if label == "asian_handicap" else "UNDER"))
        actual = recommendations.get(rec_key)
        if positive + negative <= 1e-12:
            if actual != "UNAVAILABLE":
                raise ValueError(f"FOOTBALL_{label.upper()}_DIRECTION_WITHOUT_DECISIVE_MASS")
        elif actual != expected or recommendations.get(rec_key + "_model_lean") != expected:
            raise ValueError(f"FOOTBALL_{label.upper()}_RECOMMENDATION_BUCKET_MISMATCH")
        checks[label] = {
            "status": "VALID", "direction": expected,
            "positive_settlement_mass": positive,
            "negative_settlement_mass": negative,
            "push_mass": values["push"], "total_mass": mass,
        }
    cross = result.get("cross_market_direction_diagnostics", {})
    unified = cross.get("status") != "CROSS_MARKET_DIRECTION_DIVERGENCE"
    return {
        "status": "PASS" if checks else "NO_MARKET_LINES_TO_CHECK",
        "markets": checks,
        "unified_recommendation_status": "PASS" if unified else "BLOCKED_NOT_UNIFIED",
        "policy": "Each market must match its own settlement masses; a conflicting 1X2/AH pair cannot be published as one unified pick.",
    }



def _current_market_odds(page_markets: dict | None) -> dict:
    """Read paired current prices from normalized request or Titan007 odds shape."""
    page = page_markets if isinstance(page_markets, dict) else {}
    if isinstance(page.get("page"), dict):
        page = page["page"]
    current = page.get("current") if isinstance(page.get("current"), dict) else page
    odds = page.get("odds") if isinstance(page.get("odds"), dict) else {}
    ah_hk = odds.get("current_asian_handicap_hk") if isinstance(
        odds.get("current_asian_handicap_hk"), dict
    ) else {}
    total_hk = odds.get("current_total_hk") if isinstance(
        odds.get("current_total_hk"), dict
    ) else {}
    aliases = {
        "home_handicap": (current, ("home_handicap_odds", "home_handicap", "home_asian_odds")),
        "away_handicap": (current, ("away_handicap_odds", "away_handicap", "away_asian_odds")),
        "over": (current, ("over_odds", "over", "big_odds")),
        "under": (current, ("under_odds", "under", "small_odds")),
    }
    out = {}
    # Parsed Titan007 captures store paired live prices per bookmaker. Aggregate
    # those directly when no pre-normalized "current" odds object is supplied.
    books = page.get("bookmakers")
    if isinstance(books, list):
        buckets = {
            "asian_handicap": {"home": [], "away": [], "formats": []},
            "total": {"over": [], "under": [], "formats": []},
            "1x2": {"home": [], "draw": [], "away": [], "formats": []},
        }
        for book in books:
            if not isinstance(book, dict):
                continue
            market = str(book.get("market", "")).lower()
            current_book = book.get("current") if isinstance(book.get("current"), dict) else {}
            prices = current_book.get("odds") if isinstance(current_book.get("odds"), dict) else {}
            if market == "asian_handicap":
                pairs = (("home", "home_handicap_odds"), ("away", "away_handicap_odds"))
                target = buckets[market]
            elif market == "total":
                pairs = (("over", "over_odds"), ("under", "under_odds"))
                target = buckets[market]
            elif market == "1x2":
                pairs = (("home", "home"), ("draw", "draw"), ("away", "away"))
                target = buckets[market]
            else:
                continue
            values = [prices.get(source_key) for _, source_key in pairs]
            if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values):
                continue
            for (dest, _), value in zip(pairs, values):
                target[dest].append(float(value))
            target["formats"].append(str(prices.get("odds_format", "auto")).lower())
        def median(values):
            ordered = sorted(values)
            n = len(ordered)
            if not n:
                return None
            return ordered[n // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) / 2
        ah = buckets["asian_handicap"]
        if ah["home"] and ah["away"]:
            out["home_handicap"] = median(ah["home"])
            out["away_handicap"] = median(ah["away"])
            out["asian_handicap_odds_format"] = ah["formats"][0] if ah["formats"] else "auto"
        total = buckets["total"]
        if total["over"] and total["under"]:
            out["over"] = median(total["over"])
            out["under"] = median(total["under"])
            out["total_odds_format"] = total["formats"][0] if total["formats"] else "auto"
        one = buckets["1x2"]
        if one["home"] and one["draw"] and one["away"]:
            out["1x2_home_decimal"] = median(one["home"])
            out["1x2_draw_decimal"] = median(one["draw"])
            out["1x2_away_decimal"] = median(one["away"])
    for market, (source, keys) in aliases.items():
        for key in keys:
            value = source.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < float(value) < 100:
                out[market] = float(value)
                break
    # Native request schema stores current prices in explicitly named HK maps.
    for market, source, key in (
        ("home_handicap", ah_hk, "home"),
        ("away_handicap", ah_hk, "away"),
        ("over", total_hk, "over"),
        ("under", total_hk, "under"),
    ):
        value = source.get(key)
        if market not in out and isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < float(value) < 100:
            out[market] = float(value)
    raw_format = str(
        current.get("odds_format", odds.get("odds_format", "hong_kong"))
    ).lower()
    if ah_hk or total_hk:
        raw_format = "hong_kong"
    out["odds_format"] = raw_format

    # 1X2 prices are stored separately from Asian-handicap/total HK prices.
    # Accept both normalized request fields and flat page-adapter aliases.
    one_x_two = odds.get("current_1x2_decimal")
    if not isinstance(one_x_two, dict):
        one_x_two = {}
    for key, aliases in {
        "home": ("home_win_odds", "home_win", "home"),
        "draw": ("draw_odds", "draw"),
        "away": ("away_win_odds", "away_win", "away"),
    }.items():
        value = one_x_two.get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 1:
            value = next((current.get(alias) for alias in aliases
                          if isinstance(current.get(alias), (int, float))
                          and not isinstance(current.get(alias), bool)
                          and current.get(alias) > 1), None)
        if value is not None:
            out[f"1x2_{key}_decimal"] = float(value)
    return out

def _net_odds(price: float, odds_format: str) -> float:
    """Convert decimal or Hong Kong odds to net profit per unit stake."""
    if odds_format == "decimal":
        if price <= 1.0:
            raise ValueError("decimal odds must be greater than 1.0")
        return price - 1.0
    if odds_format == "hong_kong":
        if price <= 0.0:
            raise ValueError("Hong Kong odds must be positive")
        return price
    # Auto mode: prices above one are treated as decimal; sub-one prices
    # match the Hong Kong odds used by the source-page captures.
    return price - 1.0 if price > 1.0 else price


def _expected_roi(win: float, half_win: float, loss: float, half_loss: float,
                  price: float, odds_format: str) -> float:
    profit = _net_odds(price, odds_format)
    return (win + 0.5 * half_win) * profit - loss - 0.5 * half_loss


def _no_vig_probabilities(prices: list[float], odds_format: str) -> list[float]:
    """Convert paired prices to normalized implied probabilities."""
    if odds_format == "decimal":
        implied = [1.0 / price for price in prices]
    elif odds_format == "hong_kong":
        implied = [1.0 / (1.0 + price) for price in prices]
    else:
        implied = [1.0 / price if price > 1.0 else 1.0 / (1.0 + price)
                   for price in prices]
    total = sum(implied)
    return [value / total for value in implied] if total > 0 else []


def _bookmaker_no_vig_consensus(page_markets: dict | None) -> dict:
    """Average each company's own no-vig current probabilities, line-matched for AH/OU."""
    page = page_markets if isinstance(page_markets, dict) else {}
    if isinstance(page.get("page"), dict): page = page["page"]
    books = page.get("bookmakers")
    if not isinstance(books, list): return {"status": "NO_BOOKMAKER_ROWS", "markets": {}}
    selection = page.get("automatic_line_selection") if isinstance(page.get("automatic_line_selection"), dict) else {}
    specs = {
        "1X2": ("1x2", ("home", "draw", "away"), None, ("HOME_WIN", "DRAW", "AWAY_WIN")),
        "asian_handicap": ("asian_handicap", ("home_handicap_odds", "away_handicap_odds"), "home_signed_line", ("HOME", "AWAY")),
        "total_goals": ("total", ("over_odds", "under_odds"), "total_line", ("OVER", "UNDER")),
    }
    output = {}
    for label, (market, keys, line_key, sides) in specs.items():
        selected_line = None
        if label == "asian_handicap": selected_line = (selection.get("asian_handicap") or {}).get("line")
        elif label == "total_goals": selected_line = (selection.get("total") or {}).get("line")
        rows = []
        for book in books:
            if not isinstance(book, dict) or str(book.get("market", "")).lower() != market: continue
            current = book.get("current") if isinstance(book.get("current"), dict) else {}
            if line_key:
                line = current.get(line_key)
                if not isinstance(selected_line, (int, float)) or isinstance(selected_line, bool): continue
                if not isinstance(line, (int, float)) or isinstance(line, bool) or abs(float(line)-float(selected_line)) > 1e-6: continue
            prices = current.get("odds") if isinstance(current.get("odds"), dict) else current
            values = [prices.get(k) for k in keys]
            if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and float(v) > 0 for v in values): continue
            fmt = str(prices.get("odds_format", current.get("odds_format", ""))).lower()
            if fmt not in {"decimal", "hong_kong"}: continue
            if fmt == "decimal":
                if any(float(v) <= 1 for v in values): continue
                implied = [1.0/float(v) for v in values]
            else: implied = [1.0/(1.0+float(v)) for v in values]
            total = sum(implied)
            if total <= 0: continue
            probs = [x/total for x in implied]
            rows.append({"company": str(book.get("company") or book.get("source_company") or "UNKNOWN"),
                         "probabilities": dict(zip(sides, probs)),
                         "odds_format": fmt, "selected_line": selected_line})
        if rows:
            means = {side: sum(row["probabilities"][side] for row in rows)/len(rows) for side in sides}
            output[label] = {"book_count": len(rows), "selected_line": selected_line,
                             "mean_no_vig_probabilities": means, "companies": rows,
                             "aggregation": "arithmetic_mean_of_company_level_no_vig_probabilities"}
        else: output[label] = {"book_count": 0, "selected_line": selected_line, "status": "NO_CURRENT_LINE_MATCHED_COMPANY_PROBABILITIES"}
    return {"status": "COMPANY_LEVEL_NO_VIG_CONSENSUS" if output.get("1X2", {}).get("book_count", 0) else "PARTIAL_OR_UNAVAILABLE", "markets": output}
def _direction_conflict(model_probs: list[float], market_probs: list[float],
                        threshold: float = 0.25) -> dict:
    """Flag only extreme cases where model and no-vig market choose different sides."""
    if len(model_probs) != len(market_probs) or not model_probs:
        return {"conflict": False, "reason": "MISSING_PAIRED_PROBABILITIES"}
    model_side = max(range(len(model_probs)), key=model_probs.__getitem__)
    market_side = max(range(len(market_probs)), key=market_probs.__getitem__)
    gap = abs(model_probs[model_side] - market_probs[model_side])
    conflict = model_side != market_side and gap >= threshold
    return {
        "conflict": conflict,
        "model_side_index": model_side,
        "market_side_index": market_side,
        "model_probability_on_model_side": model_probs[model_side],
        "market_probability_on_model_side": market_probs[model_side],
        "absolute_probability_gap": gap,
        "threshold": threshold,
    }


def _market_movement_diagnostics(page_markets: dict | None) -> dict:
    """Quantify opening-to-current market sentiment from paired, same-book prices.

    Odds are converted to per-book no-vig probabilities before comparing.
    AH and totals line movement is reported separately from price movement:
    the two must agree before a strong directional sentiment is declared.
    """
    page = page_markets if isinstance(page_markets, dict) else {}
    if isinstance(page.get("page"), dict):
        page = page["page"]
    books = page.get("bookmakers")
    if not isinstance(books, list):
        return {"status": "OPENING_CURRENT_BOOKMAKER_ROWS_UNAVAILABLE"}

    specs = {
        "1x2": ("1x2", None, ("home", "draw", "away"),
                ("HOME_WIN", "DRAW", "AWAY_WIN")),
        "asian_handicap": ("asian_handicap", "home_signed_line",
                           ("home_handicap_odds", "away_handicap_odds"),
                           ("HOME", "AWAY")),
        "total": ("total", "total_line", ("over_odds", "under_odds"),
                  ("OVER", "UNDER")),
    }

    def implied(price, odds_format):
        value = float(price)
        if odds_format == "decimal":
            return 1.0 / value if value > 1.0 else None
        if odds_format == "hong_kong":
            return 1.0 / (1.0 + value) if value > 0 else None
        if value > 1.0:
            return 1.0 / value
        return 1.0 / (1.0 + value) if value > 0 else None

    output = {}
    for key, (market_name, line_key, price_keys, sides) in specs.items():
        paired = []
        for book in books:
            if not isinstance(book, dict) or str(book.get("market", "")).lower() != market_name:
                continue
            opening = book.get("opening") if isinstance(book.get("opening"), dict) else book.get("initial")
            current = book.get("current") if isinstance(book.get("current"), dict) else {}
            if not isinstance(opening, dict) or not current:
                continue
            op = opening.get("odds") if isinstance(opening.get("odds"), dict) else opening
            cp = current.get("odds") if isinstance(current.get("odds"), dict) else current
            ov, cv = [op.get(k) for k in price_keys], [cp.get(k) for k in price_keys]
            if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 for v in ov + cv):
                continue
            fmt = str(cp.get("odds_format", op.get("odds_format", "auto"))).lower()
            if fmt not in ("decimal", "hong_kong", "auto"):
                continue
            oi = [implied(v, fmt) for v in ov]
            ci = [implied(v, fmt) for v in cv]
            if any(v is None for v in oi + ci):
                continue
            osum, csum = sum(oi), sum(ci)
            if osum <= 0 or csum <= 0:
                continue
            opv, cpv = [v / osum for v in oi], [v / csum for v in ci]
            row = {
                "bookmaker": book.get("source_company"),
                "opening_odds": [float(v) for v in ov],
                "current_odds": [float(v) for v in cv],
                "odds_change": [float(c) - float(o) for o, c in zip(ov, cv)],
                "opening_no_vig_probabilities": dict(zip(sides, opv)),
                "current_no_vig_probabilities": dict(zip(sides, cpv)),
                "no_vig_probability_change_pp": {
                    side: (cpv[i] - opv[i]) * 100.0 for i, side in enumerate(sides)
                },
                "odds_format": fmt,
            }
            if line_key:
                ol, cl = opening.get(line_key), current.get(line_key)
                if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (ol, cl)):
                    continue
                row["opening_line"], row["current_line"] = float(ol), float(cl)
                row["line_change"] = float(cl) - float(ol)
            paired.append(row)

        if not paired:
            output[key] = {"status": "NO_VERIFIABLE_PAIRED_OPENING_CURRENT_ROWS"}
            continue

        probability_changes = {
            side: float(median(row["no_vig_probability_change_pp"][side] for row in paired))
            for side in sides
        }
        odds_changes = {
            side: float(median(row["odds_change"][i] for row in paired))
            for i, side in enumerate(sides)
        }
        strongest = max(probability_changes, key=probability_changes.get)
        weakest = min(probability_changes, key=probability_changes.get)
        if probability_changes[strongest] >= 1.0:
            price_direction = strongest
            price_status = "PRICE_SUPPORTS_" + strongest
        elif probability_changes[weakest] <= -1.0:
            price_direction = weakest
            price_status = "PRICE_MOVES_AWAY_FROM_" + weakest
        else:
            price_direction = None
            price_status = "NO_MATERIAL_NO_VIG_PRICE_SHIFT"

        row = {
            "status": "PAIRED_BOOKMAKER_MOVEMENT_AVAILABLE",
            "paired_book_count": len(paired),
            "sides": {
                side: {
                    "median_opening_odds": float(median(x["opening_odds"][i] for x in paired)),
                    "median_current_odds": float(median(x["current_odds"][i] for x in paired)),
                    "median_odds_change": odds_changes[side],
                    "median_no_vig_probability_change_pp": probability_changes[side],
                    "odds_interpretation": (
                        "SHORTENED_AND_IMPLIED_PROBABILITY_ROSE" if odds_changes[side] < 0
                        else "DRIFTED_AND_IMPLIED_PROBABILITY_FELL" if odds_changes[side] > 0
                        else "UNCHANGED"
                    ),
                } for i, side in enumerate(sides)
            },
            "price_sentiment": {
                "status": price_status,
                "most_strengthened_side": strongest if price_direction else None,
                "probability_change_pp": probability_changes[strongest] if price_direction else 0.0,
                "interpretation": "Based on median same-book no-vig probability movement, not raw odds alone.",
            },
            "same_book_details": paired,
        }
        row["sides"] = {
            side: {
                **row["sides"][side],
                "median_opening_no_vig_probability": float(median(
                    x["opening_no_vig_probabilities"][side] for x in paired
                )),
                "median_current_no_vig_probability": float(median(
                    x["current_no_vig_probabilities"][side] for x in paired
                )),
            } for side in sides
        }
        current_side = max(
            sides,
            key=lambda side: row["sides"][side]["median_current_no_vig_probability"]
        )
        row["current_market_favourite"] = current_side
        if line_key:
            line_changes = [x["line_change"] for x in paired]
            line_change = float(median(line_changes))
            if key == "asian_handicap":
                # home_signed_line: a more negative line means stronger home handicap;
                # a more positive line means stronger away/receiving side.
                line_side = "HOME" if line_change < -1e-9 else "AWAY" if line_change > 1e-9 else None
                line_status = ("LINE_STRENGTHENS_HOME" if line_side == "HOME" else
                               "LINE_STRENGTHENS_AWAY" if line_side == "AWAY" else "LINE_UNCHANGED")
            else:
                line_side = "OVER" if line_change > 1e-9 else "UNDER" if line_change < -1e-9 else None
                line_status = ("TOTAL_LINE_RISES_SUPPORT_OVER" if line_side == "OVER" else
                               "TOTAL_LINE_FALLS_SUPPORT_UNDER" if line_side == "UNDER" else "LINE_UNCHANGED")
            row.update({
                "opening_line_median": float(median(x["opening_line"] for x in paired)),
                "current_line_median": float(median(x["current_line"] for x in paired)),
                "line_change_median": line_change,
                "line_sentiment": {
                    "status": line_status, "direction": line_side,
                    "same_book_line_changes": [
                        {"bookmaker": x["bookmaker"], "opening": x["opening_line"],
                         "current": x["current_line"], "change": x["line_change"]}
                        for x in paired
                    ],
                },
            })
            if line_side and price_direction:
                price_side = (price_direction if key == "total" else price_direction)
                row["combined_market_sentiment"] = (
                    "LINE_AND_PRICE_ALIGNED" if price_side == line_side
                    else "LINE_AND_PRICE_CONFLICT"
                )
            elif line_side:
                row["combined_market_sentiment"] = "LINE_MOVE_ONLY_PRICE_SIGNAL_INSUFFICIENT"
            elif price_direction:
                row["combined_market_sentiment"] = "PRICE_MOVE_ONLY_LINE_UNCHANGED"
            else:
                row["combined_market_sentiment"] = "NO_CLEAR_DIRECTIONAL_SENTIMENT"
        else:
            row["combined_market_sentiment"] = price_status
        output[key] = row

    available = [v for v in output.values()
                 if v.get("status") == "PAIRED_BOOKMAKER_MOVEMENT_AVAILABLE"]
    summary = {}
    for market_key, market_row in output.items():
        if market_row.get("status") != "PAIRED_BOOKMAKER_MOVEMENT_AVAILABLE":
            summary[market_key] = {"status": market_row.get("status", "UNAVAILABLE")}
            continue
        summary[market_key] = {
            "current_market_favourite": market_row.get("current_market_favourite"),
            "price_most_strengthened_side": market_row.get("price_sentiment", {}).get("most_strengthened_side"),
            "price_sentiment_status": market_row.get("price_sentiment", {}).get("status"),
            "line_direction": market_row.get("line_sentiment", {}).get("direction"),
            "line_sentiment_status": market_row.get("line_sentiment", {}).get("status"),
            "combined_market_sentiment": market_row.get("combined_market_sentiment"),
            "paired_book_count": market_row.get("paired_book_count", 0),
        }
    return {
        "status": "OPENING_CURRENT_DATA_USED" if available else "NO_PAIRED_MOVEMENT_DATA",
        "market_first_summary": summary,
        "markets": output,
        "interpretation_rule": (
            "Odds shortening means implied probability rises; odds drifting means it falls. "
            "All price direction uses same-book no-vig probabilities. AH/total line movement "
            "is a separate signal and must be checked against price movement. "
            "These are market-price signals, not proof of actual betting volume or manipulation."
        ),
    }


def _independent_market_judgement(model_probs: list[float], market_probs: list[float] | None,
                                      labels: list[str]) -> dict:
    """Explain model/market disagreement without letting either side erase the other."""
    if len(model_probs) != len(labels):
        return {"status": "INSUFFICIENT_MODEL_PROBABILITIES"}
    model_idx = max(range(len(model_probs)), key=model_probs.__getitem__)
    model_margin = float(model_probs[model_idx]) - sorted(
        (float(x) for x in model_probs), reverse=True
    )[1] if len(model_probs) > 1 else float(model_probs[model_idx])
    confidence = "HIGH" if model_margin >= 0.20 else "MEDIUM" if model_margin >= 0.08 else "LOW"
    report = {
        "model_direction": labels[model_idx],
        "model_probabilities": {label: float(p) for label, p in zip(labels, model_probs)},
        "model_top_probability": float(model_probs[model_idx]),
        "model_probability_margin": model_margin,
        "model_confidence_heuristic": confidence,
        "market_direction": None,
        "market_probabilities": None,
        "agreement": "MARKET_ODDS_UNAVAILABLE",
        "independent_view": "MODEL_LEAN_MARKET_UNVERIFIED",
        "interpretation": "No paired, line-matched market prices; retain model direction and disclose missing market evidence.",
    }
    if market_probs is None or len(market_probs) != len(labels):
        return report
    market_idx = max(range(len(market_probs)), key=market_probs.__getitem__)
    gap = abs(float(model_probs[model_idx]) - float(market_probs[model_idx]))
    report.update({
        "market_direction": labels[market_idx],
        "market_probabilities": {label: float(p) for label, p in zip(labels, market_probs)},
        "model_market_top_side_gap": gap,
        "agreement": "ALIGNED" if model_idx == market_idx else (
            "STRONG_CONFLICT" if gap >= 0.25 else
            "MODERATE_CONFLICT" if gap >= 0.10 else "WEAK_CONFLICT"
        ),
    })
    if model_idx == market_idx:
        report["independent_view"] = "MODEL_AND_MARKET_ALIGNED"
        report["interpretation"] = "Both model and no-vig market favour the same direction."
    elif gap >= 0.25:
        report["independent_view"] = "MODEL_LEAN_WITH_STRONG_MARKET_WARNING"
        report["interpretation"] = (
            "Large disagreement: check team news, source/line mapping, odds format and timing. "
            "This alone does NOT prove bait or manipulation."
        )
    elif gap >= 0.10:
        report["independent_view"] = "MODEL_LEAN_WITH_MARKET_CAUTION"
        report["interpretation"] = "Meaningful disagreement; retain model direction but lower confidence pending evidence."
    else:
        report["independent_view"] = "MODEL_LEAN"
        report["interpretation"] = "Small disagreement; model direction remains the primary lean."
    return report


def add_recommendations(
    result: dict, page_markets: dict | None = None, min_expected_roi: float = 0.02
) -> dict:
    """Report the model's simulated direction independently of bookmaker prices.

    Market odds and EV remain separate diagnostics; they never choose or reverse
    the model's directional prediction. Quarter-line settlement probabilities
    are taken from the same Monte Carlo scoreline sample as 1X2 and totals.
    """
    if "score_matrix" in result:
        result["cross_market_integrity"] = validate_football_score_matrix_consistency(result)
    result = apply_market_calibration(result)
    probs = result["probabilities"]
    recommendations = {
        "1X2": max(probs, key=probs.get).upper(),
        "1X2_probability": max(probs.values()),
    }
    odds = filter_line_matched_bookmaker_odds(page_markets, _current_market_odds(page_markets))
    bookmaker_consensus = _bookmaker_no_vig_consensus(page_markets)
    result["bookmaker_consensus"] = bookmaker_consensus
    result["market_odds_validation"] = {
        key: value for key, value in odds.items()
        if key.endswith("_odds_status") or key.endswith("_odds_book_count") or "_best_" in key
    }
    odds_format = odds.get("odds_format", "auto")
    value_checks = {}

    ah = result.get("markets", {}).get("asian_handicap_home")
    if ah is not None:
        home_win = float(ah.get("full_win", 0.0))
        home_half_win = float(ah.get("half_win", 0.0))
        away_win = float(ah.get("full_loss", 0.0))
        away_half_win = float(ah.get("half_loss", 0.0))
        home_p, away_p = _conditional_directional_probabilities(
            home_win + home_half_win, away_win + away_half_win
        )
        recommendations["asian_handicap_home_conditional_win_probability"] = home_p
        recommendations["asian_handicap_away_conditional_win_probability"] = away_p
        recommendations["asian_handicap_push_probability"] = float(ah.get("push", 0.0))
        if home_p is not None and away_p is not None:
            recommendations["asian_handicap_model_lean"] = "HOME" if home_p >= away_p else "AWAY"
            recommendations["asian_handicap"] = recommendations["asian_handicap_model_lean"]
        ah_odds_format = odds.get("asian_handicap_odds_format", odds_format)
        home_price = odds.get("asian_handicap_best_home_handicap", odds.get("home_handicap"))
        away_price = odds.get("asian_handicap_best_away_handicap", odds.get("away_handicap"))
        if home_price is not None and away_price is not None:
            home_ev = _expected_roi(home_win, home_half_win, away_win, away_half_win,
                                    home_price, ah_odds_format)
            away_ev = _expected_roi(away_win, away_half_win, home_win, home_half_win,
                                    away_price, ah_odds_format)
            value_checks["asian_handicap"] = {
                "home_expected_roi": home_ev, "away_expected_roi": away_ev,
                "home_odds": home_price, "away_odds": away_price,
                "odds_format": ah_odds_format,
                "home_best_price_company": odds.get("asian_handicap_best_home_handicap_company"),
                "away_best_price_company": odds.get("asian_handicap_best_away_handicap_company"),
            }
            best_side = "HOME" if home_ev >= away_ev else "AWAY"
            best_ev = max(home_ev, away_ev)
            recommendations["asian_handicap_model_lean"] = (
                "HOME" if home_p >= away_p else "AWAY"
            )
            recommendations["asian_handicap"] = recommendations["asian_handicap_model_lean"]
            recommendations["asian_handicap_expected_roi"] = best_ev
            recommendations["asian_handicap_ev_side"] = best_side
            recommendations["asian_handicap_ev_best"] = best_ev
        else:
            recommendations["asian_handicap"] = (
                recommendations.get("asian_handicap_model_lean", "UNAVAILABLE")
            )
            value_checks["asian_handicap"] = {
                "status": "NO_DECISIVE_SETTLEMENT_MASS" if home_p is None or away_p is None
                          else "MISSING_PAIRED_CURRENT_ODDS"
            }
        recommendations["asian_handicap_settlement_probabilities"] = {
            key: float(ah.get(key, 0.0))
            for key in ("full_win", "half_win", "push", "half_loss", "full_loss")
        }

    total = result.get("markets", {}).get("total")
    if total is not None:
        over_win = float(total.get("full_win", 0.0))
        over_half_win = float(total.get("half_win", 0.0))
        under_win = float(total.get("full_loss", 0.0))
        under_half_win = float(total.get("half_loss", 0.0))
        over_p, under_p = _conditional_directional_probabilities(
            over_win + over_half_win, under_win + under_half_win
        )
        recommendations["total_over_conditional_win_probability"] = over_p
        recommendations["total_under_conditional_win_probability"] = under_p
        recommendations["total_push_probability"] = float(total.get("push", 0.0))
        if over_p is not None and under_p is not None:
            recommendations["total_goals_model_lean"] = "OVER" if over_p >= under_p else "UNDER"
            recommendations["total_goals"] = recommendations["total_goals_model_lean"]
        total_odds_format = odds.get("total_odds_format", odds_format)
        over_price = odds.get("total_best_over", odds.get("over"))
        under_price = odds.get("total_best_under", odds.get("under"))
        if over_price is not None and under_price is not None:
            over_ev = _expected_roi(over_win, over_half_win, under_win, under_half_win,
                                    over_price, total_odds_format)
            under_ev = _expected_roi(under_win, under_half_win, over_win, over_half_win,
                                     under_price, total_odds_format)
            value_checks["total_goals"] = {
                "over_expected_roi": over_ev, "under_expected_roi": under_ev,
                "over_odds": over_price, "under_odds": under_price,
                "odds_format": total_odds_format,
                "over_best_price_company": odds.get("total_best_over_company"),
                "under_best_price_company": odds.get("total_best_under_company"),
            }
            best_side = "OVER" if over_ev >= under_ev else "UNDER"
            best_ev = max(over_ev, under_ev)
            recommendations["total_goals_model_lean"] = (
                "OVER" if over_p >= under_p else "UNDER"
            )
            recommendations["total_goals"] = recommendations["total_goals_model_lean"]
            recommendations["total_goals_expected_roi"] = best_ev
            recommendations["total_goals_ev_side"] = best_side
            recommendations["total_goals_ev_best"] = best_ev
        else:
            recommendations["total_goals"] = (
                recommendations.get("total_goals_model_lean", "UNAVAILABLE")
            )
            value_checks["total_goals"] = {
                "status": "NO_DECISIVE_SETTLEMENT_MASS" if over_p is None or under_p is None
                          else "MISSING_PAIRED_CURRENT_ODDS"
            }
        recommendations["total_goals_settlement_probabilities"] = {
            key: float(total.get(key, 0.0))
            for key in ("full_win", "half_win", "push", "half_loss", "full_loss")
        }

    # A very large model/market favourite reversal is treated as a data/model
    # integrity warning, not as an automatic value opportunity. Preserve the
    # model lean and probabilities, but block the affected recommendation.
    divergence = {}
    one_x_two_prices = [odds.get("1x2_home_decimal"),
                        odds.get("1x2_draw_decimal"),
                        odds.get("1x2_away_decimal")]
    one_company_probs = bookmaker_consensus.get("markets", {}).get("1X2", {}).get("mean_no_vig_probabilities")
    if one_company_probs:
        market_probs = [one_company_probs["HOME_WIN"], one_company_probs["DRAW"], one_company_probs["AWAY_WIN"]]
    elif all(value is not None and value > 1.0 for value in one_x_two_prices):
        market_probs = _no_vig_probabilities(one_x_two_prices, "decimal")
        model_probs = [float(probs["home_win"]), float(probs["draw"]),
                       float(probs["away_win"])]
        check = _direction_conflict(model_probs, market_probs)
        divergence["1X2"] = {**check, "market_probabilities": {
            "home_win": market_probs[0], "draw": market_probs[1], "away_win": market_probs[2]
        }}
        recommendations["1X2_market_direction"] = (
            "HOME_WIN" if market_probs[0] >= max(market_probs[1:]) else
            "DRAW" if market_probs[1] >= market_probs[2] else "AWAY_WIN"
        )
        recommendations["1X2_model_market_conflict"] = bool(check["conflict"])

    if ah is not None and odds.get("home_handicap") is not None and odds.get("away_handicap") is not None:
        paired = [float(odds["home_handicap"]), float(odds["away_handicap"])]
        market_probs = _no_vig_probabilities(paired, odds_format)
        if home_p is not None and away_p is not None:
            check = _direction_conflict([home_p, away_p], market_probs)
            divergence["asian_handicap"] = {**check, "market_probabilities": {
                "home": market_probs[0], "away": market_probs[1]
            }}
            recommendations["asian_handicap_market_direction"] = (
                "HOME" if market_probs[0] >= market_probs[1] else "AWAY"
            )
            recommendations["asian_handicap_model_market_conflict"] = bool(check["conflict"])

    # Independent judgement is explicit: keep the model's direction, show the
    # no-vig market direction separately, and explain disagreement. No "bait"
    # label is allowed without opening/current line movement and supporting evidence.
    one_market = (
        [one_company_probs["HOME_WIN"], one_company_probs["DRAW"], one_company_probs["AWAY_WIN"]]
        if one_company_probs else
        _no_vig_probabilities(one_x_two_prices, "decimal")
        if all(value is not None and value > 1.0 for value in one_x_two_prices) else None
    )
    ah_company_probs = bookmaker_consensus.get("markets", {}).get("asian_handicap", {}).get("mean_no_vig_probabilities")
    ah_market = (
        [ah_company_probs["HOME"], ah_company_probs["AWAY"]] if ah_company_probs else
        _no_vig_probabilities([float(odds["home_handicap"]), float(odds["away_handicap"])],
                              odds.get("asian_handicap_odds_format", odds_format))
        if ah is not None and odds.get("home_handicap") is not None
        and odds.get("away_handicap") is not None else None
    )
    total_company_probs = bookmaker_consensus.get("markets", {}).get("total_goals", {}).get("mean_no_vig_probabilities")
    total_market = (
        [total_company_probs["OVER"], total_company_probs["UNDER"]] if total_company_probs else
        _no_vig_probabilities([float(odds["over"]), float(odds["under"])],
                              odds.get("total_odds_format", odds_format))
        if total is not None and odds.get("over") is not None
        and odds.get("under") is not None else None
    )
    judgement = {
        "1X2": _independent_market_judgement(
            [float(probs["home_win"]), float(probs["draw"]), float(probs["away_win"])],
            one_market, ["HOME_WIN", "DRAW", "AWAY_WIN"]),
    }
    if ah is not None and home_p is not None and away_p is not None:
        judgement["asian_handicap"] = _independent_market_judgement(
            [home_p, away_p], ah_market, ["HOME", "AWAY"])
        judgement["asian_handicap"]["settlement_probabilities"] = {
            key: float(ah.get(key, 0.0))
            for key in ("full_win", "half_win", "push", "half_loss", "full_loss")
        }
    if total is not None and over_p is not None and under_p is not None:
        judgement["total_goals"] = _independent_market_judgement(
            [over_p, under_p], total_market, ["OVER", "UNDER"])
        judgement["total_goals"]["settlement_probabilities"] = {
            key: float(total.get(key, 0.0))
            for key in ("full_win", "half_win", "push", "half_loss", "full_loss")
        }
    result["independent_judgement"] = judgement
    movement = _market_movement_diagnostics(page_markets)
    result["market_movement_diagnostics"] = movement
    # Explain whether the captured movement supports, opposes, or cannot yet
    # adjudicate the model lean. Movement alone is not proof of manipulation.
    for market_key, market_judgement in judgement.items():
        move_key = {"1X2": "1x2", "asian_handicap": "asian_handicap",
                    "total_goals": "total"}.get(market_key)
        if move_key:
            market_judgement["opening_current_market_evidence"] = movement.get(
                "markets", {}).get(move_key, {"status": "UNAVAILABLE"})
    divergence_threshold = 0.25
    result["market_divergence_diagnostics"] = {
        "status": "REVIEW_REQUIRED" if any(x.get("conflict") for x in divergence.values())
                  else "NO_EXTREME_DIRECTION_CONFLICT",
        "threshold": divergence_threshold,
        "legacy_extreme_conflict_threshold": divergence_threshold,
        "markets": divergence,
        "policy": "preserve_model_lean_in_diagnostics; PASS_the_market_when_extreme_model_market_direction_conflict; "
                  "do_not_call_bait_without_line_movement_evidence",
    }
    # Market disagreement is a separately reported warning. It must not
    # overwrite the model's simulation-derived direction.
    recommendations["market_conflict_warning"] = bool(
        any(item.get("conflict") for item in divergence.values())
    )
    recommendations["minimum_expected_roi_diagnostic_only"] = min_expected_roi
    recommendations["value_checks"] = value_checks
    result["recommendations"] = recommendations
    result["cross_market_direction_diagnostics"] = _cross_market_direction_diagnostics(
        probs, ah, home_p if ah is not None else None, away_p if ah is not None else None
    )
    result["recommendation_integrity_gate"] = _validate_recommendation_market_integrity(
        result, recommendations
    )
    # Audit the actual scoreline distribution against the selected handicap.
    # A match-winner lean and an AH lean can differ legitimately on quarter/whole
    # lines (draw/push/half-settlement regions), so never infer consistency from
    # team labels alone. Show the modal score's exact settlement explicitly.
    matrix = result.get("score_matrix")
    if isinstance(matrix, list) and matrix and all(isinstance(row, list) for row in matrix):
        modal_home, modal_away = max(
            ((hg, ag) for hg, row in enumerate(matrix) for ag, _ in enumerate(row)),
            key=lambda score: float(matrix[score[0]][score[1]])
        )
        score_audit = {
            "most_likely_score_home_away": [modal_home, modal_away],
            "most_likely_score_probability": float(matrix[modal_home][modal_away]),
            "scoreline_is_modal_not_a_certain_result": True,
        }
        if ah is not None and isinstance(ah.get("home_line"), (int, float)):
            line = float(ah["home_line"])
            bucket = __import__("FOOTBALL.model", fromlist=["_settlement_bucket"])._settlement_bucket(
                modal_home - modal_away, line
            )
            score_audit.update({
                "asian_handicap_home_signed_line": line,
                "modal_score_home_handicap_settlement": bucket,
                "modal_score_away_handicap_settlement": {
                    "full_win": "full_loss", "half_win": "half_loss",
                    "push": "push", "half_loss": "half_win",
                    "full_loss": "full_win",
                }[bucket],
            })
        if total is not None and isinstance(total.get("line"), (int, float)):
            from FOOTBALL.model import _settlement_bucket
            over_bucket = _settlement_bucket(modal_home + modal_away, -float(total["line"]))
            inverse = {"full_win": "full_loss", "half_win": "half_loss",
                       "push": "push", "half_loss": "half_win", "full_loss": "full_win"}
            score_audit.update({
                "total_goals_line": float(total["line"]),
                "most_likely_score_total_goals": modal_home + modal_away,
                "modal_score_over_settlement": over_bucket,
                "modal_score_under_settlement": inverse[over_bucket],
            })
        result["scoreline_handicap_consistency"] = score_audit
    else:
        result["scoreline_handicap_consistency"] = {
            "status": "SCORE_MATRIX_UNAVAILABLE",
            "reason": "Cannot verify a score-specific handicap settlement without the joint score matrix.",
        }
    recommendations["cross_market_direction_status"] = result[
        "cross_market_direction_diagnostics"
    ]["status"]
    recommendations["unified_direction_recommendation"] = (
        "NOT_UNIFIED" if result["cross_market_direction_diagnostics"]["status"]
        == "CROSS_MARKET_DIRECTION_DIVERGENCE" else
        result["cross_market_direction_diagnostics"]["most_likely_match_outcome"]
    )
    result["recommendation_policy"] = (
        "all_directions_come_from_model_monte_carlo_probabilities; "
        "bookmaker_odds_and_expected_roi_are_independent_diagnostics_only; "
        "1X2_match_outcome_and_asian_handicap_settlement_are_distinct_prediction_targets; "
        "opposing_directions_are_flagged_and_must_not_be_presented_as_one_unified_recommendation; "
        "market_disagreement_never_overwrites_model_direction"
    )
    return result

def main() -> None:
    p = argparse.ArgumentParser(description="Football pregame prediction")
    p.add_argument("--home-team", required=True)
    p.add_argument("--away-team", required=True)
    p.add_argument("--asian-handicap-home", type=float, default=None,
                   help="Home team's signed Asian handicap, e.g. -0.75")
    p.add_argument("--source-raw-home-line", type=float, default=None,
                   help="Unnormalized source line; requires --source-line-convention")
    p.add_argument("--source-line-convention", choices=("home_signed", "favorite_signed"), default=None,
                   help="Explicit source sign convention; never inferred")
    p.add_argument("--total-line", type=float, default=None,
                   help="Actual match total-goals line")
    p.add_argument("--simulations", type=int, default=20000)
    p.add_argument("--min-expected-roi", type=float, default=0.02,
                   help="Minimum expected net return per unit stake required to recommend a market side")
    p.add_argument("--market-odds-json", type=Path, default=None,
                   help="JSON file with paired current odds and optional odds_format")
    p.add_argument("--page-observations-jsonl", type=Path, default=None,
                   help="Archived Titan007 opening/live observation JSONL")
    p.add_argument("--page-snapshots-jsonl", type=Path, default=None,
                   help="Archived page snapshot metadata JSONL; required with observations")
    p.add_argument("--seed", type=int, default=20261220)
    p.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    p.add_argument("--competition", default="UNSPECIFIED")
    p.add_argument("--event-id", default=None)
    p.add_argument("--source-url", default=None)
    p.add_argument("--kickoff", default=None)
    p.add_argument("--source-captured-at", default=None)
    p.add_argument("--no-archive", action="store_true", help="Print forecast without writing a match record")
    a = p.parse_args()
    if a.source_raw_home_line is not None or a.source_line_convention is not None:
        forecast_quality_gate(
            home_team=a.home_team, away_team=a.away_team,
            home_signed_line=a.asian_handicap_home,
            source_raw_line=a.source_raw_home_line,
            source_convention=a.source_line_convention,
        )
    page_markets = json.loads(a.market_odds_json.read_text(encoding="utf-8")) if a.market_odds_json else {}
    page_markets = page_markets if isinstance(page_markets, dict) else {}
    page_audit = None
    if a.page_observations_jsonl or a.page_snapshots_jsonl:
        if not (a.page_observations_jsonl and a.page_snapshots_jsonl and a.event_id):
            p.error("--page-observations-jsonl, --page-snapshots-jsonl and --event-id must be supplied together")
        def read_jsonl(path):
            return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        normalized = normalize_observations(
            read_jsonl(a.page_observations_jsonl),
            read_jsonl(a.page_snapshots_jsonl), event_id=a.event_id)
        page_markets["bookmakers"] = normalized["bookmakers"]
        page_audit = normalized["audit"]
        # Use page-derived lines only when the source adapter has verified
        # home-signed AH direction. Never infer it from a favorite marker.
        def median_line(market, key):
            values = [b.get("current", {}).get(key) for b in normalized["bookmakers"]
                      if b.get("market") == market
                      and (market != "asian_handicap" or b.get("direction_verified") is True)]
            values = [float(v) for v in values if isinstance(v, (int, float))]
            return median(values) if values else None
        if a.asian_handicap_home is None:
            a.asian_handicap_home = median_line("asian_handicap", "home_signed_line")
        if a.total_line is None:
            a.total_line = median_line("total", "total_line")
        page_markets["automatic_line_selection"] = {
            "asian_handicap": {"line": a.asian_handicap_home} if a.asian_handicap_home is not None else {},
            "total": {"line": a.total_line} if a.total_line is not None else {},
        }
    model = load_model(a.model)
    home_team = resolve_team(model, a.home_team)
    away_team = resolve_team(model, a.away_team)
    result = model.predict(
        home_team, away_team, asian_handicap_home=a.asian_handicap_home,
        total_line=a.total_line, simulations=a.simulations, seed=a.seed)
    result = add_recommendations(result, page_markets=page_markets,
                                  min_expected_roi=a.min_expected_roi)
    if page_audit is not None:
        result["page_data_ingestion_audit"] = page_audit
        result["page_data_ingestion_audit"]["model_probability_inputs"] = (
            "team strength from trained historical results; page odds/line movement used for market diagnostics and line selection, not silently treated as validated team-strength features"
        )
    result["model_status"] = "CANDIDATE"
    result["artifact_path"] = str(a.model)
    if not a.no_archive:
        archive_root = Path(__file__).resolve().parents[1] / "historical_archive" / "predictions"
        result["archive"] = archive_forecast(
            archive_root, sport="FOOTBALL", competition=a.competition,
            home_team=a.home_team, away_team=a.away_team, result=result,
            event_id=a.event_id, source_url=a.source_url, kickoff=a.kickoff,
            source_captured_at=a.source_captured_at,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
