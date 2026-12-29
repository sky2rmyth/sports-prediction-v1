import json

import pytest

from SHARED.append_verified_post_match import append_verified_post_match


def _sample():
    return {
        "canonical_id": "NBA-0001",
        "sport": "NBA",
        "actual": {"home_score": 101, "away_score": 99},
        "settlement": {"handicap_result": "full_win", "total_result": "full_loss"},
    }


def _ledger(sample):
    return {"review_date": "2026-12-28", "records": [
        {"canonical_id": sample["canonical_id"], "home_score": 101, "away_score": 99}
    ]}


def _archive(tmp_path, record):
    path = tmp_path / "NBA" / "records" / "NBA-0001.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


def test_post_match_writeback_is_idempotent_and_preserves_pregame_forecast(tmp_path):
    sample = _sample()
    original = {
        "canonical_id": "NBA-0001",
        "sport": "NBA",
        "forecast": {"winner": "HOME", "probability": 0.61},
        "page_capture": {"source_url": "https://example.test/match"},
        "post_match": None,
    }
    path = _archive(tmp_path, original)

    first = append_verified_post_match(
        [sample], _ledger(sample), tmp_path, "verified.json", "samples.json"
    )
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert first == {
        "status": "ARCHIVED", "updated": ["NBA-0001"],
        "unchanged": [], "conflicts": [], "total": 1,
    }
    assert saved["forecast"] == original["forecast"]
    assert saved["page_capture"] == original["page_capture"]
    assert saved["post_match"]["status"] == "VERIFIED"
    assert saved["post_match"]["actual"] == sample["actual"]

    second = append_verified_post_match(
        [sample], _ledger(sample), tmp_path, "verified.json", "samples.json"
    )
    assert second["updated"] == []
    assert second["unchanged"] == ["NBA-0001"]
    assert json.loads(path.read_text(encoding="utf-8")) == saved


def test_conflicting_verified_result_is_reported_without_overwrite(tmp_path):
    sample = _sample()
    original = {
        "canonical_id": "NBA-0001",
        "sport": "NBA",
        "post_match": {
            "status": "VERIFIED",
            "actual": {"home_score": 100, "away_score": 99},
            "settlement": {"handicap_result": "push"},
        },
    }
    path = _archive(tmp_path, original)

    result = append_verified_post_match(
        [sample], _ledger(sample), tmp_path, "verified.json", "samples.json"
    )
    assert result["status"] == "ARCHIVED_WITH_CONFLICTS"
    assert result["conflicts"] == ["NBA-0001"]
    assert json.loads(path.read_text(encoding="utf-8")) == original


def test_duplicate_or_missing_verified_ledger_ids_fail_closed(tmp_path):
    sample = _sample()
    ledger = _ledger(sample)
    ledger["records"].append(dict(ledger["records"][0]))
    with pytest.raises(ValueError, match="count mismatch"):
        append_verified_post_match(
            [sample], ledger, tmp_path, "verified.json", "samples.json"
        )


def test_sample_score_must_match_verified_ledger_before_archive_write(tmp_path):
    sample = _sample()
    sample["actual"] = {"home_score": 102, "away_score": 99}
    original = {"canonical_id": "NBA-0001", "sport": "NBA", "post_match": None}
    path = _archive(tmp_path, original)

    with pytest.raises(ValueError, match="VERIFIED_RESULT_SAMPLE_SCORE_MISMATCH"):
        append_verified_post_match(
            [sample], _ledger(_sample()), tmp_path, "verified.json", "samples.json"
        )
    assert json.loads(path.read_text(encoding="utf-8")) == original
