import json
from pathlib import Path

from SHARED.build_review_dataset import build_one, load_record

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "NBA": ["NBA-0200", "NBA-0201", "NBA-0202", "NBA-0203", "NBA-0204",
            "NBA-0206", "NBA-0212", "NBA-0213", "NBA-0214"],
    "CBA": ["CBA-0007", "CBA-0015"],
    "FOOTBALL": ["FOOTBALL-0382", "FOOTBALL-0383", "FOOTBALL-0384",
                 "FOOTBALL-0385", "FOOTBALL-0388", "FOOTBALL-0389", "FOOTBALL-0390"],
}


def test_legacy_archive_evidence_recovers_expected_market_samples():
    recovered = {sport: [] for sport in EXPECTED}
    for sport, canonical_ids in EXPECTED.items():
        for canonical_id in canonical_ids:
            record = load_record(ROOT / "historical_archive" / "predictions", canonical_id)
            actual = record.get("post_match", {}).get("actual", {})
            if not actual:
                # The review ledger is the authoritative settled-score source.
                for report_path in sorted((ROOT / "reports").glob("review_samples_*.json")):
                    report = json.loads(report_path.read_text(encoding="utf-8"))
                    match = next((row for row in report.get("samples", [])
                                  if row.get("canonical_id") == canonical_id), None)
                    if match and match.get("actual"):
                        actual = match["actual"]
                        break
            sample = build_one(record, {
                "home_score": actual["home_score"],
                "away_score": actual["away_score"],
            })
            assert sample["production_calibration_eligible"] is True, canonical_id
            assert sample["production_eligibility_basis"] == "VERIFIED_ARCHIVE_EVIDENCE"
            recovered[sport].append(sample["market_calibration_eligibility"])

    assert len(recovered["NBA"]) == 9
    assert len(recovered["CBA"]) == 2
    assert len(recovered["FOOTBALL"]) == 7
    for flags in recovered["NBA"] + recovered["CBA"]:
        assert flags["winner"] is True
        assert flags["handicap"] is True
        assert flags["total"] is True
    for flags in recovered["FOOTBALL"]:
        assert flags["football_1x2"] is True
        assert flags["handicap"] is True
        assert flags["total"] is True
