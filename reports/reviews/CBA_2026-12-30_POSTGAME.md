# CBA Postgame Review — 2026-12-30

## Scope and result source

This review covers the six canonical CBA forecasts generated for the 2026-12-30 slate:
CBA-0056 through CBA-0061. Final scores were cross-checked against the Sina CBA completed-scoreboard page:
https://cba.sports.sina.com.cn/cba/

The original pregame forecasts and their simulations are preserved. This review does not rewrite those forecasts.

## Match-by-match audit

| ID | Match | Pregame winner call | Probability | Final score | Winner | Handicap lean / line | Handicap settlement | Total lean / line | Total settlement |
|---|---|---:|---:|---:|---|---|---|---|---|
| CBA-0056 | Guangzhou vs Beijing | Beijing | 91.30% | 82-92 | Correct | Guangzhou +18.5, 52.91% | Win | Over 188.5, 53.21% | Loss |
| CBA-0057 | Zhejiang Guangsha vs Jilin | Guangsha | 89.75% | 90-82 | Correct | Guangsha -12, 63.23% | Loss | Over 177.5, 56.41% | Loss |
| CBA-0058 | Shanxi vs Beikong | Shanxi | 67.90% | 97-98 | Wrong | Shanxi -5.5, 51.55% | Loss | PASS | Not scored |
| CBA-0059 | Qingdao vs Shanghai | Qingdao | 59.01% | 82-91 | Wrong | Final corrected lean: Shanghai +3.5, 51.72% | Win | PASS | Not scored |
| CBA-0060 | Sichuan vs Shandong | Shandong | 90.26% | 104-103 | Wrong | Shandong -9, 72.56% | Loss | PASS | Not scored |
| CBA-0061 | Tianjin vs Nanjing | Tianjin | 67.98% | 102-97 | Correct | Nanjing +7.5, 54.52% | Win | Under 194.5, 51.06% | Loss |

Note: "Lean" is a model direction, not necessarily a price-qualified bet. CBA-0056 handicap had a staking PASS due to market-movement conflict; CBA-0057/0058/0059/0060 handicap outputs were marked NO_PRICE_EVALUATION; CBA-0056/0057 totals were directional diagnostics rather than price-qualified wagers. The CBA-0059 final revision corrected the handicap direction to AWAY at 51.72%; the original top-level archive fields still show the stale pre-correction HOME lean, so the revision must be used for evaluation.

## Batch-level diagnostics

- Winner calls: 3/6 correct (50.0%).
- Winner probabilities assigned to the selected side averaged 77.70%, materially above the observed 50.0% hit rate in this six-game batch.
- Selected-side binary Brier score: 0.291; log loss: 0.824. Small-sample diagnostics only, not a stable season estimate.
- High-confidence miss: CBA-0060, Shandong away win at 90.26%.
- Handicap directional leans: 3/6 settled correctly when the corrected CBA-0059 revision is used.
- Total directional leans: 0/3 settled correctly (CBA-0056, CBA-0057, CBA-0061).
- Mean absolute per-team score error: 6.77 points.
- Mean absolute game-total error: 13.53 points.

## Failure analysis

1. **Overconfident winner probabilities.** The 90.26% Shandong call failed despite the final score being 104-103 to Sichuan. Shanxi at 67.90% and Qingdao at 59.01% also lost. Six games are not enough to refit calibration, but they are enough to flag the current confidence as unsafe.
2. **Score/total estimation weakness.** CBA-0060 projected 84.41-101.15 (185.56 total), while the actual was 104-103 (207 total): the home score was underestimated by 19.59 and total by 21.44. CBA-0056 and CBA-0059 totals were also overestimated by about 17 points.
3. **Totals direction failed in every scored lean.** The three evaluated directional leans (Over 188.5, Over 177.5, Under 194.5) all lost. The total probability shrinkage did not prevent these misses.
4. **Monte Carlo is not the source of final probabilities in the current implementation.** CBA/model.py runs simulations for score-distribution diagnostics, then overwrites the simulated winner/handicap probabilities with analytic normal marginals; totals are also derived analytically and shrunk toward 0.5. This does not meet the intended requirement that final market probabilities be calculated from the Monte Carlo results.
5. **Feature coverage is incomplete.** The score model's prediction means are based on team EWMA attack/defense, home advantage and Elo. It does not directly consume lineup/injury/rest/pace features in the prediction equation. The CBA-0060 archived page extraction also declares PARTIAL_MODEL_INPUT with missing opening lines, current lines and market odds, despite a high-confidence forecast being produced.
6. **Archive consistency defect.** CBA-0059's top-level decision/market fields retain the old HOME +3.5 / 69.11% direction while forecast-001 records the corrected AWAY +3.5 / 51.72% lean. The review must select the latest valid revision and preserve that distinction.
7. **Model-status metadata inconsistency.** The CBA deployment record calls the artifact deployed, but CBA/predict.py tags each generated output as CANDIDATE and the six archived records likewise carry candidate status. The production/deployment identity needs to be made unambiguous before claiming these are formal production-model forecasts.

## Actions required before any production promotion

- Rebuild the CBA probability path so Monte Carlo empirical probabilities are the published probabilities, with analytic marginals retained only as cross-checks.
- Run chronological, date-grouped out-of-sample calibration for winner, spread and totals separately; do not fit on this six-game batch and then score on the same games.
- Investigate CBA-0060's severe home-score and total underestimation, including feature/identity validation and source snapshot completeness.
- Add a hard forecast gate: incomplete page/market extraction must block price-qualified recommendations and clearly label any model-only diagnostic.
- Make revision-aware archive serialization consistent: final corrected decision, market line, signed direction, simulation and result must agree at the top level or be explicitly linked.
- Reconcile CBA deployment metadata with the actual prediction entrypoint's model status.
- Do not promote or claim improvement from this six-game sample alone.

## Review status

POSTGAME_DIAGNOSTIC_COMPLETED — no model parameters or production artifacts were changed by this report. The six fixtures have not yet been inserted into the verified-results ledger or the daily model-update workflow. That workflow currently writes directly to the sport model artifacts, so it must be gated by a separate chronological validation before it is used to change production.
