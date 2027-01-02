"""Execute a structured pregame request against one isolated trained sport model."""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from SHARED.market_movement import (build_market_movement_diagnostics,
                                    apply_market_movement_safety_gate)
from SHARED.prediction_archive import archive_forecast
from SHARED.market_validation import forecast_quality_gate
from SHARED.page_capture_adapter import build_bookmaker_market_snapshots
from SHARED.market_line_selection import select_market_lines
from SHARED.titan007_page_parser import parse_titan007_page_capture
from SHARED.titan007_football_context_parser import parse_titan007_football_context
from SHARED.titan007_cba_page_parser import parse_titan007_cba_page_capture
from SHARED.titan007_nba_capture_parser import parse_titan007_nba_page_capture

ROOT = Path(__file__).resolve().parents[1]


def _validate_request_handicap_provenance(request: dict) -> dict | None:
    """Validate source line, declared sign convention and three-book consensus."""
    sport = str(request.get("sport", "")).upper()
    market_key = "asian_handicap_home" if sport == "FOOTBALL" else "home_spread"
    selected_line = request.get(market_key)
    raw_line = request.get("source_raw_home_line")
    convention = request.get("source_line_convention")
    company_lines = request.get("company_home_lines")
    if selected_line is None:
        if raw_line is not None or convention is not None or company_lines is not None:
            raise ValueError("MARKET_PROVENANCE_WITHOUT_SELECTED_LINE: source evidence has no selected handicap")
        return None

    markets = request.get("markets", {})
    current = markets.get("current", {}) if isinstance(markets, dict) else {}
    page_line = current.get(market_key)
    if page_line is not None and abs(float(page_line) - float(selected_line)) > 1e-6:
        raise ValueError(
            f"PAGE_MARKET_LINE_MISMATCH: request {market_key}={selected_line}, "
            f"page current {market_key}={page_line}"
        )
    return forecast_quality_gate(
        home_team=str(request.get("home_team", "")),
        away_team=str(request.get("away_team", "")),
        home_signed_line=selected_line,
        source_raw_line=raw_line,
        source_convention=convention,
        company_lines=company_lines,
        require_market_evidence=True,
    )

def resolve_model_input_lines(sport: str, request: dict, capture: dict | None,
                               market_selection: dict | None) -> dict:
    """Resolve actual model input lines; captured pages override request fallbacks."""
    if capture is None:
        handicap = request.get("asian_handicap_home") if sport == "FOOTBALL" else request.get("home_spread")
        return {"handicap": handicap, "total": request.get("total_line"),
                "source": "request_parameters"}
    selection = market_selection or {}
    ah = selection.get("asian_handicap") or {}
    total = selection.get("total") or {}
    # A blocked selection remains blocked for market-quality purposes. An
    # explicitly requested diagnostic simulation may nevertheless use the
    # verified bookmaker median as a reference line; it must remain labelled
    # diagnostic and must not clear publish_blocked in market metadata.
    diagnostic_medians = request.get("allow_divergent_market_medians_for_diagnostic_simulation") is True
    total_line = total.get("line")
    total_source = "verified_page_capture_selection"
    if total_line is None and diagnostic_medians and total.get("median_line") is not None:
        total_line = total.get("median_line")
        total_source = "observed_bookmaker_median_diagnostic"
    handicap_line = ah.get("line")
    handicap_source = "verified_page_capture_selection"
    if handicap_line is None and diagnostic_medians and ah.get("median_line") is not None:
        handicap_line = ah.get("median_line")
        handicap_source = "observed_bookmaker_median_diagnostic"
    overall_source = (
        "observed_bookmaker_median_diagnostic"
        if "observed_bookmaker_median_diagnostic" in (handicap_source, total_source)
        else "verified_page_capture_selection"
    )
    return {"handicap": handicap_line, "total": total_line,
            "source": overall_source,
            "handicap_source": handicap_source,
            "total_source": total_source}


def normalize_page_capture_for_sport(sport: str, capture: dict) -> dict:
    """Route raw and structured captures through the sport-specific validator."""
    raw_excerpt = capture.get("raw_excerpt")
    source_name = str(capture.get("source_url", "")).lower()
    if sport == "NBA":
        if "nba.titan007.com" not in source_name:
            raise ValueError("PAGE_CAPTURE_PARSER_UNSUPPORTED: NBA structured parser currently supports Titan007 only")
        if not isinstance(capture.get("markets"), list):
            raise ValueError(
                "PAGE_CAPTURE_PARSER_UNSUPPORTED: NBA raw HTML parser is not implemented; "
                "provide normalized NBA markets instead"
            )
        # Structured captures must not bypass direction validation merely
        # because they lack raw HTML text. The parser validates event identity,
        # timing-specific favorite audit, raw magnitude, normalized line and odds.
        return parse_titan007_nba_page_capture(capture)
    if sport == "CBA":
        if "titan007" not in source_name:
            raise ValueError("PAGE_CAPTURE_PARSER_UNSUPPORTED: CBA parser currently supports Titan007 only")
        return parse_titan007_cba_page_capture(capture)
    if sport == "FOOTBALL":
        if "titan007" not in source_name:
            raise ValueError("PAGE_CAPTURE_PARSER_UNSUPPORTED: football raw parser currently supports Titan007 only")
        # Always parse the visible page rows. Existing normalized rows are
        # retained as corroboration for home-side AH direction verification.
        return parse_titan007_page_capture(capture)
    if sport == "NBA" and not isinstance(capture.get("markets"), list):
        raise ValueError(
            "PAGE_CAPTURE_PARSER_UNSUPPORTED: NBA raw HTML parser is not implemented; "
            "provide normalized NBA markets instead"
        )
    return capture


def extract_embedded_football_page_capture(request: dict) -> dict | None:
    """Recover the raw Titan007 page capture embedded in page_snapshot.

    Newer request records may carry the rendered page as
    page_snapshot.full_page_capture without a separate page_capture object.
    Preserve the source timestamp and kickoff; never synthesize either value.
    """
    if str(request.get("sport", "")).upper() != "FOOTBALL":
        return None
    snapshot = request.get("page_snapshot")
    if isinstance(snapshot, str):
        try:
            snapshot = json.loads(snapshot)
        except (TypeError, ValueError):
            return None
    if not isinstance(snapshot, dict):
        return None
    raw_html = snapshot.get("full_page_capture")
    if not isinstance(raw_html, str) or not raw_html.strip():
        return None
    source_url = str(snapshot.get("source_url") or request.get("source_url") or "")
    if "titan007" not in source_url.lower():
        raise ValueError("PAGE_SNAPSHOT_PROVIDER_UNSUPPORTED: embedded football capture must be Titan007")
    event_id = str(snapshot.get("event_id") or request.get("event_id") or "")
    home = str(snapshot.get("home_team") or request.get("home_team") or "")
    away = str(snapshot.get("away_team") or request.get("away_team") or "")
    kickoff = snapshot.get("kickoff") or request.get("kickoff")
    captured_at = (snapshot.get("page_capture_at") or snapshot.get("captured_at")
                   or request.get("source_captured_at"))
    if not all((event_id, home, away, kickoff, captured_at)):
        raise ValueError("PAGE_SNAPSHOT_METADATA_INCOMPLETE: event_id, teams, kickoff and capture time are required")
    return {
        "snapshot_id": f"embedded-titan007-{event_id}-{captured_at}",
        "event_id": event_id,
        "sport": "football",
        "competition": snapshot.get("competition") or request.get("competition"),
        "home_team": home,
        "away_team": away,
        "event_time": kickoff,
        "captured_at": captured_at,
        "source_url": source_url,
        "source_page_title": snapshot.get("page_title"),
        "raw_excerpt": raw_html,
        "capture_origin": "page_snapshot.full_page_capture",
    }


def resolve_page_context_capture(sport: str, request: dict, market_capture: dict | None) -> dict | None:
    """Prefer full-page context with source-native team labels over odds-only capture."""
    if str(sport).upper() == "FOOTBALL":
        embedded = extract_embedded_football_page_capture(request)
        if isinstance(embedded, dict):
            return embedded
    return market_capture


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
    handicap_provenance = None if request.get("page_capture") is not None else _validate_request_handicap_provenance(request)
    page_markets = request.get("markets", {})
    # Keep the market-table capture and the full-page context capture separate:
    # the former may omit team labels, while the latter carries page-native
    # home/away labels needed to align standings, form, H2H and injury rows.
    capture = request.get("page_capture")
    embedded_context_capture = resolve_page_context_capture(sport, request, capture)
    if capture is None:
        capture = embedded_context_capture
    market_selection = None
    normalized_capture = None
    page_context = None
    if capture is not None:
        if not isinstance(capture, dict):
            raise ValueError("PAGE_CAPTURE_INVALID: page_capture must be an object")
        if sport == "FOOTBALL":
            page_context = parse_titan007_football_context(embedded_context_capture or capture)
        normalized_capture = normalize_page_capture_for_sport(sport, capture)
        capture_markets = build_bookmaker_market_snapshots(normalized_capture)
        page_markets = dict(page_markets) if isinstance(page_markets, dict) else {}
        page_markets["bookmakers"] = capture_markets["bookmakers"]
        page_markets["company_lines"] = capture_markets["company_home_lines"]
        page_markets["page_capture_metadata"] = {
            "capture_id": capture_markets["capture_id"],
            "source_url": capture_markets["source_url"],
            "captured_at": capture_markets["captured_at"],
            "company_count": capture_markets["company_count"],
            "paired_company_counts": capture_markets["paired_company_counts"],
            "parser_provenance": normalized_capture.get("parser_provenance"),
        }
        market_selection = select_market_lines(page_markets)
        page_markets["automatic_line_selection"] = market_selection

    # A supplied page capture is authoritative: never fall back to a stale or
    # manually copied request line when its verified multi-book selection fails.
    resolved_lines = resolve_model_input_lines(sport, request, capture, market_selection)
    model_handicap_line = resolved_lines["handicap"]
    model_total_line = resolved_lines["total"]

    if sport == "NBA":
        from NBA.predict import DEFAULT_MODEL, add_recommendations, load_model
        from NBA.team_aliases import resolve_team
        model = load_model(DEFAULT_MODEL)
        home, away = resolve_team(model, home_label), resolve_team(model, away_label)
        result = model.predict(
            home, away,
            home_spread=model_handicap_line,
            total_line=model_total_line,
            simulations=simulations, seed=seed,
        )
        from NBA.score_residual_shadow import (
            CANDIDATE as SCORE_RESIDUAL_CANDIDATE,
            forecast_pair as score_residual_forecast_pair,
            validate_pair as validate_score_residual_pair,
        )
        shadow_pair = score_residual_forecast_pair(
            model, home, away,
            home_spread=model_handicap_line,
            total_line=model_total_line,
            simulations=1000, seed=seed + 1,
            offsets=SCORE_RESIDUAL_CANDIDATE,
        )
        validate_score_residual_pair(shadow_pair, 1000)
        result["score_residual_shadow"] = {
            "status": "SHADOW_ONLY",
            "candidate_published": False,
            "official_forecast_source": "baseline_only",
            "production_artifact_modified": False,
            "candidate_offsets": SCORE_RESIDUAL_CANDIDATE,
            "monte_carlo_iterations": 1000,
            "forecasts": shadow_pair,
        }
        result = add_recommendations(result, page_markets=page_markets)
    elif sport == "CBA":
        from CBA.predict import DEFAULT_MODEL, add_recommendations, load_model
        from CBA.team_aliases import resolve_team
        model = load_model(DEFAULT_MODEL)
        home, away = resolve_team(model, home_label), resolve_team(model, away_label)
        result = model.predict(
            home, away,
            home_spread=model_handicap_line,
            total_line=model_total_line,
            simulations=simulations, seed=seed,
        )
        # Research-only score projection candidate. It is archived beside the
        # production forecast but cannot alter probabilities, recommendations,
        # notifications, or the official production model.
        try:
            from CBA.score_projection_shadow import (
                DEFAULT_CANDIDATE_MODEL,
                describe_candidate,
                forecast_pair as cba_score_forecast_pair,
                load_candidate_model,
                validate_pair as validate_cba_score_pair,
            )
            candidate_model = load_candidate_model(DEFAULT_CANDIDATE_MODEL)
            shadow_pair = cba_score_forecast_pair(
                model, candidate_model, home, away,
                home_spread=model_handicap_line,
                total_line=model_total_line,
                simulations=1000, seed=seed + 1,
            )
            validate_cba_score_pair(shadow_pair, 1000)
            result["score_projection_shadow"] = {
                "status": "SHADOW_ONLY",
                "scope": "score_projection_research",
                "candidate_published": False,
                "market_probabilities_are_diagnostic_only": True,
                "official_forecast_source": "production_baseline_only",
                "production_artifact_modified": False,
                "candidate_parameters": describe_candidate(candidate_model),
                "candidate_trained_games": candidate_model.trained_games,
                "candidate_artifact": str(DEFAULT_CANDIDATE_MODEL.relative_to(ROOT)),
                "monte_carlo_iterations": 1000,
                "forecasts": shadow_pair,
            }
        except Exception as exc:
            result["score_projection_shadow"] = {
                "status": "SHADOW_FAILED",
                "official_forecast_source": "production_baseline_only",
                "production_artifact_modified": False,
                "error": f"{type(exc).__name__}: {exc}",
            }
        result = add_recommendations(result, page_markets=page_markets)
    elif sport == "FOOTBALL":
        from FOOTBALL.predict import DEFAULT_MODEL, add_recommendations, load_model
        from FOOTBALL.team_aliases import resolve_team
        model = load_model(DEFAULT_MODEL)
        home, away = resolve_team(model, home_label), resolve_team(model, away_label)
        result = model.predict(
            home, away,
            asian_handicap_home=model_handicap_line,
            total_line=model_total_line,
            simulations=simulations, seed=seed, match_context=page_context,
        )
        result = add_recommendations(
            result, page_markets=page_markets,
            min_expected_roi=float(request.get("min_expected_roi", 0.02)),
        )
        from FOOTBALL.context_analysis import build_match_context_analysis
        result["match_context_analysis"] = build_match_context_analysis(page_context)

        # Real-fixture live shadow: run the independently tuned temperature
        # candidate beside production on the exact same fixture and market lines.
        # It is intentionally diagnostic-only until live out-of-sample evidence
        # is collected; it cannot replace production recommendations or alerts.
        import copy
        football_live_candidate = copy.deepcopy(model)
        football_live_candidate.probability_temperature = 0.95
        candidate_prediction = football_live_candidate.predict(
            home, away,
            asian_handicap_home=model_handicap_line,
            total_line=model_total_line,
            simulations=1000, seed=seed + 1, match_context=page_context,
        )
        result["football_live_shadow"] = {
            "status": "LIVE_EXPERIMENT",
            "candidate_published": False,
            "official_forecast_source": "production_baseline",
            "candidate_parameters": {
                "home_advantage_log": float(football_live_candidate.home_advantage_log),
                "ewma_alpha": float(football_live_candidate.ewma_alpha),
                "dc_rho": float(football_live_candidate.dc_rho),
                "probability_temperature": 0.95,
                "goal_dispersion": football_live_candidate.goal_dispersion,
            },
            "candidate_trained_games": int(football_live_candidate.trained_games),
            "monte_carlo_iterations": 1000,
            "candidate_forecast": {
                "projected_home_goals": candidate_prediction.get("projected_home_goals"),
                "projected_away_goals": candidate_prediction.get("projected_away_goals"),
                "probabilities": candidate_prediction.get("probabilities"),
                "markets": candidate_prediction.get("markets"),
                "probability_diagnostics": candidate_prediction.get("probability_diagnostics"),
                "simulation": candidate_prediction.get("simulation"),
            },
            "historical_gate": "NOT_PASSED",
            "live_evaluation_policy": "record_every_fixture_including_PASS; settle_1X2_asian_handicap_and_totals; compare_production_vs_candidate_on_identical_inputs",
        }
    else:
        raise ValueError("sport must be NBA, CBA, or FOOTBALL")

    result["model_status"] = "CANDIDATE"
    result["automatic_market_selection"] = market_selection
    result["model_input_lines"] = {
        "home_handicap": model_handicap_line,
        "total": model_total_line,
        "source": resolved_lines["source"],
        "handicap_source": resolved_lines.get("handicap_source", resolved_lines["source"]),
        "total_source": resolved_lines.get("total_source", resolved_lines["source"]),
    }
    if capture is not None:
        # Keep model direction/probabilities for every market even when the
        # bookmaker consensus gate blocks price qualification. Record data quality
        # independently; never replace an actual model lean with PASS.
        result["market_data_quality"] = {
            "handicap": (market_selection or {}).get("asian_handicap"),
            "total": (market_selection or {}).get("total"),
            "handicap_simulation_line_source": resolved_lines.get("handicap_source", resolved_lines["source"]),
            "total_simulation_line_source": resolved_lines.get("total_source", resolved_lines["source"]),
        }
    result["handicap_line_provenance"] = handicap_provenance
    result["page_snapshot"] = request.get("page_snapshot")
    # Preserve both the exact source capture and its normalized parser output.
    # This prevents team/context fields outside the odds table from being lost
    # before later, league-specific feature engineering and audit.
    result["page_capture_raw"] = capture
    result["page_capture"] = normalized_capture
    result["page_context"] = page_context
    result["page_markets"] = page_markets
    result["market_movement_diagnostics"] = build_market_movement_diagnostics(
        sport, page_markets, result.get("recommendations")
    )
    # A material line move against a model lean downgrades only that market to
    # PASS. Keep the underlying lean/probability for diagnostics and review.
    result["recommendations"] = apply_market_movement_safety_gate(
        sport, result.get("recommendations", {}),
        result["market_movement_diagnostics"],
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
