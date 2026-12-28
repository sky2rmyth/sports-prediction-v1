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
  "total_line": 220.5,\n  "markets": {\n    "line_provenance": {\n      "home_spread": {"raw": -4.5, "source_convention": "home_signed", "normalized_home_signed": -4.5}\n    }\n  },
  "simulations": 20000
}
\`\`\`

For CBA, change `sport` to `CBA`; use the home team's canonical signed handicap. Chinese CBA club aliases and the model's canonical English names are accepted.

**Mandatory line provenance for every supplied handicap:** include `markets.line_provenance` and declare the raw source sign convention. Canonical convention: negative = home lays points/goals; positive = home receives points/goals. Example: `"line_provenance": {"home_spread": {"raw": 3.5, "source_convention": "favorite_signed", "normalized_home_signed": -3.5}}`. Never infer the source convention from the number alone.

For football, add the corresponding `markets.line_provenance.asian_handicap_home` object with the same `raw`, `source_convention`, and `normalized_home_signed` fields.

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
  "total_line": 2.75,\n  "markets": {\n    "line_provenance": {\n      "asian_handicap_home": {"raw": -0.5, "source_convention": "home_signed", "normalized_home_signed": -0.5}\n    }\n  },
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
