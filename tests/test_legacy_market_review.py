from SHARED.build_legacy_market_review import ROOT, normalize_snapshot


def test_row_level_legacy_market_observation_is_normalized():
    source = ROOT / "historical_archive/LEGACY_MIGRATION/payloads/nba-quant-system-v10/data/market-history/observations.jsonl"
    row = {
        "sport": "nba", "event_id": "728433",
        "snapshot_id": "titan007-nba-728433-20261218T222200+0800",
        "home_team": "多伦多猛龙", "away_team": "金州勇士",
        "market": "spread", "timing": "live", "line": -1.5,
        "home_odds": 2.03, "away_odds": 1.83,
        "direction_verified": True,
    }
    entries = normalize_snapshot("NBA", source, 1, row)
    assert len(entries) == 1
    assert entries[0]["market"] == "handicap"
    assert entries[0]["timing"] == "current"
    assert entries[0]["home_signed_line"] == -1.5
    assert entries[0]["home_odds"] == 2.03
    assert entries[0]["production_calibration_eligible"] is False


def test_football_1x2_observation_keeps_three_way_market_and_ids():
    source = ROOT / "historical_archive/LEGACY_MIGRATION/payloads/football-quant-system-v10/data/market-history/observations.jsonl"
    row = {
        "sport": "football", "event_id": "2993909",
        "snapshot_id": "titan007-football-2993909-20261218164700",
        "home_team": "弗洛西诺尼", "away_team": "拉齐奥",
        "market": "1x2", "timing": "opening",
        "odds_home": 2.37, "odds_draw": 3.1, "odds_away": 2.24,
    }
    entries = normalize_snapshot("FOOTBALL", source, 1, row)
    assert len(entries) == 1
    assert entries[0]["market"] == "winner"
    assert entries[0]["timing"] == "opening"
    assert entries[0]["snapshot_id"] == row["snapshot_id"]
    assert entries[0]["draw_odds"] == 3.1


def test_cba_nested_home_gives_points_orientation_is_normalized():
    source = ROOT / "historical_archive/LEGACY_MIGRATION/payloads/cba-quant-system-v10/data/market-history/observations.jsonl"
    row = {
        "match_code": "CBA-00000002",
        "spread_company_snapshots": [{
            "company": "Crow*", "market": "spread",
            "opening": {"home_handicap": 9.5, "orientation": "home_gives_points"},
            "current": {"home_handicap": 8.5, "orientation": "home_gives_points"},
        }],
    }
    entries = normalize_snapshot("CBA", source, 1, row)
    assert [e["home_signed_line"] for e in entries] == [-9.5, -8.5]
    assert [e["timing"] for e in entries] == ["opening", "current"]



def test_legacy_forecast_payload_keeps_prediction_and_snapshot_identity():
    from SHARED.build_legacy_market_review import normalize_prediction

    source = ROOT / "historical_archive/LEGACY_MIGRATION/payloads/football-quant-system-v10/data/events/predictions/F-V10-20261218-2993909-001.json"
    row = {
        "prediction_id": "F-V10-20261218-2993909-001",
        "event_id": "prediction:F-V10-20261218-2993909-001",
        "snapshot_id": "titan007-football-2993909-20261218164700",
        "market": "total", "selection": "UNDER", "decision": "PASS",
        "diagnostic_probability": 0.5052,
    }
    normalized = normalize_prediction("FOOTBALL", source, 1, row)
    assert normalized["prediction_id"] == row["prediction_id"]
    assert normalized["snapshot_id"] == row["snapshot_id"]
    assert normalized["probability"] == 0.5052
    assert normalized["production_calibration_eligible"] is False
