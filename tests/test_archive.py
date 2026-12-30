import pytest

from SHARED.archive import append_record, read_records, validate_record
from SHARED.ids import Sport, canonical_id


def sample_record():
    return {
        "canonical_id": "NBA-0001",
        "sport": "NBA",
        "competition": "NBA",
        "event_id": "event-1",
        "source_captured_at": "2026-12-20T08:00:00Z",
        "decision_at": "2026-12-20T08:05:00Z",
        "model_version": "nba-scaffold-0.1.0",
    }


def test_canonical_ids_are_sport_scoped():
    assert canonical_id(Sport.NBA, 1) == "NBA-0001"
    assert canonical_id(Sport.CBA, 1) == "CBA-0001"
    assert canonical_id(Sport.FOOTBALL, 1) == "FOOTBALL-0001"


def test_append_and_readback(tmp_path):
    record = sample_record()
    digest = append_record(tmp_path, record)
    rows = read_records(tmp_path / "NBA" / "predictions.jsonl")
    assert len(rows) == 1
    assert rows[0]["record_sha256"] == digest


def test_rejects_cross_sport_id():
    record = sample_record()
    record["canonical_id"] = "CBA-0001"
    with pytest.raises(ValueError):
        validate_record(record)


def test_rejects_decision_before_capture():
    record = sample_record()
    record["decision_at"] = "2026-12-20T07:00:00Z"
    with pytest.raises(ValueError):
        validate_record(record)


def test_detects_tampering(tmp_path):
    append_record(tmp_path, sample_record())
    path = tmp_path / "NBA" / "predictions.jsonl"
    path.write_text(path.read_text().replace("event-1", "event-2"), encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        read_records(path)



def _basketball_archive_result():
    return {
        "recommendations": {
            "winner": "HOME", "winner_probability": 0.6,
            "handicap": "AWAY", "handicap_probability": 0.6,
            "total": "UNDER", "total_probability": 0.6,
        },
        "probabilities": {"home_win": 0.6, "away_win": 0.4, "tie": 0.0},
        "markets": {
            "home_handicap": {"home_line": -4.5, "home_cover": 0.4, "away_cover": 0.6},
            "total": {"line": 220.5, "over": 0.4, "under": 0.6},
        },
        "page_markets": {
            "opening": {"home_spread": -2.5, "total": 221.5},
            "current": {"home_spread": -4.5, "total": 220.5},
            "odds": {"home_spread": 0.9, "away_spread": 0.9, "over": 0.9, "under": 0.9},
        },
        "page_snapshot": {
            "odds_rows": [
                {"current": {"home_spread": -4.5}},
                {"current": {"home_spread": -5.5}},
                {"current": {"home_spread": -4.5}},
                {"current": {"home_spread": -3.5}},
                {"current": {"home_spread": -4.5}},
            ]
        },
    }


def test_prediction_archive_accepts_consistent_signed_home_handicap(tmp_path):
    from SHARED.prediction_archive import archive_forecast

    result = _basketball_archive_result()
    archived = archive_forecast(
        tmp_path, sport="NBA", competition="NBA", home_team="Home", away_team="Away",
        result=result,
    )
    assert archived["canonical_id"] == "NBA-0001"


def test_prediction_archive_rejects_handicap_sign_conflict_with_raw_bookmaker_rows(tmp_path):
    import pytest
    from SHARED.prediction_archive import archive_forecast

    result = _basketball_archive_result()
    result["page_markets"]["current"]["home_spread"] = 4.5
    result["markets"]["home_handicap"]["home_line"] = 4.5
    result["recommendations"]["handicap"] = "HOME"
    result["recommendations"]["handicap_probability"] = 0.6
    result["markets"]["home_handicap"]["home_cover"] = 0.6
    result["markets"]["home_handicap"]["away_cover"] = 0.4
    with pytest.raises(ValueError, match="orientation was reversed"):
        archive_forecast(
            tmp_path, sport="NBA", competition="NBA", home_team="Home", away_team="Away",
            result=result,
        )


def test_prediction_archive_rejects_model_line_different_from_page_line(tmp_path):
    import pytest
    from SHARED.prediction_archive import archive_forecast

    result = _basketball_archive_result()
    result["markets"]["home_handicap"]["home_line"] = 4.5
    with pytest.raises(ValueError, match="handicap line mismatch"):
        archive_forecast(
            tmp_path, sport="NBA", competition="NBA", home_team="Home", away_team="Away",
            result=result,
        )


def test_prediction_archive_rejects_handicap_direction_probability_mismatch(tmp_path):
    import pytest
    from SHARED.prediction_archive import archive_forecast

    result = _basketball_archive_result()
    result["recommendations"]["handicap"] = "HOME"
    with pytest.raises(ValueError, match="contradicts home_cover"):
        archive_forecast(
            tmp_path, sport="NBA", competition="NBA", home_team="Home", away_team="Away",
            result=result,
        )



def test_prediction_archive_revision_becomes_active_without_losing_initial_decision(tmp_path):
    import copy
    import json
    from SHARED.prediction_archive import archive_forecast

    initial = _basketball_archive_result()
    first = archive_forecast(
        tmp_path, sport="NBA", competition="NBA", home_team="Home", away_team="Away",
        result=initial, event_id="same-event",
    )
    revised = copy.deepcopy(initial)
    revised["recommendations"]["handicap"] = "HOME"
    revised["recommendations"]["handicap_probability"] = 0.6
    revised["markets"]["home_handicap"]["home_cover"] = 0.6
    revised["markets"]["home_handicap"]["away_cover"] = 0.4
    revised["trained_games"] = 2345
    revised["model"] = "nba-revision-model-v2"
    revised["market_calibration"] = {"status": "REVISION_VALIDATED", "forward_validation": True}
    revised["market_movement_diagnostics"] = {"status": "CLEAR", "probabilities_adjusted": False}
    revised["page_snapshot"] = {"page_title": "Revised page snapshot"}
    revised["page_markets"] = {
        "opening": {"home_spread": -3.5},
        "current": {"home_spread": -4.5},
        "odds": {"home_spread": 0.91, "away_spread": 0.91},
    }
    second = archive_forecast(
        tmp_path, sport="NBA", competition="NBA", home_team="Home", away_team="Away",
        result=revised, event_id="same-event",
    )

    record_path = tmp_path / "NBA" / "records" / f'{first["canonical_id"]}.json'
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert second["revision_id"] == "forecast-001"
    assert record["initial_decision"]["handicap"] == "AWAY"
    assert record["decision"]["handicap"] == "HOME"
    assert record["analysis"]["recommendations"]["handicap"] == "HOME"
    assert record["current_revision_id"] == "forecast-001"
    assert record["revisions"][0]["forecast"]["recommendations"]["handicap"] == "HOME"
    assert record["decision_at"] == record["active_decision_at"]
    assert record["model"]["trained_games"] == 2345
    assert record["model"]["model_name"] == "nba-revision-model-v2"
    assert record["model_version"] == "nba-revision-model-v2"
    assert record["market_calibration"]["status"] == "REVISION_VALIDATED"
    assert record["initial_forecast_snapshot"]["decision"]["handicap"] == "AWAY"
    assert record["market_movement_diagnostics"]["status"] == "CLEAR"
    assert record["page_extraction"]["page_snapshot"]["page_title"] == "Revised page snapshot"
    assert record["markets"]["page"]["current"]["home_spread"] == -4.5



def test_active_revision_rejects_older_timestamp(tmp_path):
    import json
    from SHARED.archive import append_match_revision
    from SHARED.prediction_archive import archive_forecast

    first = archive_forecast(
        tmp_path, sport="NBA", competition="NBA", home_team="Home", away_team="Away",
        result=_basketball_archive_result(), event_id="stale-revision-event",
    )
    with pytest.raises(ValueError, match="older revision cannot replace"):
        append_match_revision(
            tmp_path, "NBA", first["canonical_id"],
            {
                "revision_id": "stale-forecast",
                "created_at": "2020-01-01T00:00:00Z",
                "reason": "stale revision test",
                "forecast": {"recommendations": {"handicap": "HOME"}},
            },
            activate=True,
        )
    record_path = tmp_path / "NBA" / "records" / f'{first["canonical_id"]}.json'
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert "current_revision_id" not in record
    assert record["decision"]["handicap"] == "AWAY"



def test_active_revision_normalizes_legacy_model_string_and_preserves_forward_validation(tmp_path):
    import json
    from SHARED.archive import append_match_revision
    from SHARED.prediction_archive import archive_forecast

    first = archive_forecast(
        tmp_path, sport="NBA", competition="NBA", home_team="Home", away_team="Away",
        result=_basketball_archive_result(), event_id="legacy-model-event",
    )
    path = tmp_path / "NBA" / "records" / f'{first["canonical_id"]}.json'
    record = json.loads(path.read_text(encoding="utf-8"))
    record["model"] = "legacy-model-v1"
    record["forward_validation"] = {"status": "DO_NOT_OVERWRITE"}
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    revision_forecast = {
        "model": "nba-revision-model-v2",
        "trained_games": 2500,
        "projected_home_score": 112.0,
        "projected_away_score": 108.0,
        "projected_total": 220.0,
        "probabilities": {"home_win": 0.61, "away_win": 0.39, "tie": 0.0},
        "recommendations": {
            "winner": "HOME", "winner_probability": 0.61,
            "handicap": "HOME", "handicap_probability": 0.60,
            "total": "UNDER", "total_probability": 0.60,
        },
        "markets": {
            "home_handicap": {"home_line": -4.5, "home_cover": 0.60, "away_cover": 0.40},
            "total": {"line": 220.5, "over": 0.40, "under": 0.60},
        },
        "market_calibration": {"status": "REVISION_CALIBRATION"},
        "simulation": {"iterations": 20000, "mean_home_score": 112.0, "mean_away_score": 108.0},
    }
    append_match_revision(
        tmp_path, "NBA", first["canonical_id"],
        {
            "revision_id": "forecast-001",
            "created_at": "2026-12-31T00:00:00Z",
            "reason": "legacy model activation test",
            "forecast": revision_forecast,
        },
        activate=True,
    )

    updated = json.loads(path.read_text(encoding="utf-8"))
    assert updated["initial_forecast_snapshot"]["model"] == "legacy-model-v1"
    assert updated["model"]["model_name"] == "nba-revision-model-v2"
    assert updated["model"]["trained_games"] == 2500
    assert updated["model"]["projected_total"] == 220.0
    assert updated["model_version"] == "nba-revision-model-v2"
    assert updated["market_calibration"]["status"] == "REVISION_CALIBRATION"
    assert updated["forward_validation"] == {"status": "DO_NOT_OVERWRITE"}
    assert updated["decision"]["handicap"] == "HOME"



def test_activate_existing_forecast_revision_without_duplicate_and_preserve_initial_snapshot(tmp_path):
    import copy
    import json
    from SHARED.archive import activate_existing_match_revision
    from SHARED.prediction_archive import archive_forecast

    initial = _basketball_archive_result()
    created = archive_forecast(
        tmp_path, sport="CBA", competition="CBA", home_team="Home", away_team="Away",
        result=initial, event_id="existing-revision-activation",
    )
    path = tmp_path / "CBA" / "records" / f'{created["canonical_id"]}.json'
    record = json.loads(path.read_text(encoding="utf-8"))
    revised = copy.deepcopy(initial)
    revised["recommendations"]["handicap"] = "HOME"
    revised["recommendations"]["handicap_probability"] = 0.6
    revised["markets"]["home_handicap"]["home_cover"] = 0.6
    revised["markets"]["home_handicap"]["away_cover"] = 0.4
    record["revisions"] = [{
        "revision_id": "forecast-001",
        "created_at": "2026-12-30T11:18:50+00:00",
        "reason": "previously archived pregame forecast",
        "forecast": revised,
    }]
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    activate_existing_match_revision(
        tmp_path, "CBA", created["canonical_id"], "forecast-001",
        reason="historical revision activation audit",
        activated_at="2026-12-31T03:00:00Z",
    )
    updated = json.loads(path.read_text(encoding="utf-8"))
    assert len(updated["revisions"]) == 1
    assert updated["current_revision_id"] == "forecast-001"
    assert updated["decision"]["handicap"] == "HOME"
    assert updated["initial_decision"]["handicap"] == "AWAY"
    assert updated["initial_forecast_snapshot"]["decision"]["handicap"] == "AWAY"
    assert updated["revision_activation_audit"] == [{
        "revision_id": "forecast-001",
        "activated_at": "2026-12-31T03:00:00Z",
        "reason": "historical revision activation audit",
    }]


def test_activate_existing_revision_rejects_diagnostic_only_revision(tmp_path):
    import json
    from SHARED.archive import activate_existing_match_revision
    from SHARED.prediction_archive import archive_forecast

    created = archive_forecast(
        tmp_path, sport="CBA", competition="CBA", home_team="Home", away_team="Away",
        result=_basketball_archive_result(), event_id="diagnostic-revision-not-forecast",
    )
    path = tmp_path / "CBA" / "records" / f'{created["canonical_id"]}.json'
    record = json.loads(path.read_text(encoding="utf-8"))
    record["revisions"] = [{
        "revision_id": "market-diagnostic-001",
        "created_at": "2026-12-30T11:10:16+00:00",
        "reason": "diagnostic only; no forecast payload",
    }]
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="requires a forecast object"):
        activate_existing_match_revision(
            tmp_path, "CBA", created["canonical_id"], "market-diagnostic-001",
            reason="must not activate diagnostic revision",
        )


def test_append_match_revision_still_rejects_duplicate_revision_id(tmp_path):
    import pytest
    from SHARED.archive import append_match_revision
    from SHARED.prediction_archive import archive_forecast

    created = archive_forecast(
        tmp_path, sport="CBA", competition="CBA", home_team="Home", away_team="Away",
        result=_basketball_archive_result(), event_id="duplicate-revision-id",
    )
    revision = {
        "revision_id": "forecast-001",
        "created_at": "2026-12-30T11:18:50+00:00",
        "reason": "first append",
        "forecast": _basketball_archive_result(),
    }
    append_match_revision(tmp_path, "CBA", created["canonical_id"], revision)
    with pytest.raises(ValueError, match="revision_id already exists"):
        append_match_revision(tmp_path, "CBA", created["canonical_id"], revision)
