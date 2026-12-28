"""Execute a structured pregame request against one isolated trained sport model."""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from SHARED.market_movement import build_market_movement_diagnostics
from SHARED.prediction_archive import archive_forecast
from SHARED.market_validation import forecast_quality_gate

ROOT = Path(__file__).resolve().parents[1]


def _validate_request_handicap_provenance(request: dict) -> dict:
    """Require explicit source-sign provenance and a verified canonical home line."""
    sport = str(request.get("sport", "")).upper()
    market_key = "asian_handicap_home" if sport == "FOOTBALL" else "home_spread"
    top_line = request.get(market_key)
    if top_line is None:
        return {"status": "NO_HANDICAP_MARKET"}
    markets = request.get("markets")
    if not isinstance(markets, dict):
        raise ValueError("HANDICAP_LINE_PROVENANCE_REQUIRED: markets object is missing")
    provenance = markets.get("line_provenance", {})
    item = provenance.get(market_key) if isinstance(provenance, dict) else None
    if not isinstance(item, dict):
        raise ValueError(f"HANDICAP_LINE_PROVENANCE_REQUIRED: markets.line_provenance.{market_key}")
    required = ("raw", "source_convention", "normalized_home_signed")
    if any(key not in item for key in required):
        raise ValueError(f"HANDICAP_LINE_PROVENANCE_INCOMPLETE: markets.line_provenance.{market_key}")
    normalized = float(item["normalized_home_signed"])
    if abs(normalized - float(top_line)) > 1e-6:
        raise ValueError("REQUEST_MARKET_LINE_MISMATCH: normalized provenance differs from model input")
    current = markets.get("current", {})
    if isinstance(current, dict) and current.get(market_key) is not None:
        if abs(float(current[market_key]) - float(top_line)) > 1e-6:
            raise ValueError("REQUEST_MARKET_LINE_MISMATCH: current market line differs from model input")
    report = forecast_quality_gate(
        home_team=str(request.get("home_team", "")),
        away_team=str(request.get("away_team", "")),
        home_signed_line=normalized,
        source_raw_line=item["raw"],
        source_convention=str(item["source_convention"]),
    )
    return {"status": "VALID", "market_key": market_key, "conversion": report["market_checks"][0]}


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
    handicap_provenance = _validate_request_handicap_provenance(request)

    if sport == "NBA":
        from NBA.predict import DEFAULT_MODEL, add_recommendations, load_model
        from NBA.team_aliases import resolve_team
        model = load_model(DEFAULT_MODEL)
        home, away = resolve_team(model, home_label), resolve_team(model, away_label)
        result = model.predict(
            home, away,
            home_spread=request.get("home_spread"),
            total_line=request.get("total_line"),
            simulations=simulations, seed=seed,
        )
        result = add_recommendations(result, page_markets=request.get("markets"))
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
        result = add_recommendations(result, page_markets=request.get("markets"))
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
    result["handicap_line_provenance"] = handicap_provenance
    result["page_snapshot"] = request.get("page_snapshot")
    result["page_markets"] = request.get("markets", {})
    result["market_movement_diagnostics"] = build_market_movement_diagnostics(
        sport, request.get("markets"), result.get("recommendations")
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
