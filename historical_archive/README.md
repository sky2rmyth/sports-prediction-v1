# Historical archive

This is the destination for audited, provenance-preserving historical records. Migration is not complete merely because files have been copied.

Required migration controls:
1. inventory source branches, files, ledgers, databases, and page captures;
2. preserve original bytes and source identifiers;
3. compute hashes and build old-ID to canonical-ID mappings;
4. deduplicate only with documented event/run identity rules;
5. reconcile prediction, settlement, and result counts independently per sport;
6. verify every migrated record by readback and produce a signed-off audit report.

Do not train on this directory until event timestamps, decision timestamps, source provenance, and leakage checks have passed.


## Canonical prediction ID protocol (mandatory)

The only authoritative counters are `predictions/ID_SEQUENCE.json` and the canonical record files under `predictions/<SPORT>/records/`. Chat history, remembered counters, report filenames, and browser-page IDs are never valid sources for allocating an ID.

For every new prediction archive:

1. Read the current `predictions/ID_SEQUENCE.json` from the repository's `main` branch immediately before allocation.
2. Reconcile that sport's counter against every existing canonical record filename. The effective counter is the larger value; never decrement or reuse an ID.
3. Allocate only within the matching sport namespace: `NBA-####`, `CBA-####`, or `FOOTBALL-####`.
4. Refuse to overwrite an existing canonical record. If the event already exists, append a revision to that record and retain its original canonical ID.
5. Write the immutable record first, then atomically advance only that sport's counter in `predictions/ID_SEQUENCE.json`.
6. Read both files back and verify the record ID and counter before reporting success. If either write or readback fails, report archive failure and do not announce an ID as committed.
7. Production archives must run through the serialized `predict-request.yml` workflow. Its concurrency group prevents two prediction runs from allocating from the same stale checkout. Do not bypass it with parallel direct writes.

If the sequence file is missing, malformed, or cannot be read from `main`, fail closed. Never guess the next ID from conversation context.
