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

## Status — trained candidate models available (2026-12-20)

All three sport-isolated trained artifacts are now committed and their real-artifact smoke tests pass. Forecasting is active now; do not wait for market validation before generating predictions and collecting first-party samples.

| Model | Trained games | Chronological OOS | Accuracy | Baseline accuracy | Current limitation |
|---|---:|---:|---:|---:|---|
| NBA | 40,482 | 12,155 | 62.62% | 55.89% | Historical spread/totals lines not joined; those markets are not validated. |
| CBA | 4,347 | 1,307 | 74.22% | 61.13% | Matched closing 1X2 market reached 74.74% accuracy and better Brier/log loss than the model; spread/totals not validated. |
| Football | 90,046 | 27,070 | 45.15% | 44.30% | Brier is slightly better but log loss slightly worse than baseline; handicap/totals not validated. |

NBA and football metrics are in [NBA backtest](reports/backtest/NBA.json) and [football backtest](reports/backtest/FOOTBALL.json). All three outputs remain CANDIDATE, not proven betting edges. This is not a reason to suppress forecasts: every available market must receive a directional lean and be archived for settlement and review.

All three prediction entrypoints load the persisted artifacts, normalize/reject team labels, output explicit directions, and append match records by default. The CLI archive marks records partial when it lacks an immutable source-page snapshot or complete opening/current odds. Historical migration continues in parallel and does not block per-match prediction.

## Record identity

Canonical IDs are sport-scoped and monotonic: NBA-0001, CBA-0001, and FOOTBALL-0001. Preserve every legacy ID in an explicit mapping; never silently renumber historical records.

## Change control

All archive writes must be append-only, committed, and read back for verification. Model releases require a validation report and a tagged immutable model version.


## Single-file match records

Every new match is stored in one canonical sport-specific JSON file containing page extraction, opening/current odds and lines, context, model output, analysis, simulations, decisions, archive metadata and later settlement/review. See [Single Match File Standard](docs/SINGLE_MATCH_FILE_STANDARD.md). JSONL is only a derived search index, never the canonical record.


## Chat-assisted execution

For a page that has been extracted and checked, submit its structured snapshot and exact market inputs as one JSON file under `requests/predictions/<fixture>.json`. Pushing that file to `main` triggers [the prediction runner](.github/workflows/predict-request.yml): it executes only the matching sport model, emits explicit directional outputs, and commits the prediction report and append-only match record. Request fields and examples are documented in [Prediction Request Schema](docs/PREDICTION_REQUEST_SCHEMA.md).

The prediction workflow is separate from historical retraining. Archiving a new match does not retrain the models or trigger a full historical backtest. Repeated event IDs append a revision while preserving the original forecast.
