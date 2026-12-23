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
