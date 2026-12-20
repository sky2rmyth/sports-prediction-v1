"""Sport-scoped canonical record identifiers."""

from enum import StrEnum


class Sport(StrEnum):
    NBA = "NBA"
    CBA = "CBA"
    FOOTBALL = "FOOTBALL"


def canonical_id(sport: Sport, sequence: int) -> str:
    if sequence < 1:
        raise ValueError("sequence must be >= 1")
    return f"{sport.value}-{sequence:04d}"
