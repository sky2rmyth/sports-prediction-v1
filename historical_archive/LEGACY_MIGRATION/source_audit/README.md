# Complete historical prediction audit — kickoff

Audit start: 2026-12-20
Canonical branch: main
Repository: sky2rmyth/nba999
Scope: all retained historical records across NBA, CBA and football, including legacy/V10/V11, page-capture predictions, corrections, recovered conversation samples, Shadow/research outputs, results and settlements.

## Audit rules

1. Preserve every source record. Never rewrite a historical pick, line, timestamp, model version or decision.
2. Build a canonical review projection keyed by sport + fixture + market + prediction revision. Keep correction/supersession chains; do not count duplicates or superseded records as independent fixtures.
3. Separate production recommendations, PASS diagnostics, recovered conversation records, Shadow/research experiments and score-only samples. Never blend these into one headline hit rate.
4. Reconstruct the exact frozen line, price, home/away orientation and event timestamp before settlement. Use win/loss/push/half-win/half-loss/void settlement, including quarter-lines.
5. Verify final scores from official league/competition sources where possible. Record source and verification status; unresolved records remain unresolved.
6. Score each sport and market independently. No cross-sport training or shared calibration.
7. Evaluate only chronologically out-of-sample probabilities. Manual or uncalibrated diagnostic probabilities are error-analysis evidence, not production calibration inputs.
8. Keep historical predictions immutable. Any corrected interpretation is a new audit annotation with provenance.
9. Do not promote any candidate from hit rate alone. Include sample size, Wilson interval, Brier, log loss, calibration, price/EV, ROI and market-baseline comparison.

## Repository inventory — first-pass file census

These are file counts from the recursive main-branch Git tree, not unique match counts.

| Sport | Data files | Prediction event JSON files | Settlement feedback JSON files | Page capture files |
|---|---:|---:|---:|---:|
| NBA | 229 | 186 | 8 | 11 |
| CBA | 23 | 0 in events/predictions; 3 rows in data/predictions/cba-v11-predictions.jsonl | 4 | 2 |
| Football | 433 | 370 | 25 | 13 |

Additional known ledger sizes:
- NBA: 6 rows in prediction-ledger.jsonl and 6 in prediction-ledger-canonical.jsonl; 8 settlement rows. An existing integrity audit identifies 2 identical duplicate ledger rows in the source ledger. Canonical deduplication must use ledger_event_id.
- CBA: 4 settlement-ledger rows; 10 historical-results rows; 9 recent-games feedback rows; 9 two-day feedback rows.
- Football: 6 prediction-ledger rows and 25 settlement-ledger rows.

These figures are a starting census only. They do not represent the full number of predictions because records are stored in several formats and old branches/archives may add more history.

## Confirmed first-pass issues

### NBA
- Existing settlement ledger contains 8 feedback settlements: 4 spread and 4 total; all are marked official decision PASS. They must not be counted as formal recommendation results.
- The NBA prediction ledger has an integrity audit recording 6 source rows, 4 unique ledger event IDs and 2 identical duplicates. Use the canonical projection and preserve the original ledger unchanged.
- A prior V11 research report covers 963 historical events with partial 2025–26 odds coverage. Its moneyline, spread and total outputs remain RESEARCH_ONLY_NOT_PROMOTED. Spread and total ROI confidence intervals include zero; moneyline calibration does not beat the no-vig market baseline on Brier score. These research rows are not the same population as page-capture production predictions.

### CBA
- Current canonical V11 page-prediction file has 3 rows. Recent feedback and historical results are stored separately from settlement events.
- Four settlement events exist; two recorded spread recommendations won, one spread PASS lost, and one total PASS won. These small recovered samples cannot establish a reliable hit rate.
- The 2026-12-19 error file includes a total-overprojection case, a favorite-margin miss and a major total underprojection/winner miss. Root causes remain hypotheses until original pregame features, odds and lineups are checked.

### Football
- 25 settlement rows include several different decision classes: PASS, WATCH_ONLY, LEAN_LOW_CONFIDENCE, EXPERIMENTAL_SAMPLE_LEAN and SAMPLE_LEAN. They must be stratified by decision class and model revision.
- Existing error analysis explicitly flags uncalibrated preliminary/experimental Poisson probabilities, missing pregame snapshots and Asian-handicap orientation/settlement risks.
- Original and corrected versions of the same fixture must remain linked, not counted as independent fixtures.

## Work queue

### Phase 1 — inventory and canonicalization
- Enumerate every prediction/result/settlement/capture/feedback file on main.
- Inspect retained branches and legacy archive for additional unique source records.
- Parse all schemas and construct a duplicate-safe canonical index.
- Link corrections, supersessions, snapshots, prices and results.

### Phase 2 — event-by-event review
For every recoverable prediction-market row, record:
- immutable source path and source hash;
- sport, competition, fixture ID, home/away teams and kickoff;
- model/version/commit and prediction timestamp;
- original line, odds, bookmaker, market and normalized selection;
- decision class and probability provenance;
- exact settlement and score source;
- data completeness, verification status and root-cause classification.

### Phase 3 — performance evaluation
Publish independent NBA/CBA/football scorecards by market, model version, season/league, line/odds bucket, favorite/underdog and home/away. Include sample sizes and uncertainty intervals. Exclude unresolved and diagnostic-only records from production metrics, but retain them in separate diagnostic reports.

### Phase 4 — learning and release decisions
Create sport-isolated error datasets and walk-forward comparisons. Only eligible, verified, timestamp-safe samples may enter model fitting/calibration. Freeze the final holdout. Any promotion decision requires documented evidence against the no-vig market baseline and existing production candidate.



## Retained-branch recovery — second pass

The repository branch list was inspected and retained branch trees were checked for historical data paths. Counts below are branch-specific file counts, not additive unique-record totals; branches contain overlapping copies.

| Retained branch | Data files | Prediction/archive/ledger-named files | Finding |
|---|---:|---:|---|
| `v7/nba-simulation-integration` | 0 | 0 | Code snapshot; no `/data/` paths in tree |
| `v9-three-engine-rollout` | 0 | 0 | Code snapshot; no `/data/` paths in tree |
| `v10/nba-independent` | 41 | 10 | Contains earlier NBA prediction JSON events and ledgers |
| `v10/cba-independent` | 18 | 1 | Contains CBA settlement history |
| `v10/football-independent` | 53 | 7 | Contains initial football prediction events and ledgers |
| `v11/nba-experiments` | 228 | 191 | Retains a large NBA prediction/event history |
| `v11/cba-experiments` | 22 | 2 | Retains CBA prediction JSONL and settlement history |
| `v11/football-experiments` | 432 | 373 | Retains a large football prediction/event history |
| `v11/integrated` | 685 | 566 | Frozen integrated snapshot; overlaps sport branches and main |
| `maintenance/canonical-main-workflows` | 685 | 566 | Maintenance snapshot; overlaps integrated/main data |

The pre-V11 NBA Supabase-era source is retained under `archive/legacy-nba-quant-system` on main and must be audited separately for recoverable prediction/review records. Copilot development branches are not yet individually scanned for unique data and are not assumed to be authoritative. The branch file counts above must not be summed into a match total.

## Immediate audit priorities from branch scan

1. Compare historical data blobs across `v10/*`, `v11/*`, maintenance and main by path + blob SHA; retain only one canonical source row while preserving all provenance.
2. Extract prediction and settlement files from the frozen branches that are absent from main.
3. Inspect the legacy NBA Supabase-era schemas and review/backfill logic to determine which historical records can be recovered without fabricating frozen odds or decisions.
4. Scan the remaining retained development branches only for files/commits that contain prediction, review, result, odds or archive data; exclude code-only duplicates.



### Blob-level branch reconciliation

A second comparison checked every `/data/` file path and Git blob SHA on the principal retained V10/V11/maintenance branches against the canonical main snapshot used for this audit.

- No principal retained branch contained a `/data/` path absent from main.
- NBA V10, CBA V10, NBA V11, CBA V11, Football V11, integrated V11 and maintenance snapshots had no differing data blobs at matching paths in this comparison.
- The Football V10 branch had one differing blob at `football-quant-system-v10/data/history/prediction-ledger.jsonl`. Main contains additional later records, including V11 page-analysis entries that are explicitly marked unvalidated / not run through the production prediction pipeline. The older branch copy is not a separate independent sample; main is the later canonical ledger.
- This substantially reduces branch-level missing-data risk for the principal model branches. It does not yet cover every Copilot/development branch or establish that all legacy Supabase records were migrated.

The repository registry's instruction that `main` is canonical is consistent with this comparison. Branch copies must not be added to main counts as extra records.

## Status

- Kickoff and first-pass repository census: complete.
- Main and principal retained V7/V9/V10/V11/maintenance branches enumerated and compared by data path/blob SHA; no missing principal-branch data paths found. Remaining development branches and legacy Supabase recovery still pending.
- Event-level canonicalization: not yet complete.
- Full settlement verification and performance scorecards: not yet complete.
- Model retraining or production promotion: not started.

No historical source data or production model files were changed by this kickoff report.
