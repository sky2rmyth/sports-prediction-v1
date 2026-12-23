# Football legacy calibration fixture candidate recovery — 2026-12-23

**Weak research candidates only. No records are promoted to calibration.**

- Calibration rows: 585
- Event-ID groups: 231
- Groups with complete 1X2/AH/total set: 134
- Unique date + 1X2 settlement candidates: 20
- Ambiguous candidate groups: 211
- No candidate groups: 0
- Production eligible: 0

The legacy calibration rows have no team names and no stored market lines. Candidate generation therefore joins only by UTC calendar date and checks the 1X2 selected-side win/loss outcome against OpenFootball final scores. This is intentionally weak: multiple fixtures on the same date often share the same selected-side result. Asian-handicap and totals cannot be independently checked without their missing exact lines and team identity. No event identity is asserted.

Machine-readable candidates: football_calibration_fixture_candidates.json.
