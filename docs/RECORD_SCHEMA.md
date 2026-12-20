# Canonical record contract

Every event/prediction record must retain:
- canonical_id and all original/legacy IDs;
- sport, competition, season, event identity, home/away orientation;
- source URL/provider, capture timestamp, decision timestamp, raw snapshot path, SHA-256;
- market type, exact line, side orientation, odds, bookmaker/source, odds timestamp;
- feature set/version and cutoff timestamp;
- model name/version/artifact hash, calibration version, simulation configuration and seed;
- probabilities for every relevant outcome, market-implied probabilities, edge and uncertainty;
- final decision per market (direction or PASS), stake policy if enabled, and machine-readable rationale;
- later final score, event status, settlement result, settlement source/time;
- review findings and error taxonomy, appended separately after settlement.

Records are append-only. Corrections are new superseding records with explicit references; never silently rewrite historical decisions.

## ID rules

Use independent monotonic namespaces: NBA-0001, CBA-0001, FOOTBALL-0001. Preserve legacy IDs and source filenames in a migration mapping. A duplicate event is not automatically a duplicate prediction: distinguish event identity from prediction run identity.
