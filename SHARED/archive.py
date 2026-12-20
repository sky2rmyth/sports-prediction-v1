"""Append-only JSONL archive with deterministic serialization and readback checks."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

ALLOWED_SPORTS = {"NBA", "CBA", "FOOTBALL"}
REQUIRED_FIELDS = {
    "canonical_id", "sport", "competition", "event_id",
    "source_captured_at", "decision_at", "model_version",
}


def canonical_json(record: dict[str, Any]) -> str:
    return json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def validate_record(record: dict[str, Any]) -> None:
    missing = REQUIRED_FIELDS.difference(record)
    if missing:
        raise ValueError(f"missing required fields: {sorted(missing)}")
    sport = record["sport"]
    if sport not in ALLOWED_SPORTS:
        raise ValueError(f"unsupported sport: {sport!r}")
    expected_prefix = f"{sport}-"
    if not str(record["canonical_id"]).startswith(expected_prefix):
        raise ValueError("canonical_id sport prefix does not match record sport")
    if record.get("decision_at") < record.get("source_captured_at"):
        raise ValueError("decision_at cannot precede source_captured_at")


def record_sha256(record: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(record).encode("utf-8")).hexdigest()


def append_record(root: str | Path, record: dict[str, Any]) -> str:
    """Append one validated record to its sport ledger; return the record hash.

    Existing records are never rewritten. The caller is responsible for committing
    the resulting file to version control and performing an independent readback.
    """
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
