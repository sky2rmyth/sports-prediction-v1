"""Merge every dated, verified post-cutoff result ledger for a clean model rebuild."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def merge_verified_result_ledgers(review_root: Path) -> dict:
    paths = sorted(review_root.glob(
        "verified_results_[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].json"
    ))
    if not paths:
        raise ValueError("no dated verified-result ledgers found; refusing to rebuild models")

    merged: dict[str, dict] = {}
    duplicate_ids = []
    for path in paths:
        payload = json.loads(path.read_text(encoding="utf-8"))
        for record in payload.get("records", []):
            canonical_id = record.get("canonical_id")
            if not canonical_id:
                raise ValueError(f"{path}: record missing canonical_id")
            if canonical_id in merged:
                old_scores = (
                    merged[canonical_id].get("home_score"),
                    merged[canonical_id].get("away_score"),
                )
                new_scores = (record.get("home_score"), record.get("away_score"))
                if old_scores != new_scores:
                    raise ValueError(f"conflicting verified scores for {canonical_id}")
                duplicate_ids.append({
                    "canonical_id": canonical_id,
                    "duplicate_ledger": str(path),
                })
                continue
            merged[canonical_id] = record

    review_dates = [path.stem.removeprefix("verified_results_") for path in paths]
    return {
        "review_date": max(review_dates),
        "review_status": "MERGED_ALL_VERIFIED_POST_CUTOFF_RESULTS",
        "source_ledgers": [str(path) for path in paths],
        "duplicate_ledger_entries_deduplicated": duplicate_ids,
        "records": list(merged.values()),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", default="historical_archive/reviews")
    parser.add_argument(
        "--output",
        default="historical_archive/reviews/verified_results_rebuild_all.json",
    )
    args = parser.parse_args()
    payload = merge_verified_result_ledgers(Path(args.input_dir))
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"Merged {len(payload['records'])} unique verified results from "
        f"{len(payload['source_ledgers'])} ledgers; deduplicated "
        f"{len(payload['duplicate_ledger_entries_deduplicated'])} repeated IDs "
        f"through {payload['review_date']}"
    )


if __name__ == "__main__":
    main()
