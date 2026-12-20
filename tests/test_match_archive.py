import json

import pytest

from SHARED.archive import append_match_revision, next_match_id, parse_timestamp, validate_record, write_match_record


def sample_record():
    return {
        "canonical_id": "NBA-0001",
        "sport": "NBA",
        "competition": "NBA",
        "event_id": "event-1",
        "source_captured_at": "2026-12-20T08:00:00Z",
        "decision_at": "2026-12-20T08:05:00Z",
        "model_version": "nba-candidate-0.1.0",
        "identity": {"canonical_id": "NBA-0001", "sport": "NBA"},
        "page_extraction": {"extraction_status": "PARTIAL_EXTRACTION", "missing_fields": [], "conflicts": []},
        "markets": {},
        "context": {},
        "model": {},
        "analysis": {},
        "simulation": {},
        "decision": {},
        "archive": {},
        "post_match": None,
    }


def test_timestamp_comparison_uses_instants_not_strings():
    record = sample_record()
    record["source_captured_at"] = "2026-12-20T16:00:00+08:00"
    record["decision_at"] = "2026-12-20T08:01:00Z"
    validate_record(record)


def test_naive_timestamp_is_rejected():
    with pytest.raises(ValueError, match="timezone"):
        parse_timestamp("2026-12-20T08:00:00", "decision_at")


def test_one_canonical_file_and_no_overwrite(tmp_path):
    record = sample_record()
    path, digest = write_match_record(tmp_path, record)
    assert path.as_posix().endswith("NBA/records/NBA-0001.json")
    assert len(digest) == 64
    assert json.loads(path.read_text())["canonical_id"] == "NBA-0001"
    with pytest.raises(FileExistsError):
        write_match_record(tmp_path, record)


def test_revision_preserves_original_decision(tmp_path):
    record = sample_record()
    path, _ = write_match_record(tmp_path, record)
    append_match_revision(tmp_path, "NBA", "NBA-0001", {
        "revision_id": "rev-1",
        "created_at": "2026-12-20T09:00:00Z",
        "reason": "post-match review appended",
        "post_match": {"score": "100-95"},
    })
    updated = json.loads(path.read_text())
    assert updated["decision_at"] == record["decision_at"]
    assert updated["revisions"][0]["revision_id"] == "rev-1"


def test_next_match_id_is_independent_per_sport(tmp_path):
    assert next_match_id(tmp_path, "NBA") == "NBA-0001"
    assert next_match_id(tmp_path, "CBA") == "CBA-0001"
    record = sample_record()
    write_match_record(tmp_path, record)
    assert next_match_id(tmp_path, "NBA") == "NBA-0002"
