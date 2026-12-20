# Architecture and isolation contract

## Three independent engines

Each sport owns its complete modelling lifecycle:
- source adapters and raw snapshots;
- event identity and historical datasets;
- feature definitions and feature versioning;
- fitted models and hyperparameters;
- probability calibration;
- score/total simulations and market pricing;
- prediction decisions, evaluations, and settlement reviews.

NBA must never import CBA or football training data, fitted estimators, feature matrices, calibration objects, or sport-specific thresholds. The same rule applies in both directions.

## Allowed shared layer

SHARED may contain only sport-neutral infrastructure: schema validation, hashing, immutable archive writes, generic metrics, logging, and CLI plumbing. Shared functions must receive sport-specific data as arguments and must not maintain hidden cross-sport state.

## Prediction lifecycle

1. Capture and hash the source page/data before analysis.
2. Normalize teams, event time, competition, market, line, odds, and home/away orientation.
3. Validate freshness and completeness; preserve missing values as missing.
4. Build features using information available strictly before the decision timestamp.
5. Run the sport's own model and simulation.
6. Convert distributions into outcome, handicap, and totals probabilities.
7. Compare calibrated probabilities with de-vigged market probabilities and record edge/uncertainty.
8. Emit a direction or PASS with explicit reason; never force a bet.
9. Append an immutable prediction record.
10. After the event, append result and settlement, then create a separate review record.

## Validation gates

No production release until chronological walk-forward tests, leakage tests, calibration diagnostics, market-baseline comparisons, reproducibility checks, and end-to-end archive readback pass. Report sample size and uncertainty. Do not promote based on hit rate alone.
