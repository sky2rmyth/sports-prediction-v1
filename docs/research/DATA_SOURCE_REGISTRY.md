# Data Source Registry — 2026-12-20

Status definitions:
- `RESEARCHED`: source/docs located; not connected.
- `TECHNICAL_CANDIDATE`: interface and useful fields documented; test access/coverage before adapter.
- `TERMS_REVIEW_REQUIRED`: do not bulk-ingest or redistribute until terms are reviewed.
- `PLAN_LIMITS_REQUIRED`: verify free-tier quotas and endpoint availability.
- `NOT_APPROVED`: do not use in production yet.

| ID | Sport | Provider | Data | Initial role | Status | Priority |
|---|---|---|---|---|---|---|
| NBA_STATS | NBA | NBA Stats via nba_api | games, schedules, boxscores, player/team logs, advanced stats, PBP, shots | primary stats history | TECHNICAL_CANDIDATE; rate limits/cloud blocks | P0 |
| NBA_CDN | NBA | NBA CDN live feeds | scoreboard, boxscore, PBP, live odds payload | live reconciliation | RESEARCHED; schema monitoring required | P1 |
| NBA_INJURY | NBA | Official NBA injury reports | player status snapshots | timestamped availability | TECHNICAL_CANDIDATE; archive exact PDF/release time | P0 |
| ESPN_NBA | NBA | ESPN endpoints | fixtures, scores, injury/news cross-check | independent validation | RESEARCHED; unofficial interface | P1 |
| BDL_NBA | NBA | BALLDONTLIE | games, player/team stats, odds by plan | alternate stats / reconciliation | PLAN_LIMITS_REQUIRED | P1 |
| CBA_OFFICIAL_API | CBA | CBA data API via SportsDataverse/hoopR | schedules, finished results, player/team boxes, four factors, rosters, period scores, partial PBP | CBA-specific historical candidate | TERMS_REVIEW_REQUIRED; unofficial wrapper, encrypted bodies, datacenter blocks, uneven historical coverage | P0 research only |
| BDL_CBA | CBA | BALLDONTLIE CBA | CBA games/stat endpoints | independent CBA source | PLAN_LIMITS_REQUIRED; API key required | P0 |
| CBA_WEB | CBA | Official CBA stats site | leaders, official tables, identity/stat checks | spot validation | TERMS_REVIEW_REQUIRED for bulk use | P1 |
| FD_UK | FOOTBALL | football-data.co.uk | results, fixtures, bookmaker odds | historical core + odds baseline | TERMS_REVIEW_REQUIRED; verify data terms | P0 |
| FDATA_ORG | FOOTBALL | football-data.org | fixtures, results, standings, competition metadata | fixture/result cross-check | PLAN_LIMITS_REQUIRED | P0 |
| CLUB_ELO | FOOTBALL | ClubElo | historical club ratings | prior strength feature | RESEARCHED; preserve as-of dates | P1 |
| UNDERSTAT | FOOTBALL | Understat | xG, shots, player/team performance | xG challenger feature | TERMS_REVIEW_REQUIRED; unofficial extraction/coverage | P1 |
| STATSBOMB_OPEN | FOOTBALL | StatsBomb Open Data | event-level data for selected competitions | event-feature research | RESEARCHED; limited competition coverage | P2 |
| FPL_DATA | FOOTBALL | FPL API / vaastav mirror | EPL fixtures, player stats, selected xG | EPL enrichment | RESEARCHED; source definitions/coverage transitions | P1 |
| ESPN_FOOTBALL | FOOTBALL | ESPN / official league feeds | fixtures, results, lineups/news | independent validation | RESEARCHED; bulk rights/coverage to verify | P1 |
| ODDS_FEED | ALL | Licensed odds provider / Pinnacle where available | opening/in-play/closing prices and lines | separate market benchmark | PLAN_LIMITS_REQUIRED / commercial terms | P0 |

## Required adapter contract

Every adapter must emit canonical records with:
- `sport`, `competition_id`, `season_id`, `event_id`, `home_entity_id`, `away_entity_id`
- `event_start_utc`, `source_event_time`, `published_at_utc`, `fetched_at_utc`
- `source_id`, `source_record_id`, `source_url`, `request_params`, `raw_sha256`
- `field_name`, `field_value`, `unit`, `period`, `market`, `line`, `bookmaker` where applicable
- `quality_status`, `validation_errors`, `supersedes_observation_id`

Never collapse competing provider observations into one value during ingestion. Store raw source observations first; resolve them in a separate, auditable canonicalisation layer.

## Admission gates

1. Confirm terms/licence and redistribution permissions.
2. Confirm free/paid tier, rate limits, authentication, and cloud-host access.
3. Probe representative seasons, competitions, teams, and fields; measure missingness and duplicate rate.
4. Verify stable event IDs and team/player identity mapping.
5. Validate against a genuinely independent source.
6. Preserve the exact retrieval and publication timestamps.
7. Add contract tests, retry/backoff, pacing, caching, and outage handling.
8. Only then enable scheduled production ingestion.

## Immediate connector implementation order

1. NBA Stats: schedules, team/player game logs, boxscores, advanced team stats; then injury report snapshots.
2. BALLDONTLIE CBA: test free-account coverage, pagination, seasons and box fields; in parallel review CBA official API terms before any bulk use.
3. Football-data.co.uk + football-data.org: align event IDs and compare results; retain bookmaker-specific opening/closing prices.
4. ClubElo and xG sources: add as independent, dated features after provenance checks.
5. Odds provider: ingest opening and closing snapshots separately, with market/line/bookmaker identity.

This registry is a plan and audit record, not proof that any provider is already connected or that terms have been approved.
