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
        "company_home_signed_lines": values,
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
            raise ValueError(
                "MARKET_PROVENANCE_REQUIRED: selected handicap, raw source line, "
                "and explicit source convention are mandatory"
            )
        if company_lines is None:
            raise ValueError(
                "COMPANY_CONSENSUS_REQUIRED: at least three company home lines are mandatory"
            )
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
            raise ValueError(
                "COMPANY_CONSENSUS_INSUFFICIENT: at least three valid company lines are required"
            )
        if consensus["publish_blocked"]:
            raise ValueError(
                "MARKET_CONSENSUS_GATE_BLOCKED: selected line conflicts with company consensus"
            )
    report["publish_blocked"] = False
    return report
