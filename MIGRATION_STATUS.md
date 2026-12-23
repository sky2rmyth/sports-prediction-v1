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
