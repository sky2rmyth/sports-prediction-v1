# 2027-01-02 Targeted Model Review and Data-Gate Findings

## Scope

This update continues the review of actual NBA/CBA/FOOTBALL prediction errors. It changes research validation and regression coverage only. No production model weights or production probability formulas were changed.

## Verified changes

1. Football context shadow splits now sort by match date and partition by distinct calendar-date groups. A calendar date cannot be split between train, validation, and holdout. Fewer than three distinct dates blocks fitting.
2. Football context joins now allow a unique ordered-home/away fixture within a one-day calendar offset, covering UTC versus local kickoff-date differences. Ambiguous matches and reversed home/away matches remain rejected.
3. Football context join keys normalize common club suffixes and explicit Chinese source labels. No fuzzy matching is used.
4. The football context research workflow installs its actual required dependency (`pytest`) rather than referencing a nonexistent root `requirements.txt`.
5. The research job now records unmatched fixture diagnostics.
6. Added a real CBA 743820 regression: Ningbo is home, Xinjiang is away favorite, and the correct home-perspective handicap is +5.5. The full replay asserts the 20,000-iteration simulation.
7. Earlier CBA 743821 replay continues to block unapproved divergent bookmaker medians. Its separately authorized diagnostic medians are now labelled as diagnostic provenance, not verified market lines.

## Validation results

- Main model test workflow run 53258629025: 341 tests, 0 failures, 0 errors, 0 skipped.
- Football context shadow workflow run 53258628957: successful.
- Latest football context corpus audit: 45 request files scanned; 11 unique pre-kickoff captures; 3 matched completed fixtures; 8 unmatched; 19 request files lacked a full page capture.
- The 3 matched fixtures all map to the same completed-results date (2026-12-29), so the date-group split correctly blocks temporal fitting.
- Numeric feature coverage is at most 33.3%; no feature meets the 60% minimum. The research dataset is therefore blocked and no context candidate was trained or applied to production.

## Model-specific findings

### NBA

The NBA production model currently derives score means from team EWMA attack/defence, home advantage, and its existing rating state. The NBA training loader requires only date, teams, and final scores. Current prediction request snapshots include injury/lineup information as free-text snapshots, but the NBA runner does not parse or pass those details into `NBAPregameModel.predict`. There is no verified historical, timestamped player-availability feature table in the training path reviewed here.

The January 1 misses (including Bucks–76ers and Rockets–Mavericks) are score/winner projection errors, not evidence of a home/away handicap sign inversion. Do not add manual post-game injury deductions or hard-coded favorite adjustments. A validated historical availability dataset is required before fitting such features.

### CBA

For event 743820, the source lists Ningbo as home and Xinjiang as away. Titan007 raw handicap values are negative; the CBA parser converts them to home-perspective positive lines. The selected median is +5.5 for Ningbo, meaning Ningbo receives points and Xinjiang gives points. The new full-run regression locks this direction.

For event 743821, the diagnostic-median provenance correction remains in place. The bookmaker-divergence gate remains blocking for publication.

### FOOTBALL

The context corpus still cannot support a temporal feature fit. Only 3 of 11 pre-kickoff captures join uniquely to completed results; all matched records fall on one source date. Most current captures are absent from the completed-results corpus or lack sufficient page fields. Several parsed pages also have no usable numeric feature values. The next dependency is more complete, timestamped historical pregame page captures and current-season completed results, not a model weight adjustment.

## Production status

- NBA: unchanged.
- CBA: unchanged.
- FOOTBALL: unchanged.
- All three remain on their existing production artifacts.
- No claim of production accuracy improvement is made by this research-only work.
