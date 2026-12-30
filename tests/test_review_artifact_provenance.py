import json
from pathlib import Path

import pytest

from SHARED.update_candidate_models_with_reviews import (
    expected_training_state,
    validate_artifact_training_count,
)


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_same_day_deployment_with_higher_training_count_supersedes_review(tmp_path):
    reports = tmp_path / "reports"
    _write(reports / "review_training_update_2026-12-26.json", {
        "review_date": "2026-12-26",
        "sports": {"CBA": {"trained_games_after": 4372}},
    })
    _write(reports / "deployments" / "CBA_RESIDUAL_UNCERTAINTY_2026-12-26.json", {
        "deployment_id": "CBA-RESIDUAL-UNCERTAINTY-2026-12-26",
        "sport": "CBA",
        "status": "DEPLOYED_PRODUCTION_SMOKE_TEST_PASSED",
        "training_games": 4373,
    })

    assert expected_training_state("CBA", reports) == (
        4373,
        str(reports / "deployments" / "CBA_RESIDUAL_UNCERTAINTY_2026-12-26.json"),
    )


def test_later_review_supersedes_older_deployment(tmp_path):
    reports = tmp_path / "reports"
    _write(reports / "deployments" / "CBA_RESIDUAL_UNCERTAINTY_2026-12-26.json", {
        "deployment_id": "CBA-RESIDUAL-UNCERTAINTY-2026-12-26",
        "sport": "CBA",
        "status": "DEPLOYED",
        "training_games": 4366,
    })
    _write(reports / "review_training_update_2026-12-27.json", {
        "review_date": "2026-12-27",
        "sports": {"CBA": {"trained_games_after": 4367}},
    })

    assert expected_training_state("CBA", reports)[0] == 4367


def test_rolled_back_artifact_is_rejected_instead_of_skipping_reviews(tmp_path):
    reports = tmp_path / "reports"
    _write(reports / "review_training_update_2026-12-26.json", {
        "review_date": "2026-12-26",
        "sports": {"NBA": {"trained_games_after": 40500}},
    })

    with pytest.raises(ValueError, match="NBA_MODEL_ARTIFACT_STALE"):
        validate_artifact_training_count("NBA", 40482, reports)


def test_matching_artifact_passes_provenance_gate(tmp_path):
    reports = tmp_path / "reports"
    _write(reports / "review_training_update_2026-12-26.json", {
        "review_date": "2026-12-26",
        "sports": {"FOOTBALL": {"trained_games_after": 90059}},
    })

    result = validate_artifact_training_count("FOOTBALL", 90059, reports)
    assert result["status"] == "MATCHED"

def test_same_day_later_review_with_higher_count_supersedes_deployment(tmp_path):
    reports = tmp_path / "reports"
    _write(reports / "deployments" / "CBA_CURRENT_SEASON_2026-12-30.json", {
        "deployment_id": "CBA-CURRENT-SEASON-2026-12-30",
        "sport": "CBA",
        "status": "DEPLOYED_PRODUCTION_SMOKE_TEST_PASSED",
        "training_games": 4539,
    })
    _write(reports / "review_training_update_2026-12-30.json", {
        "review_date": "2026-12-30",
        "sports": {"CBA": {"trained_games_after": 4540}},
    })

    assert expected_training_state("CBA", reports)[0] == 4540

