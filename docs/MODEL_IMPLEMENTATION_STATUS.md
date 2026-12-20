# Model implementation status

## Implemented code (candidate baseline, not production)

- NBA: chronological EWMA team attack/defence state, margin Elo, score projection, correlated margin/total Monte Carlo.
- CBA: independent CBA parameters, independent team state, margin Elo, score projection, Monte Carlo.
- Football: independent attack/defence Poisson score matrix, Dixon-Coles low-score correction, 1X2 simulation, Asian handicap and totals settlement buckets including quarter lines.

## Important limitations

These are runnable baseline algorithms, not fitted production models. No audited historical dataset has yet been migrated into this repository. Default priors and uncertainty values are explicit bootstrap assumptions, not empirically validated league constants. The engines must be trained only on data strictly preceding the prediction timestamp.

No bookmaker odds/de-vigged market comparison, lineup/injury availability, player-level features, schedule fatigue, or calibration layer is yet connected. Predictions must not be advertised as production-ready until chronological walk-forward results and probability calibration are reported separately for each sport and market.

## Training row contract

Basketball rows: date, home_team, away_team, home_score, away_score.
Football rows: date, home_team, away_team, home_score, away_score.
Rows are sorted by date and scored from pre-update state before team state is updated. For actual deployment, the caller must provide a strictly historical training slice and preserve data publication/capture timestamps.
