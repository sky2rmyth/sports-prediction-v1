# Calibration event-ID identity recovery — 2026-12-23

**Identity cross-reference only. No records are promoted to training or calibration.**

Scans JSON/JSONL, CSV, read-only SQLite tables and nested JSON text. Exact timezone-normalized kickoff matches are listed as candidates separately from event-ID matches; time-only matches do not establish fixture identity.

| Sport | Input rows | Unique ID/team candidates | Conflicting ID candidates | Rows with exact kickoff candidate | Total exact kickoff candidates | No ID match | Production eligible |
|---|---:|---:|---:|---:|---:|---:|---:|
| NBA | 2109 | 0 | 0 | 2109 | 8098 | 2109 | 0 |
| FOOTBALL | 585 | 0 | 0 | 0 | 0 | 585 | 0 |

Detailed provenance: calibration_event_identity_matches.json. No candidate is promoted without independent source, competition, kickoff, exact line, prediction timestamp, model-version and settlement checks.
