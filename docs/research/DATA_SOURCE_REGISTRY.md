# Data Source Registry — 2026-12-20

Status definitions:
- `RESEARCHED`: source/docs located; not connected.
- `ADAPTER_WRITTEN`: isolated adapter exists; provider access still needs live validation.
- `PROBED`: low-volume live probe completed; result and timestamp must be retained.
- `TERMS_REVIEW_REQUIRED`: do not bulk-ingest or redistribute until terms are reviewed.
- `PLAN_LIMITS_REQUIRED`: verify free-tier quotas and endpoint availability.
- `NOT_APPROVED`: do not use in production yet.

| ID | Sport | Provider | Data | Initial role | Status | Priority |
|---|---|---|---|---|---|---|
| NBA_STATS | NBA | NBA Stats via stats.nba.com | scoreboard, schedules, boxscores, player/team logs, advanced stats, PBP, shots | primary stats history | ADAPTER_WRITTEN; rate limits/cloud blocks must be measured | P0 |
| NBA_CDN | NBA | NBA CDN live feeds | scoreboard, boxscore, PBP | live reconciliation | RESEARCHED; schema monitoring required | P1 |
| NBA_INJURY | NBA | Official NBA injury reports | timestamped player status snapshots | availability | TERMS/automation review; archive exact PDF and release time | P0 |
| ESPN_NBA | NBA | ESPN endpoints | fixtures, scores, injury/news cross-check | independent validation | RESEARCHED; unofficial interface | P1 |
| BDL_NBA | NBA | BALLDONTLIE | games, player/team stats, odds by plan | alternate stats / reconciliation | PLAN_LIMITS_REQUIRED; key and paid endpoint gates | P1 |
| CBA_OFFICIAL_API | CBA | CBA data API via SportsDataverse/hoopR | schedules, finished results, player/team boxes, four factors, rosters, period scores, partial PBP | CBA-specific historical candidate | TERMS_REVIEW_REQUIRED; unofficial wrapper, encrypted bodies, datacenter blocks, uneven historical coverage | P0 research only |
| BDL_CBA | CBA | BALLDONTLIE CBA | teams/games (free); rosters/standings/lineups/scoring (paid); player/team stats (higher tier) | CBA fixture/results primary candidate | ADAPTER_WRITTEN; live probe skipped because `BALLDONTLIE_CBA_API_KEY` is not configured in repo Actions secrets (2026-12-20) | P0 |
| CBA_WEB | CBA | Official CBA stats site | leaders, official tables, identity/stat checks | spot validation | TERMS_REVIEW_REQUIRED for bulk use | P1 |
| FD_UK | FOOTBALL | football-data.co.uk | results, fixtures, bookmaker odds | historical odds research only | NOT_APPROVED for automated ingestion/model training: site states data is for private individuals, not commercial/data-training products using automated bots/scrapers/AI | HOLD |
| FDATA_ORG | FOOTBALL | football-data.org | fixtures, results, standings, competition metadata | fixture/result cross-check | ADAPTER_WRITTEN; live probe skipped because `FOOTBALL_DATA_TOKEN` is not configured in repo Actions secrets (2026-12-20); free tier 12 competitions, delayed scores/schedules, 10 calls/min; no odds | P0 |
| CLUB_ELO | FOOTBALL | ClubElo | historical club ratings | dated prior strength feature | RESEARCHED; terms and automated access to verify | P1 |
| UNDERSTAT | FOOTBALL | Understat | xG, shots, player/team performance | xG challenger feature | TERMS_REVIEW_REQUIRED; unofficial extraction/coverage | P1 |
| STATSBOMB_OPEN | FOOTBALL | StatsBomb Open Data | event-level data for selected competitions | event-feature research | RESEARCHED; limited competition coverage and dataset licence applies | P2 |
| FPL_DATA | FOOTBALL | FPL API / vaastav mirror | EPL fixtures, player stats, selected xG | EPL enrichment | RESEARCHED; source definitions/coverage transitions | P1 |
| ESPN_FOOTBALL | FOOTBALL | ESPN soccer scoreboard | fixtures and results for ESPN league codes | independent result cross-check | LIVE PROBE: 2026-12-19 returned EPL 5, Bundesliga 5, A-League 2 events; broader competition/season coverage and terms still require audit | P0 |
| ODDS_FEED | ALL | Licensed odds provider / Pinnacle where available | opening/closing prices and lines | separate market benchmark | PLAN_LIMITS_REQUIRED / commercial terms | P0 |

## Adapter contract and safety

Each adapter must preserve raw provider observations and emit canonical records containing:
- `sport`, `competition_id`, `season_id`, `event_id`, `home_entity_id`, `away_entity_id`
- `event_start_utc`, `source_event_time`, `published_at_utc`, `fetched_at_utc`
- `source_id`, `source_record_id`, `source_url`, `request_params`, `raw_sha256`
- `field_name`, `field_value`, `unit`, `period`, `market`, `line`, `bookmaker` where applicable
- `quality_status`, `validation_errors`, `supersedes_observation_id`

Never collapse competing provider observations during ingestion. Store raw observations first; resolve them in a separate, auditable canonicalisation layer. Do not convert nulls into zero.

## Admission gates

1. Confirm terms/licence and automated-ingestion/training permissions.
2. Confirm free/paid tier, rate limits, authentication, and cloud-host access.
3. Probe representative seasons, competitions, teams, and fields; measure missingness and duplicates.
4. Verify stable event IDs and team/player identity mapping.
5. Validate against a genuinely independent source.
6. Preserve exact retrieval and publication timestamps.
7. Add contract tests, retry/backoff, pacing, caching, and outage handling.
8. Only then enable scheduled production ingestion.

## Current implementation

- `NBA/data_source.py`: NBA Stats scoreboard adapter. GitHub Actions live probe timed out after 10 seconds on 2026-12-20.
- `NBA/secondary_sources.py`: NBA CDN returned HTTP 403; ESPN date-filtered scoreboard returned 10 events for 2026-12-20, 10 for 2025-12-20, and 3 for 2024-12-20. This establishes basic historical endpoint reachability, not complete season coverage or box-score completeness.
- `FOOTBALL/data_source.py`: ESPN soccer scoreboard returned EPL 5, Bundesliga 5, and A-League 2 events for 2026-12-19. This is a successful sample only; competition-wide coverage and terms remain open.
- `CBA/data_source.py`: BALLDONTLIE CBA teams/games adapter; requires `BALLDONTLIE_CBA_API_KEY`. No key is configured in repo Actions secrets.
- `FOOTBALL/data_source.py`: football-data.org fixtures/results adapter; requires `FOOTBALL_DATA_TOKEN`; it is not an odds provider. No token is configured in repo Actions secrets.
- `SHARED/source_probe.py`: one low-volume probe per configured provider; missing credentials are reported as skipped, not passed.
- `.github/workflows/source-probes.yml`: manual and weekly probes; redacted reports are committed to `reports/source-probe/latest.json`.
- `football-data.co.uk` is explicitly held out of automated model-training ingestion pending a permission route compatible with its published restriction.

This registry is an implementation and audit record, not proof that providers are already connected, credentials exist, historical coverage is sufficient, or terms have been approved.


## Expanded source landscape

The wider global audit is recorded in [FREE_DATA_SOURCE_LANDSCAPE_2026-12-20.md](./FREE_DATA_SOURCE_LANDSCAPE_2026-12-20.md). It adds candidates that are more suitable for bulk backfill than the first API-only pass:

- NBA bulk: llimllib/nba_data remote DuckDB, SportsDataverse releases, ramirobentes PBP/possessions/lineups, shufinskiy PBP/shot details, and CC0 Hugging Face game logs.
- CBA alternatives: API-Sports CBA league coverage, Highlightly CBA, official CBA data centre, BALLDONTLIE free fixture-only layer, and apizero date-query endpoint. None is admitted until CBA season/field coverage and terms are checked.
- Football bulk: OpenFootball CC0, footballcsv CC0, open-matchday 75-competition current-season CSV, Football Charts 98-league free API plus CC BY 4.0 2023-26 dataset, OpenLigaDB ODbL, StatsBomb and Wyscout event datasets.
- Odds candidates: OddsPapi free 250 requests/month with historical odds advertised; TheRundown free delayed main lines from three US books but no history; The Odds API free only 25 requests/day NBA/MLB moneyline; API-Sports/API-Football free quota 100 requests/day with coverage/season limits. The full rights and limitations are documented in the expanded report.

Priority is now bulk datasets first, daily API delta second, odds feed separately. The previous ESPN probes are only a small connectivity check and do not establish historical completeness or reuse rights.
