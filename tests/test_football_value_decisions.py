import pytest

from FOOTBALL.predict import add_recommendations


def _forecast():
    return {
        "sport": "FOOTBALL",
        "probabilities": {"home_win": 0.40, "draw": 0.30, "away_win": 0.30},
        "markets": {
            "asian_handicap_home": {
                "full_win": 0.52, "half_win": 0.0, "push": 0.0,
                "half_loss": 0.0, "full_loss": 0.48,
            },
            "total": {
                "full_win": 0.52, "half_win": 0.0, "push": 0.0,
                "half_loss": 0.0, "full_loss": 0.48,
            },
        },
    }


def test_football_does_not_force_a_side_without_current_paired_odds(monkeypatch):
    monkeypatch.setattr("FOOTBALL.predict.apply_market_calibration", lambda result: result)
    out = add_recommendations(_forecast())
    assert out["recommendations"]["total_goals"] == "NO_ODDS"
    assert out["recommendations"]["asian_handicap"] == "NO_ODDS"
    assert out["recommendations"]["value_checks"]["total_goals"]["status"] == (
        "MISSING_PAIRED_CURRENT_ODDS"
    )


def test_football_selects_positive_ev_not_merely_higher_probability(monkeypatch):
    monkeypatch.setattr("FOOTBALL.predict.apply_market_calibration", lambda result: result)
    page = {
        "current": {
            "home_handicap_odds": 1.0,
            "away_handicap_odds": 0.85,
            "over_odds": 1.0,
            "under_odds": 0.85,
            "odds_format": "hong_kong",
        }
    }
    out = add_recommendations(_forecast(), page_markets=page, min_expected_roi=0.02)
    rec = out["recommendations"]
    assert rec["total_goals"] == "OVER"
    assert rec["total_goals_expected_roi"] == pytest.approx(0.04)
    assert rec["asian_handicap"] == "HOME"
    assert rec["asian_handicap_expected_roi"] == pytest.approx(0.04)


def test_football_returns_no_value_when_both_sides_fail_roi_threshold(monkeypatch):
    monkeypatch.setattr("FOOTBALL.predict.apply_market_calibration", lambda result: result)
    page = {
        "current": {
            "home_handicap_odds": 0.70,
            "away_handicap_odds": 0.70,
            "over_odds": 0.70,
            "under_odds": 0.70,
            "odds_format": "hong_kong",
        }
    }
    out = add_recommendations(_forecast(), page_markets=page, min_expected_roi=0.02)
    assert out["recommendations"]["total_goals"] == "NO_VALUE"
    assert out["recommendations"]["asian_handicap"] == "NO_VALUE"


def test_titan007_current_hk_odds_schema_is_used(monkeypatch):
    monkeypatch.setattr("FOOTBALL.predict.apply_market_calibration", lambda result: result)
    page = {
        "opening": {"asian_handicap_home": 0.75, "total": 3.25},
        "current": {"asian_handicap_home": 0.5, "total": 3.0},
        "odds": {
            "current_asian_handicap_hk": {"home": 1.0, "away": 0.85},
            "current_total_hk": {"over": 1.0, "under": 0.85},
        },
    }
    out = add_recommendations(_forecast(), page_markets=page, min_expected_roi=0.02)
    rec = out["recommendations"]
    assert rec["total_goals"] == "OVER"
    assert rec["asian_handicap"] == "HOME"
    assert rec["value_checks"]["total_goals"]["odds_format"] == "hong_kong"


def test_extreme_favourite_reversal_blocks_1x2_and_asian_handicap(monkeypatch):
    monkeypatch.setattr("FOOTBALL.predict.apply_market_calibration", lambda result: result)
    forecast = {
        "sport": "FOOTBALL",
        "probabilities": {
            "home_win": 0.6084741484,
            "draw": 0.2385437731,
            "away_win": 0.1529820785,
        },
        "markets": {
            "asian_handicap_home": {
                "home_line": 0.75,
                "full_win": 0.8470179215,
                "half_win": 0.0,
                "push": 0.0,
                "half_loss": 0.1077963738,
                "full_loss": 0.0451857047,
            },
            "total": {
                "full_win": 0.2411813104,
                "half_win": 0.0,
                "push": 0.2049491151,
                "half_loss": 0.0,
                "full_loss": 0.5538695745,
            },
        },
    }
    page = {
        "current": {"asian_handicap_home": 0.75, "total": 3.0},
        "odds": {
            "odds_format": "hong_kong",
            "current_1x2_decimal": {
                "home": 4.20, "draw": 3.87, "away": 1.63,
            },
            "current_asian_handicap_hk": {"home": 1.09, "away": 0.80},
            "current_total_hk": {"over": 1.03, "under": 0.86},
        },
    }

    out = add_recommendations(forecast, page_markets=page)
    rec = out["recommendations"]
    diagnostics = out["market_divergence_diagnostics"]

    assert rec["1X2"] == "PASS_MODEL_MARKET_DIVERGENCE"
    assert rec["1X2_model_lean"] == "HOME_WIN"
    assert rec["asian_handicap"] == "PASS_MODEL_MARKET_DIVERGENCE"
    assert rec["asian_handicap_model_lean"] == "HOME"
    assert diagnostics["status"] == "REVIEW_REQUIRED"
    assert diagnostics["markets"]["1X2"]["conflict"] is True
    assert diagnostics["markets"]["1X2"]["market_side_index"] == 2
    assert diagnostics["markets"]["asian_handicap"]["conflict"] is True


def test_market_divergence_gate_does_not_block_when_favourites_agree(monkeypatch):
    monkeypatch.setattr("FOOTBALL.predict.apply_market_calibration", lambda result: result)
    forecast = {
        "sport": "FOOTBALL",
        "probabilities": {"home_win": 0.20, "draw": 0.25, "away_win": 0.55},
        "markets": {
            "asian_handicap_home": {
                "full_win": 0.20, "half_win": 0.0, "push": 0.0,
                "half_loss": 0.0, "full_loss": 0.80,
            },
        },
    }
    page = {
        "odds": {
            "current_1x2_decimal": {"home": 4.5, "draw": 3.8, "away": 1.7},
            "current_asian_handicap_hk": {"home": 1.00, "away": 0.80},
            "odds_format": "hong_kong",
        },
    }
    out = add_recommendations(forecast, page_markets=page)
    assert out["recommendations"]["1X2"] == "AWAY_WIN"
    assert out["recommendations"]["asian_handicap"] == "AWAY"
    assert out["market_divergence_diagnostics"]["status"] == "NO_EXTREME_DIRECTION_CONFLICT"


def test_real_coventry_chelsea_request_respects_current_model_market_divergence_guard():
    import json
    from pathlib import Path
    from FOOTBALL.predict import DEFAULT_MODEL, load_model
    from FOOTBALL.team_aliases import resolve_team

    request_path = Path(__file__).resolve().parents[1] / "requests" / "predictions" / "FOOTBALL-3004010.json"
    request = json.loads(request_path.read_text(encoding="utf-8"))
    model = load_model(DEFAULT_MODEL)
    home = resolve_team(model, request["home_team"])
    away = resolve_team(model, request["away_team"])
    forecast = model.predict(
        home, away,
        asian_handicap_home=request["asian_handicap_home"],
        total_line=request["total_line"],
        simulations=request["simulations"],
        seed=request["seed"],
    )

    out = add_recommendations(forecast, page_markets=request["markets"])
    diagnostics = out["market_divergence_diagnostics"]
    conflicts = diagnostics["markets"]
    any_conflict = any(item.get("conflict") for item in conflicts.values())
    assert diagnostics["threshold"] == 0.25
    assert diagnostics["status"] == (
        "REVIEW_REQUIRED" if any_conflict else "NO_EXTREME_DIRECTION_CONFLICT"
    )
    for market, recommendation in (
        ("1X2", "1X2"),
        ("asian_handicap", "asian_handicap"),
    ):
        item = conflicts.get(market)
        if item and item.get("conflict"):
            assert out["recommendations"][recommendation] == "PASS_MODEL_MARKET_DIVERGENCE"
        else:
            assert out["recommendations"].get(recommendation) != "PASS_MODEL_MARKET_DIVERGENCE"
