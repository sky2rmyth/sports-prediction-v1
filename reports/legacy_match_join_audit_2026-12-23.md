# Three-sport legacy match and market audit — 2026-12-23

## Current status

**Historical assets preserved; match-level association built; zero production-eligible market samples. No retraining or model promotion has been performed.**

The original main-branch migration preserved 711 files (NBA 237, CBA 32, Football 442), with source/destination Git blob SHA equality for all 711. A further branch audit preserved 26 branch-specific files with exact SHA verification. Total preserved payload copies: **737** (711 main snapshot + 26 branch snapshots).

The full branch audit is documented separately:
[Legacy branch audit](legacy_branch_audit_2026-12-23.md)

Branch manifest:
`historical_archive/LEGACY_MIGRATION/BRANCH_MIGRATION_MANIFEST.jsonl` (46 provenance rows, 26 distinct destination files).

## Pipeline and reproducibility

Added:
- `scripts/build_legacy_match_join.py`: sport-isolated, source-provenance-preserving candidate match and market index.
- `scripts/audit_legacy_sqlite_archives.py`: read-only SQLite schema/coverage audit.
- `.github/workflows/legacy-match-join.yml`: runs the SQLite audit and join builder, serializes generated commits, and retries pushes if main changes concurrently.
- Unit tests in `tests/test_legacy_join_builder.py` cover ID-only enrichment, bilingual team aliases, line-sign checks, market quote retention, SQLite parsing, and duplicate-settlement handling.

Latest successful checks:
- [legacy-match-join #49](https://github.com/sky2rmyth/sports-prediction-v1/actions/runs/51289449996)
- [model-tests #631](https://github.com/sky2rmyth/sports-prediction-v1/actions/runs/51289482306)

Parser errors: **0**.

## Match-level join coverage

The join uses sport-scoped fixture identity, legacy ID aliases, prediction IDs, snapshot IDs, and known bilingual/team-name aliases. It preserves unresolved records rather than guessing. Candidate group counts include historical training/game rows; they are **not** counts of prediction matches.

| Metric | NBA | CBA | Football |
|---|---:|---:|---:|
| Parsed record objects | 31,977 | 10,867 | 2,504 |
| Candidate match groups | 14,498 | 5,427 | 18 |
| Groups containing prediction records | 7 | 4 | 14 |
| Groups containing settlement records | 4 | 3 | 5 |
| Groups containing result records | 5 | 8 | 4 |
| Prediction + settlement + result groups | **3** | **1** | **4** |
| Market-level audit rows | 22 | 8 | 48 |
| Market rows eligible for production training | **0** | **0** | **0** |

The market-level files preserve per-market prediction probabilities, selected direction, model/version, odds/market probabilities, opening/live observations, settlement outcome, frozen line comparison, and quarantine reasons:
- `reports/legacy-join/nba_market_audit.jsonl`
- `reports/legacy-join/cba_market_audit.jsonl`
- `reports/legacy-join/football_market_audit.jsonl`

Coverage summary:
`reports/legacy-join/summary.json`

## Market-direction and settlement integrity

| Metric | NBA | CBA | Football |
|---|---:|---:|---:|
| Market observations | 384 | 58 | 756 |
| Direction verified true | 72 | 22 | 67 |
| Direction verified false | 44 | 22 | 60 |
| Direction unverified/missing | 92 | 14 | 263 |
| Raw settlement rows | 16 | 8 | 50 |
| Unique settlement outcomes after deduplication | 8 | 4 | 16 |
| Duplicate settlement rows collapsed | 8 | 4 | 34 |
| Frozen prediction/settlement line conflicts | **1** | 0 | 0 |

Important confirmed NBA conflict:
- San Antonio Spurs vs Chicago Bulls, spread.
- Archived prediction line: **+12.5**.
- Settlement line: **-12.5**.
- No exact frozen-line match. This is quarantined, not silently sign-corrected.

CBA recovered sample:
- 山东高速 vs 广州智都集团.
- Archived exploratory recommendation normalizes to home line -8.5; settlement line is -8.5 and the final result is recorded.
- The source is a V9 exploratory/recovered record and is not production-calibration eligible.

Football:
- Four match groups have prediction, settlement and result evidence.
- Some market recommendations can be associated to their exact market and line; other markets have missing prediction/settlement lines or probabilities.
- The audit keeps recommendation evaluations and recovered-feedback rows as separate provenance and deduplicates identical settlement outcomes.

## SQLite prediction archives

Two SQLite archives were present in legacy main and are preserved byte-for-byte in the 711-file migration. They are parsed read-only by the new workflow.

### NBA archive

- 180 prediction rows, 4 page snapshots.
- All 180 rows have model probabilities and a 200,000 simulation-run count.
- All 180 rows carry `BASELINE_HOLD`; these are not released picks.
- 176 odds-bearing market observations; all 176 have `direction_verified=false` in this SQLite archive.
- No settlement or historical-result rows in SQLite.

### Football archive

- 360 prediction rows, 5 page snapshots (4 snapshots have prediction rows).
- All 360 rows have model probabilities and a `BASELINE_HOLD` reason.
- No discoverable simulation-run count field in the embedded prediction JSON.
- 366 market observations: 6 direction-verified and 360 marked unverified.
- No settlement or historical-result rows in SQLite.

Detailed report:
`reports/legacy-join/sqlite_archive_audit.json`

These SQLite predictions are indexed and linked where possible, but they remain quarantined. Their existence does not create settled training samples.

## Why no model training/promotion yet

Every market audit row remains quarantined:
- NBA: 22/22 not marked production-calibration eligible.
- CBA: 8/8 not marked production-calibration eligible.
- Football: 48/48 not marked production-calibration eligible.

Other blockers include missing market-specific probabilities, missing frozen lines, absent settlements/results, direction-verification failures, and the NBA spread-line sign conflict. Some Football records explicitly state simulation was not executed. The SQLite archives contain no settlement/result tables.

The correct next work is:
1. Resolve the NBA +12.5/-12.5 convention against the original source page and parser.
2. Backfill and independently verify results/settlements for the SQLite prediction archives.
3. Verify bookmaker-level opening/current lines and home/away direction before creating labels.
4. Reconcile all market-specific predictions to exact frozen lines and deduplicated outcomes.
5. Only then build chronological market-specific OOS datasets, calibration and backtests.

**No claim is made that hit rate improved. No V11.1 production release is certified by this audit.**


## Second pass — canonical archives included and full join workflow run (2026-12-23)

The existing `legacy-match-join` pipeline was extended to scan the canonical sport archive folders under `payloads/data/archive/{nba,cba,football}` and `historical_archive/predictions/{NBA,CBA,FOOTBALL}`, in addition to each quant-system payload and preserved branch snapshots. Source namespaces remain distinct. The update also makes future changes under `historical_archive/predictions/**` and `historical_archive/reviews/**` trigger a fresh join audit.

Workflow #50 completed successfully:
https://github.com/sky2rmyth/sports-prediction-v1/actions/runs/51291354877

Latest generated summary (`reports/legacy-join/summary.json`):
- NBA: 32,020 parsed record objects; 14,516 candidate match groups; 2,115 unmatched record objects; 26 groups with predictions; 4 with settlements; 5 with result records; 10 with market snapshots; 3 with prediction + settlement + result; 0 market-training-eligible rows; 1 market-line conflict.
- CBA: 10,937 parsed record objects; 5,443 candidate match groups; 8 unmatched record objects; 26 groups with predictions; 3 with settlements; 7 with result records; 16 with market snapshots; 3 with prediction + settlement + result; 0 market-training-eligible rows; 0 market-line conflicts.
- Football: 2,560 parsed record objects; 37 candidate match groups; 592 unmatched record objects; 32 groups with predictions; 5 with settlements; 4 with result records; 17 with market snapshots; 4 with prediction + settlement + result; 0 market-training-eligible rows; 0 market-line conflicts.
- Parse errors: 0 across all three sports.

These are candidate match groups, not unique fully verified matches. The join index preserves source records and quarantine reasons. In particular, the 0 eligible count is intentional: the recovered candidate/experimental forecasts do not meet the repository's explicit production-calibration eligibility gate. A joined score and line do not turn an exploratory or PASS forecast into a production probability sample.

## SQLite archive audit — additional findings

NBA SQLite archive:
- 544 rows across its tables, including 180 prediction rows, 176 market observations, and 4 page snapshots.
- All 180 predictions are `NO_BET` baseline holds; 180/180 have a model probability and line, but there are no settlement rows and no historical-result rows in this SQLite database.
- The four captured snapshots have market direction marked unverified in the SQLite observation table. The separate JSONL market archive has some verified direction flags, so the two sources must not be conflated.

Football SQLite archive:
- 1,096 rows, including 360 prediction rows, 366 market observations, and 5 page snapshots.
- The 360 prediction rows are 120 each for 1X2, Asian handicap, and totals; all are baseline holds. The SQLite archive has no settlement rows and no historical match/result rows.
- Simulation-run metadata is absent from these football SQLite prediction rows. This does not prove every corresponding JSON forecast lacks a simulation, but these SQLite rows alone cannot satisfy the production simulation audit.

CBA has no SQLite archive in the inspected preserved payload; its data is in JSON/JSONL streams and branch archives.

## Historical validation evidence — keep classification and betting markets separate

The existing frozen OOS reports show:
- NBA: 40,482 completed games, 12,155 chronological OOS games, 64.09% 1X2 accuracy vs 55.89% fixed prior. Spread and totals are explicitly not evaluated because verified historical pregame lines were not joined to every OOS game. Historical OOS probability method was analytic; Monte Carlo iterations per historical game were 0.
- CBA: 4,347 usable completed games, 1,307 chronological OOS games, 74.83% 1X2 accuracy vs 61.13% fixed prior. On 1,227 matched games, model accuracy was 73.27% vs 74.74% for closing no-vig market; model Brier 0.18358 vs market 0.17154 and log loss 0.54625 vs 0.51496. Spread/totals remain unvalidated.
- Football: 90,046 completed games, 27,070 chronological OOS games, 48.93% 1X2 accuracy vs 44.30% fixed prior. Historical OOS method was exact Poisson score matrix; Monte Carlo iterations per historical game were 0. Asian handicap/totals are not validated in this report.

The separate V11 research calibration reports are also not production promotion evidence:
- NBA V11 calibration input contains 2,109 event-market rows (696 moneyline, 708 spread, 705 totals) reconstructed from a partial 2025–26 season and historical closing quotes. All three markets remain research-only. On the held-out test, moneyline calibrated Brier was worse than no-vig market (0.19728 vs 0.18547); spread (0.25033 vs 0.25076) and total (0.24929 vs 0.25006) were close to market, with event-bootstrap intervals crossing zero and near-zero flat-stake ROI.
- Football V11 calibration input contains 585 rows from 231 unique odds events, with held-out samples of 70 1X2, 51 Asian-handicap, and 56 total events. Calibrated model Brier was worse than no-vig market for all three markets (1X2 0.22647 vs 0.20962; Asian handicap 0.25471 vs 0.25293; totals 0.25413 vs 0.24859). The 1X2 flat-stake ROI was -21.85%; all markets remain research-only.
- CBA score-model validation does not provide historical spread/total labels. Its closing-odds comparison shows the model behind the market on the matched 1X2 sample.

## Current execution decision

The candidate join pipeline is now reproducible and includes the previously omitted canonical archives. It has **not** produced eligible production market-calibration samples. Do not train a betting calibrator from the quarantined PASS/exploratory/recovered-feedback records. Next work must be market-specific: verify pregame timestamp and frozen line, resolve home/away line conventions, link result and settlement, then create research-evaluable vs production-calibration-eligible strata. Retraining the score model and validating betting markets remain separate tasks.


## Third pass — strict research-only market pairing (2026-12-23)

The join builder now separates **research-evaluable** records from **production-calibration-eligible** records. Research evaluation requires all of:
- a probability-bearing market prediction;
- an explicit timezone-aware decision/capture cutoff earlier than the timezone-aware kickoff;
- a selection that normalizes to the same side as the verified settlement;
- the exact frozen line to match for spread / Asian handicap / totals;
- a verified score/settlement and no line conflict.

Duplicate copies from preserved branches are deduplicated by the forecast signature while retaining every source path and legacy prediction ID. Repeated settlement feedback rows are deduplicated for scoring while retaining the raw row count, all source paths, and all training-role labels. Date-only feedback rows are not allowed to override an authoritative timezone-aware kickoff.

Workflow #63 completed successfully:
https://github.com/sky2rmyth/sports-prediction-v1/actions/runs/51294007556

The resulting research-only matched set is:
- **CBA: 3 market samples** — spread 2/2 wins, total 1/1 win. All are exploratory CBA-V9 outputs, not production runs; the sample is too small to calibrate.
- **Football: 5 market samples** — 1X2 2/3 wins, Asian handicap 0/1, totals 0/1. These are V10 exploratory records, not production-calibrated. Three of the five rows are three markets from the same Frosinone–Lazio fixture, so they are not five independent matches.
- **NBA: 0 research-evaluable market samples** — the inspected candidate records do not provide a timezone-verified pregame probability with an exact matching settlement. The NBA SQLite archive's 180 predictions are all `NO_BET` baseline holds and the SQLite archive has no settlement/result rows.

**Production-calibration-eligible market samples remain 0 for all three sports.** The eight research-only rows are retained for error analysis, not fed into a live calibrator or promoted into production training. The CBA sample contains two spread wins and one totals win; the football sample includes three losses on the Frosinone–Lazio markets (home 1X2, home +0.25, under 3.5), one Telstar home-win result, and one Bayern home-win result. This is a small diagnostic sample, not a reliable hit-rate estimate.

Two regression tests were added for the pregame cutoff, exact-line, and selection-matched settlement gates. The latest `model-tests` run completed successfully with **78 passed**:
https://github.com/sky2rmyth/sports-prediction-v1/actions/runs/51294253377

## Immediate next gate

Do not bulk-retrain betting probabilities from these eight rows. The next valid step is to expand verified, time-stamped, exact-line first-party samples, especially NBA, then run market-specific chronological evaluation with market baselines and enough independent fixtures. Keep score-model training separate from betting-market calibration.


## Fourth pass — verified score-state update completed (2026-12-23)

A separate score-only review batch was created with immutable canonical IDs:
- CBA-0019 through CBA-0024: six verified CBA final scores from the 2026-12-18 slate.
- FOOTBALL-0393 through FOOTBALL-0395: three verified football final scores.
- FOOTBALL-0396: Cottbus–Holstein result archived but excluded from model fitting because its source page explicitly records an unmapped competition and no same-competition pregame training history.
- NBA was not updated: the five legacy results are on/before the NBA training cutoff (2026-12-19), and one legacy ID collides with a different fixture in another source namespace. No duplicate NBA games were added.

The non-mutating preflight passed before training:
- NBA: 0 additions; cutoff 2026-12-19.
- CBA: 6 additions; cutoff 2025-12-31.
- Football: 3 additions; cutoff 2026-09-20.
All team aliases, chronology checks, canonical IDs, scores, and duplicate-batch checks passed.

The daily review/update workflow completed successfully:
https://github.com/sky2rmyth/sports-prediction-v1/actions/runs/51298910818

Candidate score-model state after update:
- NBA: 40,485 → 40,485 games (unchanged).
- CBA: 4,348 → 4,354 games (+6).
- Football: 90,047 → 90,050 games (+3).

All nine new canonical review records are explicitly marked `score_training_only_no_pregame_forecast`. They do not count as forecast wins/losses and carry no imported legacy probability or market pick. The three sport models remain independent.

## Fifth pass — market-calibration eligibility gate hardened

The previous calibration builder counted old review rows even when they were exploratory, lacked an explicit production eligibility flag, or lacked a verified pregame timestamp. Although the old sample counts were below the 30-per-market fitting threshold and temperatures remained at identity, this was an unsafe future-data gate.

The calibration pipeline now fails closed. A sample can enter a live market calibrator only if it has:
1. explicit `production_calibration_eligible=true`;
2. explicit per-market eligibility (`winner`, `football_1x2`, `handicap`, or `total`);
3. a timezone-aware decision cutoff strictly before the timezone-aware kickoff;
4. a verified settlement and a valid market probability.

Legacy samples without those explicit flags, score-only imports, and recovered exploratory forecasts are excluded. The latest calibration artifact reports 41 reviewed fixture records, **0 eligible calibration fixtures**, 41 excluded/ineligible records, and zero eligible samples in every market. Temperatures therefore remain at identity; no unvalidated probability adjustment is applied.

The production artifact/simulation smoke test passed in the daily review workflow. The subsequent model test suite passed **82 tests**:
https://github.com/sky2rmyth/sports-prediction-v1/actions/runs/51299602405

## Latest join-index verification

After excluding nested canonical `identity` objects from record extraction (which had created phantom duplicate prediction rows), the latest legacy join workflow #69 completed successfully with zero parse errors.

Latest candidate index:
- NBA: 14,516 candidate groups; 26 groups with predictions; 4 with settlements; 5 with results; 10 with market snapshots; 0 research-evaluable; 0 production-calibration eligible.
- CBA: 5,449 candidate groups; 26 with predictions; 3 with settlements; 7 with results; 16 with market snapshots; 3 research-evaluable; 0 production-calibration eligible.
- Football: 40 candidate groups; 31 with predictions; 5 with settlements; 5 with results; 17 with market snapshots; 5 research-evaluable; 0 production-calibration eligible.

These counts are candidate groups and source-record coverage, not unique independent model trials. Research-only samples remain quarantined from production calibration.

## Current status

The score-model state has received a small verified, chronological update for CBA and football. This does **not** establish an improvement in future accuracy and does not validate spread, Asian handicap, or totals. The betting-market calibration gate remains closed for all three sports until a sufficiently large, independently verified, production-eligible, time-stamped market sample passes chronological OOS comparison against the de-vig market.


## Sixth pass — executable three-sport join output and research-only pair export

The current `legacy-match-join` workflow completed successfully (workflow run #69; 0 JSON/JSONL parse errors). Machine-readable outputs are in `reports/legacy-join/`.

### Full candidate-index coverage

| Sport | Parsed record objects | Candidate groups | Groups with predictions | Groups with settlements | Groups with results | Groups with both prediction + settlement + result | Market audit rows | Research-evaluable pairs | Production-eligible rows |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| NBA | 32,005 | 14,516 | 26 | 4 | 5 | 3 | 22 | 0 | 0 |
| CBA | 10,932 | 5,449 | 26 | 3 | 7 | 3 | 10 | 3 | 0 |
| Football | 2,552 | 40 | 31 | 5 | 5 | 4 | 48 | 5 | 0 |

Candidate groups are not a count of independent predictions or model trials. Large NBA/CBA group counts include historical game/training records. The parser completed with zero syntax errors, but identity coverage and sample eligibility remain separate gates.

### SQLite archives — important finding

- NBA archive: 180 prediction rows (4 moneyline, 88 spread, 88 totals), 4 snapshots, all `NBA-V11-RIDGE-ELO-EXPERIMENTAL`, all `NO_BET`; 176 rows have odds, all 180 have probabilities and lines. The archive contains 176 opening/live market observations, but **0 settlements and 0 historical result rows**. The model rows are baseline-hold diagnostic outputs, not released picks.
- Football archive: 360 prediction rows (120 each for 1X2, Asian handicap, totals), 4 snapshots, all `FOOTBALL-V11-TIME-DECAY-BIVARIATE-POISSON`; all are baseline-hold rows. They have model probability and odds, but only 240 rows have a line, and **no simulation-run field was recorded**. The archive contains 366 market observations, but **0 settlements and 0 historical result rows**.
- These SQLite prediction rows cannot be used for supervised market calibration until matching frozen-line settlement and verified result records are recovered. The SQLite schema audit is retained at `reports/legacy-join/sqlite_archive_audit.json`.

### Research-only pair export

Exported 8 strictly quarantined pairs to:
- `reports/legacy-join/research_only_market_pairs.jsonl`
- `reports/legacy-join/research_only_market_pairs_summary.json`

Breakdown: CBA 3 (2 spreads, 1 total); Football 5 (3 1X2, 1 Asian handicap, 1 total); NBA 0. Outcomes in this tiny recovered set are 5 wins and 3 losses, but these are not independent production trials, are not representative, and must **not** be described as hit rate or used for fitting/calibration. All 8 records carry `production_calibration_eligible=false`, `model_training_eligible=false`, and `QUARANTINED_RESEARCH_ONLY`.

### Consequence / next data work

1. NBA: recover matching settlements and final outcomes for the 180 SQLite predictions; reconcile prediction IDs and snapshot IDs; resolve the one frozen-line conflict and the 44 observations flagged direction-unverified in the structured market-observation set.
2. CBA: recover full odds + prediction probability joins for CBA matches 1–6; only three exploratory pairs currently pass research-evaluation checks, with no production-eligible probability records.
3. Football: recover pre-match probabilities, frozen lines and result joins for the 4 prediction+settlement+result candidate matches; 5 market pairs are research-only, while 43 of 48 market rows remain quarantined. The SQLite V11 archive's missing simulation metadata and absent settlements must be resolved.
4. Keep model training and calibration blocked until explicit production eligibility, pre-kickoff timestamp, verified market side/orientation, exact frozen line, verified settlement, and result are all present.

**This pass produced a reproducible join index and an 8-row research-only export. It did not train, recalibrate, or promote any model.**


## Seventh pass — recoverable calibration-input rows found, but provenance gate fails

A second-level audit of the previously unmatched V11 calibration-input JSONL files found **2,694 probability/outcome rows** that were not represented as fixture-level match records because they lack team identity and canonical match IDs:

- NBA: 2,109 rows (696 moneyline, 708 spread, 705 total), event dates 2026-01-13 through 2026-06-14.
- Football: 585 rows (231 1X2, 168 Asian handicap, 186 total), event dates 2025-12-08 through 2026-05-24.
- No duplicate event+market keys were found within either file.

The rows contain a selected side, model probability, stored market probability, odds, binary outcome and settlement label. However, **every row is missing `predicted_at`, `production_calibration_eligible`, and `model_version`**. All Football rows also lack the exact market line; NBA moneyline rows lack a line. The event timestamp alone does not prove when the forecast was made relative to kickoff. These rows therefore cannot be admitted to a live calibrator or claimed as chronological OOS predictions.

### Descriptive probability diagnostic only

| Sport / market | N | Stored model Brier | Stored market Brier | Stored model log loss | Stored market log loss |
|---|---:|---:|---:|---:|---:|
| NBA moneyline | 696 | 0.2045 | 0.1830 | 0.5957 | 0.5442 |
| NBA spread | 708 | 0.2732 | 0.2502 | 0.7492 | 0.6935 |
| NBA total | 705 | 0.2697 | 0.2500 | 0.7388 | 0.6931 |
| Football 1X2 | 231 | 0.2419 | 0.2319 | 0.6769 | 0.6554 |
| Football Asian handicap | 168 | 0.2606 | 0.2539 | 0.7151 | 0.7010 |
| Football total | 186 | 0.2580 | 0.2483 | 0.7096 | 0.6897 |

On these raw rows, the stored model probability is worse than the stored market probability in every partition. This is a **warning signal**, not a final skill verdict: chronological OOS status, model provenance, exact lines and consistent de-vig construction are not established.

Detailed files:
- `reports/legacy-join/CALIBRATION_INPUT_DIAGNOSTICS.md`
- `reports/legacy-join/calibration_input_diagnostics.json`

### Recovery decision

These 2,694 rows are retained as an isolated diagnostic pool. Do not mix them with the 8 quarantined match-level research pairs, do not count them as new verified fixtures, and do not fit production calibrators. Recover the source run metadata, prediction timestamps, model commits, fixture identity, exact lines and outcome provenance first.
