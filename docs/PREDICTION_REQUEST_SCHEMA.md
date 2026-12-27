# Prediction request contract

The ChatGPT-assisted workflow submits one JSON request per fixture under `requests/predictions/`. A push triggers `.github/workflows/predict-request.yml`, which loads only the matching sport's persisted model, resolves team labels, calculates all supplied markets, and writes a report plus an append-only match record.

## Required common fields

- `sport`: `NBA`, `CBA`, or `FOOTBALL`.
- `competition`, `event_id`, `home_team`, `away_team`.
- `source_url`, `source_captured_at`, `kickoff`.
- `page_snapshot`: captured page text or structured page snapshot.
- `markets`: preserve the source's opening/current lines and visible odds. Do not replace missing values with estimates.

## NBA / CBA request

\`\`\`json
{
  "sport": "NBA",
  "competition": "NBA",
  "event_id": "source-event-id",
  "home_team": "Boston Celtics",
  "away_team": "New York Knicks",
  "source_url": "https://example.com/match",
  "source_captured_at": "2026-12-20T18:00:00+08:00",
  "kickoff": "2026-12-21T08:00:00+08:00",
  "page_snapshot": "captured source page text...",
  "markets": {
    "opening": {"home_spread": -3.5, "total": 221.5},
    "current": {"home_spread": -4.5, "total": 220.5},
    "odds": {"home_spread": 1.91, "away_spread": 1.91, "over": 1.90, "under": 1.92}
  },
  "home_spread": -4.5,
  "home_spread_convention": "home_signed",
  "total_line": 220.5,
  "simulations": 20000
}
\`\`\`

For CBA, change `sport` to `CBA`; use the home team's signed handicap. Chinese CBA club aliases and the model's canonical English names are accepted.

`home_spread_convention` is mandatory whenever an NBA/CBA handicap is supplied: use `home_signed` when negative means the home team gives points and positive means it receives points; use `favorite_signed` only when the source page uses positive for the home favorite. The runner converts opening/current lines and the model line to canonical home-signed form. It rejects missing conventions and a model line that does not equal the normalized current page line. Raw page lines remain archived unchanged.

## Football request

\`\`\`json
{
  "sport": "FOOTBALL",
  "competition": "Premier League",
  "event_id": "source-event-id",
  "home_team": "Arsenal",
  "away_team": "Chelsea",
  "source_url": "https://example.com/match",
  "source_captured_at": "2026-12-20T18:00:00+08:00",
  "kickoff": "2026-12-21T00:30:00+08:00",
  "page_snapshot": "captured source page text...",
  "markets": {
    "opening": {"asian_handicap_home": -0.25, "total": 2.5},
    "current": {"asian_handicap_home": -0.5, "total": 2.75},
    "odds": {"home_handicap": 1.91, "away_handicap": 1.95, "over": 1.90, "under": 1.96}
  },
  "asian_handicap_home": -0.5,
  "total_line": 2.75,
  "simulations": 20000
}
\`\`\`

## Output and IDs

- Forecast output: `reports/predictions/<canonical-id>-<event-id>.json`.
- Immutable match record: `historical_archive/predictions/<SPORT>/records/<SPORT>-NNNN.json`.
- Seeded continuation after the imported legacy ledger: NBA-0200, CBA-0007, FOOTBALL-0381.
- Repeated event IDs append a revision to the existing match record; the original prediction is not overwritten.
- Missing source snapshots, opening lines, odds, or capture times are explicitly marked. A candidate forecast is still produced when the available model inputs permit it.
- No sports API or paid data endpoint is used by this prediction runner. It executes the locally persisted model artifacts.
