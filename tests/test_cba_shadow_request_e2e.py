import json

from SHARED.run_prediction_request import run_request


def test_automated_cba_request_runs_and_archives_score_projection_shadow(tmp_path):
    request_dir = tmp_path / "requests" / "predictions"
    request_dir.mkdir(parents=True)
    request_path = request_dir / "CBA-shadow-e2e.json"
    request_path.write_text(json.dumps({
        "sport": "CBA",
        "competition": "CBA",
        "event_id": "cba-shadow-e2e-test",
        "home_team": "Beijing Ducks",
        "away_team": "Guangdong Southern Tigers",
        "simulations": 1000,
        "seed": 20261230,
    }), encoding="utf-8")

    result = run_request(request_path, root=tmp_path)
    shadow = result["score_projection_shadow"]
    assert shadow["status"] == "SHADOW_ONLY"
    assert shadow["scope"] == "score_projection_research"
    assert shadow["official_forecast_source"] == "production_baseline_only"
    assert shadow["candidate_published"] is False
    assert shadow["market_probabilities_are_diagnostic_only"] is True
    assert shadow["monte_carlo_iterations"] == 1000
    assert shadow["candidate_parameters"]["score_bias_alpha"] == 0.03
    assert shadow["candidate_trained_games"] == 4539
    assert set(shadow["forecasts"]) == {"baseline", "candidate"}
    assert result["simulation"]["iterations"] == 1000

    # Baseline score projection is the official production projection;
    # candidate output remains separately labelled and cannot replace it.
    assert shadow["forecasts"]["baseline"]["projected_total"] == result["projected_total"]
    assert shadow["forecasts"]["candidate"]["projected_total"] != result["projected_total"]
    assert "recommendations" not in shadow["forecasts"]["candidate"]

    archive_path = (
        tmp_path / "historical_archive" / "predictions" / "CBA" / "records"
        / f"{result['archive']['canonical_id']}.json"
    )
    archived = json.loads(archive_path.read_text(encoding="utf-8"))
    assert archived["score_projection_shadow"] == shadow
    assert archived["model"]["projected_total"] == result["projected_total"]
