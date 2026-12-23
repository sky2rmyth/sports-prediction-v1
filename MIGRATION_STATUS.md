# Historical migration status

Status: IN PROGRESS — source catalog and audit evidence preserved; payload migration not yet complete.

## Canonical repositories
- Destination: `sky2rmyth/sports-prediction-v1`, branch `main`.
- Read-only source: `sky2rmyth/nba999`, branch `main`.
- Source repository and all its branches remain unchanged.

## Confirmed source catalog
The legacy source has a prediction-library manifest containing 585 indexed source entries:
- NBA: 199 entries (`nba-0001` to `nba-0199`)
- CBA: 6 entries (`cba-0001` to `cba-0006`)
- Football: 380 entries (`足球-0001` to `足球-0380`)

These are source entries, not unique matches. The manifest has 186 NBA standalone event files + 13 NBA stream rows; 6 CBA stream rows; 370 football standalone event files + 10 football stream rows. The index's `source_files` summary conflicts with its per-sport counts; preserve it unchanged and resolve the discrepancy in a new migration mapping.

The destination preserves the original index, manifest, source audit, daily inventory and recovered-sample review. In addition, the first 15 football prediction payloads (`足球-0005`–`足球-0019`) have been copied under `historical_archive/LEGACY_MIGRATION/payloads/` and verified byte-for-byte by matching Git blob SHA. The append-only migration ledger is `historical_archive/LEGACY_MIGRATION/PAYLOAD_MIGRATION_MANIFEST.jsonl`.

## Source census (legacy main)
| Sport | Data files | Prediction event JSON | Settlement feedback JSON | Page captures |
|---|---:|---:|---:|---:|
| NBA | 229 | 186 | 8 | 11 |
| CBA | 23 | 0 (3 rows in prediction JSONL) | 4 | 2 |
| Football | 433 | 370 | 25 | 13 |

Known ledger details:
- NBA prediction ledger: 6 source rows, 4 unique ledger event IDs, 2 identical duplicates; 8 settlement rows.
- CBA: 4 settlement rows, 10 historical-result rows, 9 recent-games feedback rows, 9 two-day feedback rows.
- Football: 6 prediction-ledger rows and 25 settlement-ledger rows.

Principal V7/V9/V10/V11/maintenance branch data paths were compared by the legacy audit; no missing principal-branch data paths were found. Remaining Copilot/development branches and legacy NBA Supabase-era records still require dedicated recovery. Branch file counts are not additive.

## Rules
- Keep `nba999` and its branches unchanged.
- Preserve every original ID, path, timestamp, line, odds, model version, decision, snapshot and revision.
- Do not count provider/market rows as separate matches.
- Separate production, PASS diagnostics, manual, shadow, research and conflicting records.
- Do not train on unverified or post-event-derived features.
- Do not mark migration complete until payload hashes, source counts, duplicate handling, fixture links, settlements and unresolved exceptions are reconciled.

## Next steps
1. Scan remaining development/Copilot branches for unique data blobs.
2. Audit legacy NBA Supabase export availability and schemas; recover only authorized actual rows.
3. Fetch and hash-verify all 585 indexed source entries.
4. Reconcile prediction payloads, page captures, result/settlement/review records and revisions.
5. Create sport-isolated canonical migration projections and ID mappings.
6. Read back and verify every committed destination artifact.

Detailed findings: [LEGACY_ASSET_AUDIT_2026-12-20.md](docs/LEGACY_ASSET_AUDIT_2026-12-20.md).


## Latest payload migration checkpoint (2026-12-20)
- Football single prediction files 足球-0005 through 足球-0016: 12 files copied into immutable legacy payload storage and verified by exact source/destination Git blob SHA match.
- This is a partial payload migration only; it does not imply all football history or any sport's full archive is complete.

- Additional checkpoint: football single prediction files 足球-0017 through 足球-0019 copied and exact-SHA verified; cumulative football single files migrated: 15/370.

- Latest checkpoint (2026-12-23): football single prediction files 足球-0020 and 足球-0021 copied from legacy `main`, destination files read back, and both Git blob SHAs matched exactly. The append-only migration ledger was extended and read back with 17 entries. Cumulative football single files migrated: 17/370.


## Latest CBA stream migration checkpoint (2026-12-23)
- Preserved both legacy CBA prediction JSONL source files (`cba-v11-predictions.jsonl` and `data/archive/cba/predictions.jsonl`) in immutable payload storage.
- Both destination files were read back and their Git blob SHAs exactly match the legacy source. The six indexed CBA stream entries (`cba-0001`–`cba-0006`) are now preserved as two source snapshots; these are stream rows, not six standalone match files.
- The append-only migration ledger now includes two CBA stream snapshot records. CBA settlement/result/review evidence and fixture-level normalization remain outstanding.


## Latest expanded CBA recovery checkpoint (2026-12-23)
- In addition to the two prediction streams, 20 CBA settlement, match, odds, result, page-capture and feedback files have been preserved; the large CBA `games.jsonl` and `completed-games-cache.jsonl` training corpora plus `training_metrics.json` have also been copied.
- Every copied file was read back from the destination and its Git blob SHA exactly matched the legacy source. The CBA migration ledger now indexes these preserved files and both prediction streams. Source files and the legacy repository remain unchanged.
- This is source preservation, not yet a normalized match-by-match join or proof that every historical record is a valid training sample. The model artifact binary and remaining non-payload/source audit items are still outstanding.


## Automated full legacy asset preservation
- Source: read-only `sky2rmyth/nba999@main`; only tracked NBA/CBA/football archive, data, and model artifact paths are considered.
- Migration copies files byte-for-byte, refuses destination conflicts, and records source/destination Git blob SHAs in the append-only manifest.
- Run summary: `{"already_present_identical": 102, "new_entries_by_sport": {"cba": 7, "football": 390, "nba": 212}, "new_files_copied": 609, "new_manifest_entries": 609, "total_manifest_entries": 711}`.

## Full three-sport legacy preservation verified (2026-12-23)
- Automated read-only migration preserved 711 tracked source files (26,477,585 bytes) under `historical_archive/LEGACY_MIGRATION/payloads/` and appended 711 file-level records to the migration manifest.
- Sport totals: NBA 237 files, CBA 32 files, football 442 files. These include each sport's legacy archive/data roots and available NBA/CBA model artifacts.
- All 186 NBA standalone prediction payloads and all 370 football standalone prediction payloads referenced by the legacy prediction-library manifest are present. CBA's six indexed prediction rows are preserved in two source JSONL streams, not six standalone files.
- Full source-tree/destination-tree comparison: 711/711 source blob SHAs and destination blob SHAs match exactly. No source repository files were modified.
- GitHub Actions migration workflow run #2 completed successfully: https://github.com/sky2rmyth/sports-prediction-v1/actions/runs/51280899468
- This confirms preservation of selected tracked archive/data/model paths and indexed standalone prediction payloads. It does not claim all records have been normalized into canonical match rows, all historical predictions are production-eligible, or retraining/market backtests have passed.


## Branch preservation, SQLite audit and match-level join (2026-12-23)
- Audited all 100 branches in the legacy repository against main; full recursive tree checks were also run on the data-bearing V9/V10/V11/archive branches.
- Preserved 26 distinct branch-snapshot files under `historical_archive/LEGACY_MIGRATION/branch_payloads/`; the append-only branch manifest contains 46 provenance rows and records equivalent blob versions across branches. All 26 destination files were re-read and matched to their source Git blob SHAs.
- Branch-only content includes CBA archive analyses/predictions/recommendations/simulations, Football archive snapshots and a V11 event record, three sport sequence/schema files, V10 Football ledger variant, and NBA/CBA/Football V11 calibration/objective documents.
- Found and audited two SQLite prediction archives, both already included in the 711-file main migration: NBA database (544 rows: 180 predictions, 176 market observations, 4 page snapshots, 184 audit events); Football database (1,096 rows: 360 predictions, 366 market observations, 5 page snapshots, 365 audit events). Neither database contains settlement or historical-result rows.
- NBA SQLite predictions: 180/180 model probabilities, 180/180 200,000-run records, all BASELINE_HOLD; 176 market observations are direction-unverified. Football SQLite predictions: 360/360 model probabilities, all BASELINE_HOLD; no simulation-run count was found in embedded prediction JSON; 360/366 market observations are direction-unverified.
- Built the three-sport candidate match index and market-level quarantine audit. Parse errors: 0. Prediction + settlement + result groups: NBA 3, CBA 1, Football 4. Market audit rows: NBA 22, CBA 8, Football 48. Production-training-eligible market rows: **0 for all three sports**.
- Duplicate settlement rows were collapsed while preserving source provenance: NBA 16 raw/8 unique, CBA 8 raw/4 unique, Football 50 raw/16 unique.
- One unresolved NBA spread-line conflict is explicitly quarantined: San Antonio Spurs vs Chicago Bulls prediction +12.5 versus settlement -12.5.
- Outputs: `reports/legacy-join/summary.json`, per-sport `*_candidate_matches.jsonl`, per-sport `*_market_audit.jsonl`, and `sqlite_archive_audit.json`.
- Updated audit: https://github.com/sky2rmyth/sports-prediction-v1/blob/main/reports/legacy_match_join_audit_2026-12-23.md
- Branch audit: https://github.com/sky2rmyth/sports-prediction-v1/blob/main/reports/legacy_branch_audit_2026-12-23.md
- Latest successful join workflow #49: https://github.com/sky2rmyth/sports-prediction-v1/actions/runs/51289449996
- Latest model test run #631: https://github.com/sky2rmyth/sports-prediction-v1/actions/runs/51289482306
- No bulk retraining, calibration or model promotion was performed. Remote Supabase-only rows remain unavailable because no database export/schema dump or project credentials were found in the repository; the two local SQLite archives are separate data sources.


## Verified score-only model-state update (2026-12-23)

- CBA canonical records CBA-0019–CBA-0024 added from six official CBA final results.
- Football canonical records FOOTBALL-0393–FOOTBALL-0395 added from three cross-checked final results.
- FOOTBALL-0396 (Cottbus–Holstein) archived but excluded from fitting due unmapped competition / no same-competition pregame training history.
- NBA received no new games because the recovered results were not later than the existing training cutoff and legacy IDs collide across source namespaces.
- Preflight passed with expected additions NBA 0 / CBA 6 / Football 3.
- Candidate score-model state: NBA 40,485 unchanged; CBA 4,354; Football 90,050.
- Review samples are classified score-training-only and do not count as forecast accuracy or market-calibration examples.
- Market calibration now requires explicit per-market production eligibility and a timezone-verified pregame cutoff. Latest artifact: 41 reviewed fixture records, 0 eligible calibration fixtures, all market temperatures at identity.
- Daily review workflow passed including production artifact/simulation smoke test. Model tests: 82 passed.
- Latest full three-sport legacy join audit: workflow #69 success; zero parse errors. Full details: `reports/legacy_match_join_audit_2026-12-23.md`.

This is a candidate score-state update, not a model release or a claim of improved hit rate. Betting-market validation remains blocked until sufficient chronological OOS market samples pass the explicit eligibility gates.
