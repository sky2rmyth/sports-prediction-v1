#!/usr/bin/env python3
"""Build a conservative, reproducible match-level index from preserved legacy payloads."""
from __future__ import annotations
import argparse
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path("historical_archive/LEGACY_MIGRATION/payloads")
SPORTS = {
    "nba-quant-system-v10": "NBA",
    "cba-quant-system-v10": "CBA",
    "football-quant-system-v10": "FOOTBALL",
}
PRED = ("prediction", "predictions")
SETTLE = ("settlement", "settlements", "feedback")
RESULT = ("result", "results", "completed-games", "historical-results")
MARKET = ("market-history", "odds", "snapshot", "page-capture")
TRAIN = ("training/games", "completed-games-cache")

def norm(v):
    if v is None:
        return ""
    s = unicodedata.normalize("NFKC", str(v)).casefold()
    return re.sub(r"[\W_]+", "", s, flags=re.UNICODE)

def date_key(v):
    if not v:
        return ""
    s = str(v)
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt.date().isoformat()
    except ValueError:
        m = re.search(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})", s)
        if m:
            return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return ""

def first(d, keys):
    for k in keys:
        v = d.get(k)
        if v not in (None, ""):
            return v
    return None

def classify(path):
    p = path.as_posix().casefold()
    if "/data/training/" in p:
        return "training_feedback_or_game"
    if any(x in p for x in PRED):
        return "prediction"
    if any(x in p for x in SETTLE):
        return "settlement"
    if any(x in p for x in RESULT):
        return "result"
    if any(x in p for x in MARKET):
        return "market_snapshot"
    if any(x in p for x in TRAIN):
        return "historical_training_game"
    if "/matches.jsonl" in p or "/records/" in p:
        return "archive_match"
    return "other"

def walk_records(obj, pointer="$"):
    if isinstance(obj, dict):
        yield pointer, obj
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                yield from walk_records(v, pointer + "/" + str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            if isinstance(v, (dict, list)):
                yield from walk_records(v, pointer + "/" + str(i))

def parse_file(path):
    raw = path.read_text(encoding="utf-8-sig")
    if path.suffix == ".jsonl":
        for n, line in enumerate(raw.splitlines(), 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
                for ptr, row in walk_records(obj):
                    yield n, ptr, row, None
            except Exception as exc:
                yield n, "$", {}, str(exc)
    else:
        try:
            obj = json.loads(raw)
            for ptr, row in walk_records(obj):
                yield 1, ptr, row, None
        except Exception as exc:
            yield 1, "$", {}, str(exc)

def extract(sport, path, line, ptr, d):
    nested = []
    for k in ("identity", "teams", "fixture", "event", "match", "source", "final_score", "score", "prediction", "post_match"):
        if isinstance(d.get(k), dict):
            nested.append(d[k])
    def get(keys):
        v = first(d, keys)
        if v is not None:
            return v
        for nd in nested:
            v = first(nd, keys)
            if v is not None:
                return v
        return None
    home = get(("home_team", "home", "homeTeam"))
    away = get(("away_team", "away", "awayTeam"))
    if isinstance(home, dict):
        home = first(home, ("name", "team", "title"))
    if isinstance(away, dict):
        away = first(away, ("name", "team", "title"))
    comp = get(("competition", "league", "tournament"))
    kickoff = get(("event_time", "kickoff", "match_time", "date", "event_date", "kickoff_local"))
    event_id = get(("event_id", "source_match_id", "historical_event_id"))
    match_id = get(("match_id", "match_number", "canonical_id", "match_code", "archive_id"))
    prediction_id = get(("prediction_id",))
    snapshot_id = get(("snapshot_id",))
    market = get(("market",))
    status = get(("status", "decision", "prediction_status"))
    line_value = get(("line", "total_line", "raw_spread", "normalized_home_spread"))
    score = None
    hs = get(("home_score",))
    aws = get(("away_score",))
    if hs is not None and aws is not None:
        score = [hs, aws]
    elif isinstance(d.get("final_score"), dict):
        fs = d["final_score"]
        if fs.get("home") is not None and fs.get("away") is not None:
            score = [fs["home"], fs["away"]]
    return {
        "sport": sport,
        "record_type": classify(path),
        "source_path": path.as_posix(),
        "source_line": line,
        "json_pointer": ptr,
        "source_namespace": path.parts[3] if len(path.parts) > 3 else "unknown",
        "home_team": str(home) if home is not None else None,
        "away_team": str(away) if away is not None else None,
        "competition": str(comp) if comp is not None else None,
        "kickoff_date": date_key(kickoff),
        "kickoff_raw": str(kickoff) if kickoff is not None else None,
        "event_id": str(event_id) if event_id is not None else None,
        "legacy_match_id": str(match_id) if match_id is not None else None,
        "prediction_id": str(prediction_id) if prediction_id is not None else None,
        "snapshot_id": str(snapshot_id) if snapshot_id is not None else None,
        "market": str(market) if market is not None else None,
        "line": line_value,
        "status": str(status) if status is not None else None,
        "score": score,
        "production_calibration_eligible": d.get("production_calibration_eligible"),
        "training_role": d.get("training_role"),
        "simulation_executed": (d.get("simulation") or {}).get("executed") if isinstance(d.get("simulation"), dict) else None,
        "simulation_runs": (d.get("simulation") or {}).get("runs", (d.get("simulation") or {}).get("iterations")) if isinstance(d.get("simulation"), dict) else None,
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--out", type=Path, default=Path("reports/legacy-join"))
    args = ap.parse_args()
    records = {s: [] for s in SPORTS.values()}
    parse_errors = []
    file_counts = Counter()
    for folder, sport in SPORTS.items():
        base = args.root / folder
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in (".json", ".jsonl"):
                continue
            file_counts[sport] += 1
            try:
                for line, ptr, row, err in parse_file(path):
                    if err:
                        parse_errors.append({"sport": sport, "path": path.as_posix(), "line": line, "error": err})
                        continue
                    rec = extract(sport, path, line, ptr, row)
                    if rec["record_type"] != "other" or rec["home_team"] or rec["away_team"] or rec["event_id"] or rec["legacy_match_id"]:
                        records[sport].append(rec)
            except Exception as exc:
                parse_errors.append({"sport": sport, "path": path.as_posix(), "error": str(exc)})
    args.out.mkdir(parents=True, exist_ok=True)
    summary = {"status": "candidate_join_index_only_not_training_data", "file_counts": dict(file_counts), "parse_errors": len(parse_errors), "sports": {}}
    for sport, rows in records.items():
        groups = defaultdict(list)
        ungrouped = []
        for r in rows:
            h, a, day = norm(r["home_team"]), norm(r["away_team"]), r["kickoff_date"]
            if h and a and day:
                key = "fixture:" + "|".join((sport, norm(r["competition"]), day, h, a))
            elif h and a and r["event_id"]:
                key = "event_fixture:" + "|".join((sport, norm(r["competition"]), r["event_id"], h, a))
            elif r["event_id"] and r["source_namespace"]:
                key = "namespace_event:" + "|".join((sport, r["source_namespace"], r["event_id"]))
            elif r["legacy_match_id"] and r["source_namespace"]:
                key = "namespace_legacy_id:" + "|".join((sport, r["source_namespace"], r["legacy_match_id"]))
            else:
                ungrouped.append(r)
                continue
            groups[key].append(r)
        matches = []
        for key, members in sorted(groups.items()):
            types = Counter(x["record_type"] for x in members)
            markets = sorted({x["market"] for x in members if x["market"]})
            source_ids = sorted({x["event_id"] for x in members if x["event_id"]})
            legacy_ids = sorted({x["legacy_match_id"] for x in members if x["legacy_match_id"]})
            predictions = [x for x in members if x["record_type"] == "prediction"]
            settlements = [x for x in members if x["record_type"] == "settlement"]
            results = [x for x in members if x["record_type"] == "result"]
            market_rows = [x for x in members if x["record_type"] == "market_snapshot"]
            conflicts = []
            team_pairs = {(norm(x["home_team"]), norm(x["away_team"])) for x in members if x["home_team"] and x["away_team"]}
            dates = {x["kickoff_date"] for x in members if x["kickoff_date"]}
            if len(team_pairs) > 1:
                conflicts.append("conflicting_home_away_identity")
            if len(dates) > 1:
                conflicts.append("conflicting_kickoff_dates")
            if len(predictions) > 1:
                conflicts.append("multiple_prediction_revisions_or_market_rows_review_required")
            if not predictions:
                conflicts.append("no_prediction_record")
            if not settlements:
                conflicts.append("no_settlement_record")
            eligible = []
            for p in predictions:
                if p.get("production_calibration_eligible") is True and p.get("simulation_executed") is not False:
                    eligible.append(p)
            matches.append({
                "candidate_match_key": key,
                "sport": sport,
                "home_team": next((x["home_team"] for x in members if x["home_team"]), None),
                "away_team": next((x["away_team"] for x in members if x["away_team"]), None),
                "kickoff_dates": sorted(dates),
                "source_event_ids": source_ids,
                "legacy_match_ids": legacy_ids,
                "record_counts": dict(types),
                "markets_seen": markets,
                "prediction_count": len(predictions),
                "settlement_count": len(settlements),
                "result_record_count": len(results),
                "market_snapshot_record_count": len(market_rows),
                "candidate_training_prediction_count": len(eligible),
                "conflicts": conflicts,
                "sources": members,
            })
        out_matches = args.out / (sport.lower() + "_candidate_matches.jsonl")
        with out_matches.open("w", encoding="utf-8") as f:
            for row in matches:
                f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        out_unmatched = args.out / (sport.lower() + "_unmatched_records.jsonl")
        with out_unmatched.open("w", encoding="utf-8") as f:
            for row in ungrouped:
                f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        summary["sports"][sport] = {
            "parsed_record_objects": len(rows),
            "candidate_match_groups": len(matches),
            "unmatched_record_objects": len(ungrouped),
            "groups_with_predictions": sum(1 for x in matches if x["prediction_count"]),
            "groups_with_settlements": sum(1 for x in matches if x["settlement_count"]),
            "groups_with_results": sum(1 for x in matches if x["result_record_count"]),
            "groups_with_market_snapshots": sum(1 for x in matches if x["market_snapshot_record_count"]),
            "groups_with_conflicts": sum(1 for x in matches if x["conflicts"]),
            "candidate_training_prediction_records": sum(x["candidate_training_prediction_count"] for x in matches),
            "output": out_matches.as_posix(),
            "unmatched_output": out_unmatched.as_posix(),
        }
    (args.out / "parse_errors.json").write_text(json.dumps(parse_errors, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))

if __name__ == "__main__":
    main()
