from FOOTBALL.context_shadow import capture_is_pre_kickoff, fixture_key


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


def test_pre_kickoff_comparison_normalizes_utc_offsets():
    assert capture_is_pre_kickoff("2026-12-31T16:30:00+08:00", "2026-12-31T09:00:00Z")

# Research workflow trigger after the workflow was installed on the default branch.
