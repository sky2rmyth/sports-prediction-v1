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
