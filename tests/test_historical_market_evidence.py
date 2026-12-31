from SHARED.build_review_dataset import build_one


def _nba_record():
    return {
        "canonical_id": "NBA-0200",
        "sport": "NBA",
        "source_captured_at": "2026-12-20T20:00:00+08:00",
        "decision_at": "2026-12-20T13:23:19+00:00",
        "identity": {
            "home_team": "Home", "away_team": "Away",
            "kickoff": "2026-12-21T04:00:00+08:00",
        },
        "archive": {"source_url": "https://example.test/match"},
        "page_extraction": {
            "extraction_status": "VERIFIED_PAGE_INPUT",
            "page_snapshot": {"status": "pre-match"},
            "missing_fields": [],
        },
        "model": {"probabilities": {"home_win": 0.64, "away_win": 0.36}},
        "markets": {
            "page": {
                "opening": {"spread": -3.5, "total": 223.5},
                "current": {"spread": -3.5, "total": 223.5},
                "odds": [{"company": "book", "initial": {}, "current": {}}],
            },
            "model": {
                "home_handicap": {"home_line": -3.5, "home_cover": 0.54, "away_cover": 0.46},
                "total": {"line": 223.5, "over": 0.52, "under": 0.48},
            },
        },
        "decision": {
            "winner": "HOME", "winner_probability": 0.64,
            "handicap": "HOME", "handicap_probability": 0.54,
            "total": "OVER", "total_probability": 0.52,
        },
    }


def test_legacy_archive_with_complete_pregame_evidence_is_reconstructed():
    sample = build_one(_nba_record(), {"home_score": 110, "away_score": 100})
    assert sample["pregame_verified"] is True
    assert sample["production_calibration_eligible"] is True
    assert sample["market_calibration_eligibility"] == {
        "winner": True, "football_1x2": False, "handicap": True, "total": True
    }
    assert sample["production_eligibility_basis"] == "VERIFIED_ARCHIVE_EVIDENCE"


def test_legacy_archive_missing_odds_is_not_promoted():
    record = _nba_record()
    del record["markets"]["page"]["odds"]
    sample = build_one(record, {"home_score": 110, "away_score": 100})
    assert sample["pregame_verified"] is True
    assert sample["production_calibration_eligible"] is False
    assert sample["market_calibration_eligibility"] == {
        "winner": False, "football_1x2": False, "handicap": False, "total": False
    }
    assert sample["production_eligibility_basis"] == "OPENING_CURRENT_OR_ODDS_EVIDENCE_MISSING"


def test_legacy_archive_with_naive_capture_timestamp_is_not_promoted():
    record = _nba_record()
    record["source_captured_at"] = "2026-12-20T20:00:00"
    sample = build_one(record, {"home_score": 110, "away_score": 100})
    assert sample["pregame_verified"] is True
    assert sample["production_calibration_eligible"] is False
    assert sample["production_eligibility_basis"] == "TIMEZONE_UNVERIFIED"



def test_partial_legacy_summary_is_recovered_from_complete_paired_bookmaker_snapshots():
    record = _nba_record()
    record["page_extraction"]["extraction_status"] = "PARTIAL_MODEL_INPUT"
    record["page_extraction"]["missing_fields"] = [
        "opening_lines", "current_lines", "market_odds"
    ]
    bookmakers = []
    for company in ("book-a", "book-b", "book-c"):
        bookmakers.extend([
            {"company": company, "market": "asian_handicap",
             "opening": {"home_signed_line": -3.5, "direction_verified": True,
                         "odds": {"home_handicap_odds": 1.91, "away_handicap_odds": 1.91, "odds_format": "decimal"}},
             "current": {"home_signed_line": -4.5, "direction_verified": True,
                         "odds": {"home_handicap_odds": 1.90, "away_handicap_odds": 1.92, "odds_format": "decimal"}}},
            {"company": company, "market": "total",
             "opening": {"total_line": 223.5,
                         "odds": {"over_odds": 1.90, "under_odds": 1.92, "odds_format": "decimal"}},
             "current": {"total_line": 224.5,
                         "odds": {"over_odds": 1.91, "under_odds": 1.91, "odds_format": "decimal"}}},
        ])
    record["markets"]["page"] = {"bookmakers": bookmakers}

    sample = build_one(record, {"home_score": 110, "away_score": 100})

    assert sample["pregame_verified"] is True
    assert sample["production_calibration_eligible"] is True
    assert sample["market_calibration_eligibility"] == {
        "winner": True, "football_1x2": False, "handicap": True, "total": True
    }
    assert sample["production_eligibility_basis"] == "VERIFIED_ARCHIVE_EVIDENCE"
