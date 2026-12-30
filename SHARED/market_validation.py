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



def validate_football_monte_carlo_integrity(result: dict, *, tolerance: float = 1e-9) -> dict:
    """Validate persisted football MC counts/frequencies for every priced market."""
    if str(result.get("sport", "")).upper() != "FOOTBALL":
        raise ValueError("FOOTBALL_MONTE_CARLO_VALIDATOR_REQUIRES_FOOTBALL")
    simulation = result.get("simulation")
    if not isinstance(simulation, dict):
        raise ValueError("FOOTBALL_MONTE_CARLO_MISSING")
    iterations_value = simulation.get("iterations")
    iterations = _finite(iterations_value, "simulation.iterations")
    if iterations < 1000 or iterations != int(iterations):
        raise ValueError("FOOTBALL_MONTE_CARLO_ITERATIONS_INVALID")
    iterations = int(iterations)
    if simulation.get("seed") is None:
        raise ValueError("FOOTBALL_MONTE_CARLO_SEED_MISSING")

    buckets = ("full_win", "half_win", "push", "half_loss", "full_loss")
    empirical = simulation.get("monte_carlo_empirical")
    if not isinstance(empirical, dict):
        raise ValueError("FOOTBALL_MONTE_CARLO_EMPIRICAL_MISSING")

    def check_counts(name: str, counts: object, frequencies: object, expected_keys: tuple[str, ...]) -> dict:
        if not isinstance(counts, dict) or not isinstance(frequencies, dict):
            raise ValueError(f"FOOTBALL_MONTE_CARLO_{name.upper()}_COUNTS_OR_FREQUENCIES_MISSING")
        normalized = {}
        for key in expected_keys:
            value = _finite(counts.get(key), f"{name}.counts.{key}")
            if value < 0 or value != int(value):
                raise ValueError(f"FOOTBALL_MONTE_CARLO_COUNT_INVALID:{name}.{key}")
            normalized[key] = int(value)
            observed = _finite(frequencies.get(key), f"{name}.frequencies.{key}")
            if not 0.0 <= observed <= 1.0:
                raise ValueError(f"FOOTBALL_MONTE_CARLO_FREQUENCY_OUT_OF_RANGE:{name}.{key}")
            if abs(observed - normalized[key] / iterations) > tolerance:
                raise ValueError(f"FOOTBALL_MONTE_CARLO_COUNT_FREQUENCY_MISMATCH:{name}.{key}")
        if sum(normalized.values()) != iterations:
            raise ValueError(f"FOOTBALL_MONTE_CARLO_COUNTS_DO_NOT_SUM_TO_ITERATIONS:{name}")
        if abs(sum(_finite(frequencies.get(key), f"{name}.frequencies.{key}") for key in expected_keys) - 1.0) > tolerance:
            raise ValueError(f"FOOTBALL_MONTE_CARLO_FREQUENCIES_DO_NOT_SUM_TO_ONE:{name}")
        return normalized

    one_counts = check_counts(
        "one_x_two", simulation.get("one_x_two_counts"),
        empirical.get("one_x_two"), ("home_win", "draw", "away_win")
    )
    checked = ["1X2"]

    markets = result.get("markets", {})
    ah = markets.get("asian_handicap_home") if isinstance(markets, dict) else None
    ah_counts_obj = simulation.get("asian_handicap_home_counts")
    ah_freq_obj = empirical.get("asian_handicap_home")
    if ah is not None:
        check_counts("asian_handicap_home", ah_counts_obj, ah_freq_obj, buckets)
        checked.append("asian_handicap")
    elif ah_counts_obj is not None or ah_freq_obj is not None:
        raise ValueError("FOOTBALL_MONTE_CARLO_UNPRICED_HANDICAP_HAS_COUNTS")

    total = markets.get("total") if isinstance(markets, dict) else None
    over_counts_obj = simulation.get("total_over_counts")
    under_counts_obj = simulation.get("total_under_counts")
    over_freq_obj = empirical.get("total_over")
    under_freq_obj = empirical.get("total_under")
    if total is not None:
        over_counts = check_counts("total_over", over_counts_obj, over_freq_obj, buckets)
        under_counts = check_counts("total_under", under_counts_obj, under_freq_obj, buckets)
        inverse = {"full_win": "full_loss", "half_win": "half_loss", "push": "push",
                   "half_loss": "half_win", "full_loss": "full_win"}
        for key, opposite in inverse.items():
            if under_counts[key] != over_counts[opposite]:
                raise ValueError(f"FOOTBALL_MONTE_CARLO_TOTAL_OVER_UNDER_COUNT_MISMATCH:{key}")
        checked.append("totals")
    elif any(value is not None for value in (over_counts_obj, under_counts_obj, over_freq_obj, under_freq_obj)):
        raise ValueError("FOOTBALL_MONTE_CARLO_UNPRICED_TOTAL_HAS_COUNTS")

    return {
        "status": "VALID",
        "iterations": iterations,
        "seed": simulation.get("seed"),
        "count_pairs_checked": checked,
        "one_x_two_counts": one_counts,
    }


def validate_basketball_probability_consistency(result: dict) -> dict:
    """Fail closed on current NBA/CBA forecast MC evidence before publication."""
    sport = str(result.get("sport", "")).upper()
    if sport not in ("NBA", "CBA"):
        raise ValueError("BASKETBALL_VALIDATOR_REQUIRES_NBA_OR_CBA")
    probabilities = result.get("probabilities", {})
    validate_probability_pair(probabilities.get("home_win"), probabilities.get("away_win"), name=f"{sport}.winner")
    markets = result.get("markets", {})
    handicap = markets.get("home_handicap")
    if handicap is not None and handicap.get("home_cover") is not None and handicap.get("away_cover") is not None:
        validate_probability_pair(handicap.get("home_cover"), handicap.get("away_cover"), name=f"{sport}.handicap")
    total = markets.get("total")
    if total is not None and total.get("over") is not None and total.get("under") is not None:
        validate_probability_pair(total.get("over"), total.get("under"), name=f"{sport}.total")

    simulation = result.get("simulation", {})
    iterations = simulation.get("iterations", simulation.get("simulations", 0))
    if int(iterations or 0) < 1000:
        raise ValueError(f"{sport}_MONTE_CARLO_REQUIRED: at least 1000 iterations are required")
    if simulation.get("seed", simulation.get("random_seed")) is None:
        raise ValueError(f"{sport}_SIMULATION_SEED_REQUIRED")

    audit = inspect_archived_basketball_simulation(result)
    if audit["status"] == "INVALID":
        raise ValueError(audit.get("reason", f"{sport}_MONTE_CARLO_INTEGRITY_INVALID"))
    if audit["status"] == "UNVERIFIABLE":
        raise ValueError(f"{sport}_MONTE_CARLO_EVIDENCE_UNVERIFIABLE: {audit.get('reason')}")
    if audit["status"] == "PARTIALLY_VERIFIABLE":
        raise ValueError(f"{sport}_MONTE_CARLO_EVIDENCE_PARTIAL: {audit.get('unverifiable_pairs')}")

    checked = sorted({item.split(".", 1)[0] for item in audit.get("count_pairs_checked", []) + audit.get("frequency_pairs_checked", [])})
    return {
        "status": "VALID",
        "sport": sport,
        "simulation_iterations": int(iterations),
        "monte_carlo_pairs_checked": checked,
        "simulation_audit": audit,
    }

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



def inspect_archived_basketball_simulation(record: dict, *, tolerance: float = 1e-6) -> dict:
    """Non-destructive integrity audit across canonical and legacy NBA/CBA archive schemas.

    Distinguishes invalid internal Monte Carlo evidence from records whose
    simulation provenance or market line is insufficient to verify. Analytic
    market probabilities are not required to equal raw Monte Carlo frequencies
    unless the archive explicitly declares the latter as its output source.
    """
    sport = str(record.get("sport") or record.get("identity", {}).get("sport") or "").upper()
    if sport not in ("NBA", "CBA"):
        return {"status": "UNVERIFIABLE", "reason": "SPORT_MISSING_OR_UNSUPPORTED"}

    simulation = record.get("simulation")
    if not isinstance(simulation, dict) or not simulation:
        return {"status": "UNVERIFIABLE", "reason": "SIMULATION_MISSING"}
    iterations_value = simulation.get("iterations", simulation.get("simulations"))
    if iterations_value is None:
        return {"status": "UNVERIFIABLE", "reason": "ITERATION_COUNT_MISSING"}
    try:
        iterations_number = _finite(iterations_value, "simulation.iterations")
    except ValueError as exc:
        return {"status": "INVALID", "reason": str(exc)}
    if iterations_number < 1000 or iterations_number != int(iterations_number):
        return {"status": "INVALID", "reason": "ITERATION_COUNT_INVALID"}
    iterations = int(iterations_number)

    # Normalize old direct-count and nested-count schemas into named pairs.
    count_sources = []
    for key in ("counts", "empirical_counts"):
        value = simulation.get(key)
        if isinstance(value, dict):
            count_sources.append(value)
    direct_counts = {}
    for key, value in simulation.items():
        if not isinstance(key, str) or not key.endswith("_count"):
            continue
        direct_counts[key[:-6]] = value
    if direct_counts:
        count_sources.append(direct_counts)

    pair_aliases = [
        ("home_win", "away_win", "winner"),
        ("home_cover", "away_cover", "handicap"),
        ("over", "under", "total"),
    ]

    def find_named_pair(source, first, second):
        if first in source or second in source:
            return source.get(first), source.get(second), first, second
        # Line-qualified variants used by early CBA archives.
        candidates = [
            ("home_cover_minus_", "away_cover_plus_", "handicap"),
            ("home_cover_minus", "away_cover_plus", "handicap"),
            ("home_cover_plus", "away_cover_minus", "handicap"),
            ("home_plus_", "away_minus_", "handicap"),
            ("home_cover_at_", "away_cover_at_", "handicap"),
            ("over_", "under_", "total"),
            ("over_at_", "under_at_", "total"),
        ]
        for a_prefix, b_prefix, label in candidates:
            if label != ("handicap" if first == "home_cover" else "total"):
                continue
            a_keys = [k for k in source if isinstance(k, str) and k.startswith(a_prefix)]
            for a_key in a_keys:
                suffix = a_key[len(a_prefix):]
                b_key = b_prefix + suffix
                if b_key in source:
                    return source.get(a_key), source.get(b_key), a_key, b_key
        return None, None, first, second

    checked_count_pairs = []
    checked_frequency_pairs = []
    checked_single_frequency_fields = []
    unverifiable_pairs = []
    frequency_sources = []
    for key in ("monte_carlo_empirical", "empirical_probabilities", "probabilities", "empirical"):
        value = simulation.get(key)
        if isinstance(value, dict):
            frequency_sources.append((key, value))
    direct_frequencies = {
        key[:-10]: value for key, value in simulation.items()
        if isinstance(key, str) and key.endswith("_frequency")
    }
    if direct_frequencies:
        frequency_sources.append(("direct_frequency_fields", direct_frequencies))

    def validate_count_pair(a, b, label):
        if a is None and b is None:
            return
        if a is None or b is None:
            unverifiable_pairs.append(f"{label}:COUNT_PAIR_INCOMPLETE")
            return
        ca = _finite(a, f"{label}.count_a")
        cb = _finite(b, f"{label}.count_b")
        if ca < 0 or cb < 0 or ca != int(ca) or cb != int(cb):
            raise ValueError(f"MC_COUNTS_INVALID:{label}:counts must be non-negative integers")
        if int(ca + cb) != iterations:
            raise ValueError(f"MC_COUNTS_INVALID:{label}:counts do not sum to iterations")
        checked_count_pairs.append(label)
        return ca, cb

    def validate_frequency_pair(a, b, label):
        if a is None and b is None:
            return
        if a is None or b is None:
            # Several legacy CBA archives retain only one empirical marginal
            # because the complementary side is derivable from the count pair.
            count_pair = count_pair_values.get(label.split(".", 1)[0])
            if count_pair is not None:
                observed = _finite(a if a is not None else b, f"{label}.empirical")
                expected = count_pair[0] if a is not None else count_pair[1]
                if abs(observed - expected) > tolerance:
                    raise ValueError(f"MC_COUNT_FREQUENCY_MISMATCH:{label}")
                checked_frequency_pairs.append(label)
                return count_pair
            present = a if a is not None else b
            numeric = _finite(present, f"{label}.empirical")
            if not 0.0 <= numeric <= 1.0:
                raise ValueError(f"MC_FREQUENCY_OUT_OF_RANGE:{label}")
            checked_single_frequency_fields.append(label)
            return
        validate_probability_pair(a, b, name=f"archived.{label}")
        checked_frequency_pairs.append(label)
        return float(a), float(b)

    try:
        count_pair_values = {}
        for source_index, source in enumerate(count_sources):
            for first, second, label in pair_aliases:
                a, b, a_key, b_key = find_named_pair(source, first, second)
                result = validate_count_pair(a, b, f"{label}.counts")
                if result is not None:
                    count_pair_values[label] = (result[0] / iterations, result[1] / iterations)

        frequency_pair_values = {}
        for source_name, source in frequency_sources:
            for first, second, label in pair_aliases:
                a, b, a_key, b_key = find_named_pair(source, first, second)
                result = validate_frequency_pair(a, b, f"{label}.{source_name}")
                if result is not None:
                    frequency_pair_values[label] = result

        # CBA-0017 and early line-specific records store frequencies as
        # individual fields rather than nested pairs.
        if "direct_frequency_fields" in [name for name, _ in frequency_sources]:
            direct = direct_frequencies
            for a_prefix, b_prefix, label in (
                ("home_plus_", "away_minus_", "handicap"),
                ("home_cover_minus_", "away_cover_plus_", "handicap"),
                ("over_", "under_", "total"),
            ):
                for a_key in [k for k in direct if k.startswith(a_prefix)]:
                    suffix = a_key[len(a_prefix):]
                    b_key = b_prefix + suffix
                    if b_key in direct:
                        result = validate_frequency_pair(direct[a_key], direct[b_key], f"{label}.direct_frequency_fields")
                        if result is not None:
                            frequency_pair_values[label] = result

        # Count-derived frequencies must agree with any stored empirical
        # frequencies for the same market.
        for label, count_values in count_pair_values.items():
            if label in frequency_pair_values:
                observed = frequency_pair_values[label]
                if any(abs(a - b) > tolerance for a, b in zip(count_values, observed)):
                    raise ValueError(f"MC_COUNT_FREQUENCY_MISMATCH:{label}")

        source_label = str(simulation.get("probability_source", "")).casefold()
        policy = str(simulation.get("probability_policy", "")).casefold()
        declares_empirical_output = (
            "monte_carlo_empirical" in source_label
            or "empirical_frequencies" in source_label
            or ("实际模拟频数" in policy)
        )
        output_checks = []
        if declares_empirical_output:
            decision = record.get("decision", {}) if isinstance(record.get("decision"), dict) else {}
            markets = record.get("markets", {}) if isinstance(record.get("markets"), dict) else {}
            model_record = record.get("model", {}) if isinstance(record.get("model"), dict) else {}
            model_markets = markets.get("model", markets) if isinstance(markets.get("model", markets), dict) else {}
            home_market = model_markets.get("home_handicap", {}) if isinstance(model_markets.get("home_handicap"), dict) else {}
            total_market = model_markets.get("total", {}) if isinstance(model_markets.get("total"), dict) else {}
            empirical = simulation.get("monte_carlo_empirical") or simulation.get("empirical_probabilities") or simulation.get("probabilities") or simulation.get("empirical") or {}
            root_probabilities = record.get("probabilities", {}) if isinstance(record.get("probabilities"), dict) else {}
            # Archived pipelines may apply calibration after the raw simulation.
            # When an immutable baseline snapshot exists, compare the MC output
            # against that pre-calibration baseline, not the calibrated decision.
            baseline_markets = model_record.get("baseline_markets")
            baseline_probabilities = model_record.get("baseline_probabilities")
            has_baseline = isinstance(baseline_markets, dict) or isinstance(baseline_probabilities, dict)
            if has_baseline:
                baseline_markets = baseline_markets if isinstance(baseline_markets, dict) else {}
                baseline_probabilities = baseline_probabilities if isinstance(baseline_probabilities, dict) else {}
                baseline_handicap = baseline_markets.get("home_handicap", {})
                baseline_total = baseline_markets.get("total", {})
                expected_fields = [
                    (field, value) for field, value in (
                        ("home_win", baseline_probabilities.get("home_win")),
                        ("home_cover", baseline_handicap.get("home_cover")),
                        ("over", baseline_total.get("over")),
                    ) if value is not None
                ]
            else:
                # No post-calibration baseline exists: only compare the current
                # output when there is no evidence of a downstream calibration.
                calibrated = bool(record.get("market_calibration") or model_record.get("market_calibration")
                                  or model_record.get("baseline_markets") is not None)
                expected_fields = []
                if not calibrated:
                    for field, value in (("home_win", root_probabilities.get("home_win")),
                                         ("home_cover", home_market.get("home_cover")),
                                         ("over", total_market.get("over"))):
                        if value is not None:
                            expected_fields.append((field, value))
                    for field, value in (("home_cover", decision.get("home_cover_probability")), ("over", decision.get("over_probability"))):
                        if value is not None:
                            expected_fields.append((field, value))
                    if decision.get("winner") == "HOME" and decision.get("winner_probability") is not None:
                        expected_fields.append(("home_win", decision.get("winner_probability")))
                    if decision.get("winner") == "AWAY" and decision.get("winner_probability") is not None:
                        expected_fields.append(("away_win", decision.get("winner_probability")))
            for field, final_value in expected_fields:
                empirical_value = empirical.get(field)
                # Legacy CBA records qualify empirical keys with the exact
                # market line (e.g. home_cover_minus_18_5, over_175_5).
                if empirical_value is None and field == "home_cover" and "handicap" in frequency_pair_values:
                    empirical_value = frequency_pair_values["handicap"][0]
                if empirical_value is None and field == "over" and "total" in frequency_pair_values:
                    empirical_value = frequency_pair_values["total"][0]
                if empirical_value is None or abs(_finite(final_value, f"decision.{field}") - _finite(empirical_value, f"simulation.{field}")) > tolerance:
                    raise ValueError(f"FINAL_PROBABILITY_NOT_MONTE_CARLO:{field}")
                output_checks.append(field)

    except ValueError as exc:
        return {
            "status": "INVALID",
            "reason": str(exc),
            "iterations": iterations,
            "count_pairs_checked": checked_count_pairs,
            "frequency_pairs_checked": checked_frequency_pairs,
        }

    if not checked_count_pairs and not checked_frequency_pairs and not checked_single_frequency_fields:
        return {
            "status": "UNVERIFIABLE",
            "reason": "NO_RECONCILABLE_MONTE_CARLO_COUNTS_OR_FREQUENCIES",
            "iterations": iterations,
            "unverifiable_pairs": unverifiable_pairs,
        }
    return {
        "status": "VALID" if not unverifiable_pairs and not checked_single_frequency_fields else "PARTIALLY_VERIFIABLE",
        "iterations": iterations,
        "seed_present": simulation.get("seed") is not None or simulation.get("random_seed") is not None,
        "count_pairs_checked": checked_count_pairs,
        "frequency_pairs_checked": checked_frequency_pairs,
        "single_frequency_fields_checked": checked_single_frequency_fields,
        "unverifiable_pairs": unverifiable_pairs,
        "empirical_output_declared": declares_empirical_output,
        "final_probability_fields_checked": output_checks,
    }
