# Calibration event-ID identity recovery — 2026-12-23

**Identity cross-reference only. No records are promoted to training or calibration.**

The audit compares event IDs from the two legacy V11 calibration-input JSONL files against event IDs in all preserved main and branch JSON/JSONL payloads. A unique team-pair candidate is still not accepted as a verified fixture unless its competition, kickoff, source provenance and settlement are independently reconciled.

| Sport | Input rows | Unique team-pair candidates | Conflicting candidates | Event ID only | No event-ID match | Production eligible |
|---|---:|---:|---:|---:|---:|---:|
| NBA | 2109 | 0 | 0 | 0 | 2109 | 0 |
| FOOTBALL | 585 | 0 | 0 | 0 | 585 | 0 |

Detailed candidate provenance: `reports/legacy-join/calibration_event_identity_matches.json`.

No team names, competition, kickoff, exact frozen line, decision timestamp, model version or eligibility flag is inferred from the calibration row. Candidate matches remain unverified until source-page and settlement checks pass.
