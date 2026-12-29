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
    "odds": {"home_spread": 1.91, "away_spread": 1.91, "over": 1.90, "under": 1.92},
    "line_provenance": {
      "home_spread": {"raw": -4.5, "source_convention": "home_signed", "normalized_home_signed": -4.5}
    }
  },
  "home_spread": -4.5,
  "source_raw_home_line": -4.5,
  "source_line_convention": "home_signed",
  "company_home_lines": [-4.5, -4.0, -5.0],
  "total_line": 220.5,
  "simulations": 20000
}
\`\`\`

For CBA, change `sport` to `CBA`; use the home team's canonical signed handicap. Chinese CBA club aliases and the model's canonical English names are accepted.

**Mandatory line provenance for every supplied handicap:** provide `source_raw_home_line`, `source_line_convention`, and at least three `company_home_lines` already normalized to the canonical home-team perspective. Allowed conventions are `home_signed` (negative = home favorite) and `favorite_signed` (positive = home favorite). Never infer the convention from an unlabeled number. The selected line must agree with the page current line and the bookmaker consensus.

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
    "odds": {"home_handicap": 1.91, "away_handicap": 1.95, "over": 1.90, "under": 1.96},
    "line_provenance": {
      "asian_handicap_home": {"raw": -0.5, "source_convention": "home_signed", "normalized_home_signed": -0.5}
    }
  },
  "asian_handicap_home": -0.5,
  "source_raw_home_line": -0.5,
  "source_line_convention": "home_signed",
  "company_home_lines": [-0.5, -0.25, -0.5],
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


## Raw Titan007 page capture

For Titan007 football match pages, requests may pass the captured page excerpt directly:
```json
{
  "page_capture": {
    "snapshot_id": "source-snapshot-id",
    "source_url": "https://zq.titan007.com/analysis/...",
    "captured_at": "2026-12-29T10:00:00+08:00",
    "home_team": "Home FC",
    "away_team": "Away FC",
    "raw_excerpt": "..."
  }
}
```

The runner parses the visible `即时走势比较` bookmaker table into per-company opening/current 1X2, actual Asian-handicap prices, and totals. The derived `欧转亚盘` columns are not substituted for the actual latest Asian-handicap columns. The source AH line is preserved as raw text and remains direction-unverified until the page's sign convention is independently established; it is never silently converted to a home-signed line. Unsupported page layouts fail with a parser error rather than silently producing an empty bookmaker list.

Current raw-HTML parser coverage is Titan007 football pages only. NBA/CBA page parsers and historical per-company line-change timeline extraction are not yet implemented.
