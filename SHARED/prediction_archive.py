"""Create immutable, sport-isolated match records for every candidate forecast."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from typing import Any

from SHARED.archive import append_match_revision, next_match_id, write_match_record

ALLOWED_SPORTS = {"NBA", "CBA", "FOOTBALL"}


def sync_id_sequence(root: str | Path, sport: str, canonical_id: str | None = None) -> dict[str, int]:
    """Reconcile the persisted sequence with every canonical record before returning."""
    if sport not in ALLOWED_SPORTS:
        raise ValueError(f"unsupported sport: {sport!r}")
    root_path = Path(root)
    sequence_path = root_path / "ID_SEQUENCE.json"
    if sequence_path.exists():
        raw = json.loads(sequence_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("ID_SEQUENCE.json must contain a JSON object")
        sequence = {}
        for key in ALLOWED_SPORTS:
            value = raw.get(key, 0)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"ID_SEQUENCE.json field {key} must be a non-negative integer")
            sequence[key] = value
    else:
        sequence = {key: 0 for key in ALLOWED_SPORTS}

    records_dir = root_path / sport / "records"
    pattern = re.compile(rf"^{re.escape(sport)}-(\d+)\.json$")
    highest = sequence[sport]
    if records_dir.exists():
        for path in records_dir.glob("*.json"):
            match = pattern.fullmatch(path.name)
            if match:
                highest = max(highest, int(match.group(1)))
    if canonical_id is not None:
        match = pattern.fullmatch(f"{canonical_id}.json")
        if not match:
            raise ValueError("canonical_id does not match sport sequence")
        highest = max(highest, int(match.group(1)))
    sequence[sport] = highest

    sequence_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = sequence_path.with_suffix(sequence_path.suffix + ".tmp")
    serialized = json.dumps(sequence, ensure_ascii=False, indent=2) + "\n"
    with temporary.open("w", encoding="utf-8") as stream:
        stream.write(serialized)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, sequence_path)
    return sequence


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
    if sport not in ALLOWED_SPORTS:
        raise ValueError(f"unsupported sport: {sport!r}")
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
                sync_id_sequence(root_path, sport, existing["canonical_id"])
                return {"canonical_id": existing["canonical_id"], "revision_id": revision_id,
                        "path": str(path), "sha256": digest}

    # Reconcile first; record creation uses exclusive mode and therefore refuses ID reuse.
    sync_id_sequence(root_path, sport)
    canonical_id = next_match_id(root_path, sport)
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
        "market_movement_diagnostics": result.get("market_movement_diagnostics", {
            "status": "NOT_AVAILABLE",
            "probabilities_adjusted": False,
        }),
        "archive": {
            "created_at": decision_at,
            "source_url": source_url,
            "record_sha256": None,
        },
        "post_match": None,
    }
    path, digest = write_match_record(root_path, record)
    # Update the persistent counter only after the immutable record exists.
    sync_id_sequence(root_path, sport, canonical_id)
    return {"canonical_id": canonical_id, "path": str(path), "sha256": digest}
