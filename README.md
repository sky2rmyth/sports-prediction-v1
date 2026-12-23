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

## Status — trained candidate models available (2026-12-23)

All three sport-isolated trained artifacts are committed and their real-artifact smoke tests pass. Forecasting is active for sample collection, but every model remains CANDIDATE until its market-specific validation gates pass.

The table below reports the frozen chronological out-of-sample (OOS) classification backtests. **Accuracy is 1X2 / win-loss classification only; it is not spread, totals, or betting-market hit rate.**

| Model | Backtest corpus games | Chronological OOS | Accuracy | Baseline accuracy | Current limitation |
|---|---:|---:|---:|---:|---|
| NBA | 40,482 | 12,155 | 64.09% | 55.89% | Historical spread/totals lines were not joined to every OOS game; these markets are not validated. |
| CBA | 4,347 | 1,307 | 74.83% | 61.13% | On 1,227 matched games, model accuracy was 73.27% vs 74.74% for closing no-vig 1X2 odds; spread/totals are not validated. |
| Football | 90,046 | 27,070 | 48.93% | 44.30% | Historical Asian handicap/totals lines were not joined to every OOS game; these markets are not validated. |

Sources: [NBA backtest](reports/backtest/NBA.json), [CBA backtest](reports/backtest/CBA.json), and [Football backtest](reports/backtest/FOOTBALL.json).

The December 22 verified incremental review update advanced the model-training counters to NBA 40,485, CBA 4,348, and Football 90,047. These are update counters, **not a refreshed chronological OOS evaluation**; the accuracy figures above remain those in the committed backtest reports. Do not infer an accuracy improvement from the counter increase.

The committed NBA and football OOS reports used analytical probability methods and record 0 Monte Carlo iterations per historical game. This does not replace the production prediction runner's per-match simulation requirement. Market-specific validation and calibrated probabilities remain release blockers. No model is represented as a proven betting edge.

All three prediction entrypoints load the persisted sport-specific artifacts, normalize/reject team labels, output explicit directions, and append match records by default. The CLI archive marks records partial when it lacks an immutable source-page snapshot or complete opening/current odds. Historical migration continues in parallel and does not block per-match prediction.

## Record identity

Canonical IDs are sport-scoped and monotonic: NBA-0001, CBA-0001, and FOOTBALL-0001. Preserve every legacy ID in an explicit mapping; never silently renumber historical records.

## Change control

All archive writes must be append-only, committed, and read back for verification. Model releases require a validation report and a tagged immutable model version.


## Single-file match records

Every new match is stored in one canonical sport-specific JSON file containing page extraction, opening/current odds and lines, context, model output, analysis, simulations, decisions, archive metadata and later settlement/review. See [Single Match File Standard](docs/SINGLE_MATCH_FILE_STANDARD.md). JSONL is only a derived search index, never the canonical record.


## Chat-assisted execution

For a page that has been extracted and checked, submit its structured snapshot and exact market inputs as one JSON file under `requests/predictions/<fixture>.json`. Pushing that file to `main` triggers [the prediction runner](.github/workflows/predict-request.yml): it executes only the matching sport model, emits explicit directional outputs, and commits the prediction report and append-only match record. Request fields and examples are documented in [Prediction Request Schema](docs/PREDICTION_REQUEST_SCHEMA.md).

The prediction workflow is separate from historical retraining. Archiving a new match does not retrain the models or trigger a full historical backtest. Repeated event IDs append a revision while preserving the original forecast.
