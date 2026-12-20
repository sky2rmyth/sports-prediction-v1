# Single-file match record standard

Status: ACTIVE — applies immediately to every new NBA, CBA and FOOTBALL match.

## Core rule
One match analysis run = one self-contained canonical record file. Do not scatter the same match's page extraction, odds, analysis, predictions, simulation, archive metadata and later review across separate files. A correction or later post-match review is appended as a new version/event inside the same match record file; never silently overwrite the original pre-match decision.

## File locations and IDs
- NBA: `NBA/records/NBA-0001.json`, `NBA/records/NBA-0002.json`, ...
- CBA: `CBA/records/CBA-0001.json`, `CBA/records/CBA-0002.json`, ...
- Football: `FOOTBALL/records/FOOTBALL-0001.json`, ...
- One canonical ID per match. If the same match has a later independent prediction run, preserve it as another run in that match file; do not create a duplicate match ID.
- Keep all legacy IDs, source paths and original IDs in `legacy_ids` and `provenance`.

## Required sections in each JSON file
1. `identity`: canonical_id, sport, competition, season, event_id, home_team, away_team, scheduled_start, venue if known.
2. `page_extraction`: source_url, captured_at, page_title, raw_extracted_text or structured_snapshot, snapshot_sha256, extraction_status, missing_fields, conflicts. Preserve the actual extracted page data; do not save only a summary.
3. `markets`: opening and current 1X2/moneyline, Asian handicap/spread, totals, exact lines, side orientation, odds, bookmaker/source, odds timestamps. Use null plus a reason for unavailable values; never infer.
4. `context`: injuries/lineups, recent form, rest/travel, team/player statistics, weather/pitch only when relevant, each with source and as-of time. No unsupported claims.
5. `model`: sport-specific model name/version, artifact hash or candidate status, training data snapshot, feature cutoff, parameters, calibration status.
6. `analysis`: independent assessment of winner/1X2, handicap, totals; market movement; conflicts; risk factors; reasons. Never use a generic direction rule such as rise=over/favorite or drop=under/dog.
7. `simulation`: method, iterations, seed, score/point distribution, market probabilities, uncertainty and reproducibility details.
8. `decision`: for every market, explicit direction or PASS, probability, market-implied probability when calculable, estimated edge, confidence/uncertainty and rationale. PASS must not erase the diagnostic lean.
9. `archive`: record status, created_at, decision_at, page and data hashes, model commit, immutable revision history.
10. `post_match`: initially null; after the event append verified final score, result source/time, exact-line settlement, push/half-win/half-loss/void treatment, review and error taxonomy.

## Integrity and revisions
- The pre-match record is immutable once issued. Post-match fields may be appended without changing the original prediction.
- Any correction to pre-match extracted data or prediction must create a new entry in `revisions[]` with timestamp, reason, old/new values and supersedes reference. Preserve the prior state.
- Keep the raw page extraction in the same JSON file when size permits. If the source is too large, store a lossless compressed snapshot adjacent to the JSON and include exact relative path, byte size and SHA-256 in the same file. The match JSON remains the single index and source of truth.
- A JSONL index may exist for searching/reporting, but it is only a derived index. It must not replace or split the canonical per-match file.
- Sport isolation is mandatory: never put NBA, CBA and football data or model outputs in one match file.

## Output format to the user
Every analysis response must identify the canonical match ID and show:
- verified extracted teams/event time;
- opening/current market lines and odds (or explicit missing status);
- winner/1X2, handicap and totals direction, probability and PASS status;
- model version/candidate label, simulation summary and major risks;
- confirmation of the exact single-file path and archive status only after the file has actually been committed and read back.

## Minimum viable first-party record
If some page fields cannot be extracted, still create the one match file with missing fields explicitly marked. Do not block sample collection; do not fabricate absent odds, statistics or lineups. Mark the record `PARTIAL_EXTRACTION` and any unsupported market `PASS_DATA_INCOMPLETE`.
