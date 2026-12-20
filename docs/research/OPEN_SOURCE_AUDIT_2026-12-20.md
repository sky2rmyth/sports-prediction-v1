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
