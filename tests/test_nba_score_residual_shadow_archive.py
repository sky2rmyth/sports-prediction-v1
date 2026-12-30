import json

from SHARED.prediction_archive import archive_forecast


def test_nba_score_residual_shadow_is_archived_separately(tmp_path):
    shadow = {
        "status": "SHADOW_ONLY",
        "candidate_published": False,
        "official_forecast_source": "baseline_only",
        "candidate_offsets": {"home": -0.5037217040584814, "away": -1.0391630955381896},
        "monte_carlo_iterations": 1000,
        "forecasts": {"baseline": {"projected_total": 220.0},
                      "candidate": {"projected_total": 218.5}},
    }
    result = {
        "sport": "NBA",
        "model": "nba-rolling-elo-score-v2",
        "probabilities": {"home_win": 0.6, "away_win": 0.4, "tie": 0.0},
        "simulation": {"iterations": 1000, "seed": 123},
        "recommendations": {"winner": "HOME", "winner_probability": 0.6},
        "score_residual_shadow": shadow,
    }
    saved = archive_forecast(
        tmp_path, sport="NBA", competition="NBA",
        home_team="Boston Celtics", away_team="Los Angeles Lakers",
        result=result, event_id="shadow-archive-test",
    )
    record = json.loads((tmp_path / saved["path"]).read_text(encoding="utf-8"))
    assert record["score_residual_shadow"] == shadow
    assert record["decision"]["winner"] == "HOME"
    assert record["model"]["probabilities"]["home_win"] == 0.6
