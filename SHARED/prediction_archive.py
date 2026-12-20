"""Create immutable, sport-isolated match records for every candidate forecast."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any

from SHARED.archive import next_match_id, write_match_record


def archive_forecast(
    root: str | Path,
    *,
    sport: str,
    competition: str,
    home_team: str,
    away_team: str,
    result: dict[str, Any],
    event_id: str | None = None,
    source_url: str | None = None,
    kickoff: str | None = None,
    source_captured_at: str | None = None,
) -> dict[str, str]:
    """Append one complete prediction envelope; never overwrite an existing ID."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    captured = source_captured_at or now
    decision_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    event_id = event_id or "generated-" + sha256(
        f"{sport}|{competition}|{captured[:10]}|{home_team}|{away_team}".encode("utf-8")
    ).hexdigest()[:16]
    canonical_id = next_match_id(root, sport)
    markets = result.get("markets", {})
    missing = []
    if not source_url:
        missing.append("source_url_or_page_snapshot")
    if not kickoff:
        missing.append("kickoff_or_tipoff")
    if not markets:
        missing.append("exact_market_lines")
    if not source_captured_at:
        missing.append("original_page_capture_timestamp")
    record = {
        "canonical_id": canonical_id,
        "sport": sport,
        "competition": competition,
        "event_id": str(event_id),
        "source_captured_at": captured,
        "decision_at": decision_at,
        "model_version": str(result.get("model", f"{sport.lower()}-candidate")),
        "identity": {
            "canonical_id": canonical_id,
            "sport": sport,
            "competition": competition,
            "home_team": home_team,
            "away_team": away_team,
            "kickoff": kickoff,
        },
        "page_extraction": {
            "extraction_status": "VERIFIED_PAGE_INPUT" if source_url and not missing else "PARTIAL_MODEL_INPUT",
            "source_url": source_url,
            "missing_fields": missing,
            "conflicts": [],
        },
        "markets": markets,
        "context": {},
        "model": {
            "model_name": result.get("model"),
            "trained_games": result.get("trained_games"),
            "probabilities": result.get("probabilities", {}),
            "uncertainty": result.get("uncertainty", {}),
        },
        "analysis": {
            "recommendations": result.get("recommendations", {}),
            "model_status": result.get("model_status", "CANDIDATE"),
            "note": "Model forecast archived as a first-party validation sample; market settlement must be appended after the event.",
        },
        "simulation": result.get("simulation", {}),
        "decision": result.get("recommendations", {}),
        "archive": {
            "created_at": decision_at,
            "source_url": source_url,
            "record_sha256": None,
        },
        "post_match": None,
    }
    path, digest = write_match_record(root, record)
    return {"canonical_id": canonical_id, "path": str(path), "sha256": digest}
