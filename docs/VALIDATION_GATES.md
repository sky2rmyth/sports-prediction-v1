# Validation and release gates

A model version is a candidate until every applicable gate passes.

1. **Data provenance:** source, capture time, decision cutoff, coverage, and licensing are documented.
2. **Leakage:** no feature uses information published after decision time; target-derived state is updated only after the current event is scored.
3. **Chronology:** use expanding/rolling time splits. Random train/test splits are not accepted as the primary evidence.
4. **Calibration:** report Brier score, log loss, reliability curves, and calibration by market/line segment.
5. **Market benchmark:** compare against de-vigged closing and/or decision-time market probabilities where available; identify which benchmark is used.
6. **Market settlement:** independently test push, half-win/loss, quarter lines, overtime rules, and voids where applicable.
7. **Robustness:** report sample sizes, confidence intervals, season/competition breakdowns, and sensitivity to missing data.
8. **Reproducibility:** pin data snapshot, code commit, random seed, model artifact hash, and simulation parameters.
9. **Archive integrity:** append, commit, fetch the committed file, and verify hashes and record counts.
10. **Approval:** publish a validation report and explicit limitations before any production promotion.

A directional hit rate by itself is insufficient. Never claim guaranteed or stable profitability.
