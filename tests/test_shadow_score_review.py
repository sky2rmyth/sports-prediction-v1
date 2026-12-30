import json

from SHARED.build_review_dataset import shadow_score_diagnostics
from SHARED.append_verified_post_match import append_verified_post_match


def test_cba_shadow_candidate_is_scored_against_verified_final_score():
    record = {
        "score_projection_shadow": {
            "status": "SHADOW_ONLY",
            "scope": "score_projection_research",
            "forecasts": {
                "baseline": {
                    "projected_home_score": 100.0,
                    "projected_away_score": 90.0,
                },
                "candidate": {
                    "projected_home_score": 101.0,
                    "projected_away_score": 92.0,
                },
            },
        }
    }
    review = shadow_score_diagnostics(record, home_score=103, away_score=91)
    assert review["source_field"] == "score_projection_shadow"
    assert review["baseline"]["per_team_mae"] == 2.0
    assert review["candidate"]["per_team_mae"] == 1.5
    assert review["candidate_minus_baseline"]["per_team_mae"] == -0.5
    assert review["candidate_minus_baseline"]["total_mae"] == -3.0


def test_verified_post_match_record_retains_shadow_score_review(tmp_path):
    records = tmp_path / "CBA" / "records"
    records.mkdir(parents=True)
    canonical_id = "CBA-0001"
    shadow_review = {
        "source_field": "score_projection_shadow",
        "baseline": {"per_team_mae": 2.0},
        "candidate": {"per_team_mae": 1.5},
        "candidate_minus_baseline": {"per_team_mae": -0.5},
    }
    (records / f"{canonical_id}.json").write_text(json.dumps({
        "canonical_id": canonical_id,
        "sport": "CBA",
        "post_match": {
            "status": "VERIFIED",
            "actual": {"home_score": 103, "away_score": 91},
            "settlement": {"winner_correct": True},
        },
    }), encoding="utf-8")
    sample = {
        "canonical_id": canonical_id,
        "sport": "CBA",
        "actual": {"home_score": 103, "away_score": 91},
        "settlement": {"winner_correct": True},
        "shadow_score_review": shadow_review,
    }
    ledger = {
        "review_date": "2026-12-30",
        "records": [{"canonical_id": canonical_id, "home_score": 103, "away_score": 91}],
    }
    append_verified_post_match(
        [sample], ledger, tmp_path, "verified-results.json", "review-samples.json"
    )
    archived = json.loads((records / f"{canonical_id}.json").read_text(encoding="utf-8"))
    assert archived["post_match"]["shadow_score_review"] == shadow_review
