from FOOTBALL.context_shadow import capture_is_pre_kickoff, chronological_group_split, fixture_key, match_completed_fixture


def test_capture_must_be_strictly_before_kickoff():
    assert capture_is_pre_kickoff("2026-12-31T08:00:00Z", "2026-12-31T09:00:00Z")
    assert not capture_is_pre_kickoff("2026-12-31T09:00:00Z", "2026-12-31T09:00:00Z")
    assert not capture_is_pre_kickoff("2026-12-31T10:00:00Z", "2026-12-31T09:00:00Z")


def test_capture_requires_timezone_aware_timestamps():
    assert not capture_is_pre_kickoff("2026-12-31T08:00:00", "2026-12-31T09:00:00Z")
    assert not capture_is_pre_kickoff("not-a-date", "2026-12-31T09:00:00Z")


def test_fixture_join_key_preserves_home_away_order():
    assert fixture_key("2026-12-31", " Arsenal ", "Chelsea") == (
        "2026-12-31", "arsenal", "chelsea"
    )
    assert fixture_key("2026-12-31", "Chelsea", "Arsenal") != fixture_key(
        "2026-12-31", "Arsenal", "Chelsea"
    )


def test_timestamp_offsets_are_compared_as_absolute_instants():
    assert capture_is_pre_kickoff("2027-01-01T16:30:00+08:00", "2027-01-01T09:00:00Z")


def test_future_context_timestamp_is_rejected():
    assert not capture_is_pre_kickoff("2027-01-02T00:00:00Z", "2027-01-01T23:00:00Z")


def test_chronological_split_sorts_samples_and_keeps_same_date_together():
    samples = [
        {"date": "2027-01-08", "event_id": "late-a"},
        {"date": "2027-01-01", "event_id": "early-a"},
        {"date": "2027-01-08", "event_id": "late-b"},
        {"date": "2027-01-02", "event_id": "early-b"},
        {"date": "2027-01-03", "event_id": "mid-a"},
        {"date": "2027-01-04", "event_id": "mid-b"},
        {"date": "2027-01-05", "event_id": "mid-c"},
        {"date": "2027-01-06", "event_id": "mid-d"},
        {"date": "2027-01-07", "event_id": "mid-e"},
    ]
    split = chronological_group_split(samples)
    assert split["status"] == "READY"
    assert split["method"] == "strict_date_group_70_15_15"
    assert split["train_date_range"][1] < split["validation_date_range"][0]
    assert split["validation_date_range"][1] < split["holdout_date_range"][0]
    assert split["train_rows"] + split["validation_rows"] + split["holdout_rows"] == len(samples)
    assert split["same_date_rows_must_remain_in_one_partition"] is True
    # Both Jan 8 fixtures remain in the same final holdout date group.
    assert split["holdout_date_range"] == ["2027-01-08", "2027-01-08"]


def test_chronological_split_blocks_when_fewer_than_three_distinct_dates():
    split = chronological_group_split([
        {"date": "2027-01-01", "event_id": "a"},
        {"date": "2027-01-01", "event_id": "b"},
        {"date": "2027-01-02", "event_id": "c"},
    ])
    assert split["status"] == "BLOCKED_INSUFFICIENT_DISTINCT_DATES"
    assert split["train_rows"] == 0
    assert split["validation_rows"] == 0
    assert split["holdout_rows"] == 3


def test_fixture_join_accepts_unique_one_day_utc_local_offset():
    by_fixture = {
        ("2026-12-29", "everton", "manchester city"): [
            {"date": "2026-12-29", "home_team": "Everton", "away_team": "Manchester City",
             "home_score": 0, "away_score": 0}
        ]
    }
    game, audit = match_completed_fixture(
        "2026-12-30T03:30:00+08:00", "Everton", "Manchester City", by_fixture
    )
    assert game is not None
    assert audit["method"] == "unique_ordered_teams_within_one_day"
    assert audit["source_date_offset_days"] == -1


def test_fixture_join_never_reverses_home_and_away():
    by_fixture = {
        ("2026-12-29", "manchester city", "everton"): [
            {"date": "2026-12-29", "home_team": "Manchester City", "away_team": "Everton"}
        ]
    }
    game, audit = match_completed_fixture(
        "2026-12-30T03:30:00+08:00", "Everton", "Manchester City", by_fixture
    )
    assert game is None
    assert audit["method"] == "NO_UNIQUE_MATCH_WITHIN_ONE_DAY"


def test_fixture_join_rejects_ambiguous_matches_inside_offset_window():
    by_fixture = {
        ("2026-12-29", "everton", "manchester city"): [
            {"date": "2026-12-29", "home_team": "Everton", "away_team": "Manchester City"}
        ],
        ("2026-12-30", "everton", "manchester city"): [
            {"date": "2026-12-30", "home_team": "Everton", "away_team": "Manchester City"}
        ],
    }
    game, audit = match_completed_fixture(
        "2026-12-30T03:30:00+08:00", "Everton", "Manchester City", by_fixture
    )
    assert game is None
    assert audit["candidate_count"] == 2


def test_fixture_key_normalizes_common_suffixes_and_known_chinese_labels():
    assert fixture_key("2026-12-30", "阿斯顿维拉", "利物浦") == (
        "2026-12-30", "aston villa", "liverpool"
    )
    assert fixture_key("2026-12-30", "Central Coast Mariners", "Melbourne City FC") == (
        "2026-12-30", "central coast mariners", "melbourne city"
    )
    assert fixture_key("2026-12-30", "Brighton", "Tottenham Hotspur FC") == (
        "2026-12-30", "brighton hove albion", "tottenham hotspur"
    )
