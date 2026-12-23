# Archived calibration-input diagnostics — 2026-12-23

**Status: unverified descriptive diagnostic only. Not an OOS backtest and not eligible for production calibration.**

Two legacy calibration-input files contain records that the match-join parser previously left unmatched because they lack team names and canonical match IDs. Their market, event ID/time, selected side, model probability, market probability, odds and binary outcome can still be audited without inventing fixture identity.

## Coverage

| Sport | Rows | Market split | Event-time range | Missing prediction timestamp | Missing production eligibility | Missing model version |
|---|---:|---|---|---:|---:|---:|
| NBA | 2,109 | Moneyline 696; spread 708; total 705 | 2026-01-13 to 2026-06-14 | 2,109 | 2,109 | 2,109 |
| Football | 585 | 1X2 231; Asian handicap 168; total 186 | 2025-12-08 to 2026-05-24 | 585 | 585 | 585 |

- No duplicate event+market keys were found within either file.
- NBA moneyline has no line on all 696 rows; NBA spread/total rows carry a numeric line.
- Football has no line on all 585 rows, including Asian handicap and totals. That prevents exact frozen-line settlement validation.
- `event_time` is not a substitute for `predicted_at`; no decision timestamp is available.

## Raw probability diagnostics

Brier and log loss are calculated from each row's stored binary `outcome`, `probability` and `market_probability`. Lower is better.

| Sport / market | N | Model Brier | Market Brier | Model log loss | Market log loss |
|---|---:|---:|---:|---:|---:|
| NBA moneyline | 696 | 0.2045 | 0.1830 | 0.5957 | 0.5442 |
| NBA spread | 708 | 0.2732 | 0.2502 | 0.7492 | 0.6935 |
| NBA total | 705 | 0.2697 | 0.2500 | 0.7388 | 0.6931 |
| Football 1X2 | 231 | 0.2419 | 0.2319 | 0.6769 | 0.6554 |
| Football Asian handicap | 168 | 0.2606 | 0.2539 | 0.7151 | 0.7010 |
| Football total | 186 | 0.2580 | 0.2483 | 0.7096 | 0.6897 |

Aggregate raw diagnostics:
- NBA: model Brier 0.2493 / log loss 0.6951; stored market probability 0.2280 / 0.6441.
- Football: model Brier 0.2524 / log loss 0.6983; stored market probability 0.2434 / 0.6794.

The stored model probabilities are worse than the stored market probabilities in every partition. However, the records do not establish whether these are chronological out-of-sample predictions, whether the market probabilities are de-vigged consistently, or whether the outcomes and exact lines were independently verified. This is therefore a **data-quality warning**, not a final skill comparison.

## Required recovery before these rows can be admitted

1. Recover the source prediction timestamp and exact model/version/commit for every row.
2. Recover fixture identity and source event mapping without matching on event ID alone.
3. Restore the exact spread/Asian-handicap/total line and side convention, especially all Football rows.
4. Verify settlement outcomes and whether `market_probability` is de-vigged using a consistent bookmaker/market method.
5. Prove the rows are pre-kickoff and chronological OOS relative to model fitting.
6. Only then consider a separate research backtest. Production calibration still requires explicit `production_calibration_eligible=true` and the full production gate.

Source files:
- `historical_archive/LEGACY_MIGRATION/payloads/nba-quant-system-v10/data/training/v11-calibration-input.jsonl`
- `historical_archive/LEGACY_MIGRATION/payloads/football-quant-system-v10/data/training/v11-calibration-input.jsonl`
