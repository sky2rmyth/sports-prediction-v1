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
    residual_alpha: float = 0.10
    teams: dict[str, TeamState] = field(default_factory=dict)
    trained_games: int = 0
    probability_calibration: dict | None = None

    def _team(self, name: str) -> TeamState:
        if name not in self.teams:
            self.teams[name] = TeamState()
        return self.teams[name]

    def _means(self, home: str, away: str) -> tuple[float, float]:
        h, a = self._team(home), self._team(away)
        sh, sa = min(1.0, h.games/6.0), min(1.0, a.games/6.0)
        ph = self.league_points + 0.5*h.attack*sh + 0.5*a.defense_allowed*sa
        pa = self.league_points + 0.5*a.attack*sa + 0.5*h.defense_allowed*sh
        return max(65.0, ph+self.home_advantage), max(65.0, pa)

    def fit(self, games: Iterable[dict]) -> "CBAPregameModel":
        for g in sorted(games, key=lambda x: x["date"]):
            home, away = str(g["home_team"]), str(g["away_team"])
            hs, aws = float(g["home_score"]), float(g["away_score"])
            ph, pa = self._means(home, away)
            em, et = (hs-aws)-(ph-pa), (hs+aws)-(ph+pa)
            a = self.residual_alpha
            self.margin_sigma = sqrt(max(36.0, (1-a)*self.margin_sigma**2+a*em**2))
            self.total_sigma = sqrt(max(64.0, (1-a)*self.total_sigma**2+a*et**2))

            h, aw = self._team(home), self._team(away)
            p = 1/(1+10**((aw.elo-h.elo)/400))
            y = 1.0 if hs > aws else 0.0 if hs < aws else 0.5
            mov = abs(hs-aws)
            multiplier = ((mov+2.5)**0.75)/(7.0+0.005*abs(h.elo-aw.elo))
            delta = self.elo_k*multiplier*(y-p)
            h.elo += delta
            aw.elo -= delta

            alpha = self.ewma_alpha
            h.attack = (1-alpha)*h.attack+alpha*(hs-self.league_points)
            h.defense_allowed = (1-alpha)*h.defense_allowed+alpha*(aws-self.league_points)
            aw.attack = (1-alpha)*aw.attack+alpha*(aws-self.league_points)
            aw.defense_allowed = (1-alpha)*aw.defense_allowed+alpha*(hs-self.league_points)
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
        margin_mean, total_mean = ph-pa, ph+pa
        if exact_probabilities:
            home_win_prob = 1.0 - _normal_cdf(0.0, margin_mean, self.margin_sigma)
            home_cover_prob = (1.0 - _normal_cdf(-home_spread, margin_mean, self.margin_sigma)
                               if home_spread is not None else None)
            over_prob = (1.0 - _normal_cdf(total_line, total_mean, self.total_sigma)
                         if total_line is not None else None)
            simulation_info = {"iterations": 0, "seed": seed, "method": "analytic_normal_marginals"}
        else:
            rng = random.Random(seed)
            wins_h = wins_a = covers = overs = 0
            rho = 0.10
            for _ in range(simulations):
                z1, z2 = rng.gauss(0, 1), rng.gauss(0, 1)
                margin = margin_mean+self.margin_sigma*z1
                total = total_mean+self.total_sigma*(rho*z1+sqrt(1-rho*rho)*z2)
                if margin > 0: wins_h += 1
                elif margin < 0: wins_a += 1
                if home_spread is not None and margin+home_spread > 0: covers += 1
                if total_line is not None and total > total_line: overs += 1
            home_win_prob = wins_h/simulations
            home_cover_prob = covers/simulations if home_spread is not None else None
            over_prob = overs/simulations if total_line is not None else None
            simulation_info = {"iterations": simulations, "seed": seed, "method": "monte_carlo"}

        raw_home_win_prob = home_win_prob
        if self.probability_calibration is not None:
            from math import exp, log
            eps = 1e-9
            raw_logit = log(min(1-eps, max(eps, raw_home_win_prob)) / (1-min(1-eps, max(eps, raw_home_win_prob)))
            z = self.probability_calibration["intercept"] + self.probability_calibration["slope"] * raw_logit
            home_win_prob = 1.0 / (1.0 + exp(-max(-35.0, min(35.0, z))))

        out = {
            "sport": "CBA", "model": "cba-ewma-elo-score-v1",
            "trained_games": self.trained_games,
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
            "uncertainty": {"margin_sd": self.margin_sigma, "total_sd": self.total_sigma},
            "simulation": simulation_info
        }
        if home_spread is not None:
            out["markets"] = {"home_handicap": {"home_line": home_spread,
                            "home_cover": home_cover_prob, "away_cover": 1.0-home_cover_prob}}
        if total_line is not None:
            out.setdefault("markets", {})["total"] = {"line": total_line,
                            "over": over_prob, "under": 1.0-over_prob}
        return out
