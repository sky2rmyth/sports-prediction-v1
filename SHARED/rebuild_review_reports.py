"""Rebuild every review sample from immutable verified-result ledgers.

This job is intentionally isolated from candidate model updates and production
calibration. It regenerates only reports/review_samples_*.json.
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
PATTERN = re.compile(r"^verified_results_(\d{4}-\d{2}-\d{2})\.json$")


def main() -> None:
    ledgers = sorted(
        (p for p in LEDGER_DIR.glob("verified_results_*.json") if PATTERN.match(p.name)),
        key=lambda p: p.name,
    )
    if not ledgers:
        raise SystemExit("No canonical verified_results_YYYY-MM-DD.json ledgers found")

    rebuilt = []
    for ledger in ledgers:
        date = PATTERN.match(ledger.name).group(1)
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
            "date": date,
            "ledger": ledger.name,
            "report": output.name,
            "samples": report.get("sample_count", 0),
            "by_sport": report.get("by_sport", {}),
        })

    manifest = {
        "status": "REBUILT_FROM_IMMUTABLE_VERIFIED_RESULT_LEDGERS",
        "reports_rebuilt": len(rebuilt),
        "entries": rebuilt,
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
