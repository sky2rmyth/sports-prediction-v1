"""Load the trained football candidate and produce a pregame forecast."""
from __future__ import annotations
import argparse
import json
import pickle
from pathlib import Path
from SHARED.prediction_archive import archive_forecast
from SHARED.market_calibration import (apply_market_calibration, load_calibration,
                                       DEFAULT_ARTIFACT, RESEARCH_ARTIFACT)
from SHARED.market_validation import forecast_quality_gate, validate_football_score_matrix_consistency
from FOOTBALL.model import FootballPregameModel
from FOOTBALL.team_aliases import resolve_team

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
        candidate = float(research.get("temperature", 1.0))
        if n >= 5 and 0.90 <= candidate <= 1.10:
            temperature = 1.0 + (candidate - 1.0) * n / (n + 20.0)
    model.probability_temperature = max(0.5, min(2.0, temperature))
    return model


def _conditional_directional_probabilities(positive: float, negative: float) -> tuple[float | None, float | None]:
    """Return decisive win probabilities, excluding pushes from the denominator."""
    decisive_mass = float(positive) + float(negative)
    if decisive_mass <= 0.0:
        return None, None
    return float(positive) / decisive_mass, float(negative) / decisive_mass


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


def add_recommendations(
    result: dict, page_markets: dict | None = None, min_expected_roi: float = 0.02
) -> dict:
    """Recommend only a side with positive, price-adjusted expected value.

    Without paired current odds, retain probabilities for analysis but do not
    manufacture a directional bet. EV is computed from Asian settlement buckets,
    so quarter-lines, half-wins, half-losses and pushes are handled explicitly.
    """
    if "score_matrix" in result:
        result["cross_market_integrity"] = validate_football_score_matrix_consistency(result)
    result = apply_market_calibration(result)
    probs = result["probabilities"]
    recommendations = {
        "1X2": max(probs, key=probs.get).upper(),
        "1X2_probability": max(probs.values()),
    }
    odds = _current_market_odds(page_markets)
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
        home_price, away_price = odds.get("home_handicap"), odds.get("away_handicap")
        if home_price is not None and away_price is not None:
            home_ev = _expected_roi(home_win, home_half_win, away_win, away_half_win,
                                    home_price, odds_format)
            away_ev = _expected_roi(away_win, away_half_win, home_win, home_half_win,
                                    away_price, odds_format)
            value_checks["asian_handicap"] = {
                "home_expected_roi": home_ev, "away_expected_roi": away_ev,
                "home_odds": home_price, "away_odds": away_price,
                "odds_format": odds_format,
            }
            best_side, best_ev = ("HOME", home_ev) if home_ev >= away_ev else ("AWAY", away_ev)
            recommendations["asian_handicap"] = (
                best_side if best_ev >= min_expected_roi else "NO_VALUE"
            )
            recommendations["asian_handicap_expected_roi"] = best_ev
        else:
            recommendations["asian_handicap"] = "UNAVAILABLE" if home_p is None else "NO_ODDS"
            value_checks["asian_handicap"] = {
                "status": "NO_DECISIVE_SETTLEMENT_MASS" if home_p is None
                          else "MISSING_PAIRED_CURRENT_ODDS"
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
        over_price, under_price = odds.get("over"), odds.get("under")
        if over_price is not None and under_price is not None:
            over_ev = _expected_roi(over_win, over_half_win, under_win, under_half_win,
                                    over_price, odds_format)
            under_ev = _expected_roi(under_win, under_half_win, over_win, over_half_win,
                                     under_price, odds_format)
            value_checks["total_goals"] = {
                "over_expected_roi": over_ev, "under_expected_roi": under_ev,
                "over_odds": over_price, "under_odds": under_price,
                "odds_format": odds_format,
            }
            best_side, best_ev = ("OVER", over_ev) if over_ev >= under_ev else ("UNDER", under_ev)
            recommendations["total_goals"] = (
                best_side if best_ev >= min_expected_roi else "NO_VALUE"
            )
            recommendations["total_goals_expected_roi"] = best_ev
        else:
            recommendations["total_goals"] = "UNAVAILABLE" if over_p is None else "NO_ODDS"
            value_checks["total_goals"] = {
                "status": "NO_DECISIVE_SETTLEMENT_MASS" if over_p is None
                          else "MISSING_PAIRED_CURRENT_ODDS"
            }

    recommendations["minimum_expected_roi"] = min_expected_roi
    recommendations["value_checks"] = value_checks
    result["recommendations"] = recommendations
    result["recommendation_policy"] = (
        "price_adjusted_expected_value; no directional pick without paired current odds; "
        f"minimum_expected_roi={min_expected_roi:.4f}"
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
    model = load_model(a.model)
    home_team = resolve_team(model, a.home_team)
    away_team = resolve_team(model, a.away_team)
    result = model.predict(
        home_team, away_team, asian_handicap_home=a.asian_handicap_home,
        total_line=a.total_line, simulations=a.simulations, seed=a.seed)
    page_markets = json.loads(a.market_odds_json.read_text(encoding="utf-8")) if a.market_odds_json else None
    result = add_recommendations(result, page_markets=page_markets,
                                  min_expected_roi=a.min_expected_roi)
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
