# Market direction and review-data integrity contract

This document defines the non-negotiable pre-publish checks for NBA, CBA and FOOTBALL.

## Canonical handicap sign

Every model and archived forecast uses the home-team perspective:

- home_signed_line < 0: home team gives points/goals (home is favorite).
- home_signed_line > 0: home team receives points/goals (home is underdog).
- home_signed_line = 0: pick'em.

Never infer sign semantics from a field name such as spread, handicap, or home_line.
Every source adapter must declare one of:

- home_signed: source number already uses the canonical convention.
- favorite_signed: source positive means home is favorite; invert it to canonical form.

Use SHARED.market_validation.normalize_home_handicap and
validate_home_handicap. Unknown conventions and raw/normalized mismatches
must fail closed.

The NBA, CBA and FOOTBALL prediction CLIs now accept
--source-raw-home-line and --source-line-convention. Supplying either
requires both plus the normalized line argument. This check must be wired
into every live page adapter; a CLI option alone does not prove that an
upstream scraper supplied the raw source value.

## Multi-book consensus

When at least three comparable company lines are available, compare the
selected canonical line with the canonical company median. A sign crossing
is a categorical direction conflict and blocks publication. A gap above
1.5 points/goals also blocks publication pending review. Do not average
oppositely signed raw source values before normalizing each company row.

## Fixture and review identity

The canonical fixture identity is (sport, competition, home, away, kickoff).
The kickoff must include a timezone. A review ledger's review_date must
match the kickoff's local calendar date. SHARED.build_review_dataset
now rejects cross-day fixtures rather than silently mixing them into a
daily sample.

Prediction decision time must precede kickoff. Captured source time must
not follow decision time. Samples without verified immutable pregame
evidence remain available for error analysis only and must not enter
production calibration.

## Probability and recommendation reporting

- Binary market probabilities must be complementary and lie in [0, 1].
- Football 1X2 is a three-outcome event; Asian handicap and totals are
  different settlement events. Their top recommendations need not point
  in the same direction because draws and pushes are treated differently.
- Reports should state the selected outcome and its event definition,
  plus push/half-win/half-loss mass where applicable.
- A market-movement conflict is a risk flag, not an instruction to blindly
  follow the market. It requires an explicit review and must not be hidden.

## Model optimization gates

Do not tune model parameters from a single day's results. For each sport and
market, run chronological walk-forward validation with independent tuning,
calibration and untouched test windows. Report score MAE, margin MAE,
total MAE, 1X2 log loss/Brier, market settlement by full/half/push outcome,
and calibration by confidence bucket. Compare against a market baseline
where verified closing lines exist.

NBA, CBA and FOOTBALL retain separate data, fitted artifacts and calibration.
Do not share sport-specific coefficients or apply a single global score
correction across the three engines.

## Status of this patch

This patch establishes code-level sign validation and review-date isolation.
It does not refit model artifacts, establish a betting edge, or complete
live scraper integration. Those require verified historical source rows and
successful CI/walk-forward runs. Keep all three engines marked candidate until
those checks pass.
