# Market-data coverage audit — 2026-12-24

## Scope

Re-ran the legacy market archive normalizer after adding the separately recovered V11 football market-history branch. This is a source-inventory and identity audit only; it does not promote any recovered row into model training or calibration.

## Result

- Normalized odds rows: 895 (before adding the V11 branch: 715).
- Recovered V11 branch contributes 180 observation rows and 2 snapshot records.
- Those 180 rows are duplicate observations of the same three football fixtures already represented in the V10 archive; fixture coverage did not increase.
- Settlement rows remain 37.
- Explicitly matched research evaluation pairs remain 8; production-training eligible = 0; production-calibration eligible = 0.

### Fixture coverage by sport / market

| Sport | Market | Snapshot rows | Distinct fixtures | Settlements |
|---|---:|---:|---:|---:|
| NBA | Handicap | 116 | 6 | 4 |
| NBA | Total | 94 | 5 | 4 |
| CBA | Handicap | 176 | 6 | 3 |
| CBA | Total | 132 | 5 | 1 |
| Football | 1X2 | 122 | 3 | 9 |
| Football | Asian handicap | 122 | 3 | 8 |
| Football | Total | 122 | 3 | 8 |

## Conclusions

1. The extra V11 branch is now included in the normalizer, but it adds duplicate observations rather than new fixtures.
2. The current archive does not contain a broad, historical, fixture-level pregame spread/total dataset for NBA, CBA, or football. It is not valid to run a large-sample spread/total backtest from these 895 rows.
3. The reported CBA market comparison of 1,227 matches is a closing-odds 1X2 comparison only. It is not spread or total validation.
4. All recovered legacy forecasts and settlements remain research-only. No rows meet production calibration eligibility because the canonical forecast crosswalk, verifiable pregame cutoff, and production eligibility requirements are not jointly satisfied.

## Required next data path

Continue the no-API workflow: capture the opening line, odds, source page/event ID, capture timestamp, kickoff time, model forecast timestamp, and final settlement for each new prediction page. Keep opening and live lines distinct. Add a sample to the independent market ledger only after fixture identity and pregame timing are verified. Accumulate prospective samples before fitting spread/total calibration; do not tune on the eight legacy pairs.

## Reproducibility

- Normalizer: `SHARED/build_legacy_market_review.py`
- Run: https://github.com/sky2rmyth/sports-prediction-v1/actions/runs/51532112072
- Artifact: `legacy-market-review`
