"""Sport-neutral evaluation utilities; contains no fitted or sport-specific state."""
from __future__ import annotations

from math import log
from typing import Iterable, Iterator


def multiclass_brier(rows: Iterable[tuple[dict[str, float], str]]) -> float:
    items = list(rows)
    if not items:
        raise ValueError("at least one evaluation row is required")
    classes = sorted({key for probs, _ in items for key in probs})
    if not classes:
        raise ValueError("probability dictionaries cannot be empty")
    total = 0.0
    for probs, actual in items:
        if actual not in classes:
            raise ValueError(f"actual class {actual!r} missing from probability keys")
        if abs(sum(probs.get(k, 0.0) for k in classes)-1.0) > 1e-5:
            raise ValueError("class probabilities must sum to one")
        total += sum((probs.get(k, 0.0)-(1.0 if k == actual else 0.0))**2
                     for k in classes)
    return total/len(items)


def multiclass_log_loss(rows: Iterable[tuple[dict[str, float], str]],
                        epsilon: float = 1e-15) -> float:
    items = list(rows)
    if not items:
        raise ValueError("at least one evaluation row is required")
    return -sum(log(max(epsilon, min(1.0, probs.get(actual, 0.0))))
                for probs, actual in items)/len(items)


def binary_brier(probabilities: Iterable[float], outcomes: Iterable[int]) -> float:
    pairs = list(zip(probabilities, outcomes, strict=True))
    if not pairs:
        raise ValueError("at least one evaluation row is required")
    if any(p < 0 or p > 1 for p, _ in pairs) or any(y not in (0, 1) for _, y in pairs):
        raise ValueError("probabilities must be in [0,1] and outcomes must be 0/1")
    return sum((p-y)**2 for p, y in pairs)/len(pairs)


def walk_forward_splits(n_rows: int, min_train: int, test_size: int,
                        step: int | None = None) -> Iterator[tuple[range, range]]:
    """Yield expanding-window train/test index ranges; never random-shuffle time."""
    if min_train < 1 or test_size < 1 or n_rows <= min_train:
        raise ValueError("invalid row counts for walk-forward validation")
    stride = test_size if step is None else step
    if stride < 1:
        raise ValueError("step must be >= 1")
    start = min_train
    while start < n_rows:
        end = min(n_rows, start+test_size)
        yield range(0, start), range(start, end)
        start += stride
