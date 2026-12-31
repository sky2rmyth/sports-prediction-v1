"""NBA-only pregame rating, score projection and market simulation engine.

Training consumes completed historical games in chronological order. Each game's
prediction is generated from state before that game is incorporated.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import erf, exp, sqrt
import random
from typing import Iterable


def _normal_cdf(x: float, mean: float, sd: float) -> float:
    return 0.5 * (1.0 + erf((x - mean) / (sd * sqrt(2.0))))


@dataclass
class TeamState:
    attack: float = 0.0
    defense_allowed: float = 0.0
    elo: float = 1500.0
    games: int = 0


@dataclass
class NBAPregameModel:
    """Independent NBA model; no CBA or football artifacts are imported."""
    league_points: float = 113.0
    home_advantage: float = 2.2
    ewma_alpha: float = 0.18
    elo_k: float = 18.0
    margin_sigma: float = 12.5
    total_sigma: float = 18.0
    residual_alpha: float = 0.08
    elo_margin_factor: float = 0.0
    score_bias: float = 0.0
    score_bias_alpha: float = 0.10
    teams: dict[str, TeamState] = field(default_factory=dict)
    trained_games: int = 0

    def _team(self, name: str) -> TeamState:
        if name not in self.teams:
            self.teams[name] = TeamState()
        return self.teams[name]

    def _means(self, home: str, away: str) -> tuple[float, float]:
        h, a = self._team(home), self._team(away)
        shrink_h = min(1.0, h.games / 8.0)
        shrink_a = min(1.0, a.games / 8.0)
        home_pts = self.league_points + 0.5 * h.attack * shrink_h
        home_pts += 0.5 * a.defense_allowed * shrink_a + self.home_advantage
        away_pts = self.league_points + 0.5 * a.attack * shrink_a
        away_pts += 0.5 * h.defense_allowed * shrink_h
        return max(70.0, home_pts + self.score_bias), max(70.0, away_pts + self.score_bias)

    def fit(self, games: Iterable[dict]) -> "NBAPregameModel":
        rows = sorted(games, key=lambda x: x["date"])
        for g in rows:
            home, away = str(g["home_team"]), str(g["away_team"])
            hs, aws = float(g["home_score"]), float(g["away_score"])
            pred_h, pred_a = self._means(home, away)
            h, aw = self._team(home), self._team(away)
            elo_adjustment = self.elo_margin_factor * (h.elo - aw.elo)
            pred_h = max(70.0, pred_h + elo_adjustment / 2.0)
            pred_a = max(70.0, pred_a - elo_adjustment / 2.0)
            err_margin = (hs - aws) - (pred_h - pred_a)
            err_total = (hs + aws) - (pred_h + pred_a)
            self.score_bias = ((1.0 - self.score_bias_alpha) * self.score_bias
                               + self.score_bias_alpha * err_total / 2.0)
            a = self.residual_alpha
            self.margin_sigma = sqrt(max(25.0, (1-a)*self.margin_sigma**2 + a*err_margin**2))
            self.total_sigma = sqrt(max(49.0, (1-a)*self.total_sigma**2 + a*err_total**2))
            expected_home_win = 1.0 / (1.0 + 10.0 ** ((aw.elo - h.elo) / 400.0))
            actual_home_win = 1.0 if hs > aws else 0.0 if hs < aws else 0.5
            mov = abs(hs - aws)
            mov_mult = ((mov + 3.0) ** 0.8) / (7.5 + 0.006 * abs(h.elo - aw.elo))
            change = self.elo_k * mov_mult * (actual_home_win - expected_home_win)
            h.elo += change
            aw.elo -= change

            alpha = self.ewma_alpha
            baseline = self.league_points + self.score_bias
            h.attack = (1-alpha)*h.attack + alpha*(hs-baseline)
            h.defense_allowed = (1-alpha)*h.defense_allowed + alpha*(aws-baseline)
            aw.attack = (1-alpha)*aw.attack + alpha*(aws-baseline)
            aw.defense_allowed = (1-alpha)*aw.defense_allowed + alpha*(hs-baseline)
            h.games += 1
            aw.games += 1
            self.trained_games += 1
        return self

    def predict(self, home_team: str, away_team: str, *, home_spread: float | None = None,
                total_line: float | None = None, simulations: int = 20000,
                seed: int = 20261220, exact_probabilities: bool = False) -> dict:
        if simulations < 1000:
            raise ValueError("simulations must be at least 1000")
        if home_team == away_team:
            raise ValueError("home_team and away_team must differ")
        h, a = self._team(home_team), self._team(away_team)
        home_mean, away_mean = self._means(home_team, away_team)
        elo_adjustment = self.elo_margin_factor * (h.elo - a.elo)
        home_mean = max(70.0, home_mean + elo_adjustment / 2.0)
        away_mean = max(70.0, away_mean - elo_adjustment / 2.0)
        margin_mean = home_mean - away_mean
        total_mean = home_mean + away_mean
        # Analytic marginals are retained as a reference; production market
        # probabilities are replaced by empirical Monte Carlo frequencies below.
        home_win_prob = 1.0 - _normal_cdf(0.0, margin_mean, self.margin_sigma)
        home_cover_prob = (1.0 - _normal_cdf(-home_spread, margin_mean, self.margin_sigma)
                           if home_spread is not None else None)
        over_prob = (1.0 - _normal_cdf(total_line, total_mean, self.total_sigma)
                     if total_line is not None else None)
        if exact_probabilities:
            simulation_info = {"iterations": 0, "seed": seed,
                               "method": "analytic_normal_marginals_exact_backtest",
                               "probability_source": "analytic_normal_marginals_exact_backtest"}
        else:
            rng = random.Random(seed)
            simulated_home_sum = simulated_away_sum = 0.0
            home_win_count = home_cover_count = over_count = 0
            rho = 0.12
            for _ in range(simulations):
                z1, z2 = rng.gauss(0, 1), rng.gauss(0, 1)
                margin = margin_mean + self.margin_sigma * z1
                total = total_mean + self.total_sigma * (rho*z1 + sqrt(1-rho*rho)*z2)
                simulated_home_sum += max(0.0, (total + margin) / 2.0)
                simulated_away_sum += max(0.0, (total - margin) / 2.0)
                home_win_count += int(margin > 0.0)
                if home_spread is not None:
                    home_cover_count += int(margin > -home_spread)
                if total_line is not None:
                    over_count += int(total > total_line)
            simulation_info = {
                "iterations": simulations,
                "seed": seed,
                "method": "monte_carlo_scoreline_and_empirical_market_probabilities",
                "mean_home_score": simulated_home_sum / simulations,
                "mean_away_score": simulated_away_sum / simulations,
                "probability_source": "monte_carlo_empirical",
                "counts": {
                    "home_win": home_win_count,
                    "away_win": simulations - home_win_count,
                    "home_cover": home_cover_count if home_spread is not None else None,
                    "away_cover": simulations - home_cover_count if home_spread is not None else None,
                    "over": over_count if total_line is not None else None,
                    "under": simulations - over_count if total_line is not None else None,
                },
                "monte_carlo_empirical": {
                    "home_win": home_win_count / simulations,
                    "away_win": 1.0 - home_win_count / simulations,
                    "home_cover": home_cover_count / simulations if home_spread is not None else None,
                    "away_cover": 1.0 - home_cover_count / simulations if home_spread is not None else None,
                    "over": over_count / simulations if total_line is not None else None,
                    "under": 1.0 - over_count / simulations if total_line is not None else None,
                },
            }

        mc = simulation_info.get("monte_carlo_empirical")
        if mc is not None:
            home_win_prob = mc["home_win"]
            home_cover_prob = mc["home_cover"]
            over_prob = mc["over"]
        probability_source = simulation_info["probability_source"]
        analytic_reference = {
            "home_win": home_win_prob,
            "home_cover": home_cover_prob,
            "over": over_prob,
        }
        probability_diagnostics = {
            "final_probability_source": probability_source,
            "monte_carlo_empirical": mc,
            "analytic_reference": analytic_reference,
            "absolute_delta": ({
                key: abs(mc[key] - value)
                for key, value in analytic_reference.items()
                if mc is not None and mc.get(key) is not None and value is not None
            } if mc is not None else None),
        }

        result = {
            "sport": "NBA", "model": "nba-rolling-elo-score-v2",
            "trained_games": self.trained_games,
            "elo_margin_factor": self.elo_margin_factor,
            "score_bias": self.score_bias,
            "home_team": home_team, "away_team": away_team,
            "home_elo": round(h.elo, 2), "away_elo": round(a.elo, 2),
            "projected_home_score": round(home_mean, 2),
            "projected_away_score": round(away_mean, 2),
            "projected_total": round(total_mean, 2),
            "projected_home_margin": round(margin_mean, 2),
            "probabilities": {
                "home_win": home_win_prob,
                "away_win": 1.0-home_win_prob,
                "tie": 0.0
            },
            "uncertainty": {"margin_sd": self.margin_sigma, "total_sd": self.total_sigma},
            "simulation": simulation_info,
            "probability_diagnostics": probability_diagnostics
        }
        if home_spread is not None:
            result["markets"] = result.get("markets", {})
            result["markets"]["home_handicap"] = {
                "home_line": home_spread,
                "home_cover": home_cover_prob,
                "away_cover": 1.0-home_cover_prob
            }
        if total_line is not None:
            result["markets"] = result.get("markets", {})
            result["markets"]["total"] = {
                "line": total_line, "over": over_prob, "under": 1.0-over_prob
            }
        return result
