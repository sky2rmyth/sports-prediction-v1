"""Football-only goal model with Poisson score matrix and Asian-line settlement."""
from __future__ import annotations

from dataclasses import dataclass, field
from math import exp, lgamma, log
from random import Random
from typing import Iterable


def _poisson_pmf(k: int, lam: float) -> float:
    return exp(k*log(lam)-lam-lgamma(k+1)) if lam > 0 else (1.0 if k == 0 else 0.0)


def _negative_binomial_pmf(k: int, mean: float, dispersion: float) -> float:
    """NB2 count model: variance = mean + mean**2 / dispersion."""
    if mean <= 0 or dispersion <= 0:
        raise ValueError("mean and dispersion must be positive")
    log_p = dispersion * log(dispersion / (dispersion + mean))
    log_q = k * log(mean / (dispersion + mean)) if k else 0.0
    return exp(lgamma(k + dispersion) - lgamma(dispersion) - lgamma(k + 1)
               + log_p + log_q)


def _split_asian_line(line: float) -> list[float]:
    quarter = round(line*4)
    if abs(quarter) % 2 == 1:
        low = (quarter//2)/2
        return [low, low+0.5]
    return [round(line*2)/2]


def _settlement_bucket(diff: float, line: float) -> str:
    returns = []
    for part in _split_asian_line(line):
        value = diff+part
        returns.append(1 if value > 1e-9 else -1 if value < -1e-9 else 0)
    total = sum(returns)
    if total == len(returns): return "full_win"
    if total > 0: return "half_win"
    if total == 0: return "push"
    if total == -len(returns): return "full_loss"
    return "half_loss"


@dataclass
class TeamState:
    attack: float = 0.0
    defense: float = 0.0
    games: int = 0


@dataclass
class FootballPregameModel:
    """Independent football attack/defence Poisson model."""
    league_home_goals: float = 1.42
    league_away_goals: float = 1.16
    home_advantage_log: float = 0.04
    ewma_alpha: float = 0.08
    dc_rho: float = -0.03
    probability_temperature: float = 0.9
    # Small log-weight corrections applied to outcome regions of the joint score
    # matrix; zero defaults preserve the original model exactly.
    result_home_bias: float = 0.0
    result_draw_bias: float = 0.0
    max_goals: int = 12
    goal_dispersion: float | None = None  # preserve the public Poisson constructor default; train.py applies tuned NB2 parameters
    teams: dict[str, TeamState] = field(default_factory=dict)
    trained_games: int = 0
    baseline_games: int = 100  # pseudo-count anchoring the initial scoring prior

    def _team(self, name: str) -> TeamState:
        if name not in self.teams:
            self.teams[name] = TeamState()
        return self.teams[name]

    def _lambdas(self, home: str, away: str) -> tuple[float, float]:
        h, a = self._team(home), self._team(away)
        sh, sa = min(1.0, h.games/6.0), min(1.0, a.games/6.0)
        lh = self.league_home_goals*exp(0.5*(h.attack*sh+a.defense*sa)+self.home_advantage_log)
        la = self.league_away_goals*exp(0.5*(a.attack*sa+h.defense*sh))
        return max(0.08, min(4.5, lh)), max(0.08, min(4.5, la))

    def _score_matrix(self, lh: float, la: float) -> list[list[float]]:
        pmf = (_poisson_pmf if self.goal_dispersion is None else
               lambda k, mean: _negative_binomial_pmf(k, mean, self.goal_dispersion))
        hp = [pmf(i, lh) for i in range(self.max_goals+1)]
        ap = [pmf(i, la) for i in range(self.max_goals+1)]
        matrix = [[hp[i]*ap[j] for j in range(self.max_goals+1)]
                  for i in range(self.max_goals+1)]
        # Dixon-Coles low-score dependence correction.
        for i, j, tau in (
            (0, 0, 1-lh*la*self.dc_rho),
            (0, 1, 1+lh*self.dc_rho),
            (1, 0, 1+la*self.dc_rho),
            (1, 1, 1-self.dc_rho),
        ):
            if i <= self.max_goals and j <= self.max_goals:
                matrix[i][j] *= max(0.01, tau)
        total = sum(map(sum, matrix))
        return [[v/total for v in row] for row in matrix]

    def fit(self, games: Iterable[dict]) -> "FootballPregameModel":
        for g in sorted(games, key=lambda x: x["date"]):
            home, away = str(g["home_team"]), str(g["away_team"])
            hg, ag = int(g["home_score"]), int(g["away_score"])
            lh, la = self._lambdas(home, away)
            h, a = self._team(home), self._team(away)
            alpha = self.ewma_alpha
            # Log-ratio residuals are updated only after the pregame forecast.
            h.attack = (1-alpha)*h.attack+alpha*max(-1.8, min(1.8, log((hg+0.20)/(lh+0.20))))
            h.defense = (1-alpha)*h.defense+alpha*max(-1.8, min(1.8, log((ag+0.20)/(la+0.20))))
            a.attack = (1-alpha)*a.attack+alpha*max(-1.8, min(1.8, log((ag+0.20)/(la+0.20))))
            a.defense = (1-alpha)*a.defense+alpha*max(-1.8, min(1.8, log((hg+0.20)/(lh+0.20))))
            h.games += 1
            a.games += 1
            # Update scoring baselines as smoothed cumulative means, not a volatile
            # per-match EWMA. The old EWMA rapidly chased each individual scoreline.
            n = self.baseline_games
            self.league_home_goals = (self.league_home_goals*n + hg)/(n+1)
            self.league_away_goals = (self.league_away_goals*n + ag)/(n+1)
            self.baseline_games = n + 1
            self.trained_games += 1
        return self

    def predict(self, home_team: str, away_team: str, *, asian_handicap_home: float | None = None,
                total_line: float | None = None, simulations: int = 20000,
                seed: int = 20261220, exact_only: bool = False,
                match_context: dict | None = None) -> dict:
        if home_team == away_team:
            raise ValueError("home_team and away_team must differ")
        if simulations < 1000:
            raise ValueError("simulations must be at least 1000")
        lh, la = self._lambdas(home_team, away_team)
        base_matrix = self._score_matrix(lh, la)
        home_bias = max(-0.30, min(0.30, float(getattr(self, "result_home_bias", 0.0))))
        draw_bias = max(-0.30, min(0.30, float(getattr(self, "result_draw_bias", 0.0))))
        weighted = []
        for i, row in enumerate(base_matrix):
            weighted_row = []
            for j, probability in enumerate(row):
                bias = home_bias if i > j else draw_bias if i == j else 0.0
                weighted_row.append(probability * exp(bias))
            weighted.append(weighted_row)
        weighted_total = sum(map(sum, weighted))
        raw_matrix = [[value / weighted_total for value in row] for row in weighted]
        # Calibrate the JOINT score distribution, not only the 1X2 marginal.
        # Every downstream market and Monte Carlo draw must use this same matrix.
        temperature = max(0.5, min(2.0, float(self.probability_temperature)))
        if abs(temperature - 1.0) <= 1e-12:
            matrix = raw_matrix
        else:
            weights = [[max(1e-15, p) ** (1.0 / temperature) for p in row]
                       for row in raw_matrix]
            normalizer = sum(map(sum, weights))
            matrix = [[p / normalizer for p in row] for row in weights]
        # Exact 1X2 probabilities from the calibrated normalized score matrix.
        home_prob = sum(matrix[i][j] for i in range(len(matrix)) for j in range(len(matrix)) if i > j)
        draw_prob = sum(matrix[i][i] for i in range(len(matrix)))
        away_prob = sum(matrix[i][j] for i in range(len(matrix)) for j in range(len(matrix)) if i < j)
        buckets = ("full_win", "half_win", "push", "half_loss", "full_loss")
        ah = {k: 0.0 for k in buckets}
        ou = {k: 0.0 for k in buckets}
        # Derive 1X2 and Asian-market settlement probabilities from the complete
        # score matrix. This avoids Monte Carlo noise and also works in exact_only
        # walk-forward tuning; production Monte Carlo remains a separate simulation.
        exact_probs = {"home_win": home_prob, "draw": draw_prob, "away_win": away_prob}
        raw_home = sum(raw_matrix[i][j] for i in range(len(raw_matrix)) for j in range(len(raw_matrix)) if i > j)
        raw_draw = sum(raw_matrix[i][i] for i in range(len(raw_matrix)))
        raw_away = sum(raw_matrix[i][j] for i in range(len(raw_matrix)) for j in range(len(raw_matrix)) if i < j)
        raw_exact_probs = {"home_win": raw_home, "draw": raw_draw, "away_win": raw_away}
        if asian_handicap_home is not None:
            for hg, row in enumerate(matrix):
                for ag, probability in enumerate(row):
                    ah[_settlement_bucket(hg-ag, asian_handicap_home)] += probability
        if total_line is not None:
            for hg, row in enumerate(matrix):
                for ag, probability in enumerate(row):
                    ou[_settlement_bucket(hg+ag, -total_line)] += probability
        analytic_ah = dict(ah)
        analytic_ou = dict(ou)
        one_x_two_counts = {"home_win": 0, "draw": 0, "away_win": 0}
        ah_counts = {k: 0 for k in buckets}
        ou_counts = {k: 0 for k in buckets}
        if exact_only:
            raw_probs = [home_prob, draw_prob, away_prob]
            simulation_iterations = 0
            simulation_method = "exact_score_matrix_for_temporal_tuning"
        else:
            rng = Random(seed)
            flat = [(i, j, matrix[i][j]) for i in range(len(matrix)) for j in range(len(matrix))]
            weights = [x[2] for x in flat]
            samples = rng.choices(flat, weights=weights, k=simulations)
            for hg, ag, _ in samples:
                one_x_two_counts["home_win" if hg > ag else "away_win" if hg < ag else "draw"] += 1
                if asian_handicap_home is not None:
                    ah_counts[_settlement_bucket(hg-ag, asian_handicap_home)] += 1
                if total_line is not None:
                    ou_counts[_settlement_bucket(hg+ag, -total_line)] += 1
            raw_probs = [home_prob, draw_prob, away_prob]
            simulation_iterations = simulations
            simulation_method = "monte_carlo_scoreline_sampling"
        if self.probability_temperature <= 0:
            raise ValueError("probability_temperature must be positive")
        # Production probabilities are the empirical outcomes of the actual
        # Monte Carlo scoreline draws. The exact score matrix is retained only
        # as an independent analytic diagnostic/reference.
        if not exact_only:
            home_prob = one_x_two_counts["home_win"] / simulations
            draw_prob = one_x_two_counts["draw"] / simulations
            away_prob = one_x_two_counts["away_win"] / simulations
            if asian_handicap_home is not None:
                ah = {key: ah_counts[key] / simulations for key in buckets}
            if total_line is not None:
                ou = {key: ou_counts[key] / simulations for key in buckets}
        monte_carlo_empirical = None
        if not exact_only:
            monte_carlo_empirical = {
                "one_x_two": {key: value / simulations for key, value in one_x_two_counts.items()},
                "asian_handicap_home": (
                    {key: value / simulations for key, value in ah_counts.items()}
                    if asian_handicap_home is not None else None
                ),
                "total_over": (
                    {key: value / simulations for key, value in ou_counts.items()}
                    if total_line is not None else None
                ),
                "total_under": (
                    {key: value / simulations for key, value in {
                        "full_win": ou_counts["full_loss"],
                        "half_win": ou_counts["half_loss"],
                        "push": ou_counts["push"],
                        "half_loss": ou_counts["half_win"],
                        "full_loss": ou_counts["full_win"],
                    }.items()} if total_line is not None else None
                ),
            }
        analytic_reference = {
            "one_x_two": exact_probs,
            "asian_handicap_home": analytic_ah if asian_handicap_home is not None else None,
            "total_over": analytic_ou if total_line is not None else None,
        }
        probability_diagnostics = {
            "final_probability_source": ("exact_score_matrix_for_temporal_tuning" if exact_only
                                         else "monte_carlo_empirical"),
            "monte_carlo_empirical": monte_carlo_empirical,
            "analytic_reference": {
                "one_x_two": exact_probs,
                "asian_handicap_home": analytic_ah if asian_handicap_home is not None else None,
                "total_over": analytic_ou if total_line is not None else None,
            },
            "absolute_delta": ({
                "one_x_two": {
                    key: abs(monte_carlo_empirical["one_x_two"][key] - exact_probs[key])
                    for key in exact_probs
                },
                "asian_handicap_home": ({
                    key: abs(monte_carlo_empirical["asian_handicap_home"][key] - analytic_ah[key])
                    for key in analytic_ah
                } if asian_handicap_home is not None else None),
                "total_over": ({
                    key: abs(monte_carlo_empirical["total_over"][key] - analytic_ou[key])
                    for key in analytic_ou
                } if total_line is not None else None),
            } if monte_carlo_empirical is not None else None),
        }
        # 1X2 is already the marginal of the calibrated joint score matrix.
        calibrated_probs = [home_prob, draw_prob, away_prob]
        out = {
            "sport": "FOOTBALL", "model": "football-dixon-coles-ewma-nb2-v2" if self.goal_dispersion is not None else "football-dixon-coles-ewma-v1",
            "trained_games": self.trained_games,
            "home_team": home_team, "away_team": away_team,
            "match_context_input": (match_context.get("feature_vector", {}) if isinstance(match_context, dict) else None),
            "match_context_availability": (match_context.get("availability", {}) if isinstance(match_context, dict) else None),
            "match_context_probability_effect": "NOT_APPLIED_PENDING_TEMPORAL_VALIDATION" if isinstance(match_context, dict) else "NO_PAGE_CONTEXT",
            "expected_home_goals": round(lh, 3), "expected_away_goals": round(la, 3),
            "expected_total_goals": round(lh+la, 3),
            "probabilities": {"home_win": home_prob, "draw": draw_prob,
                              "away_win": away_prob},
            "probabilities_exact_score_matrix": exact_probs,
            "probabilities_raw_score_matrix": raw_exact_probs,
            "probabilities_calibrated": {"home_win": calibrated_probs[0], "draw": calibrated_probs[1],
                                         "away_win": calibrated_probs[2]},
            "simulation": {"iterations": simulation_iterations, "seed": seed,
                           "method": simulation_method,
                           "one_x_two_counts": one_x_two_counts,
                           "monte_carlo_empirical": monte_carlo_empirical},
            "score_matrix": matrix,
            "probability_diagnostics": probability_diagnostics,
            "score_matrix_calibration": {
                "method": "outcome_region_log_weights_then_joint_score_matrix_power_temperature",
                "temperature": temperature,
                "outcome_region_log_weights": {
                    "home_win": home_bias, "draw": draw_bias, "away_win": 0.0
                },
                "applied_before_all_market_marginals": True,
            },
        }
        if asian_handicap_home is not None:
            out["markets"] = {"asian_handicap_home": {
                "home_line": asian_handicap_home,
                **ah
            }}
        if total_line is not None:
            under = {
                "full_win": ou["full_loss"],
                "half_win": ou["half_loss"],
                "push": ou["push"],
                "half_loss": ou["half_win"],
                "full_loss": ou["full_win"],
            }
            out.setdefault("markets", {})["total"] = {
                "line": total_line,
                "over": dict(ou),
                "under": under,
                **ou,
            }
        return out
