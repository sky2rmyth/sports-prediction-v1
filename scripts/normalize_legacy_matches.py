#!/usr/bin/env python3
"""Conservative, read-only normalization of preserved legacy sports records.

Audit version: 1.0.0 (2026-12-23).

Never overwrites source payloads. Joins records only by exact fixture identity
(team pair + kickoff date) or an unambiguous sport-scoped legacy ID.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict, Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / "historical_archive/LEGACY_MIGRATION/payloads"
OUT = ROOT / "reports/data-integrity"
SPORT_DIRS = {
    "NBA": ["nba-quant-system-v10", "data/archive/nba", "historical_archive/predictions/NBA"],
    "CBA": ["cba-quant-system-v10", "data/archive/cba", "historical_archive/predictions/CBA"],
    "FOOTBALL": ["football-quant-system-v10", "data/archive/football", "historical_archive/predictions/FOOTBALL"],
}
ID_FIELDS = ("canonical_id", "match_code", "match_number", "match_id", "event_id", "archive_id", "historical_event_id")
HOME_FIELDS = ("home_team", "home", "host")
AWAY_FIELDS = ("away_team", "away", "visitor")
DATE_FIELDS = ("event_time", "match_time", "kickoff", "kickoff_local", "event_date", "match_date", "captured_date")
MARKET_FIELDS = ("market", "market_type")
PREDICTION_WORDS = ("prediction", "recommendation", "analysis", "simulation")
RESULT_WORDS = ("result", "settlement", "feedback")
ODDS_WORDS = ("odds", "observation", "snapshot", "market-history")
ELIGIBILITY_FALSE = {False, 0, "false", "False", "no", "NO", "not_eligible"}

def norm(v: Any) -> str | None:
    if v is None:
        return None
    s = re.sub(r"\s+", " ", str(v)).strip().casefold()
    return s or None

def date_key(v: Any) -> str | None:
    if not v:
        return None
    s = str(v).strip()
    m = re.search(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return None

def first(d: dict, fields: tuple[str, ...]):
    for k in fields:
        v = d.get(k)
        if v not in (None, ""):
            return v
    return None

def unwrap(d: dict) -> dict:
    # Preserve outer fields while allowing common nested identity envelopes.
    out = dict(d)
    for key in ("identity", "teams", "match", "fixture"):
        v = d.get(key)
        if isinstance(v, dict):
            for k, value in v.items():
                out.setdefault(k, value)
    return out

def sport_for(path: Path, row: dict) -> str | None:
    s = norm(row.get("sport") or row.get("competition") or "")
    ps = str(path).casefold()
    if "nba" in ps or s == "nba":
        return "NBA"
    if "cba" in ps or s == "cba":
        return "CBA"
    if "football" in ps or "soccer" in ps or s in {"football", "soccer"}:
        return "FOOTBALL"
    return None

def classify(path: Path, row: dict) -> str:
    p = str(path).casefold()
    typ = norm(row.get("event_type") or row.get("record_type") or "")
    if typ and "settlement" in typ:
        return "settlement"
    if typ and "result" in typ:
        return "result"
    if typ and "prediction" in typ:
        return "prediction"
    if any(x in p for x in ("settlement", "settled")):
        return "settlement"
    if any(x in p for x in ("result", "historical-results")):
        return "result"
    if any(x in p for x in ("prediction", "predictions", "recommendation")):
        return "prediction"
    if any(x in p for x in ("odds", "observation", "snapshot", "market-history")):
        return "odds_snapshot"
    if any(x in p for x in ("analysis", "simulation")):
        return "analysis_or_simulation"
    return "other"

def records_from_json(obj: Any):
    if isinstance(obj, list):
        for x in obj:
            if isinstance(x, dict):
                yield x
    elif isinstance(obj, dict):
        # Bundle files commonly store a list under results/events/matches.
        found = False
        for k in ("results", "events", "matches", "records", "predictions", "settlements", "observations"):
            v = obj.get(k)
            if isinstance(v, list):
                found = True
                for x in v:
                    if isinstance(x, dict):
                        yield x
        if not found:
            yield obj

def load_records():
    out, parse_errors = [], []
    roots = [PAYLOAD / p for paths in SPORT_DIRS.values() for p in paths]
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in {".jsonl", ".json"}:
                continue
            # Avoid loading huge unrelated model artifacts/configs.
            rel = path.relative_to(PAYLOAD).as_posix()
            if path.suffix.lower() == ".json" and not (
                "/events/predictions/" in rel or "/results/" in rel or
                rel.endswith("/matches.json") or rel.endswith("/archive.json")
            ):
                continue
            try:
                raw = path.read_text(encoding="utf-8")
                if path.suffix.lower() == ".jsonl":
                    for n, line in enumerate(raw.splitlines(), 1):
                        if not line.strip():
                            continue
                        try:
                            obj = json.loads(line)
                            if isinstance(obj, dict):
                                out.append((path, n, obj))
                        except Exception as e:
                            parse_errors.append({"source_path": rel, "line": n, "error": str(e)})
                else:
                    obj = json.loads(raw)
                    for i, row in enumerate(records_from_json(obj), 1):
                        out.append((path, i, row))
            except Exception as e:
                parse_errors.append({"source_path": rel, "line": None, "error": str(e)})
    return out, parse_errors

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    raw_records, parse_errors = load_records()
    records = []
    id_index = defaultdict(list)
    fixture_index = defaultdict(list)
    for path, line, raw in raw_records:
        row = unwrap(raw)
        sport = sport_for(path, row)
        if not sport:
            continue
        rel = path.relative_to(PAYLOAD).as_posix()
        ids = {k: str(row[k]).strip() for k in ID_FIELDS if row.get(k) not in (None, "")}
        home = first(row, HOME_FIELDS)
        away = first(row, AWAY_FIELDS)
        date = None
        for k in DATE_FIELDS:
            if row.get(k):
                date = date_key(row[k])
                if date:
                    break
        competition = first(row, ("competition", "league", "competition_name"))
        fixture = None
        if home and away and date:
            fixture = "|".join((sport, norm(competition) or "", norm(home) or "", norm(away) or "", date))
        kind = classify(path, row)
        eligible = row.get("production_calibration_eligible")
        role = row.get("training_role")
        prob_fields = any(k in row for k in ("probability", "probabilities", "model_probability", "model_probabilities"))
        has_line = any(row.get(k) not in (None, "") for k in ("line", "handicap", "total_line", "spread"))
        rec = {
            "sport": sport, "record_type": kind, "source_namespace": rel.split("/")[0],
            "source_path": rel, "source_line_or_item": line,
            "legacy_ids": ids, "home_team": str(home) if home else None,
            "away_team": str(away) if away else None, "competition": str(competition) if competition else None,
            "kickoff_date": date, "fixture_key": fixture,
            "prediction_id": row.get("prediction_id"), "supersedes_prediction_id": row.get("supersedes_prediction_id"),
            "snapshot_id": row.get("snapshot_id"), "result_id": row.get("result_id"),
            "market": first(row, MARKET_FIELDS), "line": first(row, ("line", "handicap", "total_line", "spread")),
            "selection": row.get("selection"), "status": row.get("status") or row.get("settlement"),
            "training_role": role, "production_calibration_eligible": eligible,
            "has_probability_field": bool(prob_fields), "has_line_field": bool(has_line),
            "simulation_executed": (row.get("simulation") or {}).get("executed") if isinstance(row.get("simulation"), dict) else None,
            "simulation_runs": (row.get("simulation") or {}).get("runs") if isinstance(row.get("simulation"), dict) else None,
        }
        rid = hashlib.sha256(f"{rel}:{line}:{json.dumps(ids,sort_keys=True)}".encode()).hexdigest()[:16]
        rec["record_ref"] = rid
        records.append(rec)
        if fixture:
            fixture_index[fixture].append(rec)
        for k, v in ids.items():
            # Use sport + exact legacy ID; do not discard namespace in output.
            id_index[(sport, v)].append(rec)

    # Union records only when fixture signature exactly matches.
    groups = defaultdict(list)
    for rec in records:
        if rec["fixture_key"]:
            groups[rec["fixture_key"]].append(rec)

    # ID-only records can be attached only where that sport-scoped ID points to
    # exactly one already-identified fixture; ambiguous IDs remain exceptions.
    unresolved, ambiguous = [], []
    for rec in records:
        if rec["fixture_key"]:
            continue
        candidates = set()
        for v in rec["legacy_ids"].values():
            for other in id_index[(rec["sport"], v)]:
                if other["fixture_key"]:
                    candidates.add(other["fixture_key"])
        if len(candidates) == 1:
            key = next(iter(candidates))
            groups[key].append(rec)
            rec["fixture_key"] = key
            rec["link_method"] = "unique_sport_scoped_legacy_id"
        elif len(candidates) > 1:
            ambiguous.append({"record_ref": rec["record_ref"], "sport": rec["sport"], "source_path": rec["source_path"], "legacy_ids": rec["legacy_ids"], "candidate_fixture_keys": sorted(candidates), "reason": "legacy ID resolves to multiple distinct fixtures"})
        else:
            unresolved.append({"record_ref": rec["record_ref"], "sport": rec["sport"], "source_path": rec["source_path"], "legacy_ids": rec["legacy_ids"], "home_team": rec["home_team"], "away_team": rec["away_team"], "kickoff_date": rec["kickoff_date"], "reason": "no exact fixture identity or unambiguous legacy-ID link"})

    matches = []
    for key, rows in sorted(groups.items()):
        rows = sorted(rows, key=lambda x: (x["record_type"], x["source_path"], x["source_line_or_item"]))
        id_values = defaultdict(set)
        for r in rows:
            for k, v in r["legacy_ids"].items():
                id_values[k].add(v)
        types = Counter(r["record_type"] for r in rows)
        markets = Counter(str(r["market"]) for r in rows if r["market"])
        false_elig = sum(1 for r in rows if r["production_calibration_eligible"] in ELIGIBILITY_FALSE)
        eligible_true = sum(1 for r in rows if r["production_calibration_eligible"] is True)
        has_pred = types["prediction"] > 0
        has_settle = types["settlement"] > 0
        has_result = types["result"] > 0
        has_odds = types["odds_snapshot"] > 0
        issues = []
        if len(id_values.get("match_id", set()) | id_values.get("match_number", set()) | id_values.get("match_code", set())) > 1:
            issues.append("multiple_legacy_match_ids")
        if false_elig:
            issues.append("contains_explicitly_ineligible_records")
        if not has_odds:
            issues.append("no_linked_odds_snapshot_record")
        if not has_result and not has_settle:
            issues.append("no_linked_result_or_settlement")
        matches.append({
            "fixture_key": key, "sport": rows[0]["sport"], "competition": rows[0]["competition"],
            "home_team": rows[0]["home_team"], "away_team": rows[0]["away_team"], "kickoff_date": rows[0]["kickoff_date"],
            "record_count": len(rows), "record_type_counts": dict(types), "market_counts": dict(markets),
            "legacy_ids_by_field": {k: sorted(v) for k, v in id_values.items()},
            "has_prediction": has_pred, "has_odds_snapshot": has_odds, "has_result": has_result,
            "has_settlement": has_settle, "explicitly_ineligible_record_count": false_elig,
            "explicitly_eligible_record_count": eligible_true, "issues": issues,
            "record_refs": [r["record_ref"] for r in rows],
        })

    # Same sport-scoped legacy ID pointing at multiple fixture keys is a hard collision.
    collisions = []
    for (sport, legacy_id), refs in sorted(id_index.items()):
        keys = sorted({r["fixture_key"] for r in refs if r["fixture_key"]})
        if len(keys) > 1:
            collisions.append({"sport": sport, "legacy_id": legacy_id, "fixture_keys": keys, "source_refs": sorted({r["source_path"] for r in refs})})

    summary = {"status": "INITIAL_NORMALIZATION_ONLY_NOT_TRAINING_READY", "source_payload_root": str(PAYLOAD.relative_to(ROOT)),
        "records_parsed": len(records), "parse_errors": len(parse_errors), "normalized_fixture_groups": len(matches),
        "unresolved_records": len(unresolved), "ambiguous_records": len(ambiguous), "legacy_id_collisions": len(collisions),
        "by_sport": {}}
    for sport in SPORT_DIRS:
        rs = [r for r in records if r["sport"] == sport]
        ms = [m for m in matches if m["sport"] == sport]
        summary["by_sport"][sport] = {
            "records": len(rs), "fixtures": len(ms),
            "record_types": dict(Counter(r["record_type"] for r in rs)),
            "fixtures_with_prediction": sum(m["has_prediction"] for m in ms),
            "fixtures_with_odds_snapshot": sum(m["has_odds_snapshot"] for m in ms),
            "fixtures_with_result": sum(m["has_result"] for m in ms),
            "fixtures_with_settlement": sum(m["has_settlement"] for m in ms),
            "fixtures_with_all_prediction_odds_and_result_or_settlement": sum(m["has_prediction"] and m["has_odds_snapshot"] and (m["has_result"] or m["has_settlement"]) for m in ms),
        }
    for name, data in (
        ("normalized_records.jsonl", records),
        ("normalized_matches.jsonl", matches),
        ("unresolved_records.jsonl", unresolved),
        ("ambiguous_links.jsonl", ambiguous),
        ("legacy_id_collisions.jsonl", collisions),
        ("parse_errors.jsonl", parse_errors),
    ):
        (OUT / name).write_text("".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in data), encoding="utf-8")
    (OUT / "normalization_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md = ["# Legacy match normalization report", "", f"Status: **{summary['status']}**", "",
          f"- Parsed records: {summary['records_parsed']}", f"- Exact-identity fixture groups: {summary['normalized_fixture_groups']}",
          f"- Unresolved records: {summary['unresolved_records']}", f"- Ambiguous links: {summary['ambiguous_records']}",
          f"- Legacy-ID collisions: {summary['legacy_id_collisions']}", f"- Parse errors: {summary['parse_errors']}", "",
          "| Sport | Records | Fixture groups | Prediction | Odds snapshots | Result | Settlement | Full coverage candidates |",
          "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for sport, d in summary["by_sport"].items():
        md.append(f"| {sport} | {d['records']} | {d['fixtures']} | {d['fixtures_with_prediction']} | {d['fixtures_with_odds_snapshot']} | {d['fixtures_with_result']} | {d['fixtures_with_settlement']} | {d['fixtures_with_all_prediction_odds_and_result_or_settlement']} |")
    md += ["", "This is a conservative structural join, not a model-training dataset. A fixture group is formed by exact sport + competition + home team + away team + kickoff date. Records lacking that identity are attached only when a sport-scoped legacy ID resolves to one unique fixture. Ambiguous or unresolved records are emitted separately. Explicitly ineligible records remain in the normalized archive and are not promoted.", ""]
    (OUT / "normalization_report.md").write_text("\n".join(md), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if parse_errors:
        raise SystemExit(f"{len(parse_errors)} source parse errors; inspect reports/data-integrity/parse_errors.jsonl")

if __name__ == "__main__":
    main()
