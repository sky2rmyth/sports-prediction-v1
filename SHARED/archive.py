"""Append-only archive helpers with strict UTC timestamp validation."""
from __future__ import annotations

from datetime import datetime, timezone
import copy
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

ALLOWED_SPORTS = {"NBA", "CBA", "FOOTBALL"}
MATCH_REQUIRED_SECTIONS = ("identity", "page_extraction", "markets", "context", "model", "analysis", "simulation", "decision", "archive")
REQUIRED_FIELDS = {
    "canonical_id", "sport", "competition", "event_id",
    "source_captured_at", "decision_at", "model_version",
}


def canonical_json(record: dict[str, Any]) -> str:
    return json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def parse_timestamp(value: Any, field: str) -> datetime:
    """Parse an ISO-8601 timestamp and require an explicit UTC offset."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty ISO-8601 timestamp")
    normalized = value.strip()
    if normalized.endswith(("Z", "z")):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"{field} must be a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include an explicit timezone offset")
    return parsed.astimezone(timezone.utc)


def validate_record(record: dict[str, Any]) -> None:
    missing = REQUIRED_FIELDS.difference(record)
    if missing:
        raise ValueError(f"missing required fields: {sorted(missing)}")
    for field in REQUIRED_FIELDS:
        if record[field] is None or (isinstance(record[field], str) and not record[field].strip()):
            raise ValueError(f"{field} cannot be empty")
    sport = record["sport"]
    if sport not in ALLOWED_SPORTS:
        raise ValueError(f"unsupported sport: {sport!r}")
    expected_prefix = f"{sport}-"
    if not str(record["canonical_id"]).startswith(expected_prefix):
        raise ValueError("canonical_id sport prefix does not match record sport")
    captured = parse_timestamp(record["source_captured_at"], "source_captured_at")
    decided = parse_timestamp(record["decision_at"], "decision_at")
    if decided < captured:
        raise ValueError("decision_at cannot precede source_captured_at")


def record_sha256(record: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(record).encode("utf-8")).hexdigest()


def append_record(root: str | Path, record: dict[str, Any]) -> str:
    """Append one validated record to its sport ledger; return the record hash."""
    validate_record(record)
    digest = record_sha256(record)
    payload = {**record, "record_sha256": digest}
    path = Path(root) / record["sport"] / "predictions.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    line = canonical_json(payload) + "\n"
    with path.open("a", encoding="utf-8") as stream:
        stream.write(line)
        stream.flush()
        os.fsync(stream.fileno())
    return digest


def validate_match_record(record: dict[str, Any]) -> None:
    """Validate the single-file match envelope while allowing explicit partial data."""
    validate_record(record)
    for section in MATCH_REQUIRED_SECTIONS:
        if not isinstance(record.get(section), dict):
            raise ValueError(f"match record section {section!r} must be an object")
    identity = record["identity"]
    if identity.get("canonical_id") != record["canonical_id"] or identity.get("sport") != record["sport"]:
        raise ValueError("identity section must match top-level canonical_id and sport")
    page = record["page_extraction"]
    for key in ("extraction_status", "missing_fields", "conflicts"):
        if key not in page:
            raise ValueError(f"page_extraction.{key} is required; use an empty list when none")
    if record.get("post_match", None) is not None and not isinstance(record["post_match"], dict):
        raise ValueError("post_match must be an object or null")


def next_match_id(root: str | Path, sport: str) -> str:
    """Return the next sport-scoped ID based on existing canonical record files."""
    if sport not in ALLOWED_SPORTS:
        raise ValueError(f"unsupported sport: {sport!r}")
    directory = Path(root) / sport / "records"
    pattern = re.compile(rf"^{re.escape(sport)}-(\d+)\.json$")
    highest = 0
    sequence_file = Path(root) / "ID_SEQUENCE.json"
    if sequence_file.exists():
        sequence = json.loads(sequence_file.read_text(encoding="utf-8"))
        highest = int(sequence.get(sport, 0))
    if directory.exists():
        for path in directory.glob("*.json"):
            match = pattern.match(path.name)
            if match:
                highest = max(highest, int(match.group(1)))
    return f"{sport}-{highest + 1:04d}"


def write_match_record(root: str | Path, record: dict[str, Any]) -> tuple[Path, str]:
    """Create exactly one canonical JSON file per match; refuse to overwrite it."""
    validate_match_record(record)
    path = Path(root) / record["sport"] / "records" / f'{record["canonical_id"]}.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = canonical_json(record) + "\n"
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    return path, digest


def append_match_revision(root: str | Path, sport: str, canonical_id: str,
                          revision: dict[str, Any], *, activate: bool = False,
                          _activate_existing_id: str | None = None,
                          _activation_reason: str | None = None,
                          _activated_at: str | None = None) -> tuple[Path, str]:
    """Append a revision; optionally make its forecast the explicit active decision."""
    if sport not in ALLOWED_SPORTS or not canonical_id.startswith(f"{sport}-"):
        raise ValueError("sport and canonical_id do not match")
    path = Path(root) / sport / "records" / f"{canonical_id}.json"
    if not path.is_file():
        raise FileNotFoundError(path)
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("sport") != sport or record.get("canonical_id") != canonical_id:
        raise ValueError("canonical match record identity mismatch")
    required_revision = ("revision_id", "created_at", "reason")
    if any(not revision.get(key) for key in required_revision):
        raise ValueError(f"revision requires {required_revision}")
    parse_timestamp(revision["created_at"], "revision.created_at")
    revisions = record.setdefault("revisions", [])
    existing = next((item for item in revisions
                     if item.get("revision_id") == revision["revision_id"]), None)
    if existing is not None:
        if not activate or _activate_existing_id != revision["revision_id"]:
            raise ValueError("revision_id already exists")
        revision = existing
    else:
        if _activate_existing_id is not None:
            raise ValueError("cannot activate a revision that is not already archived")
        revisions.append(revision)

    if activate:
        forecast = revision.get("forecast")
        if not isinstance(forecast, dict):
            raise ValueError("an active revision requires a forecast object")
        recommendations = forecast.get("recommendations")
        if not isinstance(recommendations, dict):
            raise ValueError("an active revision requires forecast.recommendations")
        revision_at = parse_timestamp(revision["created_at"], "revision.created_at")
        active_at = record.get("active_decision_at") or record.get("decision_at")
        if active_at and revision_at < parse_timestamp(active_at, "active decision timestamp"):
            raise ValueError("an older revision cannot replace the active forecast")
        if "initial_decision" not in record:
            record["initial_decision"] = copy.deepcopy(record.get("decision", {}))
            record["initial_decision_at"] = record.get("decision_at")
        if "initial_forecast_snapshot" not in record:
            snapshot_fields = (
                "decision", "decision_at", "model", "model_version", "markets",
                "simulation", "forward_validation", "market_calibration",
                "market_movement_diagnostics", "page_extraction", "page_snapshot",
                "analysis", "score_projection_shadow", "score_residual_shadow",
            )
            record["initial_forecast_snapshot"] = {
                key: copy.deepcopy(record[key])
                for key in snapshot_fields if key in record
            }
        record["current_revision_id"] = revision["revision_id"]
        record["active_decision_at"] = revision["created_at"]
        activation_time = _activated_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
        parse_timestamp(activation_time, "activation.activated_at")
        record.setdefault("revision_activation_audit", []).append({
            "revision_id": revision["revision_id"],
            "activated_at": activation_time,
            "reason": _activation_reason or ("activate_existing_revision" if _activate_existing_id else "new_revision"),
        })
        record["decision_at"] = revision["created_at"]
        record["decision"] = recommendations
        if isinstance(record.get("analysis"), dict):
            record["analysis"]["recommendations"] = recommendations
            if "model_status" in forecast:
                record["analysis"]["model_status"] = forecast["model_status"]

        # Forecast outputs are stored at the revision.forecast root. Legacy
        # archives may store model as a string; normalize it without losing the
        # exact original value, which is retained in initial_forecast_snapshot.
        if isinstance(record.get("model"), str):
            record["model"] = {"model_name": record["model"]}
        elif not isinstance(record.get("model"), dict):
            record["model"] = {}
        model_fields = (
            "trained_games", "probabilities", "raw_probabilities",
            "baseline_probabilities", "baseline_markets", "uncertainty",
            "projected_home_score", "projected_away_score", "projected_total",
            "projected_home_margin", "expected_home_goals", "expected_away_goals",
            "elo_margin_factor", "home_elo", "away_elo", "probability_diagnostics",
            "probabilities_raw_market_calibration", "market_integrity", "score_bias",
        )
        for key in model_fields:
            if key in forecast:
                record["model"][key] = copy.deepcopy(forecast[key])
        if isinstance(forecast.get("model"), str):
            record["model"]["model_name"] = forecast["model"]
            record["model_version"] = forecast["model"]
        if isinstance(forecast.get("model"), dict):
            record["model"].update(copy.deepcopy(forecast["model"]))

        if isinstance(record.get("markets"), dict):
            record["markets"]["model"] = copy.deepcopy(forecast.get("markets", {}))
            if "page_markets" in forecast:
                record["markets"]["page"] = copy.deepcopy(forecast["page_markets"])
        if "simulation" in forecast:
            record["simulation"] = copy.deepcopy(forecast["simulation"])
        if "market_movement_diagnostics" in forecast:
            record["market_movement_diagnostics"] = copy.deepcopy(forecast["market_movement_diagnostics"])
        if "market_calibration" in forecast:
            record["market_calibration"] = copy.deepcopy(forecast["market_calibration"])
        for key in (
            "model_status", "recommendation_policy", "automatic_market_selection",
            "model_input_lines", "handicap_line_provenance",
            "market_calibration_eligibility", "production_calibration_eligible",
            "score_projection_shadow", "score_residual_shadow",
            "prediction_generated_at", "request_file",
        ):
            if key in forecast:
                record[key] = copy.deepcopy(forecast[key])
        if "page_snapshot" in forecast:
            record["page_snapshot"] = copy.deepcopy(forecast["page_snapshot"])

        # Keep the top-level page view aligned with the active revision while
        # retaining the complete prior page evidence inside the append-only revision.
        page_extraction = record.get("page_extraction")
        if not isinstance(page_extraction, dict) and any(
            key in forecast for key in ("page_snapshot", "page_capture", "page_capture_raw")
        ):
            page_extraction = {}
            record["page_extraction"] = page_extraction
        if isinstance(page_extraction, dict):
            if revision.get("source_url"):
                page_extraction["source_url"] = revision["source_url"]
            if "page_snapshot" in forecast:
                page_extraction["page_snapshot"] = copy.deepcopy(forecast["page_snapshot"])
            if "page_capture" in forecast:
                page_extraction["page_capture"] = copy.deepcopy(forecast["page_capture"])
            if "page_capture_raw" in forecast:
                page_extraction["page_capture_raw"] = copy.deepcopy(forecast["page_capture_raw"])
            page_extraction["active_revision_id"] = revision["revision_id"]

    serialized = json.dumps(record, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("x", encoding="utf-8") as stream:
        stream.write(serialized)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    return path, hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def activate_existing_match_revision(
    root: str | Path, sport: str, canonical_id: str, revision_id: str, *,
    reason: str, activated_at: str | None = None,
) -> tuple[Path, str]:
    """Activate a previously archived forecast revision without duplicating it."""
    if not reason or not reason.strip():
        raise ValueError("activation reason must be a non-empty string")
    if sport not in ALLOWED_SPORTS or not canonical_id.startswith(f"{sport}-"):
        raise ValueError("sport and canonical_id do not match")
    path = Path(root) / sport / "records" / f"{canonical_id}.json"
    if not path.is_file():
        raise FileNotFoundError(path)
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("sport") != sport or record.get("canonical_id") != canonical_id:
        raise ValueError("canonical match record identity mismatch")
    revision = next((item for item in record.get("revisions", [])
                     if item.get("revision_id") == revision_id), None)
    if revision is None:
        raise ValueError(f"archived revision not found: {revision_id}")
    if not isinstance(revision.get("forecast"), dict):
        raise ValueError("an active revision requires a forecast object")
    if not isinstance(revision["forecast"].get("recommendations"), dict):
        raise ValueError("an active revision requires forecast.recommendations")
    return append_match_revision(
        root, sport, canonical_id, revision, activate=True,
        _activate_existing_id=revision_id, _activation_reason=reason,
        _activated_at=activated_at,
    )


def read_records(path: str | Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    source = Path(path)
    if not source.exists():
        return records
    with source.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSONL at {source}:{line_number}") from exc
            expected = record.pop("record_sha256", None)
            if expected is None or record_sha256(record) != expected:
                raise ValueError(f"record hash mismatch at {source}:{line_number}")
            record["record_sha256"] = expected
            records.append(record)
    return records
