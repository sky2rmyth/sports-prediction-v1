# Calibration event-ID identity recovery — 2026-12-23

**Identity cross-reference only. No records are promoted to training or calibration.**

The audit compares event IDs from the two legacy V11 calibration-input JSONL files against preserved main and branch payloads. Version 2 scans JSON/JSONL, CSV and read-only SQLite tables, including nested JSON serialized in SQLite text columns. A unique team-pair candidate remains unverified until competition, kickoff, provenance and settlement are independently reconciled.

| Sport | Input rows | Unique team-pair candidates | Conflicting candidates | Event ID only | No event-ID match | Production eligible |
|---|---:|---:|---:|---:|---:|---:|
| NBA | 2109 | 0 | 0 | 0 | 2109 | 0 |
| FOOTBALL | 585 | 0 | 0 | 0 | 585 | 0 |

Detailed candidate provenance: `reports/legacy-join/calibration_event_identity_matches.json`.

No team names, competition, kickoff, exact frozen line, decision timestamp, model version or eligibility flag is inferred from a calibration row. Candidate matches remain unverified until source-page and settlement checks pass.
