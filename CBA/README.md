# CBA engine

CBA-only source data, features, models, calibration, simulation, market conversion, prediction ledger, evaluation, and review. Do not import NBA or football fitted artifacts or training records.

## Historical data acquired

A one-time, no-API-key public CSV import from [Bet-Done China CBA](https://bet-done.com/en/knowledge/databases/basketball/china-china-cba) completed successfully for 2015–2025.

- Source rows: 4,532 across 11 seasons.
- Usable completed games: 4,347.
- 185 regulation-tied records without overtime-final scores are retained separately and excluded from win/loss model fitting.
- The archive includes date, home/away teams, final scores, and closing 1X2 odds where supplied.
- Per-season raw checksums, normalized-data checksum, retrieval time, and source URLs are recorded in the bootstrap manifest.
- No API, API key, token, or paid endpoint was used.

**Rights limitation:** the source offers downloadable CSVs but does not state an open redistribution licence on the data page. Keep raw and normalized source data in restricted internal research storage pending terms review; do not commit or redistribute the dataset publicly.

## Initial chronological validation (2026-12-20)

- Initial training: 3,040 games.
- Parameter tuning: 608 games.
- Out-of-sample: 1,307 games (2022-12-30 to 2025-12-31).
- Model accuracy: 74.22%; Brier: 0.17396; log loss: 0.52079; ECE: 0.06030.
- Closing 1X2 odds comparison on 1,227 matched games: market accuracy 74.74%, Brier 0.17154, log loss 0.51496; market outperformed this model on these probability metrics.
- Spread and totals have not yet been validated.

This is an initial candidate backtest, not a production release or proof of betting edge. See [CBA backtest report](../reports/backtest/CBA.json). The raw CSVs, normalized dataset, model artifact, and manifest are retained in the 30-day GitHub Actions artifact for run [50609544919](https://github.com/sky2rmyth/sports-prediction-v1/actions/runs/50609544919).

## Data-source policy

Use free, no-API-key historical files and public pages where their terms permit collection and internal research use. Do not require API credentials, paid endpoints, or recurring polling. Public accessibility alone does not establish redistribution rights. Record source URL, retrieval time, checksum, coverage, and terms notes for every imported dataset.

During normal pre-match operation, use the user's captured match-page snapshot for current odds and lines. Missing information must remain explicitly missing; never fill it with fabricated values.

## Current status

The CBA candidate has now been trained and chronologically evaluated on the acquired dataset. It is not production-ready: probability calibration needs further work, the closing market was stronger on the matched sample, and spread/total market validation plus the end-to-end prediction/archive path remain outstanding.
