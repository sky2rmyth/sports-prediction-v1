# Immediate operating mode (2026-12-20)

Status: ACTIVE FOR ASSISTED PRE-GAME ANALYSIS; NOT A CLAIM OF PRODUCTION VALIDATION.

## Purpose
Start collecting first-party prediction evidence immediately. Do not block individual match analysis on completion of the legacy migration or long-horizon validation.

## Isolation
- NBA: use only NBA data, NBA model code, NBA features, NBA probability calculations and NBA ledger.
- CBA: use only CBA data, CBA model code, CBA features, CBA probability calculations and CBA ledger.
- FOOTBALL: use only football data, football model code, football features, football probability calculations and football ledger.
- SHARED is limited to schemas, hashing, ID generation and generic archive utilities.

## Per-match workflow
1. Capture the user-provided current pre-game page and preserve its source URL/capture time when available.
2. Verify event identity, competition, home/away orientation, kickoff/tipoff, initial and current lines, odds and bookmaker. Never infer a missing line.
3. Record missing or conflicting fields explicitly; do not silently repair them.
4. Run only the matching sport's candidate model and its market calculations. Clearly distinguish model-derived probabilities from market-implied probabilities.
5. Every match must output a directional forecast for every available market; do not suppress a market direction because confidence is low:
   - NBA/CBA: home/away winner, exact home/away spread side, and over/under.
   - Football: home/draw/away 1X2, exact home/away Asian handicap side, and over/under goals.
6. For every market provide the selected direction, probability/uncertainty, key evidence and reason. A betting PASS may be added as a separate risk decision, but must never replace or hide the model's directional forecast.
7. Record model/version, input snapshot hash, market lines/odds, decision timestamp, simulation settings and output.
8. Assign the next sport-scoped ID. Never reuse an ID or overwrite a prior prediction. Corrections are appended as superseding records.
9. After the event, append verified final score, exact-line settlement and a separate review.

## Immediate-mode limitations
- NBA, CBA and football each have a separately trained candidate artifact and chronological out-of-sample report committed in the repository. Real-artifact loading and prediction smoke tests pass.
- Label outputs CANDIDATE / ASSISTED, not PRODUCTION-VALIDATED. This status does not block predictions; it means the market edge is still being measured through live first-party forecast records.
- If current page data or an exact market line is unavailable, still output the model's available directional forecast, clearly mark the missing market input, and do not invent odds or lines.
- No guaranteed accuracy, profitability or stable hit-rate claim.
- Continue legacy migration in parallel; it must not block first-party sample capture.

## Activation phrase
"激活 V11，提取页面并分析"（沿用用户原有口令；实际执行新库即时流程，不调用旧 V11.1）

This activates the above per-match workflow. It does not imply that the long-term production validation gates have passed.
