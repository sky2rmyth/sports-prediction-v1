# Football engine

Football-only source data, features, models, calibration, scoreline simulation, 1X2/Asian handicap/totals market conversion, prediction ledger, evaluation, and review. No NBA or CBA fitted artifacts or training records are shared.

## Candidate prediction entrypoint

From the repository root, after the historical validation workflow has persisted `artifacts/FOOTBALL/model.pkl`:

```bash
python -m FOOTBALL.predict --home-team "Arsenal" --away-team "Chelsea" --asian-handicap-home -0.5 --total-line 2.5 --simulations 20000
```

Use the canonical team labels present in the football training corpus (case and punctuation are normalized). Unknown labels are rejected with close corpus-name suggestions instead of silently receiving league-average priors. The Asian handicap is signed from the home team's perspective; total goals and market lines must be copied from the actual pre-game page. The example values are placeholders, not live lines.

The command returns exact score-matrix 1X2 probabilities and simulated Asian handicap / totals settlement probabilities, including half-win, push and half-loss. It currently prints a forecast; it does not itself extract a browser page or commit a match archive record.

## Validation status

Football chronological walk-forward validation is run by `.github/workflows/historical-model-validation.yml`. Treat the artifact as CANDIDATE until the run completes, its trained model/report are committed, and the forecast is captured with its exact market lines. Validate 1X2, Asian handicap and totals independently against settled results.


## Automatic prediction archive

Each prediction command writes one append-only match JSON record by default under `historical_archive/predictions/FOOTBALL/records/`. The sequence continues after imported records: NBA-0214, CBA-0024, FOOTBALL-0396. A repeated event ID is appended as a revision rather than creating a duplicate fixture ID. Use `--event-id`, `--competition`, `--source-url`, `--kickoff`, and `--source-captured-at` to preserve page provenance. Use `--no-archive` only when a forecast should not be recorded.

The CLI does not scrape or store a full browser-page snapshot; such records are explicitly marked partial until that snapshot and opening/current odds are preserved. Do not treat a partial CLI record as a fully verified page capture.
