# Sports Prediction Platform

A clean rebuild for three strictly isolated pre-game prediction engines: NBA, CBA, and football.

## Non-negotiable boundaries

- NBA, CBA, and football have independent datasets, feature pipelines, model artifacts, calibration, simulation, evaluation, and prediction ledgers.
- Shared code is limited to infrastructure: validation, archive I/O, schemas, and generic evaluation utilities. No shared training samples, fitted weights, or calibration parameters.
- External historical datasets are a **one-time bootstrap**: fetch, preserve, clean, validate, and freeze. No recurring third-party data polling is required.
- The continuing sample base is our own first-party evidence: pre-match page snapshots, immutable model predictions, verified results, exact-line settlements, and post-match reviews.
- Every prediction is timestamped and immutable. Store the source snapshot, exact market lines/odds visible at capture, model version, probabilities, simulation metadata, decision, and later settlement/review.
- Never leak post-event information into pre-match features or training. Reconstruct features using only information available at the original capture cutoff.
- No production claim without reproducible tests, chronological validation, probability calibration, and market-baseline comparison.
- Missing or unverifiable data must be explicitly marked; never fabricate odds, statistics, or outcomes.

## Data lifecycle

See [Data Lifecycle Policy](docs/DATA_LIFECYCLE_POLICY.md) for the one-time bootstrap corpus, continuous first-party sample archive, ingestion gates, and retraining rules.

## Repository layout

NBA/ — NBA-only data, features, models, simulation, calibration, predictions, review  
CBA/ — CBA-only data, features, models, simulation, calibration, predictions, review  
FOOTBALL/ — Football-only data, features, models, simulation, calibration, predictions, review  
SHARED/ — Generic schemas, validation, archive and evaluation infrastructure only  
historical_archive/ — Audited historical records, preserving original IDs and provenance  
tests/ — Isolation, leakage, schema, reproducibility and end-to-end tests  
docs/ — Architecture, data policy, validation and operations

## Status

Immediate assisted pre-game analysis is active under [Immediate Operating Mode](docs/IMMEDIATE_OPERATING_MODE.md). NBA, CBA and football candidate algorithm modules are available for sport-isolated analysis and first-party sample capture; outputs remain CANDIDATE / ASSISTED until sport-specific trained artifacts, chronological validation, calibration and end-to-end archive verification pass. Historical migration continues in parallel and does not block per-match analysis.

## Record identity

Canonical IDs are sport-scoped and monotonic: NBA-0001, CBA-0001, and FOOTBALL-0001. Preserve every legacy ID in an explicit mapping; never silently renumber historical records.

## Change control

All archive writes must be append-only, committed, and read back for verification. Model releases require a validation report and a tagged immutable model version.


## Single-file match records

Every new match is stored in one canonical sport-specific JSON file containing page extraction, opening/current odds and lines, context, model output, analysis, simulations, decisions, archive metadata and later settlement/review. See [Single Match File Standard](docs/SINGLE_MATCH_FILE_STANDARD.md). JSONL is only a derived search index, never the canonical record.
