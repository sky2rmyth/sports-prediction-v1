import pytest

from FOOTBALL.model import _settlement_bucket


@pytest.mark.parametrize(
    ("line", "home_goal_difference", "expected"),
    [
        (-0.25, 1, "full_win"),
        (-0.25, 0, "half_loss"),
        (-0.25, -1, "full_loss"),
        (-0.50, 1, "full_win"),
        (-0.50, 0, "full_loss"),
        (-0.50, -1, "full_loss"),
        (-0.75, 2, "full_win"),
        (-0.75, 1, "half_win"),
        (-0.75, 0, "full_loss"),
        (-0.75, -1, "full_loss"),
    ],
)
def test_home_favourite_quarter_handicap_settlement(line, home_goal_difference, expected):
    assert _settlement_bucket(home_goal_difference, line) == expected


@pytest.mark.parametrize(
    ("line", "home_goal_difference"),
    [(-0.25, 1), (-0.50, 1), (-0.75, 1), (-0.75, 2)],
)
def test_home_win_cannot_be_home_handicap_loss_or_push(line, home_goal_difference):
    assert _settlement_bucket(home_goal_difference, line) in {"full_win", "half_win"}


@pytest.mark.parametrize("line", [-0.25, -0.50, -0.75])
def test_home_and_away_handicap_settlement_are_mirrors(line):
    for difference in range(-5, 6):
        home = _settlement_bucket(difference, line)
        away = _settlement_bucket(-difference, -line)
        mirror = {
            "full_win": "full_loss",
            "half_win": "half_loss",
            "push": "push",
            "half_loss": "half_win",
            "full_loss": "full_win",
        }
        assert away == mirror[home]


@pytest.mark.parametrize("total_line", [2.25, 2.50, 2.75, 3.0])
def test_over_under_settlement_are_mirrors(total_line):
    mirror = {
        "full_win": "full_loss",
        "half_win": "half_loss",
        "push": "push",
        "half_loss": "half_win",
        "full_loss": "full_win",
    }
    for total_goals in range(10):
        over = _settlement_bucket(total_goals, -total_line)
        under = _settlement_bucket(-total_goals, total_line)
        assert under == mirror[over]
