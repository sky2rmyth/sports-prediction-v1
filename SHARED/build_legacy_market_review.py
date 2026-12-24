"""Normalize legacy sportsbook snapshots and settlements for auditable review.

Recovered records are diagnostic only: no legacy row is promoted into live
probability calibration without a canonical forecast, verified pregame cutoff,
and explicit production eligibility.
"""
from __future__ import annotations
import argparse, json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "historical_archive/LEGACY_MIGRATION/payloads"

SOURCES = {
    "NBA": [
        BASE / "data/archive/nba/odds_snapshots.jsonl",
        BASE / "nba-quant-system-v10/data/market-history/observations.jsonl",
        BASE / "nba-quant-system-v10/data/market-history/snapshots.jsonl",
        BASE / "nba-quant-system-v10/data/history/settlement-ledger.jsonl",
    ],
    "CBA": [
        BASE / "data/archive/cba/odds_snapshots.jsonl",
        BASE / "cba-quant-system-v10/data/market-history/observations.jsonl",
        BASE / "cba-quant-system-v10/data/market-history/snapshots.jsonl",
        BASE / "cba-quant-system-v10/data/history/settlement-ledger.jsonl",
        ROOT / "historical_archive/LEGACY_MIGRATION/branch_payloads/archive-cba-00000002-clean/data/archive/cba/odds_snapshots.jsonl",
    ],
    "FOOTBALL": [
        BASE / "data/archive/football/odds_snapshots.jsonl",
        BASE / "football-quant-system-v10/data/market-history/observations.jsonl",
        BASE / "football-quant-system-v10/data/market-history/snapshots.jsonl",
        BASE / "football-quant-system-v10/data/history/settlement-ledger.jsonl",
        # V11 branch archive recovered separately during migration.
        ROOT / "historical_archive/LEGACY_MIGRATION/branch_payloads/v11-football-experiments/football-quant-system-v10/data/market-history/observations.jsonl",
        ROOT / "historical_archive/LEGACY_MIGRATION/branch_payloads/v11-football-experiments/football-quant-system-v10/data/market-history/snapshots.jsonl",
    ],
}

def read_jsonl(path):
    if not path.is_file():
        return []
    rows = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append((n, json.loads(line)))
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{n}: invalid JSONL: {exc}") from exc
    return rows

def fnum(value):
    try:
        return float(value) if value is not None and str(value).strip() != "" else None
    except (TypeError, ValueError):
        return None

def norm_timing(value):
    value = str(value or "").lower()
    if value in ("opening", "open", "initial", "初盘"):
        return "opening"
    if value in ("current", "live", "即时", "closing", "close"):
        return "current"
    return value or "unspecified"

def norm_market(value):
    value = str(value or "").lower()
    if value in ("spread", "handicap", "asian_handicap", "asian_handicap_home"):
        return "handicap"
    if value in ("total", "totals", "over_under"):
        return "total"
    if value in ("1x2", "winner", "moneyline"):
        return "winner"
    return value or "unknown"

def make_entry(sport, source, line_no, obj, market, timing, company=None,
               line=None, home_odds=None, away_odds=None, over_odds=None,
               under_odds=None, draw_odds=None, note=None):
    teams = obj.get("teams") or {}
    return {
        "sport": sport, "source_file": str(source.relative_to(ROOT)),
        "source_line": line_no, "match_code": obj.get("match_code"),
        "match_id": obj.get("match_id"), "source_match_id": obj.get("source_match_id"),
        "event_id": obj.get("event_id"), "snapshot_id": obj.get("snapshot_id"),
        "home_team": obj.get("home_team") or teams.get("home"),
        "away_team": obj.get("away_team") or teams.get("away"),
        "competition": obj.get("competition"),
        "kickoff": obj.get("event_time") or obj.get("kickoff_local"),
        "captured_at": obj.get("captured_at"), "market": norm_market(market),
        "timing": norm_timing(timing), "company": company,
        "home_signed_line": fnum(line), "home_odds": fnum(home_odds),
        "away_odds": fnum(away_odds), "over_odds": fnum(over_odds),
        "under_odds": fnum(under_odds), "draw_odds": fnum(draw_odds), "note": note,
        "production_calibration_eligible": False,
    }

def normalize_prediction(sport, source, line_no, obj):
    identity = obj.get("identity") or {}
    prediction = obj.get("prediction") or {}
    return {
        "sport": sport,
        "source_file": str(source.relative_to(ROOT)),
        "source_line": line_no,
        "prediction_id": obj.get("prediction_id") or obj.get("archive_id"),
        "match_id": obj.get("match_id") or obj.get("match_number"),
        "event_id": str(obj.get("event_id") or ""),
        "snapshot_id": obj.get("snapshot_id"),
        "model_version": obj.get("model_version") or obj.get("model_name") or prediction.get("model_label"),
        "predicted_at": obj.get("predicted_at") or obj.get("captured_at"),
        "home_team": obj.get("home_team") or identity.get("home_team"),
        "away_team": obj.get("away_team") or identity.get("away_team"),
        "market": norm_market(obj.get("market")),
        "selection": obj.get("selection"),
        "decision": obj.get("decision"),
        "probability": fnum(obj.get("model_probability", obj.get("diagnostic_probability", obj.get("probability")))),
        "production_calibration_eligible": False,
        "raw_prediction": obj,
    }

def normalize_snapshot(sport, source, line_no, obj):
    out = []
    # v10 market-history observations are one bookmaker/market/timing per
    # JSONL row (not nested under a "rows" array). Their line is already
    # normalized to the home-team perspective by the archived extractor.
    if obj.get("market") is not None:
        market = norm_market(obj.get("market"))
        timing = norm_timing(obj.get("timing") or obj.get("period"))
        out.append(make_entry(
            sport, source, line_no, obj, market, timing,
            obj.get("source_company") or obj.get("company"),
            obj.get("line"),
            obj.get("home_odds", obj.get("odds_home")),
            obj.get("away_odds", obj.get("odds_away")),
            obj.get("over_odds", obj.get("odds_over")),
            obj.get("under_odds", obj.get("odds_under")),
            obj.get("draw_odds", obj.get("odds_draw")),
            "row-level v10 observation; direction_verified=" + str(obj.get("direction_verified"))
        ))
    rows = obj.get("rows")
    if isinstance(rows, list):
        for row in rows:
            market = norm_market(row.get("market"))
            timing = row.get("snapshot_type") or row.get("timing") or row.get("period")
            line = row.get("line")
            if market == "handicap":
                if row.get("home_signed_line") is not None:
                    line = row.get("home_signed_line")
                elif row.get("home_handicap") is not None:
                    # Legacy CBA home_handicap is the number of points the home
                    # team gives; normalize to negative signed home spread.
                    line = -abs(float(row["home_handicap"]))
                elif row.get("raw_handicap") is not None:
                    line = -float(row["raw_handicap"])
            elif market == "total":
                line = row.get("total_line", line)
            out.append(make_entry(sport, source, line_no, obj, market, timing,
                row.get("company") or row.get("source_company"), line,
                row.get("home_odds"), row.get("away_odds"),
                row.get("over_odds"), row.get("under_odds"), row.get("draw_odds"),
                "normalized from row-level legacy odds snapshot"))
    for market_key, market_name in (("spread_company_snapshots", "handicap"),):
        for book in obj.get(market_key, []) or []:
            for timing_key in ("opening", "current"):
                part = book.get(timing_key) or {}
                line = part.get("home_signed_line")
                if line is None and part.get("home_handicap") is not None:
                    orientation = part.get("orientation", "home_gives_points")
                    line = -abs(float(part["home_handicap"])) if orientation == "home_gives_points" else float(part["home_handicap"])
                if line is not None:
                    out.append(make_entry(sport, source, line_no, obj, market_name,
                        timing_key, book.get("company"), line,
                        part.get("home_odds"), part.get("away_odds"),
                        note="normalized from company opening/current snapshot"))
    # NBA v10 capture stores a compact spread-company array.
    spread = obj.get("spread")
    if isinstance(spread, dict):
        for book in spread.get("companies", []) or []:
            for timing_key, key in (("opening", "open"), ("current", "current")):
                value = fnum(book.get(key))
                if value is not None:
                    # NBA source defines normalized_home_handicap=-raw_handicap.
                    out.append(make_entry(sport, source, line_no, obj, "handicap",
                        timing_key, book.get("name"), -value,
                        note="NBA V10 raw spread normalized by documented convention"))
    return out

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "reports/legacy_market_review_2026-12-23.json")
    args = parser.parse_args()
    entries, settlements, forecasts, source_counts = [], [], [], {}
    for sport, paths in SOURCES.items():
        for path in paths:
            rows = read_jsonl(path)
            source_counts[str(path.relative_to(ROOT))] = len(rows)
            is_ledger = "settlement-ledger" in path.name
            for line_no, obj in rows:
                if is_ledger:
                    settlements.append({
                        "sport": sport, "source_file": str(path.relative_to(ROOT)),
                        "source_line": line_no, "match_id": obj.get("match_id"),
                        "prediction_id": obj.get("prediction_id"),
                        "snapshot_id": obj.get("snapshot_id"), "event_id": obj.get("event_id"),
                        "market": norm_market(obj.get("market")), "line": fnum(obj.get("line")),
                        "selection": obj.get("selection"), "probability": fnum(obj.get("probability", obj.get("diagnostic_probability"))),
                        "status": obj.get("status"), "home_score": obj.get("home_score"),
                        "away_score": obj.get("away_score"), "verified_at": obj.get("verified_at"),
                        "production_calibration_eligible": obj.get("production_calibration_eligible") is True,
                    })
                else:
                    entries.extend(normalize_snapshot(sport, path, line_no, obj))
    # Recover archived forecast payloads too; these remain diagnostic-only.
    prediction_sources = {
        "NBA": [BASE / "data/archive/nba/predictions.jsonl", BASE / "nba-quant-system-v10/data/events/predictions"],
        "CBA": [BASE / "data/archive/cba/predictions.jsonl", BASE / "cba-quant-system-v10/data/predictions"],
        "FOOTBALL": [BASE / "data/archive/football/predictions.jsonl", BASE / "football-quant-system-v10/data/events/predictions"],
    }
    for sport, paths in prediction_sources.items():
        for path in paths:
            if path.is_dir():
                for prediction_path in sorted(path.glob("*.json")):
                    obj = json.loads(prediction_path.read_text(encoding="utf-8"))
                    forecasts.append(normalize_prediction(sport, prediction_path, 1, obj))
            else:
                for line_no, obj in read_jsonl(path):
                    forecasts.append(normalize_prediction(sport, path, line_no, obj))

    # Exact event-id crosswalk to current canonical forecasts only.
    canonical_by_event = {}
    for sport in SOURCES:
        record_dir = ROOT / "historical_archive/predictions" / sport / "records"
        if record_dir.is_dir():
            for record_path in sorted(record_dir.glob("*.json")):
                record = json.loads(record_path.read_text(encoding="utf-8"))
                event_id = str(record.get("event_id") or "")
                if event_id:
                    canonical_by_event.setdefault((sport, event_id), []).append(record.get("canonical_id"))
    for row in entries:
        matches = canonical_by_event.get((row["sport"], str(row.get("event_id") or "")), [])
        row["canonical_id"] = matches[0] if len(matches) == 1 else None
        row["canonical_crosswalk_status"] = "exact_event_id" if len(matches) == 1 else (
            "ambiguous_event_id" if len(matches) > 1 else "unmatched")
    for row in forecasts:
        matches = canonical_by_event.get((row["sport"], str(row.get("event_id") or "")), [])
        row["canonical_id"] = matches[0] if len(matches) == 1 else None
        row["canonical_crosswalk_status"] = "exact_event_id" if len(matches) == 1 else (
            "ambiguous_event_id" if len(matches) > 1 else "unmatched")

    # Join only on explicit source identifiers; never infer identity from team names.
    snapshot_ids = {e.get("snapshot_id") for e in entries if e.get("snapshot_id")}
    match_codes = {e.get("match_code") for e in entries if e.get("match_code")}
    prediction_ids = {f.get("prediction_id") for f in forecasts if f.get("prediction_id")}
    for row in settlements:
        row["snapshot_link"] = "exact_snapshot_id" if row.get("snapshot_id") in snapshot_ids else (
            "exact_match_code" if row.get("match_id") in match_codes else None)
        row["prediction_link"] = "exact_prediction_id" if row.get("prediction_id") in prediction_ids else None
        linked = [f for f in forecasts if row.get("prediction_id") and f.get("prediction_id") == row.get("prediction_id")]
        canonical_ids = {f.get("canonical_id") for f in linked if f.get("canonical_id")}
        row["canonical_id"] = next(iter(canonical_ids)) if len(canonical_ids) == 1 else None
    coverage = {}
    for sport in SOURCES:
        coverage[sport] = {}
        for market in ("handicap", "total", "winner"):
            odds = [e for e in entries if e["sport"] == sport and e["market"] == market]
            settled = [s for s in settlements if s["sport"] == sport and s["market"] == market]
            coverage[sport][market] = {
                "snapshot_rows": len(odds),
                "fixtures_with_snapshot": len({e.get("match_code") or e.get("event_id") or e.get("source_match_id") for e in odds}),
                "opening_rows": sum(e["timing"] == "opening" for e in odds),
                "current_rows": sum(e["timing"] == "current" for e in odds),
                "settlement_rows": len(settled),
                "settlements_linked_by_explicit_id": sum(bool(s.get("snapshot_link")) for s in settled),
                "settlements_linked_to_legacy_forecast": sum(bool(s.get("prediction_link")) for s in settled),
                "settlements_with_probability": sum(s.get("probability") is not None for s in settled),
                "production_calibration_eligible": sum(s["production_calibration_eligible"] for s in settled),
                "canonical_forecast_crosswalks": sum(bool(e.get("canonical_id")) for e in odds),
                "legacy_forecast_rows": sum(f["sport"] == sport for f in forecasts),
                "legacy_forecasts_linked_to_current_canonical": sum(f["sport"] == sport and bool(f.get("canonical_id")) for f in forecasts),
                "legacy_forecasts_with_probability": sum(f["sport"] == sport and f.get("probability") is not None for f in forecasts),
                "calibration_fit_eligible": 0,
            }
    payload = {
        "schema_version": 1, "status": "LEGACY_MARKET_ARCHIVE_NORMALIZED_DIAGNOSTIC_ONLY",
        "created_from": "checked-in legacy archive JSONL; no external API calls",
        "identity_policy": "explicit match_code/match_id/snapshot_id/event_id only; no team-name guessing",
        "calibration_policy": "recovered legacy rows remain ineligible without canonical forecast crosswalk, verified pregame timestamp and explicit production eligibility",
        "source_record_counts": source_counts, "coverage": coverage,
        "odds_snapshot_rows": entries, "legacy_forecast_rows": forecasts, "settlement_rows": settlements,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "odds_rows": len(entries),
        "settlement_rows": len(settlements), "coverage": coverage}, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
