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
