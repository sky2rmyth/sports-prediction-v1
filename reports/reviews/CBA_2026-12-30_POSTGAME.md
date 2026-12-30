# CBA Postgame Review — 2026-12-30

## Scope and scoring rule

This review includes **all six** CBA fixtures forecast on 2026-12-30, CBA-0056 through CBA-0061. A PASS is a staking/market-action status, not evidence that the model analysis was correct. Therefore every match is evaluated on its score projection and model-implied total direction, including matches whose bookmaker-dispersion gate blocked a published total recommendation.

Final scores were cross-checked against the completed CBA scoreboard. Original pregame records and simulations are preserved.

## Match-by-match audit

| ID | Match | Pregame winner call | Probability | Final score | Winner | Handicap lean | Handicap result |
|---|---|---:|---:|---:|---|---|---|
| CBA-0056 | Guangzhou vs Beijing | Beijing | 91.30% | 82-92 | Correct | Guangzhou +18.5 | Win |
| CBA-0057 | Zhejiang Guangsha vs Jilin | Guangsha | 89.75% | 90-82 | Correct | Guangsha -12 | Loss |
| CBA-0058 | Shanxi vs Beikong | Shanxi | 67.90% | 97-98 | Wrong | Shanxi -5.5 | Loss |
| CBA-0059 | Qingdao vs Shanghai | Qingdao | 59.01% | 82-91 | Wrong | Corrected revision: Shanghai +3.5 | Win |
| CBA-0060 | Sichuan vs Shandong | Shandong | 90.26% | 104-103 | Wrong | Shandong -9 | Loss |
| CBA-0061 | Tianjin vs Nanjing | Tianjin | 67.98% | 102-97 | Correct | Nanjing +7.5 | Win |

Winner calls: **3/6**. Selected-side average confidence was approximately 77.70%, while observed accuracy was 50.0%. This six-game sample is diagnostic, not a stable calibration estimate.

## Full six-game totals review — PASS matches included

For all six games, compare the archived model's expected total with the actual total and the available market reference. The three PASS games remain in this evaluation.

| ID | Market reference | Model projected total | Actual total | Model minus actual | Model-implied direction vs reference | Assessment |
|---|---:|---:|---:|---:|---|---|
| CBA-0056 | 188.5 | 191.76 | 174 | +17.76 | Over | Wrong |
| CBA-0057 | 177.5 | 184.10 | 172 | +12.10 | Over | Wrong |
| CBA-0058 | 179.5 median; market dispersion gate PASS | 188.05 | 195 | -6.95 | Over | Direction correct; market action blocked |
| CBA-0059 | 189.5 median; market dispersion gate PASS | 190.26 | 173 | +17.26 | Over | Wrong; market action blocked |
| CBA-0060 | 177.5 median; market dispersion gate PASS | 185.57 | 207 | -21.43 | Over | Direction correct; market action blocked |
| CBA-0061 | 194.5 | 193.48 | 199 | -5.52 | Under | Wrong |

**All six model score projections imply a direction when compared with the archived market reference. That diagnostic direction was correct in only 2/6 games (CBA-0058 and CBA-0060), and wrong in 4/6.** This is the correct six-game model-evaluation denominator. Separately, only three games had an explicit published total lean; those were 0/3. Neither metric should replace the other.

- Mean absolute total projection error across all six: **13.50 points**.
- Largest total miss: CBA-0060, model 185.57 vs actual 207, under-projection by **21.43 points**.
- CBA-0056 and CBA-0059 over-projected totals by 17.76 and 17.26 points.
- The PASS gate did not make CBA-0058/0059/0060 correct or exempt them from evaluation. It only blocked a price-qualified market action because of bookmaker-line dispersion.

## Handicap review

Using the corrected CBA-0059 revision, handicap directional outcomes were 3/6. These are model leans and settlement diagnostics, not a claim that all six were price-qualified wagers. The CBA-0059 original top-level archive fields retain a stale HOME lean; the later valid revision changes it to AWAY Shanghai +3.5 and must be used for scoring.

## Root-cause findings

1. **Overconfident winner probabilities.** CBA-0060 assigned Shandong 90.26% and lost; CBA-0058 assigned Shanxi 67.90% and lost; CBA-0059 assigned Qingdao 59.01% and lost.
2. **Total score projection is materially inaccurate.** Four of six model-implied total directions were wrong, and mean absolute total error was 13.50 points. The misses are not limited to the three published leans.
3. **Severe CBA-0060 projection miss.** The model projected Sichuan 84.41 and Shandong 101.15, total 185.57; actual was Sichuan 104 and Shandong 103, total 207. The home score was underestimated by 19.59 and game total by 21.43.
4. **Monte Carlo does not determine the final published probabilities.** CBA/model.py executes simulations but subsequently overwrites winner and handicap probabilities with analytic normal marginals; totals use analytic probability with shrinkage. Simulation frequencies are retained as diagnostics. This does not satisfy the required Monte Carlo probability calculation.
5. **Incomplete feature coverage.** The score projection primarily uses team EWMA attack/defense, home advantage and Elo. Lineup, injury, rest and pace information do not directly enter the prediction equation. CBA-0060 also has incomplete source-market extraction, despite receiving a very high-confidence winner call.
6. **PASS gate and model evaluation are being conflated.** The bookmaker-dispersion gate blocked a market action in CBA-0058, CBA-0059 and CBA-0060. It did not erase their score projections or their implied direction. All six must remain in model diagnostics.
7. **Archive revision inconsistency.** CBA-0059's top-level fields preserve the old HOME direction, while its valid revision records AWAY Shanghai +3.5. The review pipeline must consistently use the latest valid revision and preserve both the original and corrected decisions.
8. **Model status metadata inconsistency.** Deployment metadata describes a deployed CBA artifact, while the prediction entrypoint tags generated forecasts as CANDIDATE. The production/deployment identity must be reconciled.

## Required corrective work

- Use Monte Carlo empirical frequencies as the published market probabilities; keep analytic probabilities as cross-checks, not replacements.
- Validate winner, handicap and total probabilities separately with chronological, date-grouped out-of-sample testing.
- Investigate CBA-0060's 21.43-point total miss, including team identity, recent scoring, opponent defense, source completeness and missing lineup/rest/pace inputs.
- Evaluate totals on all fixtures regardless of PASS; record separately (a) model projection error, (b) model-implied direction, (c) bookmaker dispersion gate, and (d) price-qualified action.
- Keep a PASS as a market-action restriction only. Never omit a PASS fixture from model accuracy, probability calibration, score residual or direction diagnostics.
- Enforce hard data-quality gates before publishing high-confidence forecasts.
- Fix revision-aware archive serialization and reconcile model status metadata.
- Do not tune or promote using this six-game batch; use it as an untouched diagnostic set and validate changes on later chronological holdouts.

## Review status

POSTGAME_DIAGNOSTIC_COMPLETED — this report corrects the previous incomplete 0/3-only totals assessment and evaluates all six fixtures. No model parameters or production artifacts were changed. The six results have not yet been inserted into the verified-results ledger or used for model fitting.
