from __future__ import annotations

import json
import pickle

import FOOTBALL.predict as runner
from FOOTBALL.model import FootballPregameModel


def test_loader_uses_eligible_calibration_temperature_for_joint_score_matrix(tmp_path, monkeypatch):
    model_path = tmp_path / "football.pkl"
    with model_path.open("wb") as stream:
        pickle.dump(FootballPregameModel(trained_games=120), stream)

    production = tmp_path / "production.json"
    research = tmp_path / "research.json"
    production.write_text(json.dumps({
        "schema_version": 3,
        "football_1x2": {"temperature": 1.12, "samples": 40},
    }), encoding="utf-8")
    research.write_text(json.dumps({
        "schema_version": 2,
        "football_1x2": {"temperature": 1.08, "samples": 10,
                         "validation_samples": 6, "validation_status": "PASSED",
                         "baseline_brier": 0.60, "candidate_brier": 0.59,
                         "baseline_log_loss": 1.00, "candidate_log_loss": 0.99},
    }), encoding="utf-8")
    monkeypatch.setattr(runner, "DEFAULT_ARTIFACT", production)
    monkeypatch.setattr(runner, "RESEARCH_ARTIFACT", research)

    loaded = runner.load_model(model_path)
    assert abs(loaded.probability_temperature - (1 + 0.08 * 10 / 30)) < 1e-12
