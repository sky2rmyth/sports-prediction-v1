# Legacy branch and archive audit — 2026-12-23

## Scope and result

Compared all **100 branches** returned by the legacy repository's branch listing against `main`. For the data-bearing V9/V10/V11 and archive branches, also compared complete recursive Git trees so that the 300-file limit of the compare endpoint could not hide additional files.

The branch audit found historical variants not represented by the current main-branch snapshot. These were preserved separately under:

`historical_archive/LEGACY_MIGRATION/branch_payloads/`

- **26 distinct destination files** copied from branch snapshots.
- **46 provenance manifest rows**, because several branches point to the same exact blob version.
- **26/26 destination files re-read and verified against the source Git blob SHA.**
- No branch snapshot was merged over the current main payload. The branch name and original source path are retained.

Manifest:
`historical_archive/LEGACY_MIGRATION/BRANCH_MIGRATION_MANIFEST.jsonl`

## Branch-only and branch-version assets preserved

### Archive / V9 rollout family

Preserved 16 files from `archive/cba-00000002-clean`, with matching references from `archive/cba-00000002-743761` and `v9-three-engine-rollout` where the source blob was identical.

Contents include:
- CBA analyses, matches, odds snapshots, predictions, recommendations and simulations.
- Football matches, odds snapshots, predictions and simulations.
- CBA/NBA/Football sequence counters and the Football match-record schema.
- CBA archive README and shared archive counters.

These are provenance-specific historical versions. In particular, the CBA V9 prediction/recommendation records remain exploratory and are not promoted to production labels.

### V10/V11 Football variants

Preserved:
- The V10 Football prediction ledger variant from `v10/football-independent`.
- The V11 Football `FB-00000006` event record.
- Football market-history `observations.jsonl` and `snapshots.jsonl` variants whose blobs differ from main.
- Equivalent source references from `v10/football-independent` and `v11/integrated` for the same exact observations/snapshots blobs.

### Three-model V11 audit documents

Preserved the High Hit Rate Objective and V11 Calibration Audit documents from the NBA, CBA and Football experiment branches. The copies are retained under their branch-specific paths even where their contents have identical Git blob SHAs.

## SQLite archives found on legacy main

Two binary SQLite archives were present in the legacy main tree and were also included in the 711-file main migration. Their source and destination Git blob SHAs match exactly:

- `nba-quant-system-v10/data/prediction-archive.sqlite3`
- `football-quant-system-v10/data/prediction-archive.sqlite3`

A read-only audit was added as `scripts/audit_legacy_sqlite_archives.py`. It inspects schemas and row counts without changing either database.

### NBA SQLite archive

| Table | Rows |
|---|---:|
| predictions | 180 |
| market_observations | 176 |
| page_snapshots | 4 |
| audit_events | 184 |
| **Total** | **544** |

All 180 prediction rows have a model probability and a recorded 200,000 simulation-run count. All 180 carry a `BASELINE_HOLD` reason. The 176 market observations have `direction_verified=false`; they are not safe ATS/total labels until line orientation is independently verified. The SQLite database contains no settlement or historical-result rows.

### Football SQLite archive

| Table | Rows |
|---|---:|
| predictions | 360 |
| market_observations | 366 |
| page_snapshots | 5 |
| audit_events | 365 |
| **Total** | **1,096** |

All 360 prediction rows have model probabilities and a `BASELINE_HOLD` reason. The embedded prediction JSON contains no discoverable simulation-run count field. Market observations include 6 direction-verified rows and 360 rows marked unverified. The SQLite database contains no settlement or historical-result rows.

Detailed schema/coverage output:
`reports/legacy-join/sqlite_archive_audit.json`

## Supabase / remote database boundary

The legacy repository contains Supabase client code, but the inspected main tree contains no Supabase SQL migration/export or SQLite dump of the remote Supabase tables. The two SQLite files above are local prediction archives, not evidence that remote Supabase rows have been recovered. Recovering remote-only records still requires a permitted database export or project credentials; no credentials were present in the repository audit.

## Decision

Branch-only files and SQLite archives are now preserved and indexed. This closes the repository-branch preservation pass, but **does not** establish model readiness. Historical variants remain separate, and no model is promoted by this audit.
