# Titan007 source adapter scope

The shared adapter currently provides URL routing and a deliberately narrow set
of parsers. NBA and CBA use the same Titan007 basketball page family but remain
separate model pipelines. Football uses the football analysis page family.

## Known page routes

- Football analysis: `https://zq.titan007.com/analysis/{match_id}cn.htm`
- Basketball analysis: `https://nba.titan007.com/analysis/{match_id}.htm`
- Basketball spread: `https://nba.titan007.com/odds/AsianOdds_n.aspx?id={match_id}`
- Basketball total: `https://nba.titan007.com/odds/OverDown_n.aspx?id={match_id}`
- Basketball moneyline: `https://nba.titan007.com/1x2/oddslist/{match_id}.htm`

The adapter extracts analysis links from captured list-page HTML and parses
football Chinese handicap notation only when the caller explicitly declares
the displayed team's perspective. Unknown notation is rejected.

## Important limitations (not yet implemented)

- No bookmaker table parser is enabled yet.
- No opening/current bookmaker odds are claimed as extracted.
- Basketball spread sign semantics are intentionally unresolved until a real
  AsianOdds detail-page row is inspected and independently verified.
- The live football list is JavaScript-populated. The adapter requires a
  captured HTML snapshot or a verified browser capture; it does not invent an
  HTTP endpoint or bypass source protections.
- A production source request must retain raw text, page URL, capture time,
  company name, original handicap text, parsed line, and explicit perspective.

A handicap forecast must remain blocked by the existing request-runner gate
until three independently parsed company lines have been normalized to the
canonical home-team perspective.
