import json
from pathlib import Path

import pytest

from SHARED.merge_verified_review_ledgers import merge_verified_result_ledgers


def _ledger(root: Path, date: str, records: list[dict]) -> None:
    path = root / f"verified_results_{date}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"review_date": date, "records": records}), encoding="utf-8")


def test_merge_uses_all_dated_ledgers_and_deduplicates_identical_results(tmp_path):
    _ledger(tmp_path, "2026-12-20", [
        {"canonical_id": "NBA-1", "home_score": 100, "away_score": 90}
    ])
    _ledger(tmp_path, "2026-12-26", [
        {"canonical_id": "NBA-1", "home_score": 100, "away_score": 90},
        {"canonical_id": "CBA-1", "home_score": 88, "away_score": 82},
    ])
    # The merged output must not be re-ingested as a dated source ledger.
    (tmp_path / "verified_results_rebuild_all.json").write_text("{}", encoding="utf-8")

    result = merge_verified_result_ledgers(tmp_path)

    assert result["review_date"] == "2026-12-26"
    assert {r["canonical_id"] for r in result["records"]} == {"NBA-1", "CBA-1"}
    assert len(result["duplicate_ledger_entries_deduplicated"]) == 1
    assert len(result["source_ledgers"]) == 2


def test_merge_rejects_conflicting_verified_scores(tmp_path):
    _ledger(tmp_path, "2026-12-20", [
        {"canonical_id": "NBA-1", "home_score": 100, "away_score": 90}
    ])
    _ledger(tmp_path, "2026-12-26", [
        {"canonical_id": "NBA-1", "home_score": 99, "away_score": 90}
    ])

    with pytest.raises(ValueError, match="conflicting verified scores for NBA-1"):
        merge_verified_result_ledgers(tmp_path)


def test_merge_fails_closed_when_no_dated_ledgers_exist(tmp_path):
    with pytest.raises(ValueError, match="no dated verified-result ledgers"):
        merge_verified_result_ledgers(tmp_path)
