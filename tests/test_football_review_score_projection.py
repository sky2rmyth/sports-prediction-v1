# Regression coverage for archived football expected-goals score residuals.
import pytest

from SHARED.build_review_dataset import build_one, latest_forecast_view


def test_football_expected_goals_are_preserved_and_evaluated_in_review():
    record = {
        "canonical_id": "FOOTBALL-9999",
        "sport": "FOOTBALL",
        "decision": {},
        "archive": {"decision_at": "2026-12-26T10:00:00+00:00"},
        "identity": {"kickoff": "2026-12-27T10:00:00+00:00"},
        "markets": {},
        "model": {},
        "page_extraction": {},
        "revisions": [{
            "revision_id": "forecast-001",
            "created_at": "2026-12-26T10:00:00+00:00",
            "forecast": {
                "model": "football-test",
                "recommendations": {
                    "1X2": "HOME_WIN",
                    "1X2_probability": 0.6,
                    "asian_handicap": "HOME",
                    "asian_handicap_positive_settlement_probability": 0.6,
                    "total_goals": "OVER",
                    "total_positive_settlement_probability": 0.6,
                },
                "markets": {
                    "asian_handicap_home": {
                        "home_line": -0.5,
                        "full_win": 0.6,
                        "full_loss": 0.4,
                        "half_win": 0.0,
                        "half_loss": 0.0,
                    },
                    "total": {
                        "line": 2.5,
                        "full_win": 0.6,
                        "full_loss": 0.4,
                        "half_win": 0.0,
                        "half_loss": 0.0,
                    },
                },
                "page_markets": {
                    "current": {
                        "actual_asian_handicap_home_consensus": -0.5,
                        "main_total": 2.5,
                    }
                },
                "probabilities": {
                    "home_win": 0.6,
                    "draw": 0.2,
                    "away_win": 0.2,
                },
                "expected_home_goals": 1.8,
                "expected_away_goals": 0.9,
                "expected_total_goals": 2.7,
            },
        }],
    }

    projected = latest_forecast_view(record)
    assert projected["model"]["projected_home_score"] == 1.8
    assert projected["model"]["projected_away_score"] == 0.9
    assert projected["model"]["expected_total_goals"] == 2.7

    sample = build_one(projected, {"home_score": 2, "away_score": 1})
    assert sample["prediction"]["score_projection"] == {
        "home_score": 1.8,
        "away_score": 0.9,
        "total": 2.7,
        "margin": 0.9,
        "source": "archived_expected_goals",
    }
    assert sample["score_error"]["home"] == pytest.approx(0.2)
    assert sample["score_error"]["away"] == pytest.approx(0.1)
    assert sample["score_error"]["total"] == pytest.approx(0.3)
    assert sample["score_error"]["margin"] == pytest.approx(0.1)
