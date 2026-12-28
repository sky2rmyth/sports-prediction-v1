import json

from SHARED.run_prediction_request import run_request


def test_request_runner_executes_cba_model_and_writes_complete_archive(tmp_path):
    request_path = tmp_path / "requests" / "predictions" / "cba-743767.json"
    request_path.parent.mkdir(parents=True)
    request = {
        "sport": "CBA",
        "competition": "CBA",
        "event_id": "743767",
        "home_team": "福建晋江文旅",
        "away_team": "浙江稠州金租",
        "source_url": "https://example.com/cba/743767",
        "source_captured_at": "2026-12-20T18:00:00+08:00",
        "kickoff": "2026-12-20T19:35:00+08:00",
        "page_snapshot": "captured match page text",
        "markets": {
            "opening": {"home_spread": 7.5, "total": 175.5},
            "current": {"home_spread": 7.5, "total": 175.5},
            "line_provenance": {"home_spread": {"raw": 7.5, "source_convention": "home_signed", "normalized_home_signed": 7.5}},
            "odds": {"home_spread": 1.90, "away_spread": 1.92, "over": 1.91, "under": 1.91},
        },
        "home_spread": 7.5,
        "source_raw_home_line": 7.5,
        "source_line_convention": "home_signed",
        "company_home_lines": [7.5, 7.5, 7.5],
        "total_line": 175.5,
        "simulations": 1000,
        "seed": 7,
    }
    request_path.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")

    result = run_request(request_path, root=tmp_path)

    assert result["sport"] == "CBA"
    assert result["recommendations"]["winner"] in ("HOME", "AWAY")
    assert result["recommendations"]["handicap"] == "NO_PRICE_EVALUATION"
    assert result["recommendations"]["total"] == "NO_PRICE_EVALUATION"
    assert result["archive"]["canonical_id"] == "CBA-0001"
    assert result["market_movement_diagnostics"]["status"] == "NO_DIRECTIONAL_CONFLICT"
    assert result["market_movement_diagnostics"]["probabilities_adjusted"] is False

    record_path = tmp_path / "historical_archive" / "predictions" / "CBA" / "records" / "CBA-0001.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["page_extraction"]["extraction_status"] == "VERIFIED_PAGE_INPUT"
    assert record["markets"]["page"]["opening"]["home_spread"] == 7.5
    assert record["model"]["trained_games"] >= 4347
    assert record["market_movement_diagnostics"]["status"] == "NO_DIRECTIONAL_CONFLICT"
    assert record["market_movement_diagnostics"]["probabilities_adjusted"] is False

    report_path = tmp_path / result["output_file"]
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["archive"]["canonical_id"] == "CBA-0001"
    assert report["market_movement_diagnostics"]["status"] == "NO_DIRECTIONAL_CONFLICT"
