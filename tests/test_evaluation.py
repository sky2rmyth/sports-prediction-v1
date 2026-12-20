import pytest

from SHARED.evaluation import (
    binary_brier, multiclass_brier, multiclass_log_loss, walk_forward_splits
)


def test_multiclass_metrics():
    rows = [
        ({"home": 0.8, "draw": 0.1, "away": 0.1}, "home"),
        ({"home": 0.2, "draw": 0.3, "away": 0.5}, "away"),
    ]
    assert multiclass_brier(rows) >= 0
    assert multiclass_log_loss(rows) > 0


def test_binary_brier_and_validation():
    assert binary_brier([0.9, 0.2], [1, 0]) == pytest.approx(0.025)
    with pytest.raises(ValueError):
        binary_brier([1.2], [1])


def test_walk_forward_never_trains_on_future_rows():
    splits = list(walk_forward_splits(11, min_train=5, test_size=2))
    assert list(splits[0][0]) == [0, 1, 2, 3, 4]
    assert list(splits[0][1]) == [5, 6]
    assert list(splits[1][0]) == list(range(7))
    assert list(splits[1][1]) == [7, 8]
    assert list(splits[-1][1]) == [9, 10]
