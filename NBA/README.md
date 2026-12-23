# NBA engine

NBA-only source data, features, models, calibration, simulation, market conversion, prediction ledger, evaluation, and review. No CBA or football fitted artifacts or training records are shared.

## Candidate prediction entrypoint

From the repository root, after the historical validation workflow has persisted `artifacts/NBA/model.pkl`:

```bash
python -m NBA.predict --home-team "Boston Celtics" --away-team "New York Knicks" --home-spread -4.5 --total-line 220.5 --simulations 20000
```

The entrypoint resolves NBA full English names, Chinese names, standard abbreviations, and historical team IDs to the training dataset's team IDs; unknown labels are rejected instead of silently receiving league-average priors. The home spread is signed from the home team's perspective; market lines must be copied from the actual pre-game page. The example values are placeholders, not live lines.

The command returns projected scores, win probability, Monte Carlo home/away spread cover probabilities, and over/under probabilities. It currently prints a forecast; it does not itself extract a browser page or commit a match archive record.

## Validation status

NBA chronological walk-forward validation is run by `.github/workflows/historical-model-validation.yml`. Treat the artifact as CANDIDATE until the run completes, its trained model/report are committed, and the forecast is captured with its exact market lines. Spread and total results must be separately reviewed against actual settled lines.


## Automatic prediction archive

Each prediction command writes one append-only match JSON record by default under `historical_archive/predictions/NBA/records/`. The sequence continues after imported records: NBA-0214, CBA-0024, FOOTBALL-0396. A repeated event ID is appended as a revision rather than creating a duplicate fixture ID. Use `--event-id`, `--competition`, `--source-url`, `--kickoff`, and `--source-captured-at` to preserve page provenance. Use `--no-archive` only when a forecast should not be recorded.

The CLI does not scrape or store a full browser-page snapshot; such records are explicitly marked partial until that snapshot and opening/current odds are preserved. Do not treat a partial CLI record as a fully verified page capture.
