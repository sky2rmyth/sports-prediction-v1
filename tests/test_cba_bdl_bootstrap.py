from CBA.bdl_bootstrap import normalise_game, write_dataset


def test_normalise_completed_cba_game_uses_shanghai_calendar_date():
    row = normalise_game({
        "id": 17705,
        "season": 2025,
        "season_type": "playoffs",
        "datetime": "2026-06-05T16:30:00Z",
        "status": "final",
        "home_team": {"name": "上海久事"},
        "visitor_team": {"name": "浙江浙商证券"},
        "home_team_score": 103,
        "visitor_team_score": 82,
    })
    assert row["date"] == "2026-06-06"
    assert row["home_score"] == 103
    assert row["provider_game_id"] == "17705"


def test_normalise_skips_live_or_incomplete_game():
    assert normalise_game({"status": "in progress"}) is None
    assert normalise_game({"status": "final", "home_team_score": None}) is None


def test_write_dataset_deduplicates_provider_ids_and_hashes(tmp_path):
    row = normalise_game({
        "id": 1, "season": 2025, "datetime": "2026-06-05T16:30:00Z",
        "status": "final", "home_team": {"name": "A"},
        "visitor_team": {"name": "B"}, "home_team_score": 90,
        "visitor_team_score": 88,
    })
    manifest = write_dataset([row, row], tmp_path / "data.csv.gz",
                             tmp_path / "manifest.json", {"2025": {"completed_games": 1}}, 1)
    assert manifest["completed_games"] == 1
    assert len(manifest["dataset"]["sha256"]) == 64
