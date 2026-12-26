"""Resolve football team labels strictly against the football-only training corpus."""
from __future__ import annotations
import re
from difflib import get_close_matches


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())


# Common source-site labels -> historical-corpus naming variants.
# Resolution remains strict: an alias is accepted only when its target exists
# in the loaded football model's actual training teams.
ALIASES = {
    "brighton": (
        "Brighton & Hove Albion",
        "Brighton and Hove Albion",
        "Brighton Hove Albion",
    ),
}


def resolve_team(model, label: str) -> str:
    raw = label.strip()
    if raw in model.teams:
        return raw

    known = {_norm(k): k for k in model.teams}
    normalized = _norm(raw)
    if normalized in known:
        return known[normalized]

    for candidate in ALIASES.get(normalized, ()):
        if candidate in model.teams:
            return candidate
        match = known.get(_norm(candidate))
        if match:
            return match

    suggestions = get_close_matches(raw, list(model.teams), n=5, cutoff=0.55)
    suffix = f" Similar corpus labels: {', '.join(suggestions)}" if suggestions else ""
    raise ValueError(f"Unknown football team '{label}' in the historical training corpus.{suffix}")
