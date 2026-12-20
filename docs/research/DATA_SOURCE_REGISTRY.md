# Data Source Registry — 2026-12-20

## Operating rule

External sources are for a **one-time historical bootstrap only**. A successful fetch is preserved, cleaned, quality-checked, and frozen as a dataset version. Do not schedule recurring polling or daily/weekly provider refreshes. Re-fetch only to repair a documented failed range, corruption, missing historical segment, or explicit data correction.

Odds are not a bootstrap dependency. During regular prediction, odds/lines are taken from the user's captured match page snapshot and stored with the prediction.

The continuing training corpus is our own first-party archive: pre-match page snapshots + model predictions + verified results + exact-line settlements + reviews. See [DATA_LIFECYCLE_POLICY.md](../DATA_LIFECYCLE_POLICY.md).

## Source status definitions

- `RESEARCHED`: source/docs located; not connected.
- `ADAPTER_WRITTEN`: adapter exists; provider access still needs live validation.
- `ONE_TIME_PROBED`: one-off low-volume availability/schema test completed.
- `BOOTSTRAP_IMPORTED`: permitted historical files fetched, preserved, cleaned, and manifested.
- `TERMS_REVIEW_REQUIRED`: do not import until terms are reviewed.
- `NOT_APPROVED`: do not use.

| ID | Sport | Provider | Data | Bootstrap role | Status | Priority |
|---|---|---|---|---|---|---|
| NBA_BULK | NBA | llimllib/nba_data DuckDB / Parquet | games, team/player logs, season stats, selected play-by-play | one-time historical bootstrap | ONE_TIME_PROBED; full table/season coverage audit pending | P0 |
| NBA_STATSDV | NBA | SportsDataverse releases | player/team logs, schedule, boxscore, PBP | one-time historical backfill candidate | RESEARCHED; licence and release-level audit pending | P1 |
| NBA_STATS | NBA | NBA Stats via stats.nba.com | boxscores, player/team logs, advanced stats, PBP, shots | one-time gap fill only | ADAPTER_WRITTEN; cloud access/timeouts unresolved | P2 |
| NBA_CDN | NBA | NBA CDN live feeds | live scoreboard/boxscore/PBP | not part of recurring pipeline | ONE_TIME_PROBED; HTTP 403 in cloud | HOLD |
| ESPN_NBA | NBA | ESPN endpoints | historical date scoreboard | one-off cross-check only | ONE_TIME_PROBED; sampled dates reachable, not completeness proof | P2 |
| CBA_OFFICIAL | CBA | Official CBA data center / official data endpoints | player/team technical stats, season tables, game data | one-time CBA historical bootstrap | ONE_TIME_PROBED page reachable; structured bulk endpoint and terms unresolved | P0 |
| CBA_BDL | CBA | BALLDONTLIE CBA | teams/games; player/team stats vary by plan | one-time gap-fill candidate | ADAPTER_WRITTEN; credentialed endpoint not tested | P1 |
| CBA_APISPORTS | CBA | API-Sports / API-Basketball | fixtures, results, stats where covered | one-time gap-fill candidate | RESEARCHED; free quota/season coverage must be tested | P1 |
| CBA_HIGHLIGHTLY | CBA | Highlightly | fixtures/results/team data; stats endpoint access varies | one-time gap-fill candidate | RESEARCHED; free endpoint access must be tested | P1 |
| FOOTBALL_OPENFOOTBALL | FOOTBALL | OpenFootball football.json | fixtures and full-time scores | one-time historical bootstrap | ONE_TIME_PROBED; CC0; sampled league/season completeness looks useful | P0 |
| FOOTBALL_CSV | FOOTBALL | footballcsv | historical results and fixtures | one-time historical bootstrap | RESEARCHED; CC0; season/competition audit pending | P1 |
| FOOTBALL_CHARTS | FOOTBALL | Football Charts | historical results and selected match stats | one-time historical bootstrap | RESEARCHED; CC BY 4.0; attribution and reuse restrictions apply | P1 |
| FOOTBALL_OPEN_MATCHDAY | FOOTBALL | open-matchday | current-season fixtures/results and selected stats | one-time bootstrap snapshot only | RESEARCHED; non-commercial use conditions require review | P2 |
| STATSBOMB_OPEN | FOOTBALL | StatsBomb Open Data | selected competition event data | one-time feature research | RESEARCHED; limited competitions; licence/attribution applies | P2 |
| UNDERSTAT | FOOTBALL | Understat | xG and shot-level features | one-time feature research | TERMS_REVIEW_REQUIRED; unofficial extraction | HOLD |
| FD_UK | FOOTBALL | football-data.co.uk | results, fixtures, bookmaker odds | excluded | NOT_APPROVED for automated AI/model-training ingestion under published restriction | HOLD |
| FDATA_ORG | FOOTBALL | football-data.org | fixtures/results/standings | one-time cross-check only | ADAPTER_WRITTEN; token missing in repo secrets | P2 |
| ESPN_FOOTBALL | FOOTBALL | ESPN soccer scoreboard | date-based fixtures/results | one-off cross-check only | ONE_TIME_PROBED; sample only, terms/coverage not fully audited | P2 |

## One-time import contract

For each selected source:
1. Record provider, exact URL/release/version, licence/terms, retrieval timestamp, and checksum.
2. Save original bytes unchanged in a raw immutable location.
3. Parse to sport-specific staging tables; preserve original provider IDs and source fields.
4. Normalize team/player/competition aliases and event identities with explicit mapping tables.
5. Audit coverage, missingness, duplicates, score validity, date/time zones, and conflicts.
6. Compare against an independent permitted source where practical.
7. Build a cleaned canonical dataset with reproducible transformation code and manifest.
8. Freeze the dataset version. Do not keep polling the source.

## First-party data (continuous; not a third-party feed)

Every prediction cycle creates a new first-party sample:
- pre-match page snapshot with exact capture timestamp and source URL;
- parsed teams, home/away orientation, markets, lines, prices, and bookmaker labels;
- immutable model outputs: model version, feature cutoff, probabilities, simulation metadata, recommendation/PASS and reason codes;
- verified final score and result-source timestamp;
- settlement for each exact captured line, including quarter-line split outcomes;
- post-match review and error attribution.

The sample is training-eligible only after event identity, result, and settlement checks pass. Reconstruct features as-of the original capture timestamp. Review labels and post-match fields must never enter pre-match features. Each sport has its own ledger and model pipeline.

## Live probes and scheduled jobs

Live provider probes are manual and exceptional. They exist only to establish whether a one-time historical import can be performed. They are not a daily/weekly data-refresh mechanism. Normal prediction operation must not depend on provider API uptime.

The source landscape and legal/technical caveats are documented in [FREE_DATA_SOURCE_LANDSCAPE_2026-12-20.md](./FREE_DATA_SOURCE_LANDSCAPE_2026-12-20.md).
