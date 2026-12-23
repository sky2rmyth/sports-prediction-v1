# NBA legacy calibration fixture candidate recovery — 2026-12-23

**Research-only identity candidates. No calibration rows are promoted to production.**

- Calibration rows: 2109
- Event-ID groups: 712
- Complete moneyline/spread/total groups: 686
- Unique settlement-consistent fixture candidates: 612
- Of those, complete three-market candidates: 596
- Ambiguous groups with multiple fixture candidates: 100
- Groups with no settlement-consistent fixture candidate: 0
- Production eligible: 0

The cross-reference uses exact kickoff timestamps, then checks every available market settlement against archived final scores. Spread lines are interpreted as the home-team handicap, consistent with the archived calibration rows. This is a candidate-generation method, not proof that the provider event ID is mapped correctly. Competition/source identity, frozen pregame line, prediction timestamp, model version and out-of-sample provenance remain to be verified.

Machine-readable candidates: nba_calibration_fixture_candidates.json.
