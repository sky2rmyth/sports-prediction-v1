# Submit a real pregame prediction

This repository runs the three isolated prediction engines through GitHub Actions.

## How to use it from ChatGPT

1. Send the actual match page URL or screenshot in the conversation. Do not type out fields that are visible in the screenshot.
2. The assistant extracts and verifies the sport, competition, home/away teams, local kickoff time, opening/current handicap and total lines, and displayed odds.
3. If a field is not visible or cannot be verified, it is left missing and called out. It must not be guessed or replaced with a fabricated line.
4. The assistant creates one request JSON in `requests/predictions/` and commits it to `main`.
5. That commit triggers `.github/workflows/predict-request.yml`. The runner loads only the matching sport model, executes the requested simulations, and writes:
   - `reports/predictions/<ID>-<event>.json`
   - `historical_archive/predictions/<SPORT>/records/<ID>.json`
6. The assistant checks the Actions run and reports the result and archive ID. If the workflow fails, the prediction is not reported as completed.

## Direct JSON contract

See [PREDICTION_REQUEST_SCHEMA.md](../docs/PREDICTION_REQUEST_SCHEMA.md) for the exact request schema.

- NBA requests route only to NBA.
- CBA requests route only to CBA.
- FOOTBALL requests route only to FOOTBALL.
- Use Asia/Kuala_Lumpur timestamps.
- Keep the original page snapshot and the source's opening/current market values in the request.
- Never fabricate absent odds or market lines.
- A prediction record is a sample for later review; it is not automatically a validated model improvement.

## Important status distinction

The current prediction entrypoints label forecasts `CANDIDATE`. This workflow can execute and archive real page-driven requests, but the models must not be described as production-validated until real page-to-archive runs and sufficient out-of-sample market validation have passed.
