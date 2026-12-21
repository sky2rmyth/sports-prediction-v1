"""Append verified post-match results to immutable canonical forecast records."""
from __future__ import annotations
import argparse, json
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--samples", default="reports/review_samples_2026-12-20.json")
    p.add_argument("--archive-root", default="historical_archive/predictions")
    p.add_argument("--ledger", default="historical_archive/reviews/verified_results_2026-12-20.json")
    a = p.parse_args()
    samples = json.loads(Path(a.samples).read_text(encoding="utf-8"))["samples"]
    ledger = json.loads(Path(a.ledger).read_text(encoding="utf-8"))
    verified = {x["canonical_id"]: x for x in ledger["records"]}
    if len(verified) != len(ledger["records"]) or len(samples) != len(verified):
        raise ValueError("review sample / verified result count mismatch")
    updated, unchanged, conflicts = [], [], []
    for sample in samples:
        cid = sample["canonical_id"]
        if cid not in verified:
            raise ValueError(f"{cid}: no verified result ledger entry")
        sport = sample["sport"]
        path = Path(a.archive_root) / sport / "records" / f"{cid}.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("canonical_id") != cid or record.get("sport") != sport:
            raise ValueError(f"{cid}: canonical archive identity mismatch")
        post_match = {
            "status": "VERIFIED",
            "review_date": ledger["review_date"],
            "result_source": "historical_archive/reviews/verified_results_2026-12-20.json",
            "actual": sample["actual"],
            "settlement": sample["settlement"],
            "review_sample": f"reports/review_samples_2026-12-20.json#{cid}",
            "note": "Original pre-match forecast, page extraction and market snapshot are preserved unchanged."
        }
        existing = record.get("post_match")
        if existing is not None:
            # Older archive entries may contain an empty placeholder. Replace only
            # that known-empty shape; never overwrite a settled result/review.
            is_empty_placeholder = (
                isinstance(existing, dict)
                and existing.get("result") is None
                and existing.get("review") is None
                and not existing.get("actual")
                and not existing.get("settlement")
            )
            # Idempotency is based on the verified sporting facts, not
            # incidental metadata/formatting. Preserve any existing archive
            # object when its verified score and settlement already agree.
            same_actual = (
                isinstance(existing, dict)
                and existing.get("status") == "VERIFIED"
                and existing.get("actual") == sample["actual"]
            )
            old_settlement = existing.get("settlement", {}) if isinstance(existing, dict) else {}
            new_settlement = sample["settlement"]
            # Allow monotonic enrichment when an earlier parser omitted a market
            # line; never replace a previously known, conflicting settlement.
            compatible_settlement = same_actual and all(
                old_settlement.get(key) is None or old_settlement.get(key) == value
                for key, value in new_settlement.items()
            )
            if compatible_settlement:
                enriched = any(
                    old_settlement.get(key) is None and value is not None
                    for key, value in new_settlement.items()
                )
                if not enriched:
                    unchanged.append(cid)
                    continue
                record["post_match"] = {**existing, **post_match}
                path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                updated.append(cid)
                continue
            if not is_empty_placeholder:
                # Preserve immutable historical reviews that disagree with the
                # rebuilt parser output; report for manual reconciliation and
                # continue archiving independent records.
                conflicts.append(cid)
                continue
        record["post_match"] = post_match
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        updated.append(cid)
    print(json.dumps({"status":"ARCHIVED_WITH_CONFLICTS" if conflicts else "ARCHIVED",
                      "updated":updated,"unchanged":unchanged,"conflicts":conflicts,
                      "total":len(samples)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
