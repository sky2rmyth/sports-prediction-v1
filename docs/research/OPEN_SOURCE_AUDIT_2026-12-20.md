# Open-source model audit — 2026-12-20

## Scope and standard

This is a source-level first pass, not a reproduction study. Candidate repositories were inspected for architecture, temporal validity, evaluation design, market comparison, data provenance, and license status. README-reported scores are treated as claims until independently reproduced on our own frozen data.

Decision rule: borrow validated ideas and algorithms, not unlicensed source code or headline metrics. Every sport remains isolated. No candidate is promoted directly to production.

## Executive decisions

| Sport | Candidate worth deeper study | Useful ideas | Main caution | Current decision |
|---|---|---|---|---|
| NBA | Ferdinandpaloma/NBApredictor | chronological Elo replay; prior-season-only logit calibration; injury/availability features; player minutes/rate modelling | team outcome engine is mainly Elo; player props are a separate target; repository tree did not show a license file | Reimplement concepts; do not copy code |
| NBA/CBA | jhon251/basketball-prediction-agent | possession-level Monte Carlo; pace, PPP, shot mix, rest and availability; walk-forward and market probabilities | source could not be fetched through the connected GitHub API in this pass; README/search claims are not independently verified | Candidate only; retrieve and inspect source before adopting |
| CBA | Ketin12138/CBA-Predicting-Enhanced-main and 2025 paper | CBA-specific box-score history; Four Factors; offensive/defensive indicators; baseline model comparisons | random 80/20 split; Elo recent-change feature is calculated after incorporating the current game's result; no LICENSE file visible in repository tree | Do not use reported accuracy as expected live performance; reimplement safe features only |
| Football | Reymes/football-match-prediction | time-decayed Dixon-Coles; shifted form; LightGBM; time-aware stacking; temperature calibration; de-vigged market baseline; block-bootstrap comparison; coherent score matrix | repository's own report says ensemble is statistically indistinguishable from market, not better; published report is a fixed historical snapshot | Strong architecture reference; MIT license; independently reproduce before adapting |

## 1. NBA source review

### Ferdinandpaloma/NBApredictor

Repository: https://github.com/Ferdinandpaloma/NBApredictor

Files inspected:
- `nbaelo/elo.py`
- `nbaelo/data.py`
- `nbaelo/injuries.py`
- `nbaelo/players.py`
- `nbaelo/props.py`
- README and repository tree

Findings:
- Team Elo is replayed in date order. The current game is predicted from pre-game ratings, then the rating is updated.
- Offseason regression is explicit; home-court advantage and margin-of-victory scaling are modelled.
- Raw Elo is explicitly acknowledged as overconfident. A two-parameter logistic calibration is fitted from earlier seasons only.
- Player-prop pipeline has shifted rolling features, role/minutes, pace, opponent defence, rest, injury/absence context, negative-binomial count distributions, and per-stat probability calibration.
- The player-prop feature engineering is useful research, but its target is player statistics, not team win/spread/total probabilities. It cannot be transplanted as a team-game model without a separate design.
- README reports approximately 9,000 Elo games and Brier improvement 0.2233 to 0.2190. These are project-reported values, not independently reproduced here.
- Public tree did not show a LICENSE file. Treat source code as not licensed for copying unless owner confirms otherwise.

Adopt as design principles:
1. pregame rating snapshot before result update;
2. calibrate probability only on earlier chronological data;
3. regress team strength between seasons;
4. capture injury/availability and role/minute changes with timestamps;
5. distinguish team-game markets from player props.

Do not adopt its fixed Elo constants without re-estimation on our own NBA history.

### jhon251/basketball-prediction-agent

Repository: https://github.com/jhon251/basketball-prediction-agent

Search-visible project description reports:
- separate league histories and baselines;
- Elo, team strength, offensive/defensive ratings, pace and points-per-possession;
- possession-level Monte Carlo with turnover, free-throw, two/three-point attempt and offensive-rebound continuation;
- rest and availability inputs;
- win, spread, total and margin-range probabilities;
- walk-forward evaluation and calibration.

The connected GitHub API returned 404 for this repository during this pass, so source files, tests, license, and reported results were not independently audited. Do not copy or depend on it yet. The possession simulator is a high-priority architecture candidate to reproduce independently.

## 2. CBA source review

### Ketin12138/CBA-Predicting-Enhanced-main

Repository: https://github.com/Ketin12138/CBA-Predicting-Enhanced-main

Paper: https://pmc.ncbi.nlm.nih.gov/articles/PMC12229449/

Files inspected:
- `dataloader/Elo.py`
- `dataloader/data_preprocessing.py`
- `dataloader/feature_engineering.py`
- `dataloader/four_factors.py`
- `dataloader/defenseofense.py`
- `train.py`
- `experiment.py`
- `main.py`
- repository data inventory

Findings:
- Repository includes CBA game data for 2020–2024 and several feature variants.
- Four-Factors features and rolling box-score summaries are relevant to a CBA-specific model.
- Both `train.py` and `experiment.py` call sklearn `train_test_split(..., test_size=0.2)` without chronological ordering or a fixed random state. This is not valid evidence of future-season performance.
- In `calculate_elo_ratings`, current game Elo ratings are written before update, which is appropriate; however, the recent Elo-change history is updated with the current game's result and then the resulting recent-change feature is written back onto that same game. This leaks the target outcome into a feature.
- The rolling box-score code appends a game's stats after calculating that row's rolling features, which is directionally correct, but the input ordering and game-pair integrity still need explicit validation.
- The paper's headline accuracy is not a production estimate because the published code's random split and current-game Elo-change leakage invalidate a clean chronological interpretation.
- No LICENSE file was visible in the repository tree. Do not copy its code or data into this project absent permission and data-rights review.

Adopt as design principles:
1. CBA-specific Four Factors and box-score rate features;
2. pregame Elo only, with every state-derived feature frozen before result update;
3. season-aware, date-ordered state reset/regression;
4. test all features with synthetic adversarial leakage cases.

Reject:
- random train/test split as primary evaluation;
- current-match result-derived Elo change as a current-match feature;
- use of the paper's headline accuracy as a target or prior.

CBA modelling should not simply reuse NBA parameter values. CBA needs its own priors, pace/possession distributions, player availability treatment, and calibration.

## 3. Football source review

### Reymes/football-match-prediction

Repository: https://github.com/Reymes/football-match-prediction

License: MIT (confirmed in repository metadata and LICENSE file).

Files inspected:
- `ARCHITECTURE.md`
- `match_predict/models/dixon_coles.py`
- `match_predict/models/gbm.py`
- `match_predict/models/markets.py`
- `match_predict/ensemble/stacker.py`
- `match_predict/calibration/calibrate.py`
- `match_predict/features/build.py`
- `match_predict/features/form.py`
- `match_predict/evaluation/backtest.py`
- `match_predict/evaluation/significance.py`
- `match_predict/pipeline/training.py`
- scorecard report and tests inventory

Strengths:
- Dixon-Coles fitted by time-weighted likelihood with attack/defence shrinkage and low-score dependence.
- Form features use group-wise shift(1), explicitly excluding the current match.
- LightGBM is complementary to the score model; a time-aware stacker combines market, GBM and Dixon-Coles outputs.
- Temperature scaling is fitted on out-of-time validation predictions and frozen for test.
- Backtest uses chronological train/validation/test windows and rolling prior-only Dixon-Coles fits.
- Market probabilities are de-vigged and included as a strong baseline; paired block bootstrap avoids treating same-day matches as independent.
- Markets are derived from a coherent score matrix rather than independently guessed.

Reported result in the repository's scorecard:
- 7,626 out-of-time matches;
- market log-loss 1.0026, Brier 0.5998;
- calibrated ensemble log-loss 1.0025, Brier 0.5998;
- paired block-bootstrap difference has a 95% interval crossing zero and p=0.96.
The repository explicitly concludes that it matches the market and does not prove it beats the market. Treat this as a useful honesty standard, not evidence of betting edge.

Caveat:
- The scorecard is a saved report with test beginning 2025-08-01 and training through 2026-05-31; it is not a fresh evaluation as of this audit date.
- Reproduce the pipeline and audit each feature's source timestamp before using any market feature. Never use closing odds for an earlier decision timestamp.

Adopt:
1. Dixon-Coles likelihood and score matrix;
2. shifted, as-of-safe form and context;
3. market de-vig benchmark;
4. time-aware stacking and validation-only calibration;
5. paired block bootstrap against the market;
6. all markets derived from the same score distribution.

## 4. Cross-sport architecture implications

### Basketball (NBA and CBA independently)

Upgrade path to evaluate:
- team-strength prior: Elo / Glicko-like rating plus season regression;
- possession model: expected pace and points per possession;
- four factors: effective FG%, turnover rate, offensive rebound rate, free-throw rate;
- player availability: projected minutes and on/off or replacement impact, with source timestamp;
- context: rest, back-to-back, travel, schedule density, home/neutral court;
- simulation: possession-level score generation with overtime handling;
- markets: win probability, margin distribution, totals distribution; push and alternate/quarter-line settlement;
- calibration: independent calibrators for winner, spread and total, trained only on past out-of-fold predictions.

NBA and CBA must have different fitted state, priors, data and calibrators.

### Football

Upgrade path to evaluate:
- per-competition time-decayed Dixon-Coles / hierarchical goal rates;
- xG features only where historical coverage and publication timestamps are defensible;
- form, rest and lineup features shifted to pre-kickoff;
- independent LightGBM challenger;
- market de-vig baseline and timestamped odds movement;
- out-of-time stacking/calibration;
- one reconciled score matrix deriving 1X2, Asian handicap, totals, BTTS and correct-score probabilities;
- explicit quarter-line settlement.

### Evaluation gates

For every sport and market:
- expanding-window / rolling-origin evaluation;
- no random split as the main score;
- Brier, log-loss, calibration curve/ECE, RPS where appropriate;
- compare to a simple sport baseline and de-vigged market baseline;
- paired confidence intervals / block bootstrap;
- report coverage, sample size, seasons, leagues, missingness and odds timestamp;
- preserve all forecasts before event start, including PASS;
- never tune on the final holdout.

## 5. Implementation plan for sports-prediction-v1

1. Keep current simple Elo/EWMA/Poisson implementations labelled as scaffold baselines.
2. Add basketball possession/Four-Factors challenger implementations separately for NBA and CBA.
3. Replace football's hand-updated Poisson baseline with a fitted, time-decayed Dixon-Coles challenger; derive all markets from its score matrix.
4. Add market-implied baselines and validation-only calibration for every sport.
5. Build chronological evaluation harnesses and leakage tests before model selection.
6. Only then compare candidates and choose the champion per sport/market. The champion may differ by market.
7. Migrate audited historical data and replay forecasts only where the original decision timestamp and pregame source data are available.

## Source URLs

- https://github.com/Ferdinandpaloma/NBApredictor
- https://github.com/jhon251/basketball-prediction-agent
- https://github.com/Ketin12138/CBA-Predicting-Enhanced-main
- https://pmc.ncbi.nlm.nih.gov/articles/PMC12229449/
- https://github.com/Reymes/football-match-prediction
- https://github.com/callumfm/dixon-coles
- https://github.com/mehmet-can-yilmaz/nba-predictions


### Additional NBA candidate: mehmet-can-yilmaz/nba-predictions

Repository: https://github.com/mehmet-can-yilmaz/nba-predictions

Files inspected:
- `src/nba_predictions/features.py`
- `src/nba_predictions/calibration.py`
- `src/nba_predictions/metrics.py`
- `src/nba_predictions/market.py`
- `scripts/train_baseline.py`
- README and repository tree

Findings:
- A chronological 20% holdout is reported for 2,640 NBA games from 2023-24 and 2024-25. The README reports logistic regression Brier 0.205 / log-loss 0.595 versus Elo Brier 0.212 / log-loss 0.616. These are project-reported, not independently reproduced.
- Features include prior-game offensive/defensive rating, net rating, pace, margin/form, rest and back-to-back; possessions use FGA + 0.44*FTA - OREB + TOV.
- Rolling features use shift(1), and the feature builder explicitly uses a chronological date split.
- The training script fits Platt calibration on in-sample training predictions rather than a dedicated earlier validation/OOF prediction set. That can make calibration optimistic; our implementation must fit calibration on strictly out-of-time validation predictions.
- Market comparison and proper probability metrics are present. The README reports a chronological holdout, but the full pipeline, data source reproducibility, and robustness across more seasons still need independent replication.
- No LICENSE file was visible in the repository tree; do not copy source code absent permission.

Adopt as design principles:
1. possessions-normalized offense/defense and pace features;
2. shift(1) rolling features and chronological split;
3. logistic regression as a strong, interpretable basketball baseline;
4. Brier, log-loss, ECE and de-vigged market comparison.

Reject:
- fitting probability calibration on the same in-sample predictions used to train the classifier.


## 6. Multi-project comparison: additional candidates

This project deliberately uses a component portfolio. No single repository is treated as the blueprint.

### NBA candidate portfolio

| Candidate | Distinct strength to extract | Evidence / caution |
|---|---|---|
| s9b/NBA-Predictor | broad feature engineering, multiple model families, Optuna, calibrated stacking, odds and injury ingestion | README reports 250+ features and 9 model types; no LICENSE file visible; reported scores require replication |
| davidlapetina/nba-forecasting | end-to-end data engineering, PostgreSQL schema, nba_api ingestion, historical player/team logs, ELO snapshots, FastAPI and automated refresh | Apache-2.0; useful engineering reference; TimesFM is used for numeric signals, not as the win classifier; repo itself says zero-minute availability feature was tested and rejected |
| filippos34/nba-forecast | public frozen pre-tip forecasts; official injury-report snapshots; availability model; walk-forward evaluation; paired bootstrap | public project reports availability reduced Brier; no LICENSE file visible; reported metrics need independent replay and its market-free design is a useful independent comparator |
| mehmet-can-yilmaz/nba-predictions | possessions-normalised rolling features, logistic baseline, chronological holdout, Platt/isotonic calibration, market math | no LICENSE file visible; calibration in training script uses in-sample training predictions, so our implementation must use a separate chronological validation/OOF set |
| mostgood1/NBA-Betting | multi-market pipeline (winner, ATS, totals, periods), historical odds and reconciliation workflow | repository has many status/implementation documents and no visible LICENSE; inspect exact production paths and tests before adopting any claims |
| Ferdinandpaloma/NBApredictor | chronological Elo replay, season regression, player availability/prop modelling | useful concepts, no visible LICENSE; player props and team-game targets must remain separate |

### Football candidate portfolio

| Candidate | Distinct strength to extract | Evidence / caution |
|---|---|---|
| callumfm/dixon-coles | time decay, shrinkage, xG-goal blend, unseen-team prior, backtest and parameter tuning | MIT; bundled EPL dataset 2016/17–2024/25; xG coverage begins part-way through 2022/23 and blends source definitions |
| Reymes/football-match-prediction | DC + LightGBM + time-aware stacker + temperature calibration + block bootstrap | MIT; saved 7,626-match report is effectively level with market, not a demonstrated edge |
| skopos-football-gaming/football-match-model | opening/closing market benchmark, Shin de-vig, Elo ordered-logit, walk-forward before each matchday, season Monte Carlo | MIT; market source prioritises Pinnacle where available, but still mixes fallback books; results-only model has no lineup/xG |
| yukunai/football-predictor | multi-source ingestion, source cache, dedup/entity resolution, data quality, per-league model profiles, champion/challenger experiments | no visible LICENSE; source connectors and league profiles are valuable architecture references, but verify every source's rights and each feature's timestamp |
| tocular/football-odds | Dixon-Coles + GBM expected-goals correction + temperature calibration; Understat xG and Pinnacle close integration | no visible LICENSE; inspect fit/validation boundary carefully; README's coverage claims need reproduction |
| Charliedrakebro/dixon-coles-football-model | clear comparison of market-average odds, xG and model limits | no confirmed license in this audit; market average is weaker than a sharp closing line |

## 7. Data-source portfolio and admissibility

The source catalog distinguishes public access from permission to republish or commercialise. Before production ingestion, each connector must store source URL, terms/licence snapshot, fetched_at, event_time, publication_time (when available), raw response hash, coverage and rate-limit policy.

### NBA

| Source | Candidate data | Use | Caveat / decision |
|---|---|---|---|
| NBA Stats via `nba_api` | historical schedules, team/player game logs, advanced stats, box scores, play-by-play, shot charts, live scoreboard | primary historical team/player/stat source | no key in client; throttling and cloud IP blocking are documented; cache/backfill slowly, do not treat as guaranteed SLA |
| NBA CDN live feeds | live scoreboard, boxscore, play-by-play, odds payloads | current event status and reconciliation | validate schema drift; capture snapshots and timestamps |
| Official NBA injury report PDFs | pregame player status | timestamped availability model and audit | preserve the exact report version and release time; never substitute later status into an earlier forecast |
| ESPN scoreboard/injury endpoints | independent fixture/result/injury cross-check | secondary validation/fallback | unofficial interface; schema/coverage may change |
| balldontlie NBA API | games, players, teams, stats, odds depending on plan | optional independent source and reconciliation | API key and tier limits; verify endpoint/plan access before relying on it |
| Basketball-Reference / Kaggle mirrors | long historical game/player datasets | gap-fill and cross-check only | source rights, scrape rules, stale mirrors and field definitions require review |

### CBA

| Source | Candidate data | Use | Caveat / decision |
|---|---|---|---|
| CBA official site data API through SportsDataverse/hoopR | schedules, results, game/team/player boxes, four factors, advanced stats, rosters, period scores and some play-by-play | strongest discovered CBA-specific historical source candidate | wrappers explicitly label access unofficial/unsupported; site terms not reviewed; encrypted response, datacenter IP blocks, minimum 1s pacing; finished games only; box data before 2009/10 unverified; PBP limited/unverified; no shot x/y; do not production-ingest until terms/access approval |
| BALLDONTLIE CBA API | CBA game data via documented API | independent provider and fallback | API key required; free account advertised, but plan quotas and historical endpoint coverage must be verified |
| Official CBA stats website | league/player leaders and official tables | spot-check and identity/stat reconciliation | page/API changes; terms and bulk extraction permission must be checked |
| Existing CBA 2020–2024 research datasets | historical box-score samples | research comparison and feature validation | provenance and redistribution rights must be checked; do not silently merge with licensed data |

Important CBA finding: SportsDataverse's own wrapper documentation states the CBA routes are unofficial/unsupported, require at least one second between requests, may block datacenter IPs, and have uneven historical coverage. It also notes that some endpoints called “game team shots/four factors” are season-level team tables rather than the requested game's statistics. This distinction must be enforced in the ingestion schema.

### Football

| Source | Candidate data | Use | Caveat / decision |
|---|---|---|---|
| football-data.co.uk | historical results, fixtures and bookmaker odds | core historical result/odds benchmark for supported competitions | inspect terms; mirror data is not an independent source; retain bookmaker identity and opening/closing timestamps |
| football-data.org | fixtures, results, standings, competition metadata | independent schedule/result source | free tier and competition coverage are limited; use as cross-check and fixture feed |
| ClubElo | historical club strength ratings | prior strength feature and independent cross-check | team coverage/league scope varies; preserve rating date and source |
| Understat | xG and shot-derived team/player features for supported leagues | xG challenger features | unofficial extraction / site terms and coverage changes; store raw source and only use where timestamp/definition is clear |
| StatsBomb Open Data | event-level match data for selected competitions/seasons | event-derived features and methodology validation | limited selected competitions, not a universal odds/results source |
| FPL API / vaastav FPL data | Premier League fixtures, player stats, selected xG fields | EPL player availability/performance and xG enrichment | EPL-specific; source definitions and historical coverage vary; cross-check match ids and xG source transitions |
| ESPN / league official feeds | fixtures, results, lineups/news cross-check | independent verification and current status | not a substitute for full historical odds or guaranteed bulk-data licence |
| Odds providers / Pinnacle where available | opening and closing prices | market baseline and CLV | paid/API terms may apply; record exact bookmaker, market, line and capture time; never infer unavailable lines |

## 8. Data engineering rules before using sources

1. Keep a source registry with `source_id`, sport, endpoint, fields, licence/terms status, authentication, rate limit, coverage window, known gaps, reliability tier and last verification date.
2. Use source-specific adapters and a canonical schema; never merge by team name alone. Maintain alias histories and stable source IDs.
3. Store immutable raw payloads with SHA256, `fetched_at`, event date, source publication time, source revision and request parameters.
4. Keep observations from different providers side-by-side. Resolve conflicts with explicit field-level precedence and a conflict log; never overwrite a source observation silently.
5. Use a source only for a feature if the information was available by the forecast decision timestamp. Postgame box-score data may update future team form, never the same game's pregame features.
6. Separate results/statistics sources from odds sources. De-vig each bookmaker/market/line independently; preserve opening, intermediate and closing snapshots.
7. Source availability does not imply permission to scrape, store, redistribute or commercialise. No unofficial CBA API bulk ingestion until terms are reviewed.
8. Every provider adapter needs fixtures, schema validation, retries/backoff, pacing, idempotency, duplicate detection, data-quality metrics and a source outage fallback.
9. If sources disagree on score, team identity, game date or market line, quarantine the record for reconciliation rather than guessing.
10. Never use the same provider's mirrored data as an “independent” cross-check.

## 9. Proposed portfolio design

- NBA: use NBA Stats as the principal game/player stats source; official injury report as timestamped availability; ESPN/CDN as cross-check; odds provider as separate market layer. Candidate model components: possessions/efficiency logistic baseline, Elo prior, LightGBM/XGBoost challengers, availability impact, and possession/score Monte Carlo. Compare each market separately.
- CBA: establish an independently sourced match/boxscore base first. Test BALLDONTLIE and the official-site API wrapper for coverage/terms. Build CBA-specific four-factor/pace/efficiency baselines, then tree-model challengers and Monte Carlo. Do not share NBA fitted coefficients or player-impact assumptions.
- Football: football-data.co.uk + football-data.org for results/fixtures and odds cross-check; ClubElo as prior; xG from Understat/FPL only where coverage is sound; StatsBomb Open Data for selected competition research. Model portfolio: Dixon-Coles, bivariate Poisson, Elo, LightGBM, market baseline, time-aware stacker and calibration. Derive all score-related markets from a common score distribution.

No external code has been copied into our model package. This catalog is a research and connector plan; it is not yet a claim that these sources are already connected, backfilled or cleared for commercial reuse.
