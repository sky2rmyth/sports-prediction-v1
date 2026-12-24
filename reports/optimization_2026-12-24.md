# 2026-12-24 Model Review and Optimization

## Scope and archive integrity

This review continues the canonical three-sport archive. No historical ID was reset or reused.

Latest confirmed archive sequence at this checkpoint:
- NBA: NBA-0215 (the provisional misnumbered file was removed; the sequence correction is committed).
- CBA: CBA-0024.
- FOOTBALL: FOOTBALL-0395. FOOTBALL-0396 remains blocked/quarantined and is not a valid forecast sample.

The 2026-12-23 review bundle contains 35 records, but it is not a single-day slate: kickoff dates span 2026-12-18 through 2026-12-23. It includes 10 NBA, 12 CBA, and 13 FOOTBALL records. Only 3 of those fixtures have kickoff date 2026-12-23. Do not label all 35 as "yesterday's games".

## Review diagnostics

| Sport | Winner/1X2 evaluated | Correct | Handicap settled wins | Total settled wins | Handicap Brier | Total Brier |
|---|---:|---:|---:|---:|---:|---:|
| NBA | 10 | 5 | 5/10 | 3/10 | 0.24929 | 0.28789 |
| CBA | 6 | 5 | 4/6 | 3/6 | 0.29782 | 0.25989 |
| FOOTBALL | 10 | 7 | 4/9 | 4/9 | 0.34793 | 0.30098 |

These are small, mixed-date diagnostic samples, not a stable long-run performance estimate. In the same review bundle, market-calibration-eligible samples are zero for all sports and all markets. No temperature update is justified.

## Historical validation baseline

- NBA: 12,155 chronological OOS games; winner accuracy 64.23%; score MAE/team 9.44. Historical spread and totals were not evaluated because verified pregame lines were not joined to the games.
- CBA: 1,307 chronological OOS games; candidate 1X2 accuracy 72.76%. On 1,227 market-matched games, candidate accuracy 71.15%, Brier 0.18970, log loss 0.55970; closing no-vig market accuracy 74.74%, Brier 0.17154, log loss 0.51496. Spread and totals remain unvalidated.
- FOOTBALL: 27,070 chronological OOS games through 2026-09-20; 1X2 accuracy 48.93%, score MAE/team 0.906. Historical Asian handicap and totals were not evaluated because verified pregame lines were not joined.

These baselines are not interchangeable with the post-review incremental candidate artifacts.

## Optimization performed

The NBA backtest tuner previously searched 27 combinations of EWMA alpha, home advantage, and residual alpha while selecting solely by score MAE. Because residual alpha changes residual uncertainty rather than projected score means, its three values were effectively indistinguishable under that objective.

Changed `NBA/backtest.py`:
- Added Gaussian marginal negative log likelihood for pregame margin and total residuals.
- Candidate selection now uses margin/total marginal NLL, with score MAE as a tie-breaker.
- Retained chronological date grouping and updates only after all same-date predictions.
- Explicitly records in code comments that this is a distribution-quality proxy, not direct handicap/over-under market validation, because verified historical spread/total lines are absent.

Changed `tests/test_models.py`:
- Added a regression test proving the NBA tuning grid reports an uncertainty-sensitive objective and can distinguish residual-alpha candidates.

Commits:
- NBA tuner: aa48ce8a9c41ad0b8ba0b9a56ce0d3e06768d6c4
- Regression test: b8cb95d9781bba58b5d1e28528cd4198c00d2061

CI:
- Workflow run 51525646303: success.
- Workflow run 51525651651: success.

## Current candidate training-state counts

Latest verified incremental update report:
- NBA: 40,492 games.
- CBA: 4,359 games.
- FOOTBALL: 90,059 games.

These counts reflect score-state incremental updates, not market calibration eligibility and not a production promotion.

## Remaining blockers and next work

1. Build a verified pregame market-line crosswalk with exact fixture identity, timezone-aware capture timestamp, opening/current line and prices, source provenance, and final settlement for each sport.
2. Keep recovered legacy market rows quarantined until fixture identity and pregame cutoff are verified; current eligible market samples remain zero.
3. Extend CBA and football tuning objectives to use handicap and totals distributions only after verified line/price samples exist. Do not tune these markets from score-only rows and call it market validation.
4. Reconcile candidate artifact versions, data cutoffs, and model hashes in each forecast record so a past forecast can be replayed against its exact model.
5. Run fresh chronological OOS market validation before any calibration change or production promotion.

## Release decision

All three models remain candidate models. The NBA tuner correction and its regression test passed CI, but no hit-rate improvement has yet been established. No model is promoted to production by this review.
