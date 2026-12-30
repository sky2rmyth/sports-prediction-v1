import json

from SHARED.run_prediction_request import run_request


def test_automated_nba_request_runs_and_archives_residual_shadow(tmp_path):
    request_dir = tmp_path / "requests" / "predictions"
    request_dir.mkdir(parents=True)
    request_path = request_dir / "NBA-shadow-e2e.json"
    request_path.write_text(json.dumps({
        "sport": "NBA",
        "competition": "NBA",
        "event_id": "nba-shadow-e2e-test",
        "home_team": "Boston Celtics",
        "away_team": "Los Angeles Lakers",
        "simulations": 1000,
        "seed": 20261230,
    }), encoding="utf-8")

    result = run_request(request_path, root=tmp_path)
    shadow = result["score_residual_shadow"]
    assert shadow["status"] == "SHADOW_ONLY"
    assert shadow["official_forecast_source"] == "baseline_only"
    assert shadow["candidate_published"] is False
    assert shadow["monte_carlo_iterations"] == 1000
    assert set(shadow["forecasts"]) == {"baseline", "candidate"}
    assert result["simulation"]["iterations"] == 1000

    archive_path = (
        tmp_path / "historical_archive" / "predictions" / "NBA" / "records"
        / f"{result['archive']['canonical_id']}.json"
    )
    archived = json.loads(archive_path.read_text(encoding="utf-8"))
    assert archived["score_residual_shadow"] == shadow
