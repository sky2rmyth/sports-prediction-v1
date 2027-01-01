"""Fail-closed coverage check for daily post-match review batches.

Every archived pre-game forecast scheduled on the review date must have a
verified final-score entry before the review dataset or training update runs.
This prevents a partial NBA-only ledger from looking like a complete three-sport
review. Unverified scores are never inferred here.
"""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

SPORTS = ("NBA", "CBA", "FOOTBALL")
REVIEW_TZ = ZoneInfo("Asia/Kuala_Lumpur")


def kickoff_local_date(record: dict) -> str | None:
    identity = record.get("identity") if isinstance(record.get("identity"), dict) else {}
    raw = identity.get("kickoff") or record.get("scheduled_start")
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    return dt.astimezone(REVIEW_TZ).date().isoformat()


def audit_review_coverage(archive_root: Path, ledger: dict, review_date: str) -> dict:
    """Return expected/covered IDs per sport; fail closed on missing or extra IDs."""
    date.fromisoformat(review_date)
    if ledger.get("review_date") != review_date:
        raise ValueError(
            f"review date mismatch: requested={review_date}, ledger={ledger.get('review_date')}"
        )
    results = ledger.get("records")
    if not isinstance(results, list):
        raise ValueError("verified result ledger must contain a records list")

    result_ids = [row.get("canonical_id") for row in results if isinstance(row, dict)]
    if len(result_ids) != len(results) or any(not item for item in result_ids):
        raise ValueError("every verified result row must contain canonical_id")
    if len(result_ids) != len(set(result_ids)):
        raise ValueError("duplicate canonical IDs in verified result ledger")

    expected: dict[str, set[str]] = {sport: set() for sport in SPORTS}
    for sport in SPORTS:
        folder = archive_root / sport / "records"
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.json")):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ValueError(f"cannot read forecast archive {path}") from exc
            canonical_id = record.get("canonical_id")
            if not canonical_id or record.get("sport") != sport:
                continue
            if kickoff_local_date(record) == review_date:
                expected[sport].add(canonical_id)

    expected_all = set().union(*expected.values())
    result_set = set(result_ids)
    unknown = sorted(result_set - expected_all)
    if unknown:
        raise ValueError(
            "result ledger contains IDs without a matching archived forecast "
            f"scheduled on {review_date}: {unknown}"
        )

    by_sport = {}
    missing_all = []
    for sport in SPORTS:
        covered = expected[sport] & result_set
        missing = sorted(expected[sport] - result_set)
        missing_all.extend(missing)
        by_sport[sport] = {
            "expected_forecasts": len(expected[sport]),
            "verified_results": len(covered),
            "missing_result_ids": missing,
            "complete": not missing,
        }

    return {
        "status": "COMPLETE" if not missing_all else "INCOMPLETE_VERIFIED_RESULTS",
        "review_date": review_date,
        "timezone": "Asia/Kuala_Lumpur",
        "expected_forecasts": len(expected_all),
        "verified_results": len(result_set),
        "missing_result_ids": sorted(missing_all),
        "by_sport": by_sport,
        "guardrail": "No result scores are inferred; incomplete batches must not train models.",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--review-date", required=True)
    parser.add_argument("--results", required=True)
    parser.add_argument("--archive-root", default="historical_archive/predictions")
    parser.add_argument("--output", default="reports/review_coverage_audit.json")
    args = parser.parse_args()

    ledger = json.loads(Path(args.results).read_text(encoding="utf-8"))
    report = audit_review_coverage(Path(args.archive_root), ledger, args.review_date)
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["status"] != "COMPLETE":
        raise SystemExit(
            "Review blocked: verified final scores are missing for "
            + ", ".join(report["missing_result_ids"])
        )


if __name__ == "__main__":
    main()
