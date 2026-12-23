# 2026-12-22 Review Optimization Record

## Scope and eligibility

Five completed, executable forecasts were admitted to the incremental model update:

- NBA-0212, NBA-0213, NBA-0214
- CBA-0018
- FOOTBALL-0391

Excluded from model fitting:
- CBA-0017: archived model status is `temporary-not-production`; retained as a diagnostic only.
- FOOTBALL-0392: execution status is `BLOCKED` because the team label could not be resolved; no forecast probabilities exist to score or train.

## Verified result summary

| Sport | Samples | Winner correct | Handicap settled wins | Total settled wins |
|---|---:|---:|---:|---:|
| NBA | 3 | 1/3 | 1/3 | 1/3 |
| CBA | 1 | 1/1 | 0/1 | 0/1 |
| Football | 1 | 0/1 | 1/1 | 1/1 |

The 5-match sample is diagnostic only. It is not a valid estimate of long-run hit rate or betting edge.

## Engineering corrections made

1. `append_verified_post_match.py` now writes the active review ledger and sample paths into each canonical post-match record rather than hard-coding the 2026-12-20 paths.
2. `market_calibration.py` now preserves probabilities exactly when temperature is 1.0. Identity calibration no longer introduces floating-point drift that could fail the production smoke test.
3. `build_review_dataset.py` now normalizes legacy CBA handicap direction and probability field names, and recognizes `current_consensus_home_spread` / `current_total_median` as market-line fields.
4. `update_candidate_models_with_reviews.py` now reads both `canonical_ids` and `already_applied_ids` from prior reports. A no-op rerun can no longer erase the idempotency record and cause the same matches to be fitted again.
5. The CBA unit test no longer pins an obsolete Elo coefficient of 0.024; it validates a positive, bounded coefficient instead.

## Single-pass incremental update

The models were restored to their pre-review artifacts and the verified games were replayed once.

| Model | Training games before | Added | Training games after |
|---|---:|---:|---:|
| NBA | 40,482 | 3 | 40,485 |
| CBA | 4,347 | 1 | 4,348 |
| Football | 90,046 | 1 | 90,047 |

This is an incremental state update from verified completed matches, not a full historical retrain or a promotion to production.

## Calibration guardrail

The calibrator retains its minimum of 30 unique samples per sport/market. Current eligible samples remain below that threshold:

- NBA: 10 winner / 10 handicap / 10 totals
- CBA: 11 winner / 11 handicap / 11 totals
- Football: 11 complete 1X2 vectors; 10 handicap / 10 totals

Therefore all temperatures remain 1.0. No unsupported probability adjustment was forced from a small sample.

## Validation

- Daily incremental review workflow: PASS (run 9)
- Production artifact and simulation smoke test: PASS
- Unit test workflow: PASS (run 445)

## Release status

All three artifacts remain candidate models. This review does not demonstrate an out-of-sample accuracy gain and does not authorize a production-performance claim. Continue collecting verified first-party forecasts and evaluate future samples chronologically before changing calibration thresholds or promoting a model.
