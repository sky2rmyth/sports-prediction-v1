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

    manifest = {
        "status": "REBUILT_FROM_IMMUTABLE_VERIFIED_RESULT_LEDGERS",
        "reports_rebuilt": len(rebuilt), "entries": rebuilt,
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
