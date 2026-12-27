# Prediction-accuracy optimization checkpoint — 2026-12-27

## Scope and evidence

This checkpoint uses the repository's existing chronological out-of-sample reports. These are previously generated baselines, not backtests rerun in this session.

| Model | Existing OOS sample | Accuracy | Other evidence | Immediate decision |
|---|---:|---:|---|---|
| NBA | 12,155 games | 64.39% | Per-team score MAE 9.46. Existing report says historical pregame spread/total lines are not joined, so ATS/O-U accuracy is unknown. | Do not change weights from the five-game 2026-12-26 sample. Need market-line history before claiming spread/total improvement. |
| CBA | 1,307 games | 74.83% | On 1,227 matched games, no-vig closing market accuracy 74.74%; market Brier 0.17154 vs model 0.18358. | Keep existing production candidate. Reject clean-rebuild mean candidate: OOS winner accuracy 71.11%, log loss 0.55238 vs baseline 74.85%, 0.51911. |
| Football | 27,070 games | 48.93% | Multiclass log loss 1.03053; per-team goal MAE 0.906. Better than fixed-prior baseline (44.30%, log loss 1.07000), but model selection currently optimizes 1X2 log loss only. | First algorithmic experiment: jointly select shared attack/defence parameters against 1X2 and exact-score likelihood, then calibrate 1X2 on a later time block. |

## Change in this research PR

- FOOTBALL/tune.py now scores each parameter candidate on both 1X2 log loss and exact-score log loss.
- The objective averages candidate-to-default relative losses, so the larger numeric scale of score log loss does not dominate.
- Fit, parameter-selection, temperature-calibration, and outer-test periods remain chronologically separated.
- SHARED/walk_forward_eval.py now records outer out-of-sample exact-score log loss and coverage for football.
- A unit test covers score-likelihood ordering and score-matrix coverage.

## Promotion rule

This is a research candidate only. It must not replace the current football artifact until:
1. CI passes.
2. Full chronological walk-forward runs on the archived 90,046-match dataset.
3. The outer holdout shows improvement in 1X2 log loss/Brier without materially degrading exact-score likelihood and goal MAE.
4. Candidate is compared with the current production parameters on identical fixtures.

## What is not claimed

- No NBA or CBA model weights were changed.
- No NBA/CBA spread or totals edge has been demonstrated.
- No new full historical backtest has completed in this checkpoint.
- A higher single-sample hit rate is not treated as evidence of a general accuracy gain.
