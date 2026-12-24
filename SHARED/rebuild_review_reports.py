"""Rebuild review samples from immutable verified-result ledgers.

When a merged rebuild ledger exists for a date, it is authoritative and
supersedes the date-local incremental ledger for the report. This preserves the
full review corpus instead of replacing it with a score-training-only subset.
The job never updates candidate models or production calibration.
"""
from __future__ import annotations
import json
import re
import subprocess
import sys
from pathlib import Path

from SHARED.build_review_dataset import SPORTS, build_one, load_record

ROOT = Path(__file__).resolve().parents[1]
LEDGER_DIR = ROOT / "historical_archive" / "reviews"
REPORT_DIR = ROOT / "reports"
DAILY = re.compile(r"^verified_results_(\d{4}-\d{2}-\d{2})\.json$")
MERGED = re.compile(r"^verified_results_rebuild_(\d{4}-\d{2}-\d{2})\.json$")


def main() -> None:
    daily = {m.group(1): p for p in LEDGER_DIR.glob("verified_results_*.json")
             if (m := DAILY.match(p.name))}
    merged = {m.group(1): p for p in LEDGER_DIR.glob("verified_results_rebuild_*.json")
              if (m := MERGED.match(p.name))}
    dates = sorted(set(daily) | set(merged))
    if not dates:
        raise SystemExit("No verified result ledgers found")

    rebuilt = []
    for date in dates:
        # A merged replay contains the cumulative, deduplicated review corpus.
        ledger = merged.get(date) or daily[date]
        if date not in daily and date not in merged:
            continue
        output = REPORT_DIR / f"review_samples_{date}.json"
        command = [
            sys.executable, "-m", "SHARED.build_review_dataset",
            "--results", str(ledger.relative_to(ROOT)),
            "--output", str(output.relative_to(ROOT)),
        ]
        subprocess.run(command, cwd=ROOT, check=True)
        report = json.loads(output.read_text(encoding="utf-8"))
        ids = [row["canonical_id"] for row in report.get("samples", [])]
        if len(ids) != len(set(ids)):
            raise SystemExit(f"Duplicate canonical IDs in rebuilt report: {date}")
        rebuilt.append({
            "date": date, "ledger": ledger.name, "report": output.name,
            "samples": report.get("sample_count", 0),
            "by_sport": report.get("by_sport", {}),
        })

    # Some older dates have a review report but no retained result ledger.
    # Rebuild only their sample envelopes from the immutable forecast archive
    # plus the already-verified actual scores in the report/post-match record.
    # This repairs omitted eligibility metadata without inventing settlements.
    recovered_reports = []
    for report_path in sorted(REPORT_DIR.glob("review_samples_*.json")):
        match = re.match(r"^review_samples_(\\d{4}-\\d{2}-\\d{2})\\.json$", report_path.name)
        if not match or match.group(1) in dates:
            continue
        report = json.loads(report_path.read_text(encoding="utf-8"))
        rebuilt_rows = []
        for old_row in report.get("samples", []):
            canonical_id = old_row.get("canonical_id")
            if not canonical_id:
                rebuilt_rows.append(old_row)
                continue
            record = load_record(ROOT / "historical_archive" / "predictions", canonical_id)
            actual = (record.get("post_match", {}).get("actual")
                      or old_row.get("actual") or {})
            if actual.get("home_score") is None or actual.get("away_score") is None:
                rebuilt_rows.append(old_row)
                continue
            rebuilt_rows.append(build_one(record, {
                "home_score": actual["home_score"],
                "away_score": actual["away_score"],
            }))
        report["samples"] = rebuilt_rows
        for sport in SPORTS:
            report.setdefault("by_sport", {}).setdefault(sport, {})[
                "market_calibration_eligible_samples"
            ] = sum(
                row.get("sport") == sport
                and row.get("production_calibration_eligible") is True
                for row in rebuilt_rows
            )
        report["eligibility_reconstruction"] = (
            "REBUILT_FROM_IMMUTABLE_ARCHIVE_AND_EXISTING_VERIFIED_ACTUALS"
        )
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\\n",
                               encoding="utf-8")
        recovered_reports.append({
            "date": match.group(1), "report": report_path.name,
            "samples": len(rebuilt_rows),
            "eligible": {
                sport: report["by_sport"][sport]["market_calibration_eligible_samples"]
                for sport in SPORTS
            },
        })

    manifest = {
        "status": "REBUILT_FROM_IMMUTABLE_VERIFIED_RESULT_LEDGERS_AND_RECOVERED_ARCHIVE_EVIDENCE",
        "reports_rebuilt": len(rebuilt), "entries": rebuilt,
        "reports_recovered_without_ledgers": recovered_reports,
        "guardrails": {
            "canonical_result_ledgers_modified": False,
            "forecast_records_modified": False,
            "candidate_models_modified": False,
            "production_calibration_modified": False,
        },
    }
    target = REPORT_DIR / "review_rebuild_manifest.json"
    target.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
