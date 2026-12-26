import csv
import gzip
import json

import pytest

from CBA.rebuild_clean_training_corpus import rebuild


def _write_gzip_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["date", "home_team", "away_team", "home_score", "away_score",
              "source", "source_url", "season_year", "home_odds_close", "away_odds_close"]
    with gzip.open(path, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _record(root, canonical_id, kickoff, home, away, hs, aws, policy=""):
    path = root / "records" / f"{canonical_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "canonical_id": canonical_id,
        "sport": "CBA",
        "identity": {"kickoff": kickoff, "home_team": home, "away_team": away},
        "post_match": {
            "status": "VERIFIED",
            "actual": {"home_score": hs, "away_score": aws},
            "training_policy": policy,
        },
    }), encoding="utf-8")


def _ledger(root, date, records):
    path = root / f"verified_results_{date}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"review_date": date, "records": records}), encoding="utf-8")


def test_clean_rebuild_deduplicates_ledger_ids_and_adds_verified_score_only(tmp_path):
    base = tmp_path / "base.csv.gz"
    _write_gzip_csv(base, [{
        "date": "2025-12-31", "home_team": "Home A", "away_team": "Away A",
        "home_score": 90, "away_score": 88, "source": "base", "source_url": "",
        "season_year": 2025, "home_odds_close": "", "away_odds_close": "",
    }])
    archive = tmp_path / "archive"
    _record(archive, "CBA-0001", "2026-01-01T19:35:00+08:00", "Home A", "Away A", 91, 89)
    _record(archive, "CBA-0002", "2026-01-02T19:35:00+08:00", "Away A", "Home A", 88, 94)
    rows = [
        {"canonical_id": "CBA-0001", "home_score": 91, "away_score": 89},
        {"canonical_id": "CBA-0002", "home_score": 88, "away_score": 94,
         "training_role": "score_training_only_no_pregame_forecast"},
    ]
    _ledger(tmp_path / "reviews", "2026-01-03", rows)
    _ledger(tmp_path / "reviews", "2026-01-04", [rows[0]])

    output = tmp_path / "clean.csv.gz"
    manifest_path = tmp_path / "manifest.json"
    manifest = rebuild(base, tmp_path / "reviews", archive, output, manifest_path)

    assert manifest["base_games"] == 1
    assert manifest["verified_post_cutoff_games_added"] == 2
    assert manifest["final_training_games"] == 3
    assert manifest["duplicate_ledger_entries_deduplicated"] == [
        {"canonical_id": "CBA-0001", "ledger": "verified_results_2026-01-04.json"}
    ]
    with gzip.open(output, "rt", encoding="utf-8", newline="") as stream:
        final_rows = list(csv.DictReader(stream))
    assert len(final_rows) == 3
    assert [row["date"] for row in final_rows] == ["2025-12-31", "2026-01-01", "2026-01-02"]
    assert json.loads(manifest_path.read_text(encoding="utf-8"))["final_training_games"] == 3


def test_clean_rebuild_fails_closed_on_conflicting_duplicate_result_scores(tmp_path):
    base = tmp_path / "base.csv.gz"
    _write_gzip_csv(base, [{
        "date": "2025-12-31", "home_team": "Home A", "away_team": "Away A",
        "home_score": 90, "away_score": 88, "source": "base", "source_url": "",
        "season_year": 2025, "home_odds_close": "", "away_odds_close": "",
    }])
    _ledger(tmp_path / "reviews", "2026-01-03", [
        {"canonical_id": "CBA-0001", "home_score": 91, "away_score": 89}
    ])
    _ledger(tmp_path / "reviews", "2026-01-04", [
        {"canonical_id": "CBA-0001", "home_score": 92, "away_score": 89}
    ])
    with pytest.raises(ValueError, match="conflicting final scores"):
        rebuild(base, tmp_path / "reviews", tmp_path / "archive",
                tmp_path / "clean.csv.gz", tmp_path / "manifest.json")


def test_clean_rebuild_rejects_archive_score_mismatch(tmp_path):
    base = tmp_path / "base.csv.gz"
    _write_gzip_csv(base, [{
        "date": "2025-12-31", "home_team": "Home A", "away_team": "Away A",
        "home_score": 90, "away_score": 88, "source": "base", "source_url": "",
        "season_year": 2025, "home_odds_close": "", "away_odds_close": "",
    }])
    archive = tmp_path / "archive"
    _record(archive, "CBA-0001", "2026-01-01T19:35:00+08:00", "Home A", "Away A", 91, 89)
    _ledger(tmp_path / "reviews", "2026-01-03", [
        {"canonical_id": "CBA-0001", "home_score": 92, "away_score": 89}
    ])
    with pytest.raises(ValueError, match="conflict with archive post_match"):
        rebuild(base, tmp_path / "reviews", archive,
                tmp_path / "clean.csv.gz", tmp_path / "manifest.json")
