import json
import sqlite3

from SHARED.build_legacy_sqlite_fixture_diagnostics import inspect_database


def test_fixture_audit_groups_predictions_and_market_rows_read_only(tmp_path):
    db = tmp_path / "legacy.sqlite3"
    conn = sqlite3.connect(db)
    conn.executescript("""
        CREATE TABLE page_snapshots (
            snapshot_id TEXT, event_id TEXT, event_time TEXT, captured_at TEXT,
            home_team TEXT, away_team TEXT, competition TEXT, source_url TEXT
        );
        CREATE TABLE predictions (
            prediction_id TEXT, snapshot_id TEXT, market TEXT, selection TEXT,
            line REAL, odds REAL, model_probability REAL, market_probability REAL,
            edge REAL, expected_value REAL, decision TEXT, decision_reason TEXT,
            simulation_runs INTEGER, random_seed INTEGER, predicted_at TEXT,
            model_version TEXT, code_commit TEXT, prediction_json TEXT
        );
        CREATE TABLE market_observations (
            snapshot_id TEXT, source_company TEXT, market TEXT, timing TEXT,
            normalized_line REAL, raw_line REAL, home_odds REAL, away_odds REAL,
            over_odds REAL, under_odds REAL, direction_verified INTEGER,
            source_label TEXT
        );
        CREATE TABLE settlements (
            prediction_id TEXT, status TEXT, home_score REAL, away_score REAL,
            settled_at TEXT, settlement_note TEXT
        );
        CREATE TABLE historical_results (
            snapshot_id TEXT, historical_event_id TEXT, home_score REAL,
            away_score REAL
        );
    """)
    conn.execute(
        "INSERT INTO page_snapshots VALUES (?,?,?,?,?,?,?,?)",
        ("snap-1", "event-1", "2026-12-20T07:00:00+08:00",
         "2026-12-19T22:35:00+08:00", "Home", "Away", "NBA", "https://example.test")
    )
    conn.execute(
        "INSERT INTO predictions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("p-1", "snap-1", "spread", "AWAY", -3.5, 1.91, 0.57, 0.50,
         0.07, 0.09, "NO_BET", "BASELINE_HOLD", 200000, 7,
         "2026-12-19T14:00:00+00:00", "NBA-V11-EXPERIMENTAL", "abc123",
         json.dumps({"diagnostic_candidate": "AWAY", "direction_verified": False}))
    )
    conn.execute(
        "INSERT INTO market_observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        ("snap-1", "Book", "spread", "opening", -2.5, 2.5, 1.9, 1.9,
         None, None, 0, "source")
    )
    conn.commit()
    conn.close()

    result = inspect_database("NBA", db)
    assert result["fixture_count"] == 1
    assert result["prediction_rows"] == 1
    assert result["market_observation_rows"] == 1
    assert result["settlement_rows"] == 0
    fixture = result["fixtures"][0]
    assert fixture["event_id"] == "event-1"
    assert fixture["markets"]["spread"]["decisions"] == {"NO_BET": 1}
    assert fixture["markets"]["spread"]["selections"] == {"AWAY": 1}
    assert fixture["markets"]["spread"]["simulation_runs"] == [200000]
    assert fixture["markets"]["spread"]["direction_verified_observations"] == 0
    assert fixture["training_eligibility"] == "EXCLUDED_NO_SETTLEMENT_AND_UNVERIFIED_MARKET_DIRECTION"
    assert result["guardrails"]["production_calibration_eligible"] is False
