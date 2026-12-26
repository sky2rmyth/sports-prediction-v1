from SHARED.build_review_dataset import extract_decision, latest_forecast_view


def test_cba_review_uses_latest_revision_not_stale_analysis_recommendations():
    record = {
        "sport": "CBA",
        "analysis": {"recommendations": {"handicap": "AWAY", "total": "OVER"}},
        "decision": {"handicap": "AWAY", "total": "OVER"},
        "revisions": [
            {
                "created_at": "2026-12-25T10:00:00+00:00",
                "forecast": {
                    "recommendations": {"handicap": "HOME", "total": "UNDER"},
                    "probabilities": {"home_win": 0.61, "away_win": 0.39},
                    "markets": {
                        "home_handicap": {"home_line": -4.5, "home_cover": 0.62, "away_cover": 0.38},
                        "total": {"line": 181.5, "over": 0.41, "under": 0.59},
                    },
                },
            },
            {
                "created_at": "2026-12-25T09:00:00+00:00",
                "forecast": {
                    "recommendations": {"handicap": "AWAY", "total": "OVER"},
                    "probabilities": {"home_win": 0.45, "away_win": 0.55},
                    "markets": {},
                },
            },
        ],
    }

    projected = latest_forecast_view(record)
    assert projected["_latest_revision_applied"] is True
    assert projected["decision"] == {"handicap": "HOME", "total": "UNDER"}
    assert extract_decision(projected, "CBA") == {"handicap": "HOME", "total": "UNDER"}
