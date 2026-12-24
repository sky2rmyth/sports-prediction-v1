from SHARED.build_legacy_handicap_settlement_audit import build_audit, settle_handicap


def test_nba_signed_home_line_examples():
    assert settle_handicap(108, 119, -4.5, "AWAY") == "FULL_WIN"
    assert settle_handicap(99, 91, -4.5, "AWAY") == "FULL_LOSS"
    assert settle_handicap(128, 107, -6.5, "AWAY") == "FULL_LOSS"
    assert settle_handicap(106, 114, 5.5, "HOME") == "FULL_LOSS"


def test_football_quarter_handicap_settlement():
    assert settle_handicap(1, 1, 0.0, "AWAY") == "PUSH"
    assert settle_handicap(2, 0, 0.75, "HOME") == "FULL_WIN"
    assert settle_handicap(0, 3, 0.25, "HOME") == "FULL_LOSS"
    assert settle_handicap(3, 0, -2.5, "AWAY") == "FULL_LOSS"
    assert settle_handicap(1, 0, -0.25, "HOME") == "HALF_LOSS"


def test_report_keeps_duplicate_bookmaker_rows_out_of_fixture_count():
    diagnostics = {"databases": [{
        "sport": "NBA",
        "fixtures": [{
            "event_id": "1", "home_team": "H", "away_team": "A",
            "source_verified_result": {"home_score": 100, "away_score": 95, "result_verification": "VERIFIED"},
            "markets": {"spread": {"prediction_details": [
                {"selection": "HOME", "line": -3.5, "model_probability": 0.6, "decision": "NO_BET"},
                {"selection": "HOME", "line": -3.5, "model_probability": 0.6, "decision": "NO_BET"},
                {"selection": "HOME", "line": -3.5, "model_probability": 0.6, "decision": "NO_BET"},
            ]}},
        }],
    }]}
    sport = build_audit(diagnostics)["by_sport"]["NBA"]
    assert sport["fixture_level_primary_forecast_count"] == 1
    assert sport["fixture_level_primary_outcome_counts"]["FULL_WIN"] == 1
    assert sport["fixtures"][0]["unique_line_probability_groups"] == 1
