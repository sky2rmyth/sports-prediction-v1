# Sports Prediction Platform

A clean rebuild for three strictly isolated pre-game prediction engines: NBA, CBA, and football.

## Non-negotiable boundaries

- NBA, CBA, and football have independent datasets, feature pipelines, model artifacts, calibration, simulation, evaluation, and prediction ledgers.
- Shared code is limited to infrastructure: validation, archive I/O, schemas, and generic evaluation utilities. No shared training samples, fitted weights, or calibration parameters.
- Every prediction is timestamped and immutable. Store the source snapshot, exact market lines/odds, model version, probabilities, simulation metadata, decision, and later settlement/review.
- Never leak post-event information into pre-match features or training.
- No production claim without reproducible tests, chronological validation, probability calibration, and market-baseline comparison.
- Missing or unverifiable data must be explicitly marked; never fabricate odds, statistics, or outcomes.

## Repository layout

NBA/ — NBA-only data, features, models, simulation, calibration, predictions, review
CBA/ — CBA-only data, features, models, simulation, calibration, predictions, review
FOOTBALL/ — Football-only data, features, models, simulation, calibration, predictions, review
SHARED/ — Generic schemas, validation, archive and evaluation infrastructure only
historical_archive/ — Audited historical records, preserving original IDs and provenance
tests/ — Isolation, leakage, schema, reproducibility and end-to-end tests
docs/ — Architecture, data policy, validation and operations

## Status

Repository bootstrap only. No model is declared production-ready. Historical migration and source-data audit must be completed before training or live prediction is enabled.

## Quick start

Python version and dependencies will be pinned in the first implementation milestone. Until then, treat this repository as the canonical architecture and archive destination, not an executable prediction service.

## Record identity

Canonical IDs are sport-scoped and monotonic: NBA-0001, CBA-0001, and FOOTBALL-0001. Preserve every legacy ID in an explicit mapping; never silently renumber historical records.

## Change control

All archive writes must be append-only, committed, and read back for verification. Model releases require a validation report and a tagged immutable model version.