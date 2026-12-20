# CBA V2 validation findings (2026-12-20)

## Data quality correction

- Source archive: 4,532 rows from 2015–2025.
- 185 records have identical home/away scores and no overtime period/final score in the source CSV. They are preserved in the raw archive but excluded from completed-result training and win/loss evaluation.
- Usable non-tied completed results: 4,347.
- Closing 1X2 odds are present on 4,133 of the full source rows after validating both decimal prices (>1.01 and <100). Comma decimal separators are parsed as decimal points.
- No spread or total lines are present in this source export; those markets are not validated here.

## Chronological evaluation protocol

- Entire calendar dates remain grouped; same-date outcomes are applied only after all same-date predictions.
- Training period: 2015-10-31 through 2022-12-29 (3,040 usable games).
- Parameter-tuning period: 2021-04-03 through 2022-12-29 (608 games; model fit begins with data through 2021-04-02).
- Out-of-sample period: 2022-12-30 through 2025-12-31 (1,307 games).
- Elo-to-margin factor searched on the earlier tuning period only, on a grid from 0.000 to 0.050 in 0.001 increments. Selected factor: 0.024.
- The fitted Platt probability transform was tested and rejected because it worsened out-of-sample Brier/log-loss versus the untransformed model. No Platt transform is applied in V2.

## Out-of-sample results

| Metric | CBA V2 model | Fixed training prior |
|---|---:|---:|
| Games | 1,307 | 1,307 |
| Accuracy | 74.22% | 61.13% |
| Brier | 0.17396 | 0.23819 |
| Log Loss | 0.52079 | 0.66936 |
| ECE (10 bins) | 0.06030 | 0.02415 |
| Score MAE per team | 9.54 | 10.75 |

## Closing-odds benchmark (same 1,227 games)

| Metric | CBA V2 model | No-vig closing 1X2 odds |
|---|---:|---:|
| Accuracy | 72.62% | 74.74% |
| Brier | 0.18384 | 0.17154 |
| Log Loss | 0.54677 | 0.51496 |
| ECE (10 bins) | 0.06372 | 0.04620 |

## Interpretation / release gate

- Elo integration materially improves the CBA model versus its earlier score-only form.
- The model still trails the closing market on the matched sample. It must not be described as having proven betting edge or used to override market prices automatically.
- The current source does not support historical spread/total evaluation. Do not infer those markets from the 1X2 data.
- Keep CBA V2 as a research candidate. Before any production betting recommendation, validate current page snapshots, line orientation, line-specific settlement, and probability calibration on first-party samples.
