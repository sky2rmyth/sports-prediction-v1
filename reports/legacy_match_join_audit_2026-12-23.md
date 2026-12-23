# Legacy match-level join audit — 2026-12-23

Status: **INITIAL DATA-INTEGRITY AUDIT — NOT CLEARED FOR TRAINING OR MARKET BACKTEST**

Scope: read-only inspection of the preserved legacy payloads in `historical_archive/LEGACY_MIGRATION/payloads/`. No source payloads, predictions, settlements, or model artifacts were changed. Counts below are rows/files, not unique matches unless explicitly stated.

## Executive finding

The historical assets are present, but the three sports do not yet have a trustworthy, uniform match-level join. The immediate blocker is not simply missing files: identifiers and record semantics differ between prediction ledgers, settlement ledgers, result files, page snapshots, and archive match indexes. Records marked manual, exploratory, shadow, recovered-feedback, PASS, or uncalibrated must not be silently promoted into production training samples.

## NBA

Inspected:
- `nba-quant-system-v10/data/history/prediction-ledger.jsonl`
- `nba-quant-system-v10/data/history/prediction-ledger-canonical.jsonl`
- `nba-quant-system-v10/data/history/prediction-ledger-integrity-audit.json`
- `nba-quant-system-v10/data/history/settlement-ledger.jsonl`
- `nba-quant-system-v10/data/market-history/observations.jsonl`
- `nba-quant-system-v10/data/results/2026-12-18.json`
- `data/archive/nba/predictions.jsonl`, `data/archive/nba/odds_snapshots.jsonl`

Findings:
1. Raw prediction ledger has 6 rows but only 4 unique `ledger_event_id` values; two rows are documented identical duplicates for `729033:spread` and `729033:total`. The preserved canonical projection has 6 rows and 6 unique prediction/event IDs across 3 match numbers. Do not train directly from the raw ledger without canonical deduplication.
2. Settlement ledger has 8 rows across 4 match IDs (4 spread, 4 total); result file has 5 final matches. Settlement rows have null `result_id`, while their `prediction_id` values (e.g. `NBA-00000001-spread-0`) do not exactly match canonical prediction IDs (e.g. `NBA-00000001-SPREAD`). Match-level linking is possible only through a documented alias rule plus sport/match/market checks; exact prediction-ID join currently fails.
3. The inspected prediction records are explicitly `NO_BET` / diagnostic-only, with null calibrated model probability, null market probability, null odds and a note that the Monte Carlo was a manual scenario sensitivity analysis, not the trained production score pipeline. Their diagnostic lean must not be scored as an issued production pick.
4. Market observations retain opening/live rows and raw source rows, but the NBA observation records inspected have `direction_verified=false`. Spread sign must be independently normalized before ATS labels are built.
5. The separate archive prediction row `NBA-00000001` describes a different fixture (Minnesota–Lakers) from the quant-system event `NBA-00000001` (Toronto–Golden State). This is a **canonical-ID collision across legacy namespaces**. Legacy IDs must remain namespaced by source system; they cannot be treated as one global match ID.

## CBA

Inspected:
- `cba-quant-system-v10/data/predictions/cba-v11-predictions.jsonl`
- `cba-quant-system-v10/data/history/settlement-ledger.jsonl`
- `cba-quant-system-v10/data/market-history/historical-results.jsonl`
- `cba-quant-system-v10/data/market-history/snapshots.jsonl`
- `cba-quant-system-v10/data/results/2026-12-18.json`
- `data/archive/cba/matches.jsonl`, `data/archive/cba/predictions.jsonl`

Findings:
1. The V11 prediction stream has 3 rows keyed by source event IDs (starting with `743767`); these records explicitly say `NOT_CONFIRMED_PRODUCTION_RUN`, `NOT_CALIBRATED`, and describe the probabilities as unverified estimates from a prior assistant response. They are archived evidence, not production model outputs.
2. The separate CBA archive prediction stream contains 3 exploratory V9 records for `CBA-00000002`, `CBA-00000003`, and `CBA-00000006`, each explicitly marked uncalibrated. They must remain a separate provenance class from V11 conversation-recovery records.
3. Settlement ledger has 4 rows (3 spread, 1 total), all marked `production_calibration_eligible=false` and `training_role=recovered_feedback_sample`; `result_id` is null. The result file has 6 final matches keyed by `CBA-00000001` through `CBA-00000006`. The settlement rows can be associated by legacy match ID, but their exact prediction/source-page/odds provenance is incomplete.
4. The 10-row `historical-results.jsonl` file is a recent historical-game sample attached to one captured event/snapshot ID (`743765`), not 10 outcomes for 10 target predictions. It must not be counted as 10 settled prediction matches.
5. The V11 stream includes explicit unresolved raw basketball handicap-sign interpretation. Preserve raw line and team orientation; do not infer a home/away sign from the numeric sign alone.

## Football

Inspected:
- `football-quant-system-v10/data/history/prediction-ledger.jsonl`
- `football-quant-system-v10/data/history/settlement-ledger.jsonl`
- `football-quant-system-v10/data/events/predictions/F-V11-20261219-2993912-001.json`
- `football-quant-system-v10/data/events/predictions/F-V10-20261218-2993909-002-correction.json`
- `football-quant-system-v10/data/results/2026-12-18.json`
- `football-quant-system-v10/data/market-history/observations.jsonl`
- `football-quant-system-v10/data/market-history/historical-results.jsonl`
- `data/archive/football/matches.jsonl`, `data/archive/football/predictions.jsonl`

Findings:
1. Prediction ledger has 6 rows, but only 3 rows carry `match_id`; the ledger mixes multi-market predictions, corrections, and records with different field shapes. The correction for event `2993909` has an event/ledger ID ending in `-correction`, while its `prediction_id` omits that suffix and separately uses `supersedes_prediction_id`. Join logic must honor the explicit supersession relation, not string equality alone.
2. Settlement ledger has 25 rows across 6 distinct `match_id` values: 9 1X2, 8 Asian-handicap, 8 totals. It mixes 13 `recommendation_evaluation` rows and 12 `recovered_feedback_sample` rows; all are marked not eligible for production calibration. Many rows have null probabilities, null result IDs, and/or missing prediction timestamps. They are settlement evidence, not automatically valid probability-training samples.
3. The result JSON contains 4 final fixtures; the separate `historical-results.jsonl` is empty. Thus result evidence is split across a JSON bundle and settlement ledger rather than a populated canonical result stream.
4. The inspected V11 prediction for `2993912` explicitly states `simulation.executed=false` and `runs=0`; it is not a production simulation output, despite having provisional probability fields.
5. The odds observation file preserves raw page rows, but Asian-handicap raw-label interpretation and the corrected home/away side must remain tied to the exact source snapshot. Do not apply a generic rise/fall-to-direction rule.

## Cross-sport blockers

- Legacy IDs are not globally unique: the same-looking `NBA-00000001` appears in two distinct source namespaces for different fixtures. Canonical IDs must be generated from verified fixture identity while preserving source namespace and legacy ID.
- Prediction IDs are not consistently identical between prediction and settlement ledgers; corrections/supersessions add another identity layer.
- Result IDs are often null; results are stored in sport-specific JSON bundles or embedded in feedback rather than a single uniform result ledger.
- `production_calibration_eligible=false` and training-role labels must be enforced, not ignored.
- Opening/current odds observations may be multi-company/multi-market rows. They are not separate matches and must be linked by source event + snapshot + company + market + timing.
- A market settlement requires the exact captured line, orientation, price/settlement convention, and verified score. A final score alone cannot validate an absent line.
- Existing OOS win/loss accuracy metrics do not validate spread, Asian handicap, or totals performance.

## Required next actions (ordered)

1. Build a read-only parser that inventories every source record with source namespace, file, line number, original IDs, event ID, teams, kickoff, market, prediction revision, snapshot, result, settlement, training role, and eligibility flags.
2. Create sport-isolated match identity mappings using verified event ID + competition + kickoff + home/away identity. Never merge on legacy ID alone.
3. Link prediction revisions and settlement rows through explicit prediction IDs, supersedes references, and documented aliases; emit unresolved links as exceptions.
4. Verify handicap orientation against raw page/team labels before generating cover labels.
5. Generate per-sport coverage reports and quarantined-sample lists. Only verified, pre-match, probability-bearing, exact-line samples may enter market calibration/backtests.
6. After the join audit is complete, run chronological market-specific backtests and calibration. Do not retrain or promote a model before these gates pass.

## Current decision

**No model promotion. No market hit-rate claim. No bulk retraining from the recovered ledgers yet.** The immediate confirmed defects are duplicate NBA source-ledger rows, cross-namespace canonical-ID collision risk, prediction/settlement ID mismatches, mixed provenance/eligibility classes, and incomplete football/CBA result-to-market joins.
