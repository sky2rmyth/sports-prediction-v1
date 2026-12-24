from SHARED.build_legacy_total_settlement_audit import build_audit, settle_total


def test_quarter_line_total_settlement():
    assert settle_total(2, 2.25, "UNDER") == "HALF_WIN"
    assert settle_total(3, 2.75, "UNDER") == "HALF_LOSS"
    assert settle_total(3, 2.75, "OVER") == "HALF_WIN"
    assert settle_total(2, 2.0, "UNDER") == "PUSH"
    assert settle_total(2, 2.5, "UNDER") == "FULL_WIN"


def test_duplicate_bookmaker_rows_collapse_to_unique_line_probability_group():
    diagnostics = {
        "databases": [{
            "sport": "FOOTBALL",
            "fixtures": [{
                "event_id": "x",
                "home_team": "A",
                "away_team": "B",
                "source_verified_result": {
                    "home_score": 1, "away_score": 1,
                    "result_verification": "VERIFIED",
                    "source_urls": ["https://example.com/match"],
                },
                "markets": {
                    "total": {"prediction_details": [
                        {"selection": "UNDER", "line": 2.5, "model_probability": 0.6,
                         "decision": "UNDER", "odds": 1.9},
                        {"selection": "UNDER", "line": 2.5, "model_probability": 0.6,
                         "decision": "UNDER", "odds": 2.0},
                    ]}
                },
            }],
        }],
    }
    report = build_audit(diagnostics)
    sport = report["by_sport"]["FOOTBALL"]
    assert sport["unique_line_probability_groups"] == 1
    assert sport["fixtures"][0]["source_prediction_rows"] == 2
    assert sport["fixtures"][0]["unique_forecasts"][0]["source_prediction_rows"] == 2
    assert sport["fixtures"][0]["unique_forecasts"][0]["outcome"] == "FULL_WIN"
    assert sport["fixtures"][0]["fixture_level_primary_forecast"]["selection"] == "UNDER"
    assert sport["fixtures"][0]["fixture_level_primary_forecast"]["outcome"] == "FULL_WIN"
