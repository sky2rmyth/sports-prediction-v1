"""Inventory every canonical archived forecast for recoverable market evidence.

This audit is deliberately read-only: it does not infer fixture identity, settle
markets, modify ledgers, or promote samples into production calibration.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "historical_archive" / "predictions"
REPORTS = ROOT / "reports"
OUTPUT = REPORTS / "canonical_market_archive_audit.json"
SPORTS = ("NBA", "CBA", "FOOTBALL")


def parse_dt(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt
    except (TypeError, ValueError):
        return None


def first(mapping, *keys):
    if not isinstance(mapping, dict):
        return None
    for key in keys:
        value = mapping.get(key)
        if value is not None and value != "":
            return value
    return None


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def market_evidence(record, sport):
    markets = record.get("markets") or {}
    model = markets.get("model") or {}
    page = markets.get("page") or {}
    decision = record.get("decision") or record.get("analysis", {}).get("recommendations") or {}
    model_handicap = model.get("home_handicap") or model.get("spread") or model.get("asian_handicap_home") or {}
    model_total = model.get("total") or {}
    page_open = page.get("opening") or page.get("initial") or {}
    page_current = page.get("current") or {}
    if sport == "FOOTBALL":
        handicap_line = first(model_handicap, "home_line", "line", "line_home")
        total_line = first(model_total, "line", "total_line")
        handicap_prob = first(decision, "handicap_probability", "asian_handicap_probability")
        total_prob = first(decision, "total_probability")
        handicap_side = first(decision, "handicap", "asian_handicap")
        total_side = first(decision, "total")
        odds_rows = page.get("odds_rows") or page.get("company_lines") or []
        open_handicap = first(page_open, "home_handicap", "asian_handicap_home", "home_spread")
        open_total = first(page_open, "total", "total_goals", "main_total")
    else:
        handicap_line = first(model_handicap, "home_line", "line_home", "line")
        total_line = first(model_total, "line", "total_line")
        handicap_prob = first(decision, "handicap_probability")
        total_prob = first(decision, "total_probability")
        handicap_side = first(decision, "handicap")
        total_side = first(decision, "total")
        odds_rows = page.get("odds") or page.get("company_lines") or page.get("odds_rows") or []
        open_handicap = first(page_open, "home_spread", "current_spread", "spread")
        open_total = first(page_open, "total", "total_points")
    # Some records place full bookmaker rows in page_snapshot rather than markets.page.
    snapshot = record.get("page_snapshot") or record.get("page_extraction", {}).get("page_snapshot") or {}
    if not odds_rows and isinstance(snapshot, dict):
        odds_rows = snapshot.get("odds_rows") or snapshot.get("odds") or []
    if isinstance(odds_rows, dict):
        odds_rows = list(odds_rows.values())
    opening_rows = 0
    current_rows = 0
    for row in odds_rows if isinstance(odds_rows, list) else []:
        if not isinstance(row, dict):
            continue
        if isinstance(row.get("opening"), dict) or isinstance(row.get("initial"), dict):
            opening_rows += 1
        if isinstance(row.get("current"), dict):
            current_rows += 1
        if first(row, "opening_spread", "opening_total", "initial_spread", "initial_total") is not None:
            opening_rows += 1
        if first(row, "current_spread", "current_total") is not None:
            current_rows += 1
    return {
        "handicap": {
            "side": handicap_side, "probability": num(handicap_prob),
            "model_line": num(handicap_line), "opening_line": num(open_handicap),
            "has_line": num(handicap_line) is not None or num(open_handicap) is not None,
        },
        "total": {
            "side": total_side, "probability": num(total_prob),
            "model_line": num(total_line), "opening_line": num(open_total),
            "has_line": num(total_line) is not None or num(open_total) is not None,
        },
        "odds_rows": len(odds_rows) if isinstance(odds_rows, list) else 0,
        "opening_quote_rows": opening_rows,
        "current_quote_rows": current_rows,
    }


def result_evidence(record):
    post = record.get("post_match") or {}
    actual = post.get("actual") or record.get("actual") or {}
    settlement = post.get("settlement") or record.get("settlement") or {}
    return {
        "has_actual_score": num(first(actual, "home_score", "home_points", "home_goals")) is not None
            and num(first(actual, "away_score", "away_points", "away_goals")) is not None,
        "has_market_settlement": any(first(settlement, k) is not None for k in (
            "handicap_result", "total_result", "asian_handicap_result", "spread_result"
        )),
    }


def main():
    REPORTS.mkdir(parents=True, exist_ok=True)
    summary = {
        "schema_version": "canonical_market_archive_audit_v1",
        "status": "READ_ONLY_INVENTORY_DIAGNOSTIC",
        "source": "all canonical historical_archive/predictions/*/records/*.json",
        "sports": {},
        "review_report_ids": {},
        "guardrails": {
            "forecast_records_modified": False,
            "result_ledgers_modified": False,
            "fixture_matches_inferred": False,
            "market_settlements_invented": False,
            "production_calibration_modified": False,
        },
    }
    report_ids = set()
    for path in REPORTS.glob("review_samples_*.json"):
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
            report_ids.update(row.get("canonical_id") for row in report.get("samples", [])
                              if row.get("canonical_id"))
        except (OSError, json.JSONDecodeError):
            continue
    summary["review_report_ids"] = {"unique_canonical_ids": len(report_ids)}

    for sport in SPORTS:
        paths = sorted((ARCHIVE / sport / "records").glob(f"{sport}-*.json"))
        counts = Counter()
        examples = defaultdict(list)
        rows = []
        for path in paths:
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                counts["invalid_json"] += 1
                continue
            cid = record.get("canonical_id") or path.stem
            if record.get("sport") != sport:
                counts["identity_mismatch"] += 1
                continue
            counts["records"] += 1
            decision_at = parse_dt(record.get("decision_at") or record.get("archive", {}).get("decision_at")
                                   or record.get("archive", {}).get("created_at"))
            kickoff = parse_dt((record.get("identity") or {}).get("kickoff")
                               or record.get("kickoff") or record.get("event_time"))
            # Only compare timestamps when both carry explicit timezone offsets.
            # Naive legacy timestamps are retained as evidence but fail closed.
            pregame = bool(
                decision_at and kickoff
                and decision_at.tzinfo is not None
                and kickoff.tzinfo is not None
                and decision_at < kickoff
            )
            counts["with_decision_timestamp"] += bool(decision_at)
            counts["with_kickoff_timestamp"] += bool(kickoff)
            counts["pregame_timestamp_verified"] += pregame
            counts["in_review_reports"] += cid in report_ids
            evidence = market_evidence(record, sport)
            result = result_evidence(record)
            for market in ("handicap", "total"):
                m = evidence[market]
                counts[f"{market}_with_direction"] += bool(m["side"])
                counts[f"{market}_with_probability"] += m["probability"] is not None
                counts[f"{market}_with_line"] += m["has_line"]
                counts[f"{market}_with_prob_line"] += m["probability"] is not None and m["has_line"]
                if result["has_market_settlement"]:
                    counts[f"{market}_with_any_settlement_record"] += 1
            counts["with_bookmaker_odds_rows"] += evidence["odds_rows"] > 0
            counts["with_opening_quote_rows"] += evidence["opening_quote_rows"] > 0
            counts["with_current_quote_rows"] += evidence["current_quote_rows"] > 0
            counts["with_verified_actual_score"] += result["has_actual_score"]
            counts["with_market_settlement"] += result["has_market_settlement"]
            if len(rows) < 5000:
                rows.append({
                    "canonical_id": cid,
                    "decision_at": decision_at.isoformat() if decision_at else None,
                    "kickoff": kickoff.isoformat() if kickoff else None,
                    "pregame_timestamp_verified": pregame,
                    "in_review_reports": cid in report_ids,
                    "markets": evidence,
                    "result": result,
                })
        summary["sports"][sport] = {
            "counts": dict(counts),
            "record_ids": [p.stem for p in paths],
            "record_evidence": rows,
        }
    summary["totals"] = {
        key: sum(value["counts"].get(key, 0) for value in summary["sports"].values())
        for key in sorted({k for v in summary["sports"].values() for k in v["counts"]})
    }
    OUTPUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(OUTPUT), "totals": summary["totals"],
                      "by_sport": {s: v["counts"] for s, v in summary["sports"].items()}},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
