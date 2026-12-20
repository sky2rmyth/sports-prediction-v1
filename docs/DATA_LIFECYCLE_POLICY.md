# Data lifecycle policy

## Core rule

External public datasets are a **one-time historical bootstrap**, not a recurring production dependency. Once a source has been successfully fetched and its permitted data has been preserved, we do not poll it for routine updates. We may run a deliberate one-off retry only when an initial fetch failed, a required historical segment is missing, or a data-quality audit identifies a specific gap.

Odds feeds are not a blocker and are not part of the bootstrap critical path. During normal use, odds and lines come from the user's captured match page snapshot.

## Two distinct data layers

### A. Bootstrap training corpus (one-time import)

For each sport, fetch the selected historical datasets once, preserve immutable raw files and source/licence metadata, then create a cleaned, canonical, versioned training dataset.

Required stages:
1. Preserve source file, source URL, licence/terms note, retrieval timestamp, checksum, and original row identifiers.
2. Normalize team/player/competition identities, dates, seasons, units, score fields, and event IDs.
3. Deduplicate without destroying provenance; keep conflicting source observations for adjudication.
4. Profile coverage, missingness, duplicates, outliers, and cross-source disagreement.
5. Split by event time, not random rows; keep strict pre-event feature cutoffs.
6. Freeze each cleaned dataset version with a manifest and reproducible transformation code.

No ongoing API refresh is assumed. A later targeted historical correction must create a new dataset version and preserve the old one.

### B. First-party prediction evidence (continuous accumulation)

This is the long-term source of new model samples. Each sport has its own append-only records.

1. **Pre-match capture:** save the page snapshot and exact capture time; parse fixture identity, home/away orientation, opening/current lines where visible, prices, bookmaker labels, and source URL. Preserve raw snapshot and parsed observations.
2. **Prediction:** save model version, feature cutoff, input snapshot IDs, probabilities, simulation settings/results, market decisions, recommendation or PASS, and reasoning codes. Prediction records are immutable.
3. **Post-match result:** append verified final score, event status, and source/time of result verification.
4. **Settlement:** append market-specific settlement against the exact captured line, including push/half-win/half-loss where relevant.
5. **Review:** append error attribution and diagnostic labels (data error, lineup uncertainty, model misspecification, calibration error, market movement, variance, etc.). Never rewrite the original prediction.
6. **Training eligibility:** only after result/settlement verification may a sample enter a training set. Training features are reconstructed strictly as of the original pre-match capture time; post-match data and review labels are targets/diagnostics only, never pre-match inputs.

The first-party corpus grows from our own captured pages, predictions, outcomes, and reviews. It does not depend on recurring third-party API pulls.

## Strict sport isolation

NBA, CBA, and FOOTBALL each have separate bootstrap datasets, first-party snapshots, prediction ledgers, settlement/review ledgers, feature pipelines, models, calibration, and evaluation. Shared code may implement generic schemas, validation, checksums, archive I/O, and evaluation math only. No shared fitted weights, calibration parameters, or cross-sport training rows.

## Source-fetch policy

- A successful one-time historical fetch is sufficient; do not schedule recurring source polling.
- Keep provider probes manual and exceptional, not weekly/daily jobs.
- Do not fetch odds as a dependency; use user-provided page snapshots during normal operation.
- Re-fetch only for an identified failed range, corruption, missing historical segment, or explicit correction, and record why.
- Respect licences and terms. A publicly reachable page/API is not automatically permission to scrape, train on, or redistribute its contents.
- A source that fails rights review is excluded even if technically downloadable.

## Release gates

A dataset is not "ready" because it downloaded. It must pass schema, identity, duplicate, temporal leakage, coverage, provenance, and licence checks. A model is not production-ready because unit tests pass; it needs sport-specific chronological walk-forward validation, calibration, and market-by-market reporting.
