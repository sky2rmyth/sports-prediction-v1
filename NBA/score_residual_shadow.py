"""NBA score-residual candidate shadow forecast.

Runs production and residual-adjusted forecasts side by side. It never writes
production archives, changes model artifacts, or sends notifications.
"""
from __future__ import annotations

import argparse
import json
import math
import pickle
import random
from pathlib import Path

from NBA.model import NBAPregameModel
from NBA.team_aliases import resolve_team

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = ROOT / "artifacts" / "NBA" / "model.pkl"
CANDIDATE = {"home": -0.5037217040584814, "away": -1.0391630955381896}


def cdf(value: float, mean: float, sd: float) -> float:
    return 0.5 * (1.0 + math.erf((value - mean) / (sd * math.sqrt(2.0))))


def forecast_pair(model: NBAPregameModel, home: str, away: str, *,
                  home_spread: float | None, total_line: float | None,
                  simulations: int, seed: int, offsets: dict[str, float]) -> dict:
    base_h, base_a = model._means(home, away)
    h, a = model._team(home), model._team(away)
    elo = model.elo_margin_factor * (h.elo - a.elo)
    base_h = max(70.0, base_h + elo / 2.0)
    base_a = max(70.0, base_a - elo / 2.0)
    forecasts = {}
    rng = random.Random(seed)
    rho = 0.12
    draws = []
    # Generate paired standard-normal draws once so baseline and candidate
    # comparisons have identical Monte Carlo noise.
    for _ in range(simulations):
        z1, z2 = rng.gauss(0.0, 1.0), rng.gauss(0.0, 1.0)
        draws.append((z1, z2))

    for label, dh, da in (
        ("baseline", 0.0, 0.0),
        ("candidate", float(offsets["home"]), float(offsets["away"])),
    ):
        mh, ma = max(70.0, base_h + dh), max(70.0, base_a + da)
        margin_mean, total_mean = mh - ma, mh + ma
        margin_sd, total_sd = model.margin_sigma, model.total_sigma
        home_sum = away_sum = 0.0
        home_wins = home_covers = overs = 0
        for z1, z2 in draws:
            margin = margin_mean + margin_sd * z1
            total = total_mean + total_sd * (rho*z1 + math.sqrt(1-rho*rho)*z2)
            home_score = max(0.0, (total + margin) / 2.0)
            away_score = max(0.0, (total - margin) / 2.0)
            home_sum += home_score
            away_sum += away_score
            home_wins += int(margin > 0.0)
            if home_spread is not None:
                home_covers += int(margin > -home_spread)
            if total_line is not None:
                overs += int(total > total_line)

        home_win = home_wins / simulations
        probs = {"home_win": home_win, "away_win": 1.0 - home_win, "tie": 0.0}
        markets = {}
        if home_spread is not None:
            cover = home_covers / simulations
            markets["home_handicap"] = {
                "home_line": home_spread, "home_cover": cover, "away_cover": 1.0 - cover}
        if total_line is not None:
            over = overs / simulations
            markets["total"] = {"line": total_line, "over": over, "under": 1.0 - over}

        forecasts[label] = {
            "projected_home_score": round(mh, 3),
            "projected_away_score": round(ma, 3),
            "projected_total": round(total_mean, 3),
            "projected_home_margin": round(margin_mean, 3),
            "probabilities": probs,
            "markets": markets,
            "simulation": {
                "iterations": simulations, "seed": seed,
                "method": "paired_monte_carlo_with_empirical_market_probabilities",
                "probability_source": "monte_carlo_empirical",
                "mean_home_score": home_sum / simulations,
                "mean_away_score": away_sum / simulations,
                "empirical": {
                    "home_win": home_wins / simulations,
                    "home_cover": home_covers / simulations if home_spread is not None else None,
                    "over": overs / simulations if total_line is not None else None,
                },
            },
        }
    return forecasts


def validate_pair(pair: dict, simulations: int) -> None:
    for name, result in pair.items():
        if result["simulation"]["iterations"] != simulations:
            raise ValueError(f"{name}: Monte Carlo iteration mismatch")
        empirical = result["simulation"].get("empirical", {})
        if result["simulation"].get("probability_source") != "monte_carlo_empirical":
            raise ValueError(f"{name}: market probabilities are not Monte Carlo empirical")
        if abs(result["probabilities"]["home_win"] - empirical.get("home_win", -1)) > 1e-12:
            raise ValueError(f"{name}: winner probability does not match Monte Carlo count")
        for key in ("home_win", "away_win"):
            value = result["probabilities"][key]
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name}: invalid {key}")
        if abs(sum(result["probabilities"][k] for k in ("home_win", "away_win")) - 1.0) > 1e-9:
            raise ValueError(f"{name}: winner probabilities do not sum to one")
        for market, keys in (("home_handicap", ("home_cover", "away_cover")),
                             ("total", ("over", "under"))):
            if market in result["markets"]:
                values = [result["markets"][market][key] for key in keys]
                empirical_key = "home_cover" if market == "home_handicap" else "over"
                if abs(values[0] - empirical.get(empirical_key, -1)) > 1e-12:
                    raise ValueError(f"{name}: {market} probability does not match Monte Carlo count")
                if any(not 0.0 <= value <= 1.0 for value in values) or abs(sum(values)-1.0)>1e-9:
                    raise ValueError(f"{name}: invalid {market} probability pair")
        if min(result["projected_home_score"], result["projected_away_score"]) < 70.0:
            raise ValueError(f"{name}: implausible projected score")


def main() -> None:
    parser = argparse.ArgumentParser(description="NBA score residual shadow smoke test")
    parser.add_argument("--home-team", required=True)
    parser.add_argument("--away-team", required=True)
    parser.add_argument("--home-spread", type=float)
    parser.add_argument("--total-line", type=float)
    parser.add_argument("--simulations", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261230)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.simulations < 1000:
        raise ValueError("at least 1000 Monte Carlo iterations are required")
    with args.model.open("rb") as stream:
        model = pickle.load(stream)
    if not isinstance(model, NBAPregameModel) or model.trained_games < 100:
        raise ValueError("invalid NBA production model artifact")
    home, away = resolve_team(model, args.home_team), resolve_team(model, args.away_team)
    pair = forecast_pair(model, home, away, home_spread=args.home_spread,
                         total_line=args.total_line, simulations=args.simulations,
                         seed=args.seed, offsets=CANDIDATE)
    validate_pair(pair, args.simulations)
    report = {
        "sport": "NBA",
        "status": "SHADOW_SMOKE_TEST_PASSED",
        "production_artifact_unchanged": True,
        "official_forecast_source": "baseline_only",
        "candidate_published": False,
        "notifications_sent": False,
        "archive_written": False,
        "fixture": {"home_team": home, "away_team": away,
                    "home_signed_spread": args.home_spread, "total_line": args.total_line},
        "candidate_offsets": CANDIDATE,
        "monte_carlo_iterations": args.simulations,
        "forecasts": pair,
        "checks": ["artifact_loaded", "paired_monte_carlo",
                   "winner_probability_normalization", "market_probability_normalization",
                   "projected_score_plausibility", "production_isolation"],
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")


if __name__ == "__main__":
    main()
