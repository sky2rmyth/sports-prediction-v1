# Free Pullable Sports Data Source Landscape — 2026-12-20

Scope: sources suitable for an independent NBA, CBA and football pre-game prediction stack. "Free" means either no-key open files or a published $0 tier. It does NOT imply unrestricted redistribution, commercial use, unlimited history, or guaranteed availability. All candidates remain subject to actual endpoint/season/field probes before admission.

## Executive decisions

1. Stop treating one live API as the whole data platform. Build a source portfolio: bulk historical files + current fixtures/results API + live snapshots + market odds source + independent reconciliation source.
2. Prefer immutable Parquet/CSV/JSON releases for historical training. Prefer low-volume APIs for daily delta updates. Do not re-download entire history each run.
3. Keep provider observations separate. Store source ID, source event ID, fetched time, published time, raw hash, season, competition and field-level provenance. Do not silently fill nulls with zero.
4. Do not train on a provider's derived predictions/probabilities as if they were match outcomes or independent features. Treat them as a separate benchmark only.
5. Free odds are the hardest layer. Some free APIs have narrow bookmakers/markets; some provide historical prices but tiny quotas; several historical archives are paid.

## NBA — ranked source candidates

### A. Best bulk/history candidates

| ID | Source | Free access / data | Use | Risks / gate |
|---|---|---|---|---|
| NBA_BILLMILL_DUCKDB | llimllib/nba_data + basketball-data.billmill.org | Public remote DuckDB/Parquet. NBA game/team/player logs, season stats, games, schedules and reference tables from 1996-97 to current; ESPN net-points data from 2018-19. | First-choice bulk history and daily current-season delta candidate. Query only needed partitions with DuckDB. | Verify current metadata, row counts, key uniqueness, season coverage, refresh time and source provenance before using. |
| NBA_SPORTSDATAVERSE | sportsdataverse-py + sportsdataverse-data releases | Open-source MIT Python toolkit across 100+ leagues; NBA prebuilt release assets include player/team game logs, schedules, box scores, PBP and other tables. Player logs span 1997-present in the cited release docs. | Second independent historical mirror and canonical schema adapter. | Verify each asset's exact coverage, producer freshness and release status. Toolkit license does not automatically relicense upstream data. |
| NBA_RAMIRO_PBP | ramirobentes/nba_data | Public Parquet releases: play-by-play, possessions, lineup stints for regular season/playoffs from 1996-97 through 2025-26; no key. | Possession efficiency, pace, lineup strength and rotation features. | PBP field definitions vary across eras; validate completeness and source lineage. |
| NBA_SHUFINSKIY | shufinskiy/nba_data | Public dataset and loading scripts: PBP and shot details; stats.nba.com since 1996-97, pbpstats since 2000-01, data.nba.com since 2016-17. | Shot/PBP features and historical cross-check. | Older/modern columns differ; one-game-at-a-time upstream pulls are slow. Verify license/redistribution before copying data. |
| NBA_HF_GAMELOGS | Hugging Face cbratkovics/nba-game-logs | CC0 Parquet per season; currently 2021-22 to 2026-27 with daily ingest noted. | Recent-season team/player game log fallback and cross-check. | Limited history and dataset-specific omissions; not a full historical archive. |
| NBA_HF_ARCHIVE | Hugging Face cdechoch/nba-data-archive | Apache-2.0 dataset card; Parquet archive of PBP, shot detail and matchups from 1996-97 through 2025-26. | Bulk shot/PBP research mirror. | Verify actual file inventory, update cadence and data lineage. |
| NBA_BASKETBALL_DATA_INDEX | nickth3man/basketball-data-index | Public repository describes game index/odds, schedules, season PBP 1996-97–2025-26 and 170+ column player boxscores. | Candidate secondary dataset / gap discovery. | License and provenance not established in this audit; do not ingest until reviewed. |

### B. APIs / daily update candidates

| ID | Source | Free access / data | Use | Risks / gate |
|---|---|---|---|---|
| NBA_STATS_API | nba_api / stats.nba.com | No key; 130+ endpoints including schedules, player/team stats, box scores, game logs, shot charts, PBP. | Reference API and gap-fill if reachable. | GitHub Actions probe previously timed out; access can be rate-limited or blocked from cloud IPs. Do not depend on it as sole production source. |
| NBA_ESPN | ESPN site API | Date-filtered scoreboard works from our GitHub Actions runner; 10 current-day events, 10 one-year-back, 3 two-years-back in a small probe. | Secondary schedule/result cross-check. | Undocumented API, no published reuse licence/limits; only a small endpoint reachability test, not a complete historical backfill. |
| NBA_CDN | NBA CDN | Current-day scoreboard endpoint. | Possible live cross-check. | GitHub Actions probe returned HTTP 403; not reliable from that runner. |
| NBA_THERUNDOWN | TheRundown | Free key, 20,000 price data points/day and 200,000/month; delayed pre-match main odds from DraftKings, FanDuel, BetMGM. | US-market main-line benchmark only. | No free historical odds; free tier limited books, delayed 5 minutes; validate NBA coverage and usage terms. |
| NBA_ODDSPAPI | OddsPapi v4 | Free key; 250 requests/month; pre-game API, historical data, unlimited sports/bookmakers stated on pricing page. | Candidate for odds and historical line movement. | Very small quota; coverage depends on event/bookmaker; test actual NBA/CBA markets and history depth before admission. |
| NBA_THE_ODDS_API | The Odds API | Free tier currently 25 requests/day, NBA + MLB, moneyline only, US books. | Small live NBA moneyline probe. | No free historical archive; free tier lacks spreads/totals according to current pricing. |

## CBA — ranked source candidates

CBA is the weakest source ecosystem in this audit. Do not assume the NBA-style bulk Parquet ecosystem exists for CBA.

| ID | Source | Free access / data | Use | Risks / gate |
|---|---|---|---|---|
| CBA_OFFICIAL_DATA | CBA official data centre / cbaleague.com/data | Official site advertises player basic/game/advanced stats and team basic/game/advanced stats; historical data reaches 1995-96, with some dimensions missing in older eras. | Primary truth/reference for historical team/player stats and result verification. | The underlying data-server API is undocumented/unofficially wrapped by community tooling, response bodies encrypted, datacenter IPs blocked, site terms not reviewed. Browser visibility is not permission for automated bulk extraction. |
| CBA_HOOPR_WRAPPER | sportsdataverse/hoopR and sdv-py CBA wrappers | 27 endpoints: seasons, schedules, game info, player boxes/advanced/extras, team tables, period scores and PBP. Season list reaches 1995-96. | API discovery, schema dictionary and cautious low-volume validation only. | Unofficial/unsupported; at least 1s pacing; encrypted AES-128-ECB payloads; datacenter blocks; finished games only; PBP verified only for 2017-18 and 2025-26 and has no player/team IDs; some endpoints named "game" actually return season-level tables; duplicates exist; terms unresolved. Do not bypass IP restrictions. |
| CBA_APISPORTS | API-Sports / API-Basketball | Free tier: 100 requests/day; league catalogue includes CBA China and exposes per-season coverage flags. | Candidate API for schedules/results/boxscores where coverage flag is true. | Coverage varies by season and does not guarantee completeness. Must query CBA league ID and inspect every season/endpoint. |
| CBA_HIGHLIGHTLY | Highlightly Basketball API | Free Basic: 100 requests/day; CBA explicitly listed among 340+ leagues; schedules, matches, standings and match-stat endpoint documented. | Independent schedule/results and possible team-stat cross-check. | Free plan may hide results/endpoints; docs say some Basic endpoints are restricted and statistics entitlement must be verified on a real free-key response. |
| CBA_BDL | BALLDONTLIE CBA | Free key; teams, players and games; 5 requests/minute. | Fixture/result and identity cross-check. | Player stats, team stats and season averages are not free; rosters/standings/lineups/scoring are paid. Not a full training data source on free tier. |
| CBA_CBANET | Chinese Basketball Association website/software | Official CBA data site and free technical-statistics software are documented by CBA. | Manual validation and possible operator-export route. | No verified public bulk API contract or machine-readable bulk download permission in this audit. |
| CBA_CBASTATS | cbastats PyPI | Older Python package advertises CBA pace, offensive rating and defensive rating. | Historical code lead only. | Last package activity/compatibility and current endpoint availability not established; do not use before code and endpoint audit. |
| CBA_APIZERO | apizero.cn basketball endpoint | Public docs advertise date-filtered CBA schedule, score and status query. | Candidate for daily fixtures/result fallback. | Provider/underlying data provenance, quota, terms, stability, and historical depth not verified; probe before any use. |

CBA admission rule: require at least two independent result sources for final score, one official-source check for box-score sample, and per-season field-completeness audit. Do not scrape/decrypt around access controls or use residential proxies to evade blocks.

## Football — ranked source candidates

### A. Broad free fixtures/results and match statistics

| ID | Source | Free access / data | Use | Risks / gate |
|---|---|---|---|---|
| FB_OPEN_MATCHDAY | oladeeayo/open-matchday | Public daily CSV, 75 competitions, 2026-27, results/fixtures/HT/goal minutes and stats such as shots, shots on target, fouls, cards, corners. No key. | Strong current-season broad fixture/result/stat candidate. | Page states free for informational, non-commercial use; verify licence/attribution before training/redistribution. Current-season focus, not deep archive. |
| FB_FOOTBALL_CHARTS | football-charts API + Zenodo/HuggingFace | Free key: 200 requests/day, 98 leagues/44 countries, current and previous season, fixtures/results/tables/goal times. Open dataset 2023-26, 76,991 matches, CC BY 4.0. | Broad daily fixtures/results; static multi-season backfill. | Free tier has no xG or closing odds; older seasons and match stats are paid. API free tier is for personal/research use with attribution; no raw redistribution. |
| FB_OPENFOOTBALL | openfootball/football.json, openfootball/world, openfootball/south-america | CC0 public-domain JSON/text fixtures and results; major European leagues plus African/Asian/South American competitions. | Licence-clean long-range results/fixture backbone. | Match stats, player data and odds generally absent; volunteer updates vary by league. |
| FB_FOOTBALLCSV | footballcsv | CC0 CSV results for multiple countries/leagues. | Additional results mirror and team-name cross-check. | Verify league/season inventory and refresh cadence; not an odds source. |
| FB_OPENLIGADB | OpenLigaDB | No-key JSON API, community-maintained German leagues/cups, ODbL. | Bundesliga/German lower-league schedule/results cross-check. | Narrower coverage; ODbL attribution/share-alike obligations. |
| FB_API_FOOTBALL | API-Football | Free key: 100 requests/day; broad competition catalogue and endpoints for fixtures, results, events, lineups, injuries, statistics, predictions and odds. Free seasons are limited. | Candidate current fixture/result and match-stat API. | Need test exact free season availability, actual league coverage, odds endpoint entitlement, quota, and terms. |
| FB_FOOTBALL_DATA_ORG | football-data.org | Free key: 12 competitions, 10 calls/min, delayed scores/schedules. | Small set of league schedule/result cross-checks. | Too narrow for all competitions; no odds. |
| FB_FOOTBALLDATA_IO | Footballdata.io | Free key; published pages differ between 1,000 and 2,000 requests/month; up to 5 leagues; fixtures/results, match stats, standings and historical fixtures/results. | Secondary candidate after quota/contract verification. | Conflicting published quota figures; validate account dashboard, coverage and terms before integration. |
| FB_ESPN | ESPN soccer scoreboard | Our low-volume probe returned EPL 5, Bundesliga 5, A-League 2 events for 2026-12-19. | Secondary result check for tested league codes. | Undocumented interface; no public reuse licence/limits; do not treat as primary bulk history. |

### B. Event / xG / player enrichment

| ID | Source | Free access / data | Use | Risks / gate |
|---|---|---|---|---|
| FB_STATSBOMB_OPEN | hudl/open-data | JSON event data and lineups for selected competitions/seasons, including passes, shots, carries, pressure and some 360 data. | Highest-value open event feature source for competitions it covers; compute xG/possession features from events. | User agreement requires attribution and logo for published research; selected competitions only. |
| FB_WYSCOUT_PUBLIC | Pappalardo et al. Figshare dataset | CC BY 4.0; ~1,941 matches from 2017-18 big-five leagues plus 2018 World Cup and Euro 2016. | Historical event-feature training for limited competitions. | One-season/limited match sample; attribution required. |
| FB_UNDERSTAT | Understat | Shot-level xG for six leagues (England, Spain, Germany, Italy, France, Russia), visible in pages. | Research reference and xG sanity-check. | No official API and no open licence established; do not bulk scrape into training without permission. |
| FB_FBREF | FBref | Historical basic results/player/team stats for many competitions. | Manual cross-check only. | Advanced stats/xG removed in Jan 2026; access can return 403; no open licence/API. |
| FB_FPL | vaastav/FPL API datasets | EPL player-level fantasy stats and some underlying xG/fixture data. | EPL player availability/form/usage enrichment. | Definitions and coverage are FPL-specific; not a general football data source. |

### C. Football odds

| ID | Source | Free access / data | Use | Risks / gate |
|---|---|---|---|---|
| ODDS_ODDSPAPI | OddsPapi v4 | Free key: 250 requests/month; pre-game REST, historical prices, unlimited sports/bookmakers advertised. Historical prices do not consume request quota according to docs. | Highest-priority broad free odds candidate to test for football 1X2, AH, totals, Pinnacle/Asian books, timestamps and history depth. | Marketing claims must be checked against account plan, bookmaker coverage and actual event responses. Very low request quota; do not assume Asian books/markets exist for each event. |
| ODDS_THERUNDOWN | TheRundown | Free key: 20,000 price rows/day, max 200,000/month; 5-minute delayed pre-match moneyline/spread/total from DraftKings, FanDuel, BetMGM. | Main-line market snapshot and odds ingestion test where those US books cover the event. | No free historical odds; limited books and sport/market availability; personal/internal use restrictions. |
| ODDS_THEODDSAPI | The Odds API | Free: 25 requests/day, NBA+MLB only, moneyline, US books. | Tiny NBA moneyline live benchmark only. | No football on free tier; no free historical odds; spreads/totals not included in free tier. |
| ODDS_API_SPORTS | API-Sports / API-Football | Free API tier 100 requests/day; pre-match and live odds endpoints are listed. | Candidate football market snapshot. | Free-season and league/market coverage must be checked; do not infer odds are populated merely because endpoint exists. |
| ODDS_FOOTBALL_DATA_UK | football-data.co.uk | Large historical results, match stats and bookmaker odds CSV. | Do not use for automated AI/model training under current published restriction. | Site explicitly says private individuals only and excludes commercial/data-training products using automated bots/scrapers/AI. |
| ODDS_ODDSAPI_IO | Odds-API.io | Public sports/bookmaker/market catalog endpoints; new free API keys paused. | Market/bookmaker coverage discovery only. | Live and pre-match odds require paid plan; not a free odds feed for new accounts. |

## Recommended data architecture by sport

### NBA
- Bulk base: NBA_BILLMILL_DUCKDB + NBA_SPORTSDATAVERSE.
- Deep possession/PBP: NBA_RAMIRO_PBP + NBA_SHUFINSKIY.
- Current daily schedule/results: ESPN cross-check + NBA Stats only when reachable; use a second permitted source before finalising.
- Player availability: official NBA injury report PDFs captured with publication time; separate from game stats.
- Odds: start with TheRundown only if the three books are useful for the selected events; OddsPapi account probe for broader bookmaker coverage. Never treat delayed US odds as Pinnacle/Asian market proxy.

### CBA
- Results and box-score truth: official CBA data site as reference; API-Sports and Highlightly free tiers as candidates for structured current data; BALLDONTLIE free tier for game/team/player IDs only.
- Historical box scores: evaluate official CBA API through an approved access path; do not bypass its cloud IP controls. If terms/access cannot be cleared, use licensed/manual exports or explicitly accept a smaller verified dataset rather than invent coverage.
- Team/player four factors: derive from validated per-game box scores; do not trust mislabeled season aggregates as game-level data.
- Odds: no verified broadly free CBA odds feed found in this pass. Preserve user-provided page snapshots and build our own timestamped market archive.

### Football
- Long-range results backbone: OpenFootball + FootballCSV + Football Charts CC BY 4.0 dataset.
- Current broad fixtures/results: open-matchday + Football Charts API; use API-Football/football-data.org only as supplementary current data after free-tier checks.
- Match stats: open-matchday current season; StatsBomb/Wyscout for event features in covered competitions; avoid assuming Understat/FBref can be bulk scraped.
- Odds: test OddsPapi first; then API-Football/football-charts paid plan only if needed. Keep a bookmaker-specific, timestamped archive from pages we can lawfully access.

## Prioritised implementation order

P0 — immediate:
1. Inspect NBA DuckDB metadata and parquet table schemas; ingest a few seasons first, validate all keys and row counts.
2. Inspect SportsDataverse releases and compare event IDs/boxscore counts to NBA DuckDB.
3. Build football dataset manifest from OpenFootball, FootballCSV, Football Charts CC BY dataset and open-matchday; compare team aliases and duplicates.
4. Query API-Sports CBA league catalogue and Highlightly CBA free-tier coverage; record which seasons/endpoints are actually exposed.
5. Run a free OddsPapi account-level coverage probe for NBA, CBA and target football leagues; capture markets, books, dates, price timestamps, and historical availability. Do not put API keys in code or logs.

P1:
6. Validate StatsBomb/Wyscout event datasets and build per-competition feature tables.
7. Add FPL player enrichment for EPL only.
8. Check source licence/terms for each intended use (internal research, model training, redistribution are different rights).

P2:
9. Only then run temporal backfills and construct the canonical historical match/event/odds archive.

## Admission checklist

A source cannot become a model input until:
- endpoint/file actually returns data from the execution environment;
- coverage by league, season and market is measured, not inferred from marketing;
- event/team/player IDs can be mapped without name-only joins;
- field completeness, duplicate rows and missingness are measured;
- publication time and retrieval time are retained;
- licence/terms permit the intended research/training and retention;
- independent source reconciliation passes;
- raw snapshot, checksum, schema version and adapter tests are archived.

No source in this document is automatically approved for production solely because it is free.
