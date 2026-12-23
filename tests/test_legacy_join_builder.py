import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "build_legacy_match_join.py"
SPEC = importlib.util.spec_from_file_location("legacy_join", MODULE_PATH)
legacy_join = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(legacy_join)


def test_training_feedback_is_not_misclassified_as_settlement():
    assert legacy_join.classify(Path("data/training/analysis-feedback-2026-12-18.jsonl")) == "training_feedback_or_game"
    assert legacy_join.classify(Path("data/history/settlement-ledger.jsonl")) == "settlement"


def test_date_key_normalizes_timezone_aware_timestamp():
    assert legacy_join.date_key("2026-12-19T19:35:00+08:00") == "2026-12-19"


def test_extract_preserves_all_match_id_aliases():
    row = legacy_join.extract(
        "CBA",
        Path("historical_archive/LEGACY_MIGRATION/payloads/data/archive/cba/matches.jsonl"),
        1,
        "$",
        {
            "match_id": "743761",
            "match_code": "CBA-00000002",
            "home_team": "山东高速",
            "away_team": "广州智都集团",
            "match_time": "2026-12-18T19:35:00+08:00",
        },
    )
    assert row["legacy_match_id"] == "743761"
    assert set(row["legacy_match_ids"]) == {"743761", "CBA-00000002"}
    assert row["kickoff_date"] == "2026-12-18"


def test_prediction_record_without_teams_can_be_enriched_by_snapshot():
    records = [
        {
            "snapshot_id": "snap-1",
            "home_team": "Toronto Raptors",
            "away_team": "Golden State Warriors",
            "competition": "NBA",
            "kickoff_date": "2026-12-19",
            "event_id": "728433",
        },
        {
            "snapshot_id": "snap-1",
            "home_team": None,
            "away_team": None,
            "competition": None,
            "kickoff_date": "",
            "event_id": "728433:spread",
        },
    ]
    from collections import defaultdict
    by_snapshot = defaultdict(set)
    for row in records:
        if row.get("snapshot_id") and row.get("home_team") and row.get("away_team"):
            by_snapshot[row["snapshot_id"]].add((row["home_team"], row["away_team"], row.get("competition"), row.get("kickoff_date"), row.get("event_id")))
    row = records[1]
    candidates = by_snapshot[row["snapshot_id"]]
    assert len(candidates) == 1
    home, away, comp, day, event_id = next(iter(candidates))
    row["home_team"], row["away_team"] = home, away
    row["competition"] = row.get("competition") or comp
    row["kickoff_date"] = row.get("kickoff_date") or day or ""
    row["event_id"] = row.get("event_id") or event_id
    assert row["home_team"] == "Toronto Raptors"
    assert row["away_team"] == "Golden State Warriors"


def test_walk_records_ignores_nested_simulation_noise_but_keeps_fixture_rows():
    obj = {
        "event_id": "game-1",
        "home_team": "Home",
        "away_team": "Away",
        "simulation": {"runs": 10000, "diagnostic_probabilities": {"over": 0.5}},
        "results": [{"match_id": "game-1", "home_team": "Home", "away_team": "Away"}],
    }
    rows = list(legacy_join.walk_records(obj))
    pointers = [pointer for pointer, _ in rows]
    assert "$" in pointers
    assert "$/results/0" in pointers
    assert "$/simulation" not in pointers


def test_known_chinese_english_team_aliases_normalize_identically():
    assert legacy_join.team_key("多伦多猛龙") == legacy_join.team_key("Toronto Raptors")
    assert legacy_join.team_key("金州勇士") == legacy_join.team_key("Golden State Warriors")
    assert legacy_join.team_key("青岛国信制药") == legacy_join.team_key("青岛崂山啤酒")


def test_match_code_enriches_id_only_prediction_and_links_settlement(tmp_path, monkeypatch):
    root = tmp_path / "payloads"
    base = root / "nba-quant-system-v10" / "data" / "archive" / "nba"
    base.mkdir(parents=True)
    (base / "matches.jsonl").write_text(json.dumps({
        "match_code": "NBA-0001",
        "sport": "NBA",
        "home_team": "Toronto Raptors",
        "away_team": "Golden State Warriors",
        "kickoff_local": "2026-12-19 09:00",
    }) + "\n", encoding="utf-8")
    (base / "predictions.jsonl").write_text(json.dumps({
        "match_code": "NBA-0001",
        "prediction_id": "pred-1",
        "sport": "NBA",
        "prediction_status": "exploratory",
    }) + "\n", encoding="utf-8")
    (root / "nba-quant-system-v10" / "data" / "history").mkdir(parents=True)
    (root / "nba-quant-system-v10" / "data" / "history" / "settlement-ledger.jsonl").write_text(json.dumps({
        "match_id": "NBA-0001",
        "prediction_id": "pred-1",
        "home_team": "多伦多猛龙",
        "away_team": "金州勇士",
        "market": "spread",
        "status": "win",
        "production_calibration_eligible": False,
    }) + "\n", encoding="utf-8")
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["build_legacy_match_join.py", "--root", str(root), "--out", str(out)])
    legacy_join.main()
    groups = [json.loads(line) for line in (out / "nba_candidate_matches.jsonl").read_text(encoding="utf-8").splitlines()]
    linked = [g for g in groups if g["prediction_count"] and g["settlement_count"]]
    assert len(linked) == 1
    assert linked[0]["legacy_match_ids"] == ["NBA-0001"]


def test_market_line_audit_flags_reversed_basketball_handicap():
    audit, conflicts = legacy_join.compare_market_lines(
        {"spread": [12.5], "total": [223.5]},
        {"spread": [-12.5], "total": [223.5]},
    )
    assert audit["total"]["matched_lines"] == [223.5]
    assert len(conflicts) == 1
    assert conflicts[0]["market"] == "spread"


def test_market_line_audit_ignores_unparseable_source_text():
    audit, conflicts = legacy_join.compare_market_lines(
        {"asian_handicap": ["*平/半", 0.25]},
        {"asian_handicap": [0.25]},
    )
    assert audit["asian_handicap"]["matched_lines"] == [0.25]
    assert conflicts == []


def test_market_audit_quarantines_nonproduction_prediction_even_when_settled():
    prediction = {
        "record_type": "prediction", "market": "spread", "line": -3.5,
        "probability": 0.61, "production_calibration_eligible": False,
        "simulation_executed": False, "source_path": "pred.json",
        "prediction_id": "p1", "status": "NO_BET",
    }
    settlement = {
        "record_type": "settlement", "market": "spread", "line": -3.5,
        "status": "win", "score": [110, 105], "training_role": "recovered_feedback_sample",
        "production_calibration_eligible": False, "source_path": "settle.json",
    }
    rows = legacy_join.build_market_audit_rows(
        "NBA", "NBA:test", [prediction, settlement], [prediction], [settlement],
        [{"record_type": "result"}], ["NBA-1"]
    )
    assert len(rows) == 1
    assert rows[0]["training_eligible"] is False
    assert "prediction_not_marked_production_calibration_eligible" in rows[0]["quarantine_reasons"]
    assert "simulation_not_executed" in rows[0]["quarantine_reasons"]


def test_cba_archive_recommendation_normalizes_away_handicap_to_home_line():
    row = legacy_join.extract(
        "CBA", Path("data/archive/cba/recommendations.jsonl"), 1, "$",
        {
            "match_code": "CBA-00000002",
            "primary_market": "spread",
            "pick": "广州智都集团 +8.5",
            "estimated_cover_probability": 0.5954933,
        },
    )
    rec = row["market_recommendations"][0]
    assert rec["market"] == "spread"
    assert rec["line"] == 8.5
    assert legacy_join.normalize_home_line("spread", rec["line"], rec["selection"], "山东高速", "广州智都集团") == -8.5


def test_cba_probability_columns_become_market_specific_records():
    row = legacy_join.extract(
        "CBA", Path("data/archive/cba/predictions.jsonl"), 1, "$",
        {
            "match_code": "CBA-00000002",
            "home_win_probability": 0.66972,
            "away_win_probability": 0.33028,
            "home_cover_probability": 0.4045067,
            "away_cover_probability": 0.5954933,
            "over_182_5_probability": 0.50993,
            "under_182_5_probability": 0.49007,
        },
    )
    markets = {(x["market"], x["selection"], x["line"]) for x in row["market_recommendations"]}
    assert ("moneyline", "HOME", None) in markets
    assert ("spread", "AWAY", None) in markets
    assert ("total", "OVER", 182.5) in markets


def test_sqlite_prediction_archive_parser_reads_predictions_and_snapshots(tmp_path):
    db = tmp_path / "archive.sqlite3"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE page_snapshots (snapshot_id TEXT, sport TEXT, competition TEXT, event_id TEXT, event_time TEXT, home_team TEXT, away_team TEXT)")
    conn.execute("CREATE TABLE predictions (prediction_id TEXT, snapshot_id TEXT, sport TEXT, market TEXT, selection TEXT, line REAL, odds REAL, model_probability REAL, decision TEXT, simulation_runs INTEGER)")
    conn.execute("INSERT INTO page_snapshots VALUES ('s1','nba','NBA','728438','2026-12-20T07:00:00+08:00','Charlotte Hornets','Portland Trail Blazers')")
    conn.execute("INSERT INTO predictions VALUES ('p1','s1','nba','spread','AWAY',-3.5,1.91,0.57,'NO_BET',200000)")
    conn.commit()
    conn.close()
    rows = legacy_join.parse_sqlite_records(db, "NBA")
    snap = next(x for x in rows if x["record_type"] == "market_snapshot")
    pred = next(x for x in rows if x["record_type"] == "prediction")
    assert snap["event_id"] == "728438"
    assert pred["snapshot_id"] == "s1"
    assert pred["probability"] == 0.57
    assert pred["simulation_executed"] is True
    assert pred["line_convention"] == "normalized_home"


def test_market_audit_deduplicates_model_output_but_preserves_bookmaker_quotes():
    common = {
        "record_type": "prediction", "market": "spread", "snapshot_id": "s1",
        "model_version": "V11", "line": -4.5, "probability": 0.61,
        "selection": "AWAY", "predicted_at": "2026-12-19T14:00:00Z",
        "source_path": "archive.sqlite3", "production_calibration_eligible": False,
        "simulation_executed": True, "simulation_runs": 200000,
    }
    p1 = {**common, "prediction_id": "p1", "odds": 1.91, "market_probability": 0.50}
    p2 = {**common, "prediction_id": "p2", "odds": 1.95, "market_probability": 0.49}
    rows = legacy_join.build_market_audit_rows("NBA", "NBA:s1", [p1, p2], [p1, p2], [], [], ["NBA-1"])
    assert len(rows[0]["prediction_records"]) == 1
    assert rows[0]["market_quote_count"] == 2


def test_market_audit_keeps_opening_live_quotes_and_direction_flag():
    observation = {
        "record_type": "market_snapshot", "market": "spread", "snapshot_id": "s1",
        "company": "Book A", "timing": "opening", "line": -3.5, "odds": 1.91,
        "direction_verified": False, "source_path": "market_observations",
    }
    rows = legacy_join.build_market_audit_rows("NBA", "NBA:s1", [observation], [], [], [], ["NBA-1"], [observation])
    assert rows[0]["market_observations"][0]["timing"] == "opening"
    assert rows[0]["market_observations"][0]["direction_verified"] is False


def test_market_audit_deduplicates_repeated_settlement_rows_by_outcome():
    prediction = {
        "record_type": "prediction", "market": "total", "line": 2.5,
        "probability": 0.55, "production_calibration_eligible": False,
        "source_path": "prediction.json",
    }
    base = {
        "record_type": "settlement", "market": "total", "line": 2.5,
        "selection": "OVER", "status": "win", "score": [2, 1],
        "production_calibration_eligible": False,
    }
    s1 = {**base, "training_role": "recommendation_evaluation", "source_path": "settlement-a.json"}
    s2 = {**base, "training_role": "recovered_feedback_sample", "source_path": "settlement-b.json"}
    rows = legacy_join.build_market_audit_rows("FOOTBALL", "FB:1", [prediction, s1, s2], [prediction], [s1, s2], [{"record_type": "result"}], ["FB-1"])
    assert rows[0]["settlement_row_count"] == 2
    assert rows[0]["unique_settlement_count"] == 1
    assert set(rows[0]["settlement_records"][0]["training_roles"]) == {"recommendation_evaluation", "recovered_feedback_sample"}


def test_research_evaluation_requires_pregame_cutoff_exact_line_and_matching_side():
    prediction = {
        "record_type": "prediction", "market": "spread", "snapshot_id": "cba-snapshot",
        "prediction_id": "CBA-0002-PRED-01", "model_version": "CBA-V9-exploratory",
        "line": -8.5, "probability": 0.595, "selection": "AWAY",
        "decision_cutoff_at": "2026-12-18T10:30:00Z",
        "kickoff_raw": "2026-12-18T19:35:00+08:00",
        "source_path": "predictions.jsonl", "production_calibration_eligible": False,
    }
    settlement = {
        "record_type": "settlement", "market": "spread", "line": -8.5,
        "selection": "AWAY", "status": "win", "score": [98, 92],
        "training_role": "recovered_feedback_sample", "source_path": "settlements.jsonl",
    }
    rows = legacy_join.build_market_audit_rows(
        "CBA", "CBA:0002", [prediction, settlement], [prediction],
        [settlement], [], ["CBA-0002"]
    )
    assert rows[0]["research_evaluable"] is True
    assert len(rows[0]["research_evaluation_pairs"]) == 1
    assert rows[0]["research_evaluation_pairs"][0]["settlement_outcome"] == "win"
    assert rows[0]["training_eligible"] is False


def test_research_evaluation_rejects_post_kickoff_or_wrong_side():
    prediction = {
        "record_type": "prediction", "market": "total", "snapshot_id": "fb-snapshot",
        "prediction_id": "FB-0001-PRED-01", "model_version": "FOOTBALL-V10",
        "line": 2.5, "probability": 0.57, "selection": "OVER",
        "decision_cutoff_at": "2026-12-19T02:00:00+08:00",
        "kickoff_raw": "2026-12-19T01:30:00+08:00",
        "source_path": "predictions.json", "production_calibration_eligible": False,
    }
    settlement = {
        "record_type": "settlement", "market": "total", "line": 2.5,
        "selection": "UNDER", "status": "win", "score": [0, 0],
        "training_role": "recommendation_evaluation", "source_path": "settlements.json",
    }
    rows = legacy_join.build_market_audit_rows(
        "FOOTBALL", "FB:0001", [prediction, settlement], [prediction],
        [settlement], [], ["FB-0001"]
    )
    assert rows[0]["research_evaluable"] is False
    assert rows[0]["research_evaluation_pairs"] == []
    assert "no_timezone_verified_pregame_probability" in rows[0]["research_quarantine_reasons"]


def test_canonical_identity_and_post_match_are_not_emitted_as_phantom_records():
    record = {
        "canonical_id": "CBA-0099",
        "sport": "CBA",
        "record_type": "post_match_training_only",
        "identity": {"sport": "CBA", "home_team": "山东高速", "away_team": "广州智都集团"},
        "post_match": {"actual": {"home_score": 98, "away_score": 92}},
    }
    found = list(legacy_join.walk_records(record))
    assert len(found) == 1
    assert found[0][1] is record


def test_main_emits_valid_quarantined_research_pair_exports(tmp_path, monkeypatch):
    root = tmp_path / "payloads"
    root.mkdir()
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["build_legacy_match_join.py", "--root", str(root), "--out", str(out)])
    legacy_join.main()
    pair_file = out / "research_only_market_pairs.jsonl"
    summary_file = out / "research_only_market_pairs_summary.json"
    assert pair_file.exists()
    assert summary_file.exists()
    assert pair_file.read_text(encoding="utf-8") == ""
    summary = json.loads(summary_file.read_text(encoding="utf-8"))
    assert summary["total_pairs"] == 0
    assert summary["production_training_eligible"] == 0
    assert summary["production_calibration_eligible"] == 0
