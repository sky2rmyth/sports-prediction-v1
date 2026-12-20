# Legacy asset migration audit — 2026-12-20

## Scope and safety
- Destination: `sky2rmyth/sports-prediction-v1`, branch `main`.
- Source: `sky2rmyth/nba999`, branch `main`.
- Source repository was inspected read-only. No source branches, files, workflows, or records were modified.
- This commit preserves the source catalog and audit documents as migration evidence. It does **not** claim that all 585 source payloads have been copied into this repository.

## Confirmed source prediction catalog
The source contains `data/prediction-library/INDEX.json` and `manifest.jsonl`. The manifest has 585 catalog rows:
- NBA: 199 (556 single prediction files are across sports; NBA-specific single files are 186; NBA stream rows 13)
- CBA: 6 (all stream rows; no standalone event prediction files in this catalog)
- Football: 380 (370 standalone event files plus 10 stream rows)
- Record types overall: {"prediction_stream_row":29,"single_prediction_file":556}

These are indexed source entries, **not unique matches or independent model samples**. Each manifest row preserves its original `library_id`, `record_identity`, `source_path`, `source_line` where applicable, `source_blob_sha` where applicable, and source URL. Payloads are not embedded in the manifest; each source file/JSONL stream must still be fetched and verified before payload migration.

The index declares 585 indexed sources and sport-specific ranges:
- NBA: `nba-0001` through `nba-0199`
- CBA: `cba-0001` through `cba-0006`
- Football: `足球-0001` through `足球-0380`

The catalog's top-level `source_files` summary does not reconcile arithmetically with its per-sport `counts` and manifest rows. The per-row manifest was counted directly; preserve the original index unchanged and resolve this discrepancy during canonicalization.

## Main-branch source census (source audit report)
| Sport | Data files | Prediction event JSON | Settlement feedback JSON | Page captures |
|---|---:|---:|---:|---:|
| NBA | 229 | 186 | 8 | 11 |
| CBA | 23 | 0 (3 rows in prediction JSONL) | 4 | 2 |
| Football | 433 | 370 | 25 | 13 |

Known ledgers:
- NBA prediction ledger: 6 source rows, 4 unique ledger event IDs, 2 identical duplicates; settlement ledger 8 rows.
- CBA: 4 settlement rows, 10 historical-result rows, 9 recent-games feedback rows, 9 two-day feedback rows.
- Football: 6 prediction-ledger rows and 25 settlement-ledger rows.

These are file/row counts, not unique fixture counts. The source audit reports that the principal V7/V9/V10/V11/maintenance branches were compared by data path and blob SHA; no missing principal-branch data paths were found. The Football V10 prediction-ledger blob differs from main, while main contains later records. Remaining Copilot/development branches and the legacy NBA Supabase-era records are not fully reconciled.

## 2026-12-19 capture inventory and review
The source audit reports 4 NBA fixtures represented by 180 UUID prediction files, 3 CBA fixtures in the V11 prediction JSONL, and 10 football fixtures represented across V11 event records, capture UUIDs, and a separate shadow archive. Multiple provider/market rows are not separate matches. Several records are manual, shadow, proxy, conflicting, or uncalibrated and must retain their provenance and decision class.

Recovered directional diagnostic review (small heterogeneous sample; not production performance):
- NBA 2026-12-18: moneyline 1/1, spread 1/4, totals 1/4.
- CBA 2026-12-19: moneyline 2/3, spread 2/3, totals 1/3.
- Football 2026-12-19: 1X2 4/5, Asian handicap 1/5, totals 1/4 decided plus one conflict.
Do not pool sports or promote a model based on these hit rates.

## Migration blockers / required next actions
1. Enumerate remaining development/Copilot branches for unique prediction, settlement, result, odds, snapshot, and review blobs. Do not sum branch copies.
2. Recover and audit legacy NBA Supabase-era rows only through authorized existing credentials/data export; do not infer records from code or schema.
3. Fetch every catalogued payload from its exact source path/ref; verify SHA against manifest where a blob SHA is provided; preserve original bytes and original IDs.
4. Parse JSONL streams by source line; reconcile source index numbering with payload identities and correct the index count discrepancy in a **new** mapping, never by rewriting the source index.
5. Canonicalize by sport + fixture + market + prediction revision, linking snapshots, prices, result and settlement; distinguish duplicate rows, provider rows, revisions and distinct predictions.
6. Copy verified payloads into sport-isolated legacy archive folders and generate a migration manifest with source/destination hashes and unresolved exceptions.

## Preserved source references
- Source catalog: `data/prediction-library/INDEX.json`, `data/prediction-library/manifest.jsonl`
- Audit: `HISTORICAL_AUDIT/README.md`
- Daily inventory: `HISTORICAL_AUDIT/2026-12-19_PREDICTION_INVENTORY.md`
- Recovered review: `HISTORICAL_AUDIT/ALL_RECOVERED_SAMPLES_REVIEW_2026-12-20.md`

Status: **IN PROGRESS — catalog and audit evidence preserved; payload-level migration and full reconciliation pending.**
