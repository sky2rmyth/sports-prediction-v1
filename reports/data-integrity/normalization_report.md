# Legacy match normalization report

Status: **INITIAL_NORMALIZATION_ONLY_NOT_TRAINING_READY**

- Parsed records: 43512
- Exact-identity fixture groups: 41
- Unresolved records: 42925
- Ambiguous links: 0
- Legacy-ID collisions: 2
- Parse errors: 0

| Sport | Records | Fixture groups | Prediction | Odds snapshots | Result | Settlement | Full coverage candidates |
|---|---:|---:|---:|---:|---:|---:|---:|
| NBA | 31425 | 5 | 5 | 0 | 1 | 1 | 0 |
| CBA | 10874 | 19 | 9 | 0 | 16 | 3 | 0 |
| FOOTBALL | 1213 | 17 | 17 | 0 | 4 | 5 | 0 |

This is a conservative structural join, not a model-training dataset. A fixture group is formed by exact sport + competition + home team + away team + kickoff date. Records lacking that identity are attached only when a sport-scoped legacy ID resolves to one unique fixture. Ambiguous or unresolved records are emitted separately. Explicitly ineligible records remain in the normalized archive and are not promoted.
