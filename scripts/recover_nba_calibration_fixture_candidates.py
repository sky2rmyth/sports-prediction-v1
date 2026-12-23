#!/usr/bin/env python3
"""Recover research-only NBA fixture candidates by exact kickoff and 3-market settlement consistency."""
from __future__ import annotations
import json
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path("historical_archive/LEGACY_MIGRATION/payloads/nba-quant-system-v10/data/training")
CALIBRATION = BASE / "v11-calibration-input.jsonl"
GAME_FILES = [BASE / "games.jsonl", BASE / "completed-games-cache.jsonl"]
OUT = Path("reports/legacy-join/nba_calibration_fixture_candidates.json")
REPORT = Path("reports/legacy-join/NBA_CALIBRATION_FIXTURE_CANDIDATE_RECOVERY.md")

def read_jsonl(path):
    rows = []
    with path.open(encoding="utf-8-sig") as handle:
        for line_no, line in enumerate(handle, 1):
            if line.strip():
                rows.append((line_no, json.loads(line)))
    return rows

def settlement_matches(game, row):
    market = str(row.get("market") or "").casefold()
    selection = str(row.get("selection") or "").strip().upper()
    settlement = str(row.get("settlement") or "").strip().casefold()
    line = row.get("line")
    home, away = float(game["home_score"]), float(game["away_score"])
    target = True if settlement == "win" else False if settlement == "loss" else None
    if target is None:
        if settlement == "push":
            target = "push"
        else:
            return None
    if market == "moneyline" and selection in ("HOME", "AWAY"):
        won = home > away if selection == "HOME" else away > home
        return won is target
    if market == "spread" and selection in ("HOME", "AWAY") and line is not None:
        # Legacy calibration lines are home-team handicap values, not selected-side lines.
        home_margin_after_line = home - away + float(line)
        if home_margin_after_line == 0:
            return target == "push"
        won = home_margin_after_line > 0 if selection == "HOME" else home_margin_after_line < 0
        return won is target
    if market == "total" and selection in ("OVER", "UNDER") and line is not None:
        total = home + away
        if total == float(line):
            return target == "push"
        won = total > float(line) if selection == "OVER" else total < float(line)
        return won is target
    return None

def main():
    calibration = [row for _, row in read_jsonl(CALIBRATION)]
    games_by_time = defaultdict(dict)
    for path in GAME_FILES:
        for _, game in read_jsonl(path):
            kickoff = game.get("date") or game.get("event_time") or game.get("kickoff")
            if not kickoff or game.get("home_team") is None or game.get("away_team") is None:
                continue
            key = (game.get("game_id"), game.get("home_team"), game.get("away_team"), kickoff)
            games_by_time[kickoff][key] = game

    grouped = defaultdict(list)
    for row in calibration:
        grouped[str(row.get("event_id") or "")].append(row)

    counts = Counter()
    output = []
    for event_id, rows in sorted(grouped.items()):
        markets = {str(row.get("market") or "").casefold() for row in rows}
        complete = {"moneyline", "spread", "total"}.issubset(markets)
        counts["event_groups"] += 1
        counts["complete_three_market_groups" if complete else "incomplete_market_groups"] += 1
        kickoff = rows[0].get("event_time")
        candidates = list(games_by_time.get(kickoff, {}).values())
        consistent = []
        for game in candidates:
            checks = [settlement_matches(game, row) for row in rows]
            if all(check is True for check in checks):
                consistent.append(game)
        unique = {}
        for game in consistent:
            key = (game.get("game_id"), game.get("home_team"), game.get("away_team"), kickoff)
            unique[key] = game
        fixtures = list(unique.values())
        if len(fixtures) == 1:
            status = "unique_settlement_consistent_fixture_candidate"
            counts["unique_fixture_candidates"] += 1
            if complete:
                counts["complete_unique_fixture_candidates"] += 1
        elif len(fixtures) > 1:
            status = "ambiguous_multiple_fixture_candidates"
            counts["ambiguous_fixture_groups"] += 1
            if complete:
                counts["complete_ambiguous_fixture_groups"] += 1
        else:
            status = "no_consistent_fixture_candidate"
            counts["no_consistent_fixture_groups"] += 1
        output.append({
            "event_id": event_id,
            "event_time": kickoff,
            "markets_present": sorted(markets),
            "complete_three_market_set": complete,
            "candidate_status": status,
            "time_collision_candidate_count": len(candidates),
            "settlement_consistent_fixture_candidates": [{
                "game_id": game.get("game_id"),
                "home_team": game.get("home_team"),
                "away_team": game.get("away_team"),
                "home_score": game.get("home_score"),
                "away_score": game.get("away_score"),
            } for game in fixtures],
            "market_rows": rows,
            "source_event_id_mapping_verified": False,
            "production_calibration_eligible": False,
        })

    summary = {
        "schema_version": "nba_calibration_fixture_candidate_recovery_v1",
        "purpose": "research_candidate_identity_only_not_production_calibration",
        "input_rows": len(calibration),
        "unique_event_id_groups": len(grouped),
        "method": {
            "kickoff_join": "exact ISO timestamp",
            "settlement_cross_check": "all available markets for event_id",
            "spread_line_convention": "home_team_handicap",
            "production_promotion": "disabled",
        },
        "counts": dict(counts),
        "production_eligible_groups": 0,
        "candidate_groups": output,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# NBA legacy calibration fixture candidate recovery — 2026-12-23", "",
        "**Research-only identity candidates. No calibration rows are promoted to production.**", "",
        f"- Calibration rows: {len(calibration)}",
        f"- Event-ID groups: {len(grouped)}",
        f"- Complete moneyline/spread/total groups: {counts['complete_three_market_groups']}",
        f"- Unique settlement-consistent fixture candidates: {counts['unique_fixture_candidates']}",
        f"- Of those, complete three-market candidates: {counts['complete_unique_fixture_candidates']}",
        f"- Ambiguous groups with multiple fixture candidates: {counts['ambiguous_fixture_groups']}",
        f"- Groups with no settlement-consistent fixture candidate: {counts['no_consistent_fixture_groups']}",
        "- Production eligible: 0",
        "",
        "The cross-reference uses exact kickoff timestamps, then checks every available market settlement against archived final scores. Spread lines are interpreted as the home-team handicap, consistent with the archived calibration rows. This is a candidate-generation method, not proof that the provider event ID is mapped correctly. Competition/source identity, frozen pregame line, prediction timestamp, model version and out-of-sample provenance remain to be verified.",
        "",
        "Machine-readable candidates: nba_calibration_fixture_candidates.json.",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "candidate_groups"}, ensure_ascii=False, sort_keys=True))

if __name__ == "__main__":
    main()
