import json
from pathlib import Path

import pytest

from SHARED.validate_review_coverage import audit_review_coverage


def write_record(root: Path, sport: str, canonical_id: str, kickoff: str) -> None:
    folder = root / sport / "records"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{canonical_id}.json").write_text(json.dumps({
        "canonical_id": canonical_id,
        "sport": sport,
        "identity": {"kickoff": kickoff},
    }), encoding="utf-8")


def test_coverage_detects_missing_sports_in_partial_ledger(tmp_path):
    root = tmp_path / "predictions"
    write_record(root, "NBA", "NBA-0001", "2026-12-31T19:00:00+08:00")
    write_record(root, "CBA", "CBA-0001", "2026-12-31T20:00:00+08:00")
    write_record(root, "FOOTBALL", "FOOTBALL-0001", "2026-12-31T21:00:00+08:00")
    ledger = {
        "review_date": "2026-12-31",
        "records": [{"canonical_id": "NBA-0001", "home_score": 100, "away_score": 90}],
    }

    report = audit_review_coverage(root, ledger, "2026-12-31")

    assert report["status"] == "INCOMPLETE_VERIFIED_RESULTS"
    assert report["missing_result_ids"] == ["CBA-0001", "FOOTBALL-0001"]
    assert report["by_sport"]["NBA"]["complete"] is True
    assert report["by_sport"]["CBA"]["complete"] is False
    assert report["by_sport"]["FOOTBALL"]["complete"] is False


def test_coverage_accepts_complete_three_sport_ledger(tmp_path):
    root = tmp_path / "predictions"
    ids = [("NBA", "NBA-0001"), ("CBA", "CBA-0001"), ("FOOTBALL", "FOOTBALL-0001")]
    for sport, canonical_id in ids:
        write_record(root, sport, canonical_id, "2026-12-31T19:00:00+08:00")
    ledger = {
        "review_date": "2026-12-31",
        "records": [{"canonical_id": canonical_id, "home_score": 100, "away_score": 90}
                    for _, canonical_id in ids],
    }

    report = audit_review_coverage(root, ledger, "2026-12-31")

    assert report["status"] == "COMPLETE"
    assert report["expected_forecasts"] == 3
    assert report["verified_results"] == 3


def test_coverage_uses_kuala_lumpur_calendar_date(tmp_path):
    root = tmp_path / "predictions"
    write_record(root, "NBA", "NBA-0001", "2026-12-30T18:00:00-05:00")
    ledger = {"review_date": "2026-12-31",
              "records": [{"canonical_id": "NBA-0001", "home_score": 100, "away_score": 90}]}

    report = audit_review_coverage(root, ledger, "2026-12-31")

    assert report["status"] == "COMPLETE"


def test_coverage_rejects_unknown_result_ids(tmp_path):
    root = tmp_path / "predictions"
    ledger = {"review_date": "2026-12-31",
              "records": [{"canonical_id": "CBA-9999", "home_score": 100, "away_score": 90}]}

    with pytest.raises(ValueError, match="without a matching archived forecast"):
        audit_review_coverage(root, ledger, "2026-12-31")


def test_coverage_rejects_duplicate_ids(tmp_path):
    ledger = {"review_date": "2026-12-31",
              "records": [{"canonical_id": "NBA-0001"}, {"canonical_id": "NBA-0001"}]}

    with pytest.raises(ValueError, match="duplicate canonical IDs"):
        audit_review_coverage(tmp_path, ledger, "2026-12-31")


def test_dec_31_production_ledger_covers_all_archived_forecasts():
    repo_root = Path(__file__).resolve().parents[1]
    ledger = json.loads(
        (repo_root / "historical_archive/reviews/verified_results_2026-12-31.json")
        .read_text(encoding="utf-8")
    )

    report = audit_review_coverage(
        repo_root / "historical_archive/predictions", ledger, "2026-12-31"
    )

    assert report["status"] == "COMPLETE", report
    assert report["by_sport"]["NBA"]["expected_forecasts"] == 6
    assert report["by_sport"]["CBA"]["expected_forecasts"] == 2
    assert report["by_sport"]["FOOTBALL"]["expected_forecasts"] == 8
