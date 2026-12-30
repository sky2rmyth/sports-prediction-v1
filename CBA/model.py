"""CBA-only pregame rating, score projection and market simulation engine.

This is a separately parameterized and separately trained CBA implementation.
It does not load NBA ratings, weights, samples, or calibration objects.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import erf, sqrt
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
class CBAPregameModel:
    """Independent CBA model with CBA-specific priors and update rates."""
    league_points: float = 101.0
    home_advantage: float = 2.8
    ewma_alpha: float = 0.22
    elo_k: float = 20.0
    margin_sigma: float = 13.8
    total_sigma: float = 19.5
    residual_alpha: float = 0.02
    teams: dict[str, TeamState] = field(default_factory=dict)
    trained_games: int = 0
    elo_margin_factor: float = 0.021
    score_bias: float = 0.0
    score_bias_alpha: float = 0.10
    total_probability_shrinkage: float = 0.50

    def _team(self, name: str) -> TeamState:
        if name not in self.teams:
            self.teams[name] = TeamState()
        return self.teams[name]

    def to_dict(self) -> dict:
        """Portable, auditable JSON representation of the fitted CBA state."""
        return {
            "model_class": "CBAPregameModel",
            "league_points": self.league_points,
            "home_advantage": self.home_advantage,
            "ewma_alpha": self.ewma_alpha,
            "elo_k": self.elo_k,
            "margin_sigma": self.margin_sigma,
            "total_sigma": self.total_sigma,
            "residual_alpha": self.residual_alpha,
            "trained_games": self.trained_games,
            "elo_margin_factor": self.elo_margin_factor,
            "score_bias": self.score_bias,
            "score_bias_alpha": self.score_bias_alpha,
            "total_probability_shrinkage": self.total_probability_shrinkage,
            "teams": {
                name: {
                    "attack": state.attack,
                    "defense_allowed": state.defense_allowed,
                    "elo": state.elo,
                    "games": state.games,
                }
                for name, state in self.teams.items()
            },
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "CBAPregameModel":
        if payload.get("model_class") != "CBAPregameModel":
            raise ValueError("artifact is not a CBAPregameModel JSON artifact")
        model = cls(
            league_points=float(payload["league_points"]),
            home_advantage=float(payload["home_advantage"]),
            ewma_alpha=float(payload["ewma_alpha"]),
            elo_k=float(payload["elo_k"]),
            margin_sigma=float(payload["margin_sigma"]),
            total_sigma=float(payload["total_sigma"]),
            residual_alpha=float(payload["residual_alpha"]),
            trained_games=int(payload["trained_games"]),
            elo_margin_factor=float(payload["elo_margin_factor"]),
            score_bias=float(payload.get("score_bias", 0.0)),
            score_bias_alpha=float(payload.get("score_bias_alpha", 0.10)),
            total_probability_shrinkage=float(payload.get("total_probability_shrinkage", 0.50)),
        )
        model.teams = {
            name: TeamState(
                attack=float(state["attack"]),
                defense_allowed=float(state["defense_allowed"]),
                elo=float(state["elo"]),
                games=int(state["games"]),
            )
            for name, state in payload["teams"].items()
        }
        return model

    def _means(self, home: str, away: str) -> tuple[float, float]:
        h, a = self._team(home), self._team(away)
        sh, sa = min(1.0, h.games/6.0), min(1.0, a.games/6.0)
        ph = self.league_points + 0.5*h.attack*sh + 0.5*a.defense_allowed*sa
        pa = self.league_points + 0.5*a.attack*sa + 0.5*h.defense_allowed*sh
        return max(65.0, ph+self.home_advantage+self.score_bias), max(65.0, pa+self.score_bias)

    def fit(self, games: Iterable[dict]) -> "CBAPregameModel":
        for g in sorted(games, key=lambda x: x["date"]):
            home, away = str(g["home_team"]), str(g["away_team"])
            hs, aws = float(g["home_score"]), float(g["away_score"])
            ph, pa = self._means(home, away)
            h, aw = self._team(home), self._team(away)
            elo_adjustment = self.elo_margin_factor * (h.elo - aw.elo)
            ph = max(65.0, ph + elo_adjustment / 2.0)
            pa = max(65.0, pa - elo_adjustment / 2.0)
            em, et = (hs-aws)-(ph-pa), (hs+aws)-(ph+pa)
            self.score_bias = ((1.0 - self.score_bias_alpha) * self.score_bias
                               + self.score_bias_alpha * et / 2.0)
            a = self.residual_alpha
            self.margin_sigma = sqrt(max(36.0, (1-a)*self.margin_sigma**2+a*em**2))
            self.total_sigma = sqrt(max(64.0, (1-a)*self.total_sigma**2+a*et**2))
            p = 1/(1+10**((aw.elo-h.elo)/400))
            y = 1.0 if hs > aws else 0.0 if hs < aws else 0.5
            mov = abs(hs-aws)
            multiplier = ((mov+2.5)**0.75)/(7.0+0.005*abs(h.elo-aw.elo))
            delta = self.elo_k*multiplier*(y-p)
            h.elo += delta
            aw.elo -= delta

            alpha = self.ewma_alpha
            baseline = self.league_points + self.score_bias
            h.attack = (1-alpha)*h.attack+alpha*(hs-baseline)
            h.defense_allowed = (1-alpha)*h.defense_allowed+alpha*(aws-baseline)
            aw.attack = (1-alpha)*aw.attack+alpha*(aws-baseline)
            aw.defense_allowed = (1-alpha)*aw.defense_allowed+alpha*(hs-baseline)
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
        ph, pa = self._means(home_team, away_team)
        elo_adjustment = self.elo_margin_factor * (self._team(home_team).elo - self._team(away_team).elo)
        ph = max(65.0, ph + elo_adjustment/2.0)
        pa = max(65.0, pa - elo_adjustment/2.0)
        margin_mean, total_mean = ph-pa, ph+pa
        analytic_home_win_prob = 1.0 - _normal_cdf(0.0, margin_mean, self.margin_sigma)
        analytic_home_cover_prob = (1.0 - _normal_cdf(-home_spread, margin_mean, self.margin_sigma)
                                    if home_spread is not None else None)
        analytic_over_prob = (1.0 - _normal_cdf(total_line, total_mean, self.total_sigma)
                              if total_line is not None else None)
        if exact_probabilities:
            home_win_prob = analytic_home_win_prob
            home_cover_prob = analytic_home_cover_prob
            over_prob = analytic_over_prob
            simulation_info = {"iterations": 0, "seed": seed, "method": "analytic_normal_marginals"}
        else:
            rng = random.Random(seed)
            simulated_home_sum = simulated_away_sum = 0.0
            home_wins = home_covers = overs = 0
            rho = 0.10
            for _ in range(simulations):
                z1, z2 = rng.gauss(0, 1), rng.gauss(0, 1)
                margin = margin_mean+self.margin_sigma*z1
                total = total_mean+self.total_sigma*(rho*z1+sqrt(1-rho*rho)*z2)
                home_score = max(0.0, (total + margin) / 2.0)
                away_score = max(0.0, (total - margin) / 2.0)
                simulated_home_sum += home_score
                simulated_away_sum += away_score
                home_wins += int(margin > 0.0)
                if home_spread is not None:
                    home_covers += int(margin > -home_spread)
                if total_line is not None:
                    overs += int(total > total_line)
            home_win_prob = home_wins / simulations
            home_cover_prob = home_covers / simulations if home_spread is not None else None
            over_prob = overs / simulations if total_line is not None else None
            simulation_info = {
                "iterations": simulations, "seed": seed, "method": "monte_carlo_joint_normal_margin_total",
                "probability_source": "monte_carlo_empirical",
                "mean_home_score": simulated_home_sum / simulations,
                "mean_away_score": simulated_away_sum / simulations,
                "counts": {"home_win": home_wins,
                           "away_win": simulations-home_wins,
                           "home_cover": home_covers if home_spread is not None else None,
                           "away_cover": simulations-home_covers if home_spread is not None else None,
                           "over": overs if total_line is not None else None,
                           "under": simulations-overs if total_line is not None else None},
                "analytic_reference": {"home_win": analytic_home_win_prob,
                                       "home_cover": analytic_home_cover_prob,
                                       "over": analytic_over_prob}
            }

        if not exact_probabilities:
            simulation_info["monte_carlo_empirical"] = {
                "home_win": home_wins / simulations,
                "away_win": 1.0 - home_wins / simulations,
                "home_cover": home_covers / simulations if home_spread is not None else None,
                "away_cover": 1.0 - home_covers / simulations if home_spread is not None else None,
                "over": overs / simulations if total_line is not None else None,
                "under": 1.0 - overs / simulations if total_line is not None else None,
            }

        # The configured total-probability shrinkage must apply to the actual
        # production Monte Carlo probability as well as deterministic research
        # probabilities. Previously it was applied only in exact mode, so the
        # production runner silently bypassed the calibrated setting.
        raw_over_probability = over_prob
        raw_home_win_prob = home_win_prob
        probability_source = ("analytic_normal_marginals_research_only"
                              if exact_probabilities else "monte_carlo_empirical")
        if over_prob is not None:
            shrinkage = min(1.0, max(0.0, float(self.total_probability_shrinkage)))
            over_prob = 0.5 + shrinkage * (over_prob - 0.5)
            simulation_info["total_probability_calibration"] = {
                "method": "shrinkage_toward_0.5",
                "shrinkage": shrinkage,
                "raw_over": raw_over_probability,
                "calibrated_over": over_prob,
                "source": "analytic" if exact_probabilities else "monte_carlo_empirical",
            }
        if not exact_probabilities:
            simulation_info["probability_source"] = probability_source

        mc = simulation_info.get("monte_carlo_empirical")
        analytic_reference = {
            "home_win": analytic_home_win_prob,
            "home_cover": analytic_home_cover_prob,
            "over": analytic_over_prob,
        }
        final_reference = {
            "home_win": home_win_prob,
            "home_cover": home_cover_prob,
            "over": over_prob,
        }
        probability_diagnostics = {
            "final_probability_source": probability_source,
            "monte_carlo_empirical": mc,
            "analytic_reference": analytic_reference,
            "final_probabilities": final_reference,
            "absolute_delta_vs_analytic": ({
                key: abs(mc[key] - value)
                for key, value in analytic_reference.items()
                if mc is not None and mc.get(key) is not None and value is not None
            } if mc is not None else None),
            "absolute_delta_vs_final": ({
                key: abs(mc[key] - value)
                for key, value in final_reference.items()
                if mc is not None and mc.get(key) is not None and value is not None
            } if mc is not None else None),
        }

        out = {
            "sport": "CBA", "model": "cba-ewma-elo-score-v2",
            "trained_games": self.trained_games,
            "elo_margin_factor": self.elo_margin_factor,
            "home_team": home_team, "away_team": away_team,
            "home_elo": round(self._team(home_team).elo, 2),
            "away_elo": round(self._team(away_team).elo, 2),
            "projected_home_score": round(ph, 2),
            "projected_away_score": round(pa, 2),
            "projected_total": round(total_mean, 2),
            "projected_home_margin": round(margin_mean, 2),
            "probabilities": {"home_win": home_win_prob,
                              "away_win": 1.0-home_win_prob,
                              "tie": 0.0},
            "raw_probabilities": {"home_win": raw_home_win_prob,
                                  "away_win": 1.0-raw_home_win_prob,
                                  "tie": 0.0},
            "uncertainty": {"margin_sd": self.margin_sigma, "total_sd": self.total_sigma,
                           "score_bias_per_team": self.score_bias},
            "simulation": simulation_info,
            "probability_diagnostics": probability_diagnostics
        }
        if home_spread is not None:
            out["markets"] = {"home_handicap": {"home_line": home_spread,
                            "home_cover": home_cover_prob, "away_cover": 1.0-home_cover_prob}}
        if total_line is not None:
            out.setdefault("markets", {})["total"] = {"line": total_line,
                            "over": over_prob, "under": 1.0-over_prob,
                            "raw_over": raw_over_probability,
                            "analytic_over": analytic_over_prob}
        return out
