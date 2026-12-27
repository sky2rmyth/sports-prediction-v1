"""Execute a structured pregame request against one isolated trained sport model."""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from SHARED.market_movement import build_market_movement_diagnostics
from SHARED.market_validation import normalize_home_handicap, validate_home_handicap
from SHARED.prediction_archive import archive_forecast

ROOT = Path(__file__).resolve().parents[1]


def normalize_basketball_request_lines(request: dict) -> tuple[float | None, dict, dict | None]:
    """Normalize every NBA/CBA spread to the canonical home-team perspective.

    Source values are never guessed: requests containing a spread must declare
    whether the page uses home_signed or favorite_signed convention. The raw
    page snapshot remains untouched for audit; diagnostics receive normalized
    opening/current values and the model receives the same canonical line.
    """
    raw_line = request.get("home_spread")
    raw_markets = request.get("markets") or {}
    if not isinstance(raw_markets, dict):
        raise ValueError("markets must be an object")
    convention = request.get("home_spread_convention")
    has_market_line = any(
        isinstance(raw_markets.get(section), dict)
        and raw_markets[section].get("home_spread") is not None
        for section in ("opening", "current")
    )
    if raw_line is None and not has_market_line:
        return None, raw_markets, None
    if convention not in ("home_signed", "favorite_signed"):
        raise ValueError(
            "HOME_SPREAD_CONVENTION_REQUIRED: declare home_signed or favorite_signed; "
            "the source sign is never inferred"
        )

    normalized_line = (normalize_home_handicap(raw_line, convention)
                       if raw_line is not None else None)
    normalized_markets = dict(raw_markets)
    line_audit = {"source_convention": convention, "model_line": None,
                  "opening_home_signed_line": None, "current_home_signed_line": None}
    for section in ("opening", "current"):
        values = raw_markets.get(section)
        if not isinstance(values, dict):
            continue
        normalized_values = dict(values)
        source_value = values.get("home_spread")
        if source_value is not None:
            canonical = normalize_home_handicap(source_value, convention)
            normalized_values["home_spread"] = canonical
            line_audit[f"{section}_home_signed_line"] = canonical
        normalized_markets[section] = normalized_values

    current_line = line_audit["current_home_signed_line"]
    if normalized_line is not None and current_line is not None and abs(normalized_line-current_line) > 1e-6:
        raise ValueError(
            "HOME_SPREAD_CURRENT_LINE_MISMATCH: model home_spread must equal "
            "the normalized current page line; "
            f"model={normalized_line:g}, current={current_line:g}"
        )
    if normalized_line is None:
        normalized_line = current_line
    line_audit["model_line"] = normalized_line
    return normalized_line, normalized_markets, line_audit


def run_request(request_path: str | Path, root: str | Path = ROOT) -> dict:
    request_path = Path(request_path)
    root = Path(root)
    request = json.loads(request_path.read_text(encoding="utf-8"))
    sport = str(request.get("sport", "")).upper()
    home_label = str(request["home_team"]).strip()
    away_label = str(request["away_team"]).strip()
    if not home_label or not away_label or home_label == away_label:
        raise ValueError("home_team and away_team must be distinct non-empty labels")
    simulations = int(request.get("simulations", 20000))
    seed = int(request.get("seed", 20261220))
    basketball_home_spread = None
    normalized_markets = request.get("markets", {})
    handicap_line_audit = None
    if sport in ("NBA", "CBA"):
        basketball_home_spread, normalized_markets, handicap_line_audit = normalize_basketball_request_lines(request)

    if sport == "NBA":
        from NBA.predict import DEFAULT_MODEL, add_recommendations, load_model
        from NBA.team_aliases import resolve_team
        model = load_model(DEFAULT_MODEL)
        home, away = resolve_team(model, home_label), resolve_team(model, away_label)
        result = model.predict(
            home, away,
            home_spread=basketball_home_spread,
            total_line=request.get("total_line"),
            simulations=simulations, seed=seed,
        )
        result = add_recommendations(result)
    elif sport == "CBA":
        from CBA.predict import DEFAULT_MODEL, add_recommendations, load_model
        from CBA.team_aliases import resolve_team
        model = load_model(DEFAULT_MODEL)
        home, away = resolve_team(model, home_label), resolve_team(model, away_label)
        result = model.predict(
            home, away,
            home_spread=request.get("home_spread"),
            total_line=request.get("total_line"),
            simulations=simulations, seed=seed,
        )
        result = add_recommendations(result)
    elif sport == "FOOTBALL":
        from FOOTBALL.predict import DEFAULT_MODEL, add_recommendations, load_model
        from FOOTBALL.team_aliases import resolve_team
        model = load_model(DEFAULT_MODEL)
        home, away = resolve_team(model, home_label), resolve_team(model, away_label)
        result = model.predict(
            home, away,
            asian_handicap_home=request.get("asian_handicap_home"),
            total_line=request.get("total_line"),
            simulations=simulations, seed=seed,
        )
        result = add_recommendations(
            result, page_markets=request.get("markets"),
            min_expected_roi=float(request.get("min_expected_roi", 0.02)),
        )
    else:
        raise ValueError("sport must be NBA, CBA, or FOOTBALL")

    result["model_status"] = "CANDIDATE"
    result["page_snapshot"] = request.get("page_snapshot")
    result["page_markets"] = request.get("markets", {})
    if handicap_line_audit is not None:
        result["handicap_line_audit"] = handicap_line_audit
    result["market_movement_diagnostics"] = build_market_movement_diagnostics(
        sport, normalized_markets, result.get("recommendations")
    )
    archive = archive_forecast(
        root / "historical_archive" / "predictions",
        sport=sport,
        competition=str(request.get("competition", "UNSPECIFIED")),
        home_team=home_label,
        away_team=away_label,
        result=result,
        event_id=request.get("event_id"),
        source_url=request.get("source_url"),
        kickoff=request.get("kickoff"),
        source_captured_at=request.get("source_captured_at"),
    )
    result["archive"] = archive
    result["request_file"] = str(request_path)
    result["prediction_generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")

    output_dir = root / "reports" / "predictions"
    output_dir.mkdir(parents=True, exist_ok=True)
    key = str(request.get("event_id") or archive["canonical_id"])
    safe_key = re.sub(r"[^A-Za-z0-9_-]+", "-", key).strip("-")[:80] or archive["canonical_id"]
    output_path = output_dir / f"{archive['canonical_id']}-{safe_key}.json"
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    result["output_file"] = str(output_path.relative_to(root))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m SHARED.run_prediction_request requests/predictions/<request>.json")
    run_request(sys.argv[1])


if __name__ == "__main__":
    main()
