# Model implementation status

Last audited: 2026-12-29

## NBA and CBA candidate engines

- NBA and CBA have separate code, fitted artifacts, team states, training corpora, prediction entrypoints, simulations, calibration namespaces, and archive IDs.
- NBA baseline: chronological EWMA team attack/defence state, Elo margin adjustment, score projection, correlated margin/total simulation.
- CBA baseline: independently parameterized EWMA team attack/defence state, Elo margin adjustment, score projection, correlated margin/total simulation, and CBA-only total-probability shrinkage.
- Both live prediction runners load the league-specific persisted artifact and run Monte Carlo for each requested match. Both remain CANDIDATE, not production validated.
- Historical evaluation exists: NBA chronological OOS report covers 12,155 games; CBA OOS report covers 1,307 games. These reports evaluate winner classification and score errors, not validated spread/total betting performance. See reports/backtest/NBA.json, reports/backtest/CBA.json, and docs/CBA_BACKTEST_FINDINGS.md.

## Page capture and market ingestion

- NBA: Titan007 browser-structured capture parser validates the exact event's home/away direction audit and normalizes the raw handicap to the canonical home-team signed line. It does not parse arbitrary NBA raw HTML.
- CBA: Titan007 visible odds-table HTML parser extracts bookmaker opening/live handicap and total rows. Handicap direction is accepted only when corroborated by a same-company, same-timing, explicitly direction-verified normalized row.
- Both routes convert Hong Kong odds to decimal odds, retain per-book opening/live rows, select consensus lines, and block unverified or materially divergent handicaps.
- The prediction request runner now retains both the exact incoming page_capture and the normalized parsed page_capture in the report/archive, in addition to bookmaker market snapshots. This preserves non-market page context for subsequent feature engineering and audit.

## Model feature gaps — not yet connected to fitted weights

The NBA/CBA prediction engines still train primarily on completed-game results: date, home team, away team, home score, away score. The following page data is not yet consumed as fitted prediction features:

- Team advanced metrics: ORtg, DRtg, Net Rating, Pace, Four Factors, shot profile.
- Player-level performance, minutes, usage, On/Off and impact metrics.
- Confirmed starters, rotation depth and lineup combinations.
- Injury availability and player absence impact.
- Rest days, back-to-back, travel distance and schedule density.
- Full historical paired bookmaker price/line trajectories for spread and totals.
- Market-specific settlement datasets and probability calibration for spread and totals.

These fields must be accumulated with source and publication timestamps, normalized separately for NBA and CBA, and tested using chronological walk-forward evaluation before they can influence model scores or probabilities. Do not insert hand-chosen coefficients or claim a performance improvement without an out-of-sample gain.

## Release limitations

- Both models remain CANDIDATE. Existing historical winner/score evaluation does not prove a spread, totals, or profitable betting edge.
- CBA's historical bootstrap has 4,347 usable non-tied completed games; 1,307 are in its chronological OOS window. Its matched closing 1X2 benchmark trails the closing no-vig market, and historical spread/total lines are unavailable in that source.
- NBA's historical OOS report does not have complete joined historical spread/total lines for market validation.
- Missing page fields, unverified handicap signs, incomplete odds, and unavailable player/context data must remain explicitly missing; never infer or fabricate them.

## Training row contract

Basketball baseline training rows: date, home_team, away_team, home_score, away_score. Feature-rich rows require an as-of timestamp and must be reconstructed only from information available before the prediction cutoff. Same-date results must not leak into predictions for another fixture on that same date.
