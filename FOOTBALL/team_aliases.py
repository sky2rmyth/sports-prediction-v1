"""Resolve football team labels strictly against the football-only training corpus."""
from __future__ import annotations
import re
from difflib import get_close_matches


def _norm(value: str) -> str:
    return re.sub(r"[\W_]", "", value.casefold())


# Common source-site labels -> historical-corpus naming variants.
# Resolution remains strict: an alias is accepted only when its target exists
# in the loaded football model's actual training teams.
ALIASES = {
    "布伦特福德": ("Brentford FC", "Brentford"),
    "水晶宫": ("Crystal Palace FC", "Crystal Palace"),
    "brighton": (
        "Brighton & Hove Albion",
        "Brighton and Hove Albion",
        "Brighton Hove Albion",
    ),
    # Titan007 Chinese labels -> exact names present in the trained model artifact.
    "阿德莱德联": ("Adelaide United",),
    "纽卡斯尔喷气机": ("Newcastle United Jets",),
    "布里斯班狮吼": ("Brisbane Roar",),
    "珀斯光荣": ("Perth Glory",),
    "melbournecity": ("Melbourne City FC",),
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
