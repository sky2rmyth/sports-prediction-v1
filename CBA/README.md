# CBA engine

CBA-only source data, features, models, calibration, simulation, market conversion, prediction ledger, evaluation, and review. Do not import NBA or football fitted artifacts or training records.

## Historical data acquired and model integrated

A one-time, no-API-key public CSV import from [Bet-Done China CBA](https://bet-done.com/en/knowledge/databases/basketball/china-china-cba) completed successfully for 2015–2025.

- Source rows: 4,532 across 11 seasons.
- Usable completed games: 4,347.
- 185 regulation-tied records without overtime-final scores are retained separately and excluded from win/loss model fitting.
- The archive includes date, home/away teams, final scores, and closing 1X2 odds where supplied.
- Per-season raw checksums, normalized-data checksum, retrieval time, and source URLs are recorded in the bootstrap manifest.
- No sports API, API key, token, or paid endpoint was used.

**The trained candidate is now installed in the model repository:** `artifacts/CBA/model.json`. Its training provenance and validation limits are in `artifacts/CBA/model_metadata.json`. The JSON model is loaded by `CBA/predict.py`; the API-key CBA adapter has been removed.

Run a forecast from the repository root:

```bash
python -m CBA.predict --home-team "Beijing Ducks" --away-team "Guangdong Southern Tigers" --home-spread -3.5 --total-line 201.5 --simulations 20000
```

The entrypoint accepts the 21 historical English team labels and mapped Chinese aliases. The handicap must be the home team's signed line; total line and spread must come from the actual match page. Do not use the example lines as live odds.

## Rights limitation

The source offers downloadable CSVs but does not state an open redistribution licence on the data page. Raw and normalized source data are therefore retained only in restricted internal research artifacts pending terms review; they are not committed to the public repository. The candidate model and its provenance metadata are committed separately.

## Initial chronological validation (2026-12-20)

- Initial training: 3,040 games.
- Parameter tuning: 608 games.
- Out-of-sample: 1,307 games (2022-12-30 to 2025-12-31).
- Model accuracy: 74.22%; Brier: 0.17396; log loss: 0.52079; ECE: 0.06030.
- Closing 1X2 odds comparison on 1,227 matched games: market accuracy 74.74%, Brier 0.17154, log loss 0.51496; market outperformed this model on these probability metrics.
- Spread and totals have not yet been validated.

This is an initial candidate backtest, not a production release or proof of betting edge. See [CBA backtest report](../reports/backtest/CBA.json) and the [training run](https://github.com/sky2rmyth/sports-prediction-v1/actions/runs/50609544919).

## Data-source policy

Use free, no-API-key historical files and public pages where their terms permit collection and internal research use. Do not require API credentials, paid endpoints, or recurring polling. Public accessibility alone does not establish redistribution rights. Record source URL, retrieval time, checksum, coverage, and terms notes for every imported dataset.

During normal pre-match operation, use the user's captured match-page snapshot for current odds and lines. Missing information must remain explicitly missing; never fill it with fabricated values.

## Current status

CBA-V1 now has an installed trained candidate and a runnable Monte Carlo prediction entrypoint. It remains CANDIDATE: probability calibration needs further review, the closing market was stronger on the matched sample, spread/total market validation is missing, and end-to-end match-page extraction/archive integration remains outstanding.


## Automatic prediction archive

Each prediction command writes one append-only match JSON record by default under `historical_archive/predictions/CBA/records/`. The sequence continues after imported records: NBA-0200, CBA-0007, FOOTBALL-0381. A repeated event ID is appended as a revision rather than creating a duplicate fixture ID. Use `--event-id`, `--competition`, `--source-url`, `--kickoff`, and `--source-captured-at` to preserve page provenance. Use `--no-archive` only when a forecast should not be recorded.

The CLI does not scrape or store a full browser-page snapshot; such records are explicitly marked partial until that snapshot and opening/current odds are preserved. Do not treat a partial CLI record as a fully verified page capture.
