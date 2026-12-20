# CBA engine

CBA-only source data, features, models, calibration, simulation, market conversion, prediction ledger, evaluation, and review. Do not import NBA or football fitted artifacts or training records.

## Historical data bootstrap

Preferred initial historical-results route: BALLDONTLIE CBA Games endpoint. The provider documents the Games endpoint as available on the Free tier, with an API key and a 5-requests/minute free-tier limit. The bootstrap script respects this with a 12.2-second request interval.

1. Add the repository Actions secret `BALLDONTLIE_CBA_API_KEY`.
2. Run the **CBA BALLDONTLIE bootstrap and validation** workflow manually.
3. Review per-season coverage, duplicates, missing values and the validation report.
4. Keep raw/normalized provider data internal pending review of provider terms; a free endpoint is not automatically an open redistribution licence.

Command-line alternative:
`python -m CBA.bdl_bootstrap --start-season 2015 --end-season 2025`

The older Bet-Done bootstrap is retained as an unapproved fallback only; its redistribution terms are not established.

## Current status

The CBA model remains CANDIDATE until a verified historical dataset is obtained, chronological validation and calibration are reviewed, and the prediction/archive path is exercised end-to-end.
