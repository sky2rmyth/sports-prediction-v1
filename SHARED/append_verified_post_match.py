"""Append verified post-match results to immutable canonical forecast records."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def append_verified_post_match(
    samples: list[dict],
    ledger: dict,
    archive_root: Path,
    ledger_path: str,
    samples_path: str,
) -> dict:
    """Idempotently write verified scores/settlements without overwriting conflicts."""
    records = ledger.get("records", [])
    verified = {item["canonical_id"]: item for item in records}
    if len(verified) != len(records) or len(samples) != len(verified):
        raise ValueError("review sample / verified result count mismatch")

    updated, unchanged, conflicts = [], [], []
    for sample in samples:
        cid = sample["canonical_id"]
        if cid not in verified:
            raise ValueError(f"{cid}: no verified result ledger entry")
        ledger_record = verified[cid]
        actual = sample.get("actual") or {}
        try:
            sample_score = (float(actual["home_score"]), float(actual["away_score"]))
            verified_score = (float(ledger_record["home_score"]), float(ledger_record["away_score"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"{cid}: verified ledger and review sample must contain numeric home/away scores") from exc
        if sample_score != verified_score:
            raise ValueError(
                f"{cid}: VERIFIED_RESULT_SAMPLE_SCORE_MISMATCH: "
                f"sample={sample_score}, ledger={verified_score}"
            )
        sport = sample["sport"]
        path = archive_root / sport / "records" / f"{cid}.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("canonical_id") != cid or record.get("sport") != sport:
            raise ValueError(f"{cid}: canonical archive identity mismatch")
        post_match = {
            "status": "VERIFIED",
            "review_date": ledger["review_date"],
            "result_source": ledger_path,
            "actual": sample["actual"],
            "settlement": sample["settlement"],
            "shadow_score_review": sample.get("shadow_score_review"),
            "review_sample": f"{samples_path}#{cid}",
            "note": "Original pre-match forecast, page extraction and market snapshot are preserved unchanged.",
        }
        existing = record.get("post_match")
        if existing is not None:
            is_empty_placeholder = (
                isinstance(existing, dict)
                and existing.get("result") is None
                and existing.get("review") is None
                and not existing.get("actual")
                and not existing.get("settlement")
            )
            same_actual = (
                isinstance(existing, dict)
                and existing.get("status") == "VERIFIED"
                and existing.get("actual") == sample["actual"]
            )
            old_settlement = existing.get("settlement", {}) if isinstance(existing, dict) else {}
            new_settlement = sample["settlement"]
            compatible_settlement = same_actual and all(
                old_settlement.get(key) is None or old_settlement.get(key) == value
                for key, value in new_settlement.items()
            )
            if compatible_settlement:
                settlement_enriched = any(
                    old_settlement.get(key) is None and value is not None
                    for key, value in new_settlement.items()
                )
                shadow_review_enriched = (
                    existing.get("shadow_score_review") is None
                    and sample.get("shadow_score_review") is not None
                )
                if not (settlement_enriched or shadow_review_enriched):
                    unchanged.append(cid)
                    continue
                record["post_match"] = {**existing, **post_match}
                path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                updated.append(cid)
                continue
            if not is_empty_placeholder:
                conflicts.append(cid)
                continue
        record["post_match"] = post_match
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        updated.append(cid)

    return {
        "status": "ARCHIVED_WITH_CONFLICTS" if conflicts else "ARCHIVED",
        "updated": updated,
        "unchanged": unchanged,
        "conflicts": conflicts,
        "total": len(samples),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", default="reports/review_samples_2026-12-20.json")
    parser.add_argument("--archive-root", default="historical_archive/predictions")
    parser.add_argument("--ledger", default="historical_archive/reviews/verified_results_2026-12-20.json")
    args = parser.parse_args()
    samples_payload = json.loads(Path(args.samples).read_text(encoding="utf-8"))
    ledger = json.loads(Path(args.ledger).read_text(encoding="utf-8"))
    result = append_verified_post_match(
        samples_payload["samples"],
        ledger,
        Path(args.archive_root),
        args.ledger,
        args.samples,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
