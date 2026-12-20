import json

import pytest

from SHARED.archive import next_match_id
from SHARED.prediction_archive import archive_forecast, sync_id_sequence


def _result():
    return {
        "model": "nba-candidate",
        "trained_games": 1000,
        "probabilities": {"home_win": 0.6, "away_win": 0.4},
        "simulation": {"iterations": 20000, "seed": 1},
        "recommendations": {"winner": "HOME"},
        "markets": {"home_handicap": {"home_line": -2.5, "home_cover": 0.55}},
    }


def test_archive_advances_persistent_sequence(tmp_path):
    (tmp_path / "ID_SEQUENCE.json").write_text(
        json.dumps({"NBA": 199, "CBA": 11, "FOOTBALL": 380}), encoding="utf-8"
    )
    saved = archive_forecast(
        tmp_path, sport="NBA", competition="NBA", home_team="Boston Celtics",
        away_team="New York Knicks", event_id="new-event", result=_result(),
        source_url="https://example.com/match", kickoff="2026-12-21T00:00:00Z",
    )
    assert saved["canonical_id"] == "NBA-0200"
    assert json.loads((tmp_path / "ID_SEQUENCE.json").read_text()) == {
        "NBA": 200, "CBA": 11, "FOOTBALL": 380
    }
    assert next_match_id(tmp_path, "NBA") == "NBA-0201"


def test_stale_sequence_is_reconciled_from_records(tmp_path):
    (tmp_path / "ID_SEQUENCE.json").write_text(
        json.dumps({"NBA": 199, "CBA": 11, "FOOTBALL": 380}), encoding="utf-8"
    )
    records = tmp_path / "NBA" / "records"
    records.mkdir(parents=True)
    (records / "NBA-0204.json").write_text("{}", encoding="utf-8")
    repaired = sync_id_sequence(tmp_path, "NBA")
    assert repaired["NBA"] == 204
    assert next_match_id(tmp_path, "NBA") == "NBA-0205"


def test_malformed_sequence_fails_closed(tmp_path):
    (tmp_path / "ID_SEQUENCE.json").write_text('{"NBA": "199"}', encoding="utf-8")
    with pytest.raises(ValueError, match="non-negative integer"):
        sync_id_sequence(tmp_path, "NBA")


def test_sports_have_independent_counters(tmp_path):
    (tmp_path / "ID_SEQUENCE.json").write_text(
        json.dumps({"NBA": 199, "CBA": 11, "FOOTBALL": 380}), encoding="utf-8"
    )
    saved = archive_forecast(
        tmp_path, sport="CBA", competition="CBA", home_team="Shanghai",
        away_team="Jiangsu", event_id="cba-event", result=_result(),
    )
    assert saved["canonical_id"] == "CBA-0012"
    counters = json.loads((tmp_path / "ID_SEQUENCE.json").read_text())
    assert counters == {"NBA": 199, "CBA": 12, "FOOTBALL": 380}
