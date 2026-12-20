"""Create immutable, sport-isolated match records for every candidate forecast."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any

from SHARED.archive import append_match_revision, next_match_id, write_match_record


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
    root_path = Path(root)
    records_dir = root_path / sport / "records"
    if records_dir.exists():
        for existing_path in records_dir.glob(f"{sport}-*.json"):
            import json
            existing = json.loads(existing_path.read_text(encoding="utf-8"))
            if str(existing.get("event_id")) == str(event_id):
                revisions = existing.get("revisions", [])
                revision_id = f"forecast-{len(revisions) + 1:03d}"
                revision = {
                    "revision_id": revision_id,
                    "created_at": decision_at,
                    "reason": "new pregame forecast for an already archived fixture",
                    "forecast": result,
                    "source_url": source_url,
                }
                path, digest = append_match_revision(root_path, sport, existing["canonical_id"], revision)
                return {"canonical_id": existing["canonical_id"], "revision_id": revision_id,
                        "path": str(path), "sha256": digest}
    canonical_id = next_match_id(root, sport)
    markets = result.get("markets", {})
    missing = []
    if not source_url:
        missing.append("source_url_or_page_snapshot")
    if not kickoff:
        missing.append("kickoff_or_tipoff")
    if not markets:
        missing.append("exact_market_lines")
    page_markets = result.get("page_markets", {})
    if not page_markets.get("opening"):
        missing.append("opening_lines")
    if not page_markets.get("current"):
        missing.append("current_lines")
    if not page_markets.get("odds"):
        missing.append("market_odds")
    if not source_captured_at:
        missing.append("original_page_capture_timestamp")
    page_snapshot = result.get("page_snapshot")
    if not page_snapshot:
        missing.append("immutable_page_snapshot")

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
            "extraction_status": "VERIFIED_PAGE_INPUT" if page_snapshot and source_url and not missing else "PARTIAL_MODEL_INPUT",
            "source_url": source_url,
            "page_snapshot": page_snapshot,
            "missing_fields": missing,
            "conflicts": [],
        },
        "markets": {"page": page_markets, "model": markets},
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
