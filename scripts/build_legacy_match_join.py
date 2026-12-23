#!/usr/bin/env python3
"""Build a conservative, reproducible match-level index from preserved legacy payloads."""
from __future__ import annotations
import argparse
import json
import hashlib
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
PRED = ("prediction", "predictions", "recommendation")
SETTLE = ("settlement", "settlements", "feedback")
RESULT = ("result", "results", "completed-games", "historical-results")
MARKET = ("market-history", "odds", "snapshot", "page-capture")
TRAIN = ("training/games", "completed-games-cache")

def norm(v):
    if v is None:
        return ""
    s = unicodedata.normalize("NFKC", str(v)).casefold()
    return re.sub(r"[\W_]+", "", s, flags=re.UNICODE)

TEAM_ALIAS_GROUPS = [
    ["多伦多猛龙", "Toronto Raptors"],
    ["金州勇士", "Golden State Warriors"],
    ["波士顿凯尔特人", "Boston Celtics"],
    ["犹他爵士", "Utah Jazz"],
    ["明尼苏达森林狼", "Minnesota Timberwolves"],
    ["洛杉矶湖人", "Los Angeles Lakers"],
    ["孟菲斯灰熊", "Memphis Grizzlies"],
    ["休斯顿火箭", "Houston Rockets"],
    ["圣安东尼奥马刺", "San Antonio Spurs"],
    ["芝加哥公牛", "Chicago Bulls"],
    ["夏洛特黄蜂", "Charlotte Hornets"],
    ["波特兰开拓者", "Portland Trail Blazers"],
    ["亚特兰大老鹰", "Atlanta Hawks"],
    ["奥兰多魔术", "Orlando Magic"],
    ["达拉斯独行侠", "Dallas Mavericks"],
    ["丹佛掘金", "Denver Nuggets"],
    ["青岛国信制药", "青岛崂山啤酒", "青岛"],
    ["长白山恩都里", "吉林长白山恩都里"],
    ["南京同曦", "南京同曦宙光"],
    ["曼城", "Manchester City"],
    ["利物浦", "Liverpool"],
    ["托特纳姆热刺", "Tottenham Hotspur", "Spurs"],
    ["莱比锡", "RB Leipzig"],
    ["拜仁慕尼黑", "Bayern Munich"],
    ["勒沃库森", "Bayer Leverkusen"],
    ["法兰克福", "Eintracht Frankfurt"],
]
TEAM_ALIAS = {}
for group in TEAM_ALIAS_GROUPS:
    canonical = norm(group[0])
    for alias in group:
        TEAM_ALIAS[norm(alias)] = canonical

def team_key(value):
    n = norm(value)
    return TEAM_ALIAS.get(n, n)

def normalize_home_line(market, line, selection, home_team, away_team, line_convention="selected_side"):
    if line is None or line_convention != "selected_side" or market not in ("spread", "asian_handicap"):
        return line
    text = norm(selection)
    away = norm(away_team)
    home = norm(home_team)
    if text and ((away and away in text) or "away" in text):
        try:
            return -float(line)
        except (TypeError, ValueError):
            return line
    if text and ((home and home in text) or "home" in text):
        return line
    return line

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

def parse_aware_datetime(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else None

def verified_pre_kickoff(decision_at, kickoff_at):
    decision = parse_aware_datetime(decision_at)
    kickoff = parse_aware_datetime(kickoff_at)
    if decision is None or kickoff is None:
        return False
    return decision < kickoff

def normalize_selection_side(selection, market, home, away):
    text = team_key(selection)
    home_key, away_key = team_key(home), team_key(away)
    raw = str(selection or "").strip().upper()
    if market in ("total", "btts", "first_half_total"):
        if "OVER" in raw or "大" in raw:
            return "OVER"
        if "UNDER" in raw or "小" in raw:
            return "UNDER"
    if market in ("moneyline", "1x2"):
        if "DRAW" in raw or "平局" in raw or raw == "平":
            return "DRAW"
    if raw == "HOME" or raw.startswith("HOME ") or "主胜" in raw or (home_key and home_key in text):
        return "HOME"
    if raw == "AWAY" or raw.startswith("AWAY ") or "客胜" in raw or (away_key and away_key in text):
        return "AWAY"
    return None

def classify(path, row=None):
    if isinstance(row, dict):
        record_type = str(row.get("record_type") or "").casefold()
        if record_type == "post_match_training_only":
            return "training_feedback_or_game"
        if record_type == "post_match_result_only_excluded_from_training":
            return "result"
    p = path.as_posix().casefold()
    if "data/training/" in p:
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
        record_keys = {"home_team", "away_team", "event_id", "source_match_id", "historical_event_id", "match_id", "match_number", "match_code", "canonical_id", "prediction_id", "snapshot_id", "archive_id", "game_id"}
        parent_key = pointer.rsplit("/", 1)[-1]
        if parent_key not in ("identity", "post_match") and record_keys.intersection(obj.keys()):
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

def compare_market_lines(prediction_lines, settlement_lines):
    audit = {}
    conflicts = []
    def numeric(values):
        out = set()
        for value in values:
            try:
                out.add(float(value))
            except (TypeError, ValueError):
                continue
        return sorted(out)
    for market in sorted(set(prediction_lines) | set(settlement_lines)):
        p = numeric(prediction_lines.get(market, []))
        z = numeric(settlement_lines.get(market, []))
        matched = sorted(set(p).intersection(z))
        audit[market] = {"prediction_lines": p, "settlement_lines": z, "matched_lines": matched}
        if p and z and not matched:
            conflicts.append({"market": market, "prediction_lines": p, "settlement_lines": z, "reason": "no_exact_frozen_line_match"})
    return audit, conflicts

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
    legacy_ids = []
    for source in [d] + nested:
        for id_key in ("match_id", "match_number", "canonical_id", "match_code", "archive_id"):
            id_value = source.get(id_key)
            if id_value not in (None, ""):
                legacy_ids.append(str(id_value))
    prediction_id = get(("prediction_id",))
    snapshot_id = get(("snapshot_id",))
    market = get(("market", "primary_market"))
    decision_reason = get(("decision_reason",))
    status = get(("status", "decision", "prediction_status")) or ("BASELINE_HOLD" if "BASELINE_HOLD" in str(decision_reason) else None)
    line_value = get(("line", "total_line", "raw_spread", "normalized_home_spread", "normalized_line", "raw_line"))
    market_lines = []
    market_recommendations = []
    recommendations = d.get("recommendations")
    if isinstance(recommendations, list):
        for item in recommendations:
            if isinstance(item, dict) and item.get("market"):
                rec = {"market": str(item["market"]), "line": item.get("line"), "selection": item.get("selection"), "probability": item.get("probability", item.get("model_probability", item.get("estimated_cover_probability", item.get("probability_not_lose")))), "decision": item.get("decision"), "line_convention": "selected_side"}
                market_recommendations.append(rec)
                if rec["line"] is not None:
                    market_lines.append(rec)
    # Legacy one-row-per-match records often encode market probabilities in column names.
    if isinstance(d.get("primary_market"), str) and d.get("pick"):
        pick_text = str(d["pick"])
        match = re.search(r"([+-]?\d+(?:\.\d+)?)", pick_text)
        pick_line = float(match.group(1)) if match else None
        if pick_line is not None and d.get("away_team") and str(d["away_team"]) in pick_text:
            pick_line = -pick_line
        market_recommendations.append({
            "market": str(d["primary_market"]),
            "line": pick_line,
            "selection": pick_text,
            "probability": d.get("estimated_cover_probability", d.get("probability_not_lose")),
            "decision": d.get("decision", d.get("status")),
        })
        if pick_line is not None:
            market_lines.append(market_recommendations[-1])
    for key, value in d.items():
        m = re.fullmatch(r"(over|under)_(\d+)_?(\d+)?_probability", str(key), re.I)
        if m and isinstance(value, (int, float)):
            whole = m.group(2)
            frac = m.group(3) or ""
            total_line = float(whole + ("." + frac if frac else ""))
            market_recommendations.append({"market": "total", "line": total_line, "selection": m.group(1).upper(), "probability": value, "decision": status})
            market_lines.append(market_recommendations[-1])
    for side, key in (("HOME", "home_win_probability"), ("AWAY", "away_win_probability")):
        value = d.get(key)
        if isinstance(value, (int, float)):
            market_recommendations.append({"market": "moneyline", "line": None, "selection": side, "probability": value, "decision": status})
    for side, key in (("HOME", "home_cover_probability"), ("AWAY", "away_cover_probability")):
        value = d.get(key)
        if isinstance(value, (int, float)):
            market_recommendations.append({"market": "spread", "line": None, "selection": side, "probability": value, "decision": status})
    if line_value is None and d.get("pick"):
        match = re.search(r"([+-]?\d+(?:\.\d+)?)", str(d["pick"]))
        if match:
            line_value = float(match.group(1))
            pick_text = str(d["pick"])
            if d.get("away_team") and str(d["away_team"]) in pick_text:
                line_value = -line_value
    score = None
    hs = get(("home_score",))
    aws = get(("away_score",))
    if hs is not None and aws is not None:
        score = [hs, aws]
    elif isinstance(d.get("final_score"), dict):
        fs = d["final_score"]
        if fs.get("home") is not None and fs.get("away") is not None:
            score = [fs["home"], fs["away"]]
    prediction_payload = d.get("prediction") if isinstance(d.get("prediction"), dict) else {}
    simulation_payload = d.get("simulation") if isinstance(d.get("simulation"), dict) else prediction_payload.get("simulation", {})
    return {
        "sport": sport,
        "record_type": classify(path, d),
        "source_path": path.as_posix(),
        "source_line": line,
        "json_pointer": ptr,
        "source_namespace": (
            path.relative_to(ROOT).parts[0] if path.is_relative_to(ROOT) and path.relative_to(ROOT).parts
            else ("main-data-archive-" + path.parts[-2] if "archive" in path.parts and len(path.parts) >= 2
                  else ("canonical-prediction-archive-" + path.parts[-3] if "predictions" in path.parts and len(path.parts) >= 3
                        else (path.parts[3] if len(path.parts) > 3 else "unknown")))
        ),
        "home_team": str(home) if home is not None else None,
        "away_team": str(away) if away is not None else None,
        "home_team_key": team_key(home) if home is not None else "",
        "away_team_key": team_key(away) if away is not None else "",
        "competition": str(comp) if comp is not None else None,
        "kickoff_date": date_key(kickoff),
        "kickoff_raw": str(kickoff) if kickoff is not None else None,
        "decision_cutoff_at": get(("predicted_at", "created_at", "decision_at", "captured_at", "extracted_at")),
        "event_id": str(event_id) if event_id is not None else None,
        "legacy_match_id": str(match_id) if match_id is not None else None,
        "legacy_match_ids": sorted(set(legacy_ids)),
        "prediction_id": str(prediction_id) if prediction_id is not None else None,
        "snapshot_id": str(snapshot_id) if snapshot_id is not None else None,
        "market": str(market) if market is not None else None,
        "line": line_value,
        "line_convention": d.get("line_convention") or ("selected_side" if d.get("pick") else "normalized_home"),
        "market_lines": market_lines,
        "market_recommendations": market_recommendations,
        "probability": get(("model_probability", "probability", "estimated_cover_probability", "probability_not_lose")),
        "diagnostic_probability": get(("diagnostic_probability",)),
        "selection": get(("selection", "pick")),
        "status": str(status) if status is not None else None,
        "decision_reason": str(decision_reason) if decision_reason is not None else None,
        "score": score,
        "production_calibration_eligible": d.get("production_calibration_eligible"),
        "training_role": d.get("training_role"),
        "simulation_executed": simulation_payload.get("executed", bool(d.get("simulation_runs")) if d.get("simulation_runs") is not None else None),
        "simulation_runs": simulation_payload.get("runs", simulation_payload.get("iterations", d.get("simulation_runs"))),
        "odds": get(("odds",)),
        "market_probability": get(("market_probability",)),
        "edge": get(("edge",)),
        "expected_value": get(("expected_value",)),
        "model_version": get(("model_version",)),
        "model_name": get(("model_name",)),
        "predicted_at": get(("predicted_at",)),
        "company": get(("company", "bookmaker", "source_company")),
        "timing": get(("timing", "snapshot_type")),
        "direction_verified": d.get("direction_verified"),
        "home_odds": get(("home_odds", "opening_home_odds", "current_home_odds")),
        "away_odds": get(("away_odds", "opening_away_odds", "current_away_odds")),
        "over_odds": get(("over_odds", "opening_over_odds", "current_over_odds")),
        "under_odds": get(("under_odds", "opening_under_odds", "current_under_odds")),
    }

def parse_sqlite_records(path, sport):
    import sqlite3
    uri = "file:" + path.resolve().as_posix() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    role_map = {
        "page_snapshots": "market_snapshot",
        "market_observations": "market_snapshot",
        "historical_odds": "market_snapshot",
        "predictions": "prediction",
        "settlements": "settlement",
        "historical_results": "result",
        "historical_matches": "historical_training_game",
    }
    output = []
    try:
        tables = [x[0] for x in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        for table in tables:
            role = role_map.get(table)
            if not role:
                continue
            query = 'SELECT * FROM "' + table.replace('"', '""') + '"'
            for i, dbrow in enumerate(conn.execute(query), 1):
                row = dict(dbrow)
                if isinstance(row.get("prediction_json"), str):
                    try:
                        row["prediction"] = json.loads(row["prediction_json"])
                    except Exception:
                        pass
                rec = extract(sport, path, i, "$/" + table + "/" + str(i - 1), row)
                rec["record_type"] = role
                rec["line_convention"] = "normalized_home"
                rec["training_role"] = row.get("training_role") or "legacy_sqlite_archive"
                if "production_calibration_eligible" not in row:
                    rec["production_calibration_eligible"] = False
                rec["sqlite_table"] = table
                output.append(rec)
    finally:
        conn.close()
    return output

def infer_line_from_selection(market, selection, home_team, away_team):
    if market not in ("spread", "asian_handicap", "total") or not selection:
        return None
    match = re.search(r"([+-]?\d+(?:\.\d+)?)", str(selection))
    if not match:
        return None
    value = float(match.group(1))
    return normalize_home_line(market, value, selection, home_team, away_team, "selected_side")

def build_market_audit_rows(sport, group_key, members, predictions, settlements, results, legacy_ids, market_rows=None):
    market_rows = market_rows or []
    market_names = set()
    for item in members:
        if item["record_type"] in ("settlement", "market_snapshot") and item.get("market"):
            market_names.add(item["market"])
        if item["record_type"] == "prediction":
            if item.get("market") and item["market"] not in ("multi_market_pre_match", "pre_match_multi_market"):
                market_names.add(item["market"])
            market_names.update(x["market"] for x in item.get("market_recommendations", []))
    output = []
    home = next((x.get("home_team") for x in members if x.get("home_team")), None)
    away = next((x.get("away_team") for x in members if x.get("away_team")), None)
    for market in sorted(market_names):
        market_predictions = []
        market_settlements = [x for x in settlements if x.get("market") == market]
        market_settlement_row_count = len(market_settlements)
        for pred in predictions:
            if pred.get("market") == market:
                market_predictions.append({
                    "prediction_id": pred.get("prediction_id"),
                    "snapshot_id": pred.get("snapshot_id"),
                    "line": pred.get("line"),
                    "probability": pred.get("probability"),
                    "diagnostic_probability": pred.get("diagnostic_probability"),
                    "selection": pred.get("selection"),
                    "decision": pred.get("status"),
                    "decision_reason": pred.get("decision_reason"),
                    "production_calibration_eligible": pred.get("production_calibration_eligible"),
                    "simulation_executed": pred.get("simulation_executed"),
                    "simulation_runs": pred.get("simulation_runs"),
                    "odds": pred.get("odds"),
                    "market_probability": pred.get("market_probability"),
                    "edge": pred.get("edge"),
                    "expected_value": pred.get("expected_value"),
                    "model_version": pred.get("model_version"),
                    "predicted_at": pred.get("predicted_at"),
                    "decision_cutoff_at": pred.get("decision_cutoff_at"),
                    "kickoff_raw": pred.get("kickoff_raw"),
                    "source_path": pred.get("source_path"),
                })
            for rec in pred.get("market_recommendations", []):
                if rec["market"] == market:
                    rec_line = rec.get("line")
                    if rec_line is None:
                        rec_line = infer_line_from_selection(market, rec.get("selection"), home, away)
                    else:
                        rec_line = normalize_home_line(market, rec_line, rec.get("selection"), home, away, rec.get("line_convention", "selected_side"))
                    market_predictions.append({
                        "prediction_id": pred.get("prediction_id"),
                        "snapshot_id": pred.get("snapshot_id"),
                        "line": rec_line,
                        "probability": rec.get("probability"),
                        "diagnostic_probability": None,
                        "selection": rec.get("selection"),
                        "decision": rec.get("decision") or pred.get("status"),
                        "decision_reason": pred.get("decision_reason"),
                        "production_calibration_eligible": pred.get("production_calibration_eligible"),
                        "simulation_executed": pred.get("simulation_executed"),
                        "simulation_runs": pred.get("simulation_runs"),
                        "odds": pred.get("odds"),
                        "market_probability": pred.get("market_probability"),
                        "edge": pred.get("edge"),
                        "expected_value": pred.get("expected_value"),
                        "model_version": pred.get("model_version"),
                        "predicted_at": pred.get("predicted_at"),
                        "decision_cutoff_at": pred.get("decision_cutoff_at"),
                        "kickoff_raw": pred.get("kickoff_raw"),
                        "source_path": pred.get("source_path"),
                    })
        # Separate one model output from repeated bookmaker quote rows.
        unique_predictions = {}
        market_quotes = []
        for item in market_predictions:
            signature = (
                item.get("snapshot_id"), item.get("model_version"),
                item.get("line"), item.get("probability"), item.get("selection"),
                item.get("predicted_at"), item.get("decision_cutoff_at"), item.get("kickoff_raw"),
            )
            if signature not in unique_predictions:
                unique_predictions[signature] = {
                    "prediction_id": item.get("prediction_id"),
                    "prediction_ids": [item.get("prediction_id")] if item.get("prediction_id") else [],
                    "snapshot_id": item.get("snapshot_id"),
                    "model_version": item.get("model_version"),
                    "line": item.get("line"),
                    "probability": item.get("probability"),
                    "diagnostic_probability": item.get("diagnostic_probability"),
                    "selection": item.get("selection"),
                    "decision": item.get("decision"),
                    "decision_reason": item.get("decision_reason"),
                    "simulation_executed": item.get("simulation_executed"),
                    "simulation_runs": item.get("simulation_runs"),
                    "predicted_at": item.get("predicted_at"),
                    "decision_cutoff_at": item.get("decision_cutoff_at"),
                    "kickoff_raw": item.get("kickoff_raw"),
                    "source_paths": [item.get("source_path")] if item.get("source_path") else [],
                }
            else:
                if item.get("prediction_id") and item.get("prediction_id") not in unique_predictions[signature]["prediction_ids"]:
                    unique_predictions[signature]["prediction_ids"].append(item.get("prediction_id"))
                if item.get("source_path") and item.get("source_path") not in unique_predictions[signature]["source_paths"]:
                    unique_predictions[signature]["source_paths"].append(item.get("source_path"))
            if item.get("odds") is not None or item.get("market_probability") is not None:
                market_quotes.append({
                    "prediction_id": item.get("prediction_id"),
                    "odds": item.get("odds"),
                    "market_probability": item.get("market_probability"),
                    "edge": item.get("edge"),
                    "expected_value": item.get("expected_value"),
                    "source_path": item.get("source_path"),
                })
        unique_predictions = list(unique_predictions.values())
        market_predictions = unique_predictions
        settlement_dedup = {}
        for settled in market_settlements:
            score_key = tuple(settled.get("score") or [])
            settlement_signature = (
                settled.get("line"), settled.get("selection"),
                settled.get("status") or settled.get("outcome"), score_key,
            )
            if settlement_signature not in settlement_dedup:
                settlement_dedup[settlement_signature] = {
                    **settled,
                    "sources": list(settled.get("sources") or ([settled.get("source_path")] if settled.get("source_path") else [])),
                    "training_roles": list(settled.get("training_roles") or ([settled.get("training_role")] if settled.get("training_role") else [])),
                }
            else:
                current = settlement_dedup[settlement_signature]
                for source in settled.get("sources") or ([settled.get("source_path")] if settled.get("source_path") else []):
                    if source not in current["sources"]:
                        current["sources"].append(source)
                for role in settled.get("training_roles") or ([settled.get("training_role")] if settled.get("training_role") else []):
                    if role not in current["training_roles"]:
                        current["training_roles"].append(role)
        market_settlements = list(settlement_dedup.values())
        prediction_lines = [x["line"] for x in market_predictions if x.get("line") is not None]
        settlement_lines = [x["line"] for x in market_settlements if x.get("line") is not None]
        line_audit, line_conflicts = compare_market_lines({market: prediction_lines}, {market: settlement_lines})
        has_result = bool(results) or any(x.get("score") for x in market_settlements)
        has_probability = any(x.get("probability") is not None for x in market_predictions)
        production_eligible = any(x.get("production_calibration_eligible") is True for x in market_predictions)
        line_required = market not in ("moneyline", "1x2", "btts")
        pregame_probability_predictions = [
            x for x in market_predictions
            if x.get("probability") is not None
            and (not line_required or x.get("line") is not None)
            and verified_pre_kickoff(x.get("decision_cutoff_at"), x.get("kickoff_raw"))
        ]
        research_pairs = []
        for pred in pregame_probability_predictions:
            pred_side = normalize_selection_side(pred.get("selection"), market, home, away)
            if pred_side is None:
                continue
            for settled in market_settlements:
                settled_side = normalize_selection_side(settled.get("selection"), market, home, away)
                if settled_side != pred_side or not settled.get("score"):
                    continue
                if line_required:
                    if pred.get("line") is None or settled.get("line") is None:
                        continue
                    if abs(float(pred["line"]) - float(settled["line"])) > 1e-9:
                        continue
                research_pairs.append({
                    "prediction_id": pred.get("prediction_id"),
                    "model_version": pred.get("model_version"),
                    "selection_side": pred_side,
                    "probability": pred.get("probability"),
                    "line": pred.get("line"),
                    "decision_cutoff_at": pred.get("decision_cutoff_at"),
                    "kickoff_raw": pred.get("kickoff_raw"),
                    "settlement_outcome": settled.get("outcome") or settled.get("status"),
                    "score": settled.get("score"),
                    "settlement_sources": settled.get("sources"),
                    "prediction_sources": pred.get("source_paths", []),
                })
        research_line_matched = (not line_required) or bool(line_audit.get(market, {}).get("matched_lines"))
        research_evaluable = bool(research_pairs and has_result and not line_conflicts)
        research_quarantine_reasons = []
        if not has_probability:
            research_quarantine_reasons.append("no_model_probability_for_market")
        if not pregame_probability_predictions:
            research_quarantine_reasons.append("no_timezone_verified_pregame_probability")
        if line_required and not research_line_matched:
            research_quarantine_reasons.append("no_exact_prediction_settlement_line_match")
        if not market_settlements:
            research_quarantine_reasons.append("no_settlement")
        if not has_result:
            research_quarantine_reasons.append("no_verified_result")
        if line_conflicts:
            research_quarantine_reasons.append("market_line_conflict")
        if pregame_probability_predictions and market_settlements and has_result and not research_pairs:
            research_quarantine_reasons.append("no_selection_matched_verified_settlement")
        line_matched = (not line_required) or bool(line_audit.get(market, {}).get("matched_lines"))
        reasons = []
        if not market_predictions:
            reasons.append("no_market_specific_prediction")
        if not has_probability:
            reasons.append("no_model_probability_for_market")
        if not production_eligible:
            reasons.append("prediction_not_marked_production_calibration_eligible")
        if line_required and not prediction_lines:
            reasons.append("prediction_market_line_missing")
        if line_required and not settlement_lines:
            reasons.append("settlement_market_line_missing")
        if line_required and prediction_lines and settlement_lines and not line_matched:
            reasons.append("frozen_market_line_mismatch")
        if not market_settlements:
            reasons.append("no_settlement")
        if not has_result:
            reasons.append("no_verified_result")
        if any(x.get("simulation_executed") is False for x in market_predictions):
            reasons.append("simulation_not_executed")
        eligible = bool(market_predictions and has_probability and production_eligible and line_matched and market_settlements and has_result and not line_conflicts and not any(x.get("simulation_executed") is False for x in market_predictions))
        settlement_groups = {}
        for settlement in market_settlements:
            score_key = tuple(settlement.get("score") or [])
            signature = (settlement.get("line"), settlement.get("selection"), settlement.get("status"), score_key)
            if signature not in settlement_groups:
                settlement_groups[signature] = {
                    "line": settlement.get("line"),
                    "selection": settlement.get("selection"),
                    "outcome": settlement.get("status"),
                    "score": settlement.get("score"),
                    "production_calibration_eligible": settlement.get("production_calibration_eligible"),
                    "training_roles": [],
                    "sources": [],
                }
            for role in settlement.get("training_roles") or ([settlement.get("training_role")] if settlement.get("training_role") else []):
                if role and role not in settlement_groups[signature]["training_roles"]:
                    settlement_groups[signature]["training_roles"].append(role)
            for source in settlement.get("sources") or ([settlement.get("source_path")] if settlement.get("source_path") else []):
                if source and source not in settlement_groups[signature]["sources"]:
                    settlement_groups[signature]["sources"].append(source)
        unique_settlements = list(settlement_groups.values())
        output.append({
            "candidate_match_key": group_key,
            "sport": sport,
            "home_team": home,
            "away_team": away,
            "legacy_match_ids": legacy_ids,
            "market": market,
            "prediction_records": unique_predictions,
            "market_quotes": market_quotes,
            "market_observations": [{
                "snapshot_id": x.get("snapshot_id"),
                "company": x.get("company"),
                "timing": x.get("timing"),
                "line": x.get("line"),
                "odds": x.get("odds"),
                "home_odds": x.get("home_odds"),
                "away_odds": x.get("away_odds"),
                "over_odds": x.get("over_odds"),
                "under_odds": x.get("under_odds"),
                "direction_verified": x.get("direction_verified"),
                "source_path": x.get("source_path"),
            } for x in market_rows if x.get("market") == market],
            "market_quote_count": len(market_quotes),
            "settlement_records": unique_settlements,
            "settlement_row_count": market_settlement_row_count,
            "unique_settlement_count": len(unique_settlements),
            "duplicate_settlement_rows": market_settlement_row_count - len(unique_settlements),
            "line_audit": line_audit.get(market, {}),
            "line_conflicts": line_conflicts,
            "result_verified": has_result,
            "training_eligible": eligible,
            "quarantine_reasons": reasons,
            "research_evaluable": research_evaluable,
            "research_evaluable_prediction_count": len(pregame_probability_predictions),
            "research_evaluation_pairs": research_pairs,
            "research_quarantine_reasons": research_quarantine_reasons,
        })
    return output

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--out", type=Path, default=Path("reports/legacy-join"))
    args = ap.parse_args()
    records = {s: [] for s in SPORTS.values()}
    parse_errors = []
    file_counts = Counter()
    sqlite_file_counts = Counter()
    sqlite_record_counts = Counter()
    for folder, sport in SPORTS.items():
        base = args.root / folder
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix.lower() == ".sqlite3":
                sqlite_file_counts[sport] += 1
                try:
                    parsed = parse_sqlite_records(path, sport)
                    records[sport].extend(parsed)
                    sqlite_record_counts[sport] += len(parsed)
                except Exception as exc:
                    parse_errors.append({"sport": sport, "path": path.as_posix(), "error": "sqlite: " + str(exc)})
                continue
            if path.suffix.lower() not in (".json", ".jsonl"):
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
    # Enrich ID-only prediction rows from a unique team identity captured under the same snapshot.
    for sport, rows in records.items():
        by_snapshot = defaultdict(set)
        for row in rows:
            if row.get("snapshot_id") and row.get("home_team") and row.get("away_team"):
                by_snapshot[row["snapshot_id"]].add((row["home_team"], row["away_team"], row.get("competition"), row.get("kickoff_date"), row.get("event_id")))
        for row in rows:
            if row.get("snapshot_id") and (not row.get("home_team") or not row.get("away_team")):
                candidates = by_snapshot.get(row["snapshot_id"], set())
                if len(candidates) == 1:
                    home, away, comp, day, event_id = next(iter(candidates))
                    row["home_team"], row["away_team"] = home, away
                    row["competition"] = row.get("competition") or comp
                    row["kickoff_date"] = row.get("kickoff_date") or day or ""
                    row["event_id"] = row.get("event_id") or event_id
    # Include canonical match archives stored beside the quant-system folders.
    # These are separate provenance namespaces and must not be dropped from joins.
    for sport in SPORTS.values():
        slug = sport.lower()
        archive_roots = [
            args.root / "data" / "archive" / slug,
            args.root.parent.parent / "predictions" / sport,
        ]
        for archive_root in archive_roots:
            if not archive_root.exists():
                continue
            for path in sorted(archive_root.rglob("*")):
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

    # Include separately preserved branch snapshots; keep their source branch in source_path/namespace.
    branch_root = args.root.parent / "branch_payloads"
    branch_file_counts = Counter()
    if branch_root.exists():
        for path in sorted(branch_root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in (".json", ".jsonl"):
                continue
            low = path.as_posix().casefold()
            if "/data/archive/cba/" in low or "/data/cba/" in low or "/cba-quant-system-v10/data/" in low:
                sport = "CBA"
            elif "/data/archive/football/" in low or "/data/football/" in low or "/football-quant-system-v10/data/" in low:
                sport = "FOOTBALL"
            elif "/data/archive/nba/" in low or "/data/nba/" in low or "/nba-quant-system-v10/data/" in low:
                sport = "NBA"
            else:
                continue
            branch_file_counts[sport] += 1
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
    # Enrich records missing team names only when a unique, sport-local identity is available.
    for sport, rows in records.items():
        by_snapshot = defaultdict(dict)
        by_legacy_id = defaultdict(dict)
        by_prediction_id = defaultdict(dict)
        for row in rows:
            if not row.get("home_team") or not row.get("away_team"):
                continue
            pair = (team_key(row["home_team"]), team_key(row["away_team"]))
            candidate = (row["home_team"], row["away_team"], row.get("competition"), row.get("kickoff_date"), row.get("event_id"))
            if row.get("snapshot_id"):
                by_snapshot[row["snapshot_id"]].setdefault(pair, candidate)
            for legacy_id in (row.get("legacy_match_ids") or ([row["legacy_match_id"]] if row.get("legacy_match_id") else [])):
                by_legacy_id[norm(legacy_id)].setdefault(pair, candidate)
            if row.get("prediction_id"):
                by_prediction_id[norm(row["prediction_id"])].setdefault(pair, candidate)
        for row in rows:
            if row.get("home_team") and row.get("away_team"):
                continue
            candidates = {}
            if row.get("snapshot_id"):
                candidates.update(by_snapshot.get(row["snapshot_id"], {}))
            for legacy_id in (row.get("legacy_match_ids") or ([row["legacy_match_id"]] if row.get("legacy_match_id") else [])):
                candidates.update(by_legacy_id.get(norm(legacy_id), {}))
            if row.get("prediction_id"):
                candidates.update(by_prediction_id.get(norm(row["prediction_id"]), {}))
            if len(candidates) == 1:
                home, away, comp, day, event_id = next(iter(candidates.values()))
                row["home_team"], row["away_team"] = home, away
                row["home_team_key"], row["away_team_key"] = team_key(home), team_key(away)
                row["competition"] = row.get("competition") or comp
                row["kickoff_date"] = row.get("kickoff_date") or day or ""
                row["event_id"] = row.get("event_id") or event_id
        for row in rows:
            if row.get("market") and row.get("line") is not None:
                row["line"] = normalize_home_line(row["market"], row["line"], row.get("selection"), row.get("home_team"), row.get("away_team"), row.get("line_convention", "normalized_home"))
            for item in row.get("market_lines", []):
                item["line"] = normalize_home_line(item.get("market"), item.get("line"), item.get("selection"), row.get("home_team"), row.get("away_team"), item.get("line_convention", "selected_side"))
            for item in row.get("market_recommendations", []):
                item["line"] = normalize_home_line(item.get("market"), item.get("line"), item.get("selection"), row.get("home_team"), row.get("away_team"))
    args.out.mkdir(parents=True, exist_ok=True)
    summary = {"status": "candidate_join_index_only_not_training_data", "file_counts": dict(file_counts), "sqlite_file_counts": dict(sqlite_file_counts), "sqlite_record_counts": dict(sqlite_record_counts), "branch_snapshot_file_counts": dict(branch_file_counts), "parse_errors": len(parse_errors), "sports": {}}
    all_market_audit_rows = []
    for sport, rows in records.items():
        market_audit_rows = []
        # Union records only when a shared, sport-scoped key is supported by team orientation.
        parent = list(range(len(rows)))
        rank = [0] * len(rows)
        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        def union(a, b):
            ra, rb = find(a), find(b)
            if ra == rb:
                return
            if rank[ra] < rank[rb]:
                ra, rb = rb, ra
            parent[rb] = ra
            if rank[ra] == rank[rb]:
                rank[ra] += 1
        seen = {}
        for i, r in enumerate(rows):
            h, aw = r.get("home_team_key") or team_key(r["home_team"]), r.get("away_team_key") or team_key(r["away_team"])
            if not h or not aw:
                continue
            pair = h + "|" + aw
            keys = []
            if r["kickoff_date"]:
                keys.append("fixture|" + norm(r["competition"]) + "|" + r["kickoff_date"] + "|" + pair)
            for legacy_id in (r.get("legacy_match_ids") or ([r["legacy_match_id"]] if r["legacy_match_id"] else [])):
                keys.append("matchid|" + pair + "|" + norm(legacy_id))
            if r["prediction_id"]:
                keys.append("prediction|" + pair + "|" + norm(r["prediction_id"]))
            if r["snapshot_id"]:
                keys.append("snapshot|" + pair + "|" + norm(r["snapshot_id"]))
            if r["event_id"] and not str(r["event_id"]).startswith(("prediction:", "settlement:")):
                keys.append("event|" + pair + "|" + norm(r["event_id"]))
            for key in keys:
                if key in seen:
                    union(i, seen[key])
                else:
                    seen[key] = i
        grouped = defaultdict(list)
        ungrouped = []
        for i, r in enumerate(rows):
            if not r["home_team"] or not r["away_team"]:
                ungrouped.append(r)
            else:
                grouped[find(i)].append(r)
        matches = []
        for _, members in sorted(grouped.items(), key=lambda kv: min(x["source_path"] + str(x["source_line"]) for x in kv[1])):
            types = Counter(x["record_type"] for x in members)
            markets = sorted({x["market"] for x in members if x["market"]})
            prediction_lines = defaultdict(list)
            settlement_lines = defaultdict(list)
            for item in members:
                if item["record_type"] == "prediction":
                    if item.get("market") and item.get("line") is not None:
                        prediction_lines[item["market"]].append(item["line"])
                    for ml in item.get("market_lines", []):
                        prediction_lines[ml["market"]].append(ml["line"])
                elif item["record_type"] == "settlement" and item.get("market") and item.get("line") is not None:
                    settlement_lines[item["market"]].append(item["line"])
            line_audit, line_conflicts = compare_market_lines(prediction_lines, settlement_lines)
            source_ids = sorted({x["event_id"] for x in members if x["event_id"]})
            legacy_ids = sorted({v for x in members for v in (x.get("legacy_match_ids") or ([x["legacy_match_id"]] if x["legacy_match_id"] else []))})
            predictions = [x for x in members if x["record_type"] == "prediction"]
            settlements = [x for x in members if x["record_type"] == "settlement"]
            results = [x for x in members if x["record_type"] == "result"]
            market_rows = [x for x in members if x["record_type"] == "market_snapshot"]
            # Propagate a fixture kickoff from the linked page snapshot and a
            # decision cutoff from its linked snapshot only when the identity is unique.
            kickoff_candidates = [
                (x.get("kickoff_raw"), parse_aware_datetime(x.get("kickoff_raw")))
                for x in members
                if x.get("kickoff_raw") and x.get("record_type") != "training_feedback_or_game"
            ]
            kickoff_instants = {dt.timestamp() for _, dt in kickoff_candidates if dt is not None}
            group_kickoff_raw = (
                next(raw for raw, dt in kickoff_candidates if dt is not None)
                if len(kickoff_instants) == 1 else None
            )
            snapshot_cutoffs = {
                x.get("snapshot_id"): x.get("decision_cutoff_at")
                for x in market_rows if x.get("snapshot_id") and x.get("decision_cutoff_at")
            }
            for pred in predictions:
                if not pred.get("kickoff_raw") and group_kickoff_raw:
                    pred["kickoff_raw"] = group_kickoff_raw
                if not pred.get("decision_cutoff_at") and pred.get("snapshot_id") in snapshot_cutoffs:
                    pred["decision_cutoff_at"] = snapshot_cutoffs[pred["snapshot_id"]]
            team_pairs = {(x.get("home_team_key") or team_key(x["home_team"]), x.get("away_team_key") or team_key(x["away_team"])) for x in members if x["home_team"] and x["away_team"]}
            dates = {x["kickoff_date"] for x in members if x["kickoff_date"]}
            conflicts = []
            if len(team_pairs) > 1:
                conflicts.append("conflicting_home_away_identity")
            if len(dates) > 1:
                conflicts.append("conflicting_kickoff_dates")
            gaps = []
            if not predictions:
                gaps.append("no_prediction_record")
            if not settlements:
                gaps.append("no_settlement_record")
            if not results and not any(x["score"] for x in members):
                gaps.append("no_verified_result_or_score_record")
            if not market_rows and not any(x["line"] is not None for x in members):
                gaps.append("no_market_line_record")
            eligible = []
            for p in predictions:
                if p.get("production_calibration_eligible") is True and p.get("probability") is not None and p.get("simulation_executed") is not False:
                    eligible.append(p)
            # Stable group key is a digest of the sorted source references, not a betting-match ID.
            refs = sorted({x["source_path"] + "#" + str(x["source_line"]) + x["json_pointer"] for x in members})
            group_key = sport + ":" + hashlib.sha256("|".join(refs).encode("utf-8")).hexdigest()[:16]
            market_audit_rows.extend(build_market_audit_rows(sport, group_key, members, predictions, settlements, results, legacy_ids, market_rows))
            matches.append({
                "candidate_match_key": group_key,
                "sport": sport,
                "home_team": next((x["home_team"] for x in members if x["home_team"]), None),
                "away_team": next((x["away_team"] for x in members if x["away_team"]), None),
                "kickoff_dates": sorted(dates),
                "source_event_ids": source_ids,
                "legacy_match_ids": legacy_ids,
                "record_counts": dict(types),
                "markets_seen": markets,
                "market_line_audit": line_audit,
                "market_line_conflicts": line_conflicts,
                "prediction_count": len(predictions),
                "settlement_count": len(settlements),
                "result_record_count": len(results),
                "market_snapshot_record_count": len(market_rows),
                "candidate_training_prediction_count": len(eligible),
                "identity_conflicts": conflicts,
                "coverage_gaps": gaps,
                "sources": members,
            })
        out_matches = args.out / (sport.lower() + "_candidate_matches.jsonl")
        with out_matches.open("w", encoding="utf-8") as f:
            for row in matches:
                f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        all_market_audit_rows.extend(market_audit_rows)
        out_market_audit = args.out / (sport.lower() + "_market_audit.jsonl")
        with out_market_audit.open("w", encoding="utf-8") as f:
            for row in market_audit_rows:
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
            "groups_with_identity_conflicts": sum(1 for x in matches if x["identity_conflicts"]),
            "groups_with_prediction_and_settlement": sum(1 for x in matches if x["prediction_count"] and x["settlement_count"]),
            "groups_with_prediction_settlement_and_result": sum(1 for x in matches if x["prediction_count"] and x["settlement_count"] and (x["result_record_count"] or any(y["score"] for y in x["sources"]))),
            "candidate_training_prediction_records": sum(x["candidate_training_prediction_count"] for x in matches),
            "market_audit_rows": len(market_audit_rows),
            "market_observation_records": sum(1 for x in rows if x["record_type"] == "market_snapshot"),
            "market_observations_direction_verified_true": sum(1 for x in rows if x["record_type"] == "market_snapshot" and x.get("direction_verified") is True),
            "market_observations_direction_verified_false": sum(1 for x in rows if x["record_type"] == "market_snapshot" and x.get("direction_verified") is False),
            "market_observations_direction_unverified_or_missing": sum(1 for x in rows if x["record_type"] == "market_snapshot" and x.get("direction_verified") not in (True, False)),
            "market_training_eligible_rows": sum(1 for x in market_audit_rows if x["training_eligible"]),
            "market_research_evaluable_rows": sum(1 for x in market_audit_rows if x.get("research_evaluable")),
            "market_research_quarantined_rows": sum(1 for x in market_audit_rows if not x.get("research_evaluable")),
            "market_quarantined_rows": sum(1 for x in market_audit_rows if not x["training_eligible"]),
            "market_line_conflict_rows": sum(1 for x in market_audit_rows if x["line_conflicts"]),
            "market_audit_output": out_market_audit.as_posix(),
            "output": out_matches.as_posix(),
            "unmatched_output": out_unmatched.as_posix(),
        }
    # Export only exact, pre-kickoff probability/side/line-to-settlement pairs for forensic review.
    # This export is deliberately quarantined: it never becomes a training/calibration input.
    research_pairs = []
    for audit in all_market_audit_rows:
        for pair in audit.get("research_evaluation_pairs", []):
            predictions = audit.get("prediction_records", [])
            matching = next((p for p in predictions
                if pair.get("prediction_id") in (p.get("prediction_ids") or [p.get("prediction_id")])
                and p.get("probability") == pair.get("probability")
                and normalize_selection_side(p.get("selection"), audit.get("market"), audit.get("home_team"), audit.get("away_team")) == pair.get("selection_side")), None)
            if matching is None:
                matching = next((p for p in predictions
                    if pair.get("prediction_id") in (p.get("prediction_ids") or [p.get("prediction_id")])), {})
            research_pairs.append({
                "schema_version": "research_pair_v1",
                "sport": audit.get("sport"),
                "candidate_match_key": audit.get("candidate_match_key"),
                "home_team": audit.get("home_team"),
                "away_team": audit.get("away_team"),
                "market": audit.get("market"),
                "prediction_id": pair.get("prediction_id"),
                "model_version": pair.get("model_version") or matching.get("model_version"),
                "selection": pair.get("selection_side"),
                "probability": pair.get("probability"),
                "line": pair.get("line"),
                "decision_cutoff_at": pair.get("decision_cutoff_at"),
                "kickoff_at": pair.get("kickoff_raw"),
                "final_score": {"home": (pair.get("score") or [None, None])[0], "away": (pair.get("score") or [None, None])[1]},
                "settlement_outcome": pair.get("settlement_outcome"),
                "prediction_source_paths": pair.get("prediction_sources", []),
                "settlement_source_paths": pair.get("settlement_sources", []),
                "market_observations": audit.get("market_observations", []),
                "research_evaluable": True,
                "production_calibration_eligible": False,
                "model_training_eligible": False,
                "status": "QUARANTINED_RESEARCH_ONLY",
                "quarantine_reason": "Recovered exploratory/recommendation evaluation pair; not explicitly production-calibration eligible. Use only for forensic review, never model fitting or performance claims.",
            })
    research_pairs.sort(key=lambda x: (x.get("sport") or "", x.get("market") or "", x.get("prediction_id") or ""))
    research_summary = {
        "schema_version": "research_pair_summary_v1",
        "generated_from": "reports/legacy-join/*_market_audit.jsonl",
        "production_training_eligible": 0,
        "production_calibration_eligible": 0,
        "total_pairs": len(research_pairs),
        "by_sport": {},
        "by_market": {},
        "outcomes": {},
        "warning": "Research-only recovered evaluation pairs are not independent verified production trials. No hit-rate, calibration, or model promotion claim is authorized.",
    }
    for pair in research_pairs:
        sport = pair.get("sport") or "UNKNOWN"
        market = pair.get("market") or "UNKNOWN"
        research_summary["by_sport"].setdefault(sport, {"pairs": 0, "training_eligible": 0, "calibration_eligible": 0})["pairs"] += 1
        research_summary["by_market"].setdefault(market, {"pairs": 0})["pairs"] += 1
        outcome = str(pair.get("settlement_outcome") or "unknown")
        research_summary["outcomes"][outcome] = research_summary["outcomes"].get(outcome, 0) + 1
    with (args.out / "research_only_market_pairs.jsonl").open("w", encoding="utf-8") as f:
        for pair in research_pairs:
            f.write(json.dumps(pair, ensure_ascii=False, sort_keys=True) + "\\n")
    (args.out / "research_only_market_pairs_summary.json").write_text(json.dumps(research_summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.out / "parse_errors.json").write_text(json.dumps(parse_errors, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))

if __name__ == "__main__":
    main()
