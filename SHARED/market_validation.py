"""Strict market-line direction and forecast-integrity checks.

Canonical convention throughout the three engines:
    home_signed_line < 0  => HOME is laying points/goals
    home_signed_line > 0  => HOME is receiving points/goals

Never infer this convention from an unlabeled numeric field. Source adapters
must explicitly declare whether the source value is already canonical or is
a favorite-signed handicap (positive means home favorite).
"""
from __future__ import annotations

import math
from statistics import median
from typing import Iterable


CANONICAL = "home_signed"
FAVORITE_SIGNED = "favorite_signed"


def _finite(value: float, name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite number")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def normalize_home_handicap(raw_line: float, convention: str) -> float:
    """Convert a source handicap to canonical home-perspective signed line."""
    raw = _finite(raw_line, "raw_line")
    if convention == CANONICAL:
        return raw
    if convention == FAVORITE_SIGNED:
        # In this source convention positive means HOME is favorite.
        # Canonical negative means HOME is favorite, hence invert the sign.
        return -raw
    raise ValueError(
        f"unknown handicap convention {convention!r}; "
        f"declare {CANONICAL!r} or {FAVORITE_SIGNED!r}"
    )


def validate_home_handicap(
    raw_line: float,
    normalized_line: float,
    convention: str,
    *,
    tolerance: float = 1e-6,
) -> dict:
    """Raise on sign/scale mismatch; return an auditable conversion record."""
    raw = _finite(raw_line, "raw_line")
    normalized = _finite(normalized_line, "normalized_line")
    expected = normalize_home_handicap(raw, convention)
    if abs(expected - normalized) > tolerance:
        raise ValueError(
            "HOME_HANDICAP_DIRECTION_MISMATCH: "
            f"source={raw:g} ({convention}), expected_home_signed={expected:g}, "
            f"received_home_signed={normalized:g}"
        )
    return {
        "raw_source_line": raw,
        "source_convention": convention,
        "normalized_home_signed_line": normalized,
        "home_is_favorite": normalized < 0,
        "away_is_favorite": normalized > 0,
        "validated": True,
    }


def validate_consensus_direction(
    normalized_line: float,
    company_lines: Iterable[float],
    *,
    minimum_companies: int = 3,
    max_median_gap: float = 1.5,
) -> dict:
    """Check a selected line against the multi-book canonical consensus."""
    selected = _finite(normalized_line, "normalized_line")
    values = [_finite(v, "company_line") for v in company_lines]
    if len(values) < minimum_companies:
        return {
            "status": "INSUFFICIENT_COMPANY_LINES",
            "company_count": len(values),
            "publish_blocked": True,
        }
    center = float(median(values))
    gap = abs(selected - center)
    # A zero/sign crossing is a categorical direction conflict, not a small
    # numeric disagreement.
    sign_conflict = selected * center < 0
    blocked = sign_conflict or gap > max_median_gap
    return {
        "status": "DIRECTION_CONFLICT" if sign_conflict else
                  "LINE_OUTLIER" if gap > max_median_gap else "VALID",
        "selected_home_signed_line": selected,
        "company_median_home_signed_line": center,
        "company_count": len(values),
        "absolute_gap": round(gap, 4),
        "publish_blocked": blocked,
    }


def validate_probability_pair(first: float, second: float, *, name: str) -> None:
    """Reject malformed complementary market probabilities."""
    a = _finite(first, f"{name}.first")
    b = _finite(second, f"{name}.second")
    if not (0.0 <= a <= 1.0 and 0.0 <= b <= 1.0):
        raise ValueError(f"{name} probabilities must be within [0, 1]")
    if abs(a + b - 1.0) > 1e-6:
        raise ValueError(f"{name} probabilities must sum to 1; got {a+b:.8f}")


def forecast_quality_gate(
    *,
    home_team: str,
    away_team: str,
    home_signed_line: float | None = None,
    source_raw_line: float | None = None,
    source_convention: str | None = None,
    company_lines: Iterable[float] | None = None,
    require_market_evidence: bool = False,
) -> dict:
    """Pre-publish gate for fixture identity and any supplied market evidence."""
    if not isinstance(home_team, str) or not home_team.strip():
        raise ValueError("home_team is required")
    if not isinstance(away_team, str) or not away_team.strip():
        raise ValueError("away_team is required")
    if home_team.strip().casefold() == away_team.strip().casefold():
        raise ValueError("home_team and away_team must be different")
    report = {"fixture_identity_valid": True, "market_checks": []}
    if require_market_evidence:
        if home_signed_line is None or source_raw_line is None or source_convention is None:
            raise ValueError("MARKET_PROVENANCE_REQUIRED: selected handicap, raw source line, and explicit source convention are mandatory")
        if company_lines is None:
            raise ValueError("COMPANY_CONSENSUS_REQUIRED: at least three company home lines are mandatory")
    if source_raw_line is not None or source_convention is not None:
        if source_raw_line is None or source_convention is None or home_signed_line is None:
            raise ValueError("raw line, source convention, and normalized line must be supplied together")
        report["market_checks"].append(
            validate_home_handicap(source_raw_line, home_signed_line, source_convention)
        )
    if company_lines is not None:
        if home_signed_line is None:
            raise ValueError("home_signed_line required when validating company consensus")
        report["market_checks"].append(
            validate_consensus_direction(home_signed_line, company_lines)
        )
        consensus = report["market_checks"][-1]
        if consensus["status"] == "INSUFFICIENT_COMPANY_LINES":
            raise ValueError("COMPANY_CONSENSUS_INSUFFICIENT: at least three valid company lines are required")
        if consensus["publish_blocked"]:
            raise ValueError("MARKET_CONSENSUS_GATE_BLOCKED: selected line conflicts with company consensus")
    report["publish_blocked"] = False
    return report


def _score_matrix_settlement_bucket(diff: int, line: float) -> str:
    """Return the standard Asian settlement bucket for one integer outcome."""
    quarter = round(float(line) * 4)
    if abs(quarter) % 2:
        low = (quarter // 2) / 2
        parts = [low, low + 0.5]
    else:
        parts = [round(float(line) * 2) / 2]
    returns = []
    for part in parts:
        value = diff + part
        returns.append(1 if value > 1e-9 else -1 if value < -1e-9 else 0)
    total = sum(returns)
    if total == len(returns):
        return "full_win"
    if total > 0:
        return "half_win"
    if total == 0:
        return "push"
    if total == -len(returns):
        return "full_loss"
    return "half_loss"


def validate_football_score_matrix_consistency(result: dict, *, tolerance: float = 1e-8) -> dict:
    """Fail closed unless 1X2, Asian handicap and totals derive from one score matrix."""
    matrix = result.get("score_matrix")
    if not isinstance(matrix, list) or not matrix or any(not isinstance(row, list) for row in matrix):
        raise ValueError("FOOTBALL_SCORE_MATRIX_MISSING")
    size = len(matrix)
    if any(len(row) != size for row in matrix):
        raise ValueError("FOOTBALL_SCORE_MATRIX_NOT_SQUARE")
    for row in matrix:
        for value in row:
            if _finite(value, "score_matrix_probability") < 0:
                raise ValueError("FOOTBALL_SCORE_MATRIX_NEGATIVE_PROBABILITY")
    mass = sum(sum(row) for row in matrix)
    if abs(mass - 1.0) > tolerance:
        raise ValueError(f"FOOTBALL_SCORE_MATRIX_MASS_INVALID: {mass:.12f}")

    expected = {
        "home_win": sum(matrix[i][j] for i in range(size) for j in range(size) if i > j),
        "draw": sum(matrix[i][i] for i in range(size)),
        "away_win": sum(matrix[i][j] for i in range(size) for j in range(size) if i < j),
    }
    probabilities = result.get("probabilities", {})
    for key, value in expected.items():
        if key not in probabilities or abs(_finite(probabilities[key], f"probabilities.{key}") - value) > tolerance:
            raise ValueError(f"FOOTBALL_CROSS_MARKET_MISMATCH: probabilities.{key} is not the score-matrix marginal")

    markets = result.get("markets", {})
    buckets = ("full_win", "half_win", "push", "half_loss", "full_loss")
    ah = markets.get("asian_handicap_home")
    if ah is not None:
        line = _finite(ah.get("home_line"), "asian_handicap_home.home_line")
        expected_ah = {key: 0.0 for key in buckets}
        for hg, row in enumerate(matrix):
            for ag, probability in enumerate(row):
                expected_ah[_score_matrix_settlement_bucket(hg - ag, line)] += probability
        for key, value in expected_ah.items():
            if key not in ah or abs(_finite(ah[key], f"asian_handicap_home.{key}") - value) > tolerance:
                raise ValueError(f"FOOTBALL_CROSS_MARKET_MISMATCH: asian_handicap_home.{key} is not score-matrix-derived")

    total = markets.get("total")
    if total is not None:
        line = _finite(total.get("line"), "total.line")
        expected_over = {key: 0.0 for key in buckets}
        for hg, row in enumerate(matrix):
            for ag, probability in enumerate(row):
                expected_over[_score_matrix_settlement_bucket(hg + ag, -line)] += probability
        nested_over = total.get("over")
        for key, value in expected_over.items():
            candidates = [total.get(key)]
            if isinstance(nested_over, dict):
                candidates.append(nested_over.get(key))
            for actual in candidates:
                if actual is None or abs(_finite(actual, f"total.over.{key}") - value) > tolerance:
                    raise ValueError(f"FOOTBALL_CROSS_MARKET_MISMATCH: total.over.{key} is not score-matrix-derived")

    simulation = result.get("simulation", {})
    if int(simulation.get("iterations", 0)) < 1000:
        raise ValueError("FOOTBALL_MONTE_CARLO_REQUIRED: at least 1000 iterations are required")
    calibration = result.get("score_matrix_calibration", {})
    if calibration and calibration.get("applied_before_all_market_marginals") is not True:
        raise ValueError("FOOTBALL_CALIBRATION_ORDER_INVALID")
    return {"status": "VALID", "score_matrix_mass": mass,
            "markets_checked": ["1X2", "asian_handicap", "totals"]}


def validate_basketball_probability_consistency(result: dict) -> dict:
    """Check complementary market probabilities and mandatory simulation metadata."""
    sport = str(result.get("sport", "")).upper()
    if sport not in ("NBA", "CBA"):
        raise ValueError("BASKETBALL_VALIDATOR_REQUIRES_NBA_OR_CBA")
    probabilities = result.get("probabilities", {})
    validate_probability_pair(probabilities.get("home_win"), probabilities.get("away_win"), name=f"{sport}.winner")
    markets = result.get("markets", {})
    handicap = markets.get("home_handicap")
    if handicap is not None:
        validate_probability_pair(handicap.get("home_cover"), handicap.get("away_cover"), name=f"{sport}.handicap")
    total = markets.get("total")
    if total is not None:
        validate_probability_pair(total.get("over"), total.get("under"), name=f"{sport}.total")
    simulation = result.get("simulation", {})
    if int(simulation.get("iterations", 0)) < 1000:
        raise ValueError(f"{sport}_MONTE_CARLO_REQUIRED: at least 1000 iterations are required")
    if simulation.get("seed") is None:
        raise ValueError(f"{sport}_SIMULATION_SEED_REQUIRED")

    iterations = int(simulation["iterations"])
    counts = simulation.get("counts")
    empirical = simulation.get("monte_carlo_empirical")
    pairs = (
        ("home_win", "away_win", "winner"),
        ("home_cover", "away_cover", "handicap"),
        ("over", "under", "total"),
    )
    checked = []
    for first, second, label in pairs:
        if isinstance(empirical, dict):
            a, b = empirical.get(first), empirical.get(second)
            if (a is None) != (b is None):
                raise ValueError(f"{sport}_MC_EMPIRICAL_PAIR_INCOMPLETE: {label}")
            if a is not None:
                validate_probability_pair(a, b, name=f"{sport}.mc.{label}")
                checked.append(label)
        if isinstance(counts, dict):
            a, b = counts.get(first), counts.get(second)
            if (a is None) != (b is None):
                raise ValueError(f"{sport}_MC_COUNT_PAIR_INCOMPLETE: {label}")
            if a is not None:
                ca, cb = _finite(a, f"{sport}.counts.{first}"), _finite(b, f"{sport}.counts.{second}")
                if ca < 0 or cb < 0 or ca != int(ca) or cb != int(cb) or int(ca + cb) != iterations:
                    raise ValueError(f"{sport}_MC_COUNTS_INVALID: {label} counts must be non-negative integers summing to iterations")
                if isinstance(empirical, dict) and empirical.get(first) is not None:
                    if abs(float(empirical[first]) - ca / iterations) > 1e-9:
                        raise ValueError(f"{sport}_MC_COUNT_FREQUENCY_MISMATCH: {label}.{first}")
                    if abs(float(empirical[second]) - cb / iterations) > 1e-9:
                        raise ValueError(f"{sport}_MC_COUNT_FREQUENCY_MISMATCH: {label}.{second}")

    if simulation.get("probability_source") == "monte_carlo_empirical":
        if not isinstance(empirical, dict):
            raise ValueError(f"{sport}_MC_EMPIRICAL_REQUIRED")
        expected_fields = (
            (probabilities, "home_win", "home_win", "winner"),
            (markets.get("home_handicap", {}), "home_cover", "home_cover", "handicap"),
            (markets.get("total", {}), "over", "over", "total"),
        )
        for container, output_key, empirical_key, label in expected_fields:
            if output_key in container and container.get(output_key) is not None:
                value = empirical.get(empirical_key)
                if value is None or abs(_finite(container[output_key], f"{sport}.{output_key}") -
                                        _finite(value, f"{sport}.mc.{empirical_key}")) > 1e-9:
                    raise ValueError(f"{sport}_FINAL_PROBABILITY_NOT_MONTE_CARLO: {label}")
    return {"status": "VALID", "sport": sport, "simulation_iterations": iterations,
            "monte_carlo_pairs_checked": checked}

def validate_archived_basketball_simulation(record: dict) -> dict:
    """Validate legacy archived cover frequencies when a half-point line makes push impossible.

    Older one-off CBA records store line-specific frequencies directly on the
    simulation object rather than under markets.home_handicap. Preserve their
    original values, but reject internally inconsistent complementary sides.
    """
    simulation = record.get("simulation", {})
    decision = record.get("decision", {})
    line = decision.get("handicap_line")
    if line is None:
        line = record.get("markets", {}).get("model_input", {}).get("handicap_reference")
    if line is None:
        return {"status": "UNVERIFIABLE", "reason": "HANDICAP_LINE_MISSING"}
    source_line = _finite(line, "archived.handicap_line")
    line = abs(source_line)
    if abs(line * 2 - round(line * 2)) > 1e-9 or abs(line - round(line)) < 1e-9:
        return {"status": "UNVERIFIABLE", "reason": "PUSH_POSSIBLE_OR_NON_HALF_LINE"}
    empirical = simulation.get("monte_carlo_empirical", {})
    home = empirical.get("home_cover")
    away = empirical.get("away_cover")
    if home is None or away is None:
        token = str(line).replace(".", "_")
        home = simulation.get(f"home_plus_{token}_cover_frequency")
        away = simulation.get(f"away_minus_{token}_cover_frequency")
    # Older CBA rows can store a negative home-signed line while their
    # explicit HOME_PLUS_n / AWAY_MINUS_n frequency keys describe the
    # selected home-plus handicap. Trust the explicit schema, not the sign.
    if source_line <= 0 and (home is None or away is None):
        return {"status": "UNVERIFIABLE", "reason": "LEGACY_HOME_PLUS_SCHEMA_ONLY"}
    if home is None or away is None:
        return {"status": "UNVERIFIABLE", "reason": "COMPLEMENTARY_COVER_FREQUENCIES_MISSING"}
    validate_probability_pair(home, away, name="archived.handicap_simulation")
    return {"status": "VALID", "line": line, "source_line": source_line, "home_cover": float(home), "away_cover": float(away)}

