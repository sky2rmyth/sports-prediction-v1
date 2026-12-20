# All recovered prediction samples — post-match review

Review date: 2026-12-20  
Repository: `sky2rmyth/nba999`  
Scope: every recovered record with an explicit market direction, regardless of PASS / LEAN / SHADOW / manual / research status. This is a diagnostic review, not a production-model performance claim.

## Inclusion and integrity rules

- Include explicit directions even when the official action was PASS or NO_BET.
- Do not invent a direction for a record with no market selection.
- Keep sports and model families separate; do not pool NBA, CBA and football into one hit rate.
- Keep each market and line separate. A match may have several market outcomes.
- Conflicting selections are recorded as conflicts and excluded from binary hit-rate denominators; they are not silently resolved after the match.
- The recovered NBA feedback below is dated 2026-12-18, not 2026-12-19. It is included because it is a recovered directional sample, but it is not relabelled as the 12/19 slate.
- CBA settlement records cite user-provided final-score screenshots. NBA results are conversation-recovered and have not yet been independently cross-checked against a second source.
- Football results were checked against match reports/results published for 2026-12-19.

## Summary by sport and market

| Sport / recovered date | Market | Correct | Incorrect | Conflict / unscorable | Record |
|---|---:|---:|---:|---:|---|
| NBA / 2026-12-18 | Moneyline | 1 | 0 | 0 | 1/1 |
| NBA / 2026-12-18 | Spread | 1 | 3 | 0 | 1/4 |
| NBA / 2026-12-18 | Total | 1 | 3 | 0 | 1/4 |
| CBA / 2026-12-19 | Moneyline | 2 | 1 | 0 | 2/3 |
| CBA / 2026-12-19 | Spread | 2 | 1 | 0 | 2/3 |
| CBA / 2026-12-19 | Total | 1 | 2 | 0 | 1/3 |
| Football / 2026-12-19 | 1X2 | 4 | 1 | 0 | 4/5 |
| Football / 2026-12-19 | Asian handicap | 1 | 4 | 0 | 1/5 |
| Football / 2026-12-19 | Total | 1 | 3 | 1 | 1/4 decided |

These are raw directional hit rates on small, heterogeneous, mostly uncalibrated samples. They are not ROI, closing-line value, or proof of model skill.

## NBA — recovered 2026-12-18 feedback

All four games with explicit directions are included, despite their official PASS status.

| Game | Direction reviewed | Score | Result | Review note |
|---|---|---:|---|---|
| Toronto Raptors–Golden State Warriors | Golden State +1.5 | 115–112 | LOSS | Away team lost by 3; +1.5 did not cover. |
| Toronto Raptors–Golden State Warriors | UNDER 223.5 | 115–112 (227 total) | LOSS | Actual total exceeded line by 3.5. |
| Boston Celtics–Utah Jazz | Boston win | 144–129 | WIN | Moneyline direction correct. |
| Boston Celtics–Utah Jazz | Utah +12.5 | 144–129 | LOSS | Utah lost by 15. |
| Boston Celtics–Utah Jazz | UNDER 223.5 | 273 total | LOSS | Actual total exceeded line by 49.5. |
| Minnesota Timberwolves–Los Angeles Lakers | No market direction recovered | 116–131 | NOT SCORED | PASS_ALL_MARKETS; no retrospective direction may be invented. |
| Memphis Grizzlies–Houston Rockets | Memphis +4.5 | 104–131 | LOSS | Memphis lost by 27. |
| Memphis Grizzlies–Houston Rockets | OVER 222.5 | 235 total | WIN | Actual total exceeded line by 12.5. |
| San Antonio Spurs–Chicago Bulls | Chicago +12.5 | 107–111 | WIN | Chicago won outright; spread covered. |
| San Antonio Spurs–Chicago Bulls | OVER 223.5 | 218 total | LOSS | Actual total fell 5.5 below line. |

### NBA diagnosis

1. Spread directions missed 3 of 4. This is a serious diagnostic warning, but the sample consists of manual/scenario estimates, not a trained and calibrated NBA production inference. Do not fit the production model directly to these labels without source and line verification.
2. Totals missed 3 of 4. The two unders both lost by substantial margins (227 and 273 actual points); Memphis–Houston over was correct; Spurs–Bulls over was wrong. Review pace, offensive availability assumptions, and the scenario distribution tails. The Boston–Utah total miss is especially large and calls for checking whether the archived line/market pairing and score record are correct.
3. The archived Raptors–Warriors ledger contains competing HOME -1.5 and AWAY +1.5 diagnostic directions, both tagged PASS. The feedback records AWAY +1.5 as the candidate. Preserve both as competing analysis, but count only the selected candidate once in the summary.
4. Minnesota–Lakers has no direction and is excluded from directional accuracy.

## CBA — 2026-12-19

| Event | Fixture | Moneyline | Spread | Total | Final |
|---|---|---|---|---|---:|
| 743767 | 福建晋江文旅–浙江稠州金租 | 浙江胜 — WIN | 福建 +7.5 — WIN | OVER 175.5 — LOSS | 83–89 |
| 743768 | 浙江浙商证券–四川锦城 | 浙江胜 — WIN | 四川 +20.5 — LOSS | OVER 173.5 — WIN | 101–79 |
| 743769 | 广东东阳光–北京控股 | 北京控股胜 — LOSS | 广东 +5.5 — WIN | UNDER 178.5 — LOSS | 103–98 |

### CBA diagnosis

1. Moneyline 2/3 and spread 2/3; totals 1/3. With only three matches, this is not enough to tune weights or infer a stable bias.
2. Total directions went OVER, OVER, UNDER; only the middle OVER won. The Guangdong–Beikong total was the clearest miss: 201 actual points against 178.5, a 22.5-point overrun.
3. Event 743767's raw handicap sign and normalized 福建 +7.5 selection require parser-level verification. Keep the raw Titan007 line, home/away identity, normalized line, and selection together; do not use the settlement result as proof that the parser convention is generally correct.
4. Event 743768's Sichuan +20.5 failed because Zhejiang won by 22. Check whether the model captured mismatch/blowout tail risk and whether the displayed live line was the exact frozen selection line.
5. These are manual/shadow research estimates, not verified production V11 outputs and not calibrated probabilities.

## Football — 2026-12-19

| Match | 1X2 direction | AH direction | Total direction | Final score |
|---|---|---|---|---:|
| Brentford–Newcastle | Brentford win — LOSS | Brentford -0.5 — LOSS | UNDER 3.0 — LOSS | 1–4 |
| Sassuolo–Parma | Sassuolo win — WIN | Parma +0.5 — LOSS | UNDER 2.5 — LOSS | 4–1 |
| Leverkusen–Frankfurt | Leverkusen win — WIN | Leverkusen -1.5 — WIN | OVER 4.0 — WIN | 4–1 |
| Man City–Hull | Man City win — WIN | Man City -2.5 — LOSS | Conflicting OVER/UNDER 3/3.5 — CONFLICT | 2–1 |
| Sevilla–Racing Santander | Sevilla win — WIN | Racing Santander +1.25 — LOSS | UNDER 3.25 — LOSS | 4–0 |

### Football diagnosis

1. 1X2 is 4/5. The only miss was Brentford home win; Brentford lost 1–4 after the archived match report records a first-half red card. The direction was still wrong at settlement; the red card is match context, not an excuse to erase the miss.
2. Asian handicap is 1/5. Four misses include two favorite handicaps (Brentford -0.5, Man City -2.5), one underdog handicap (Parma +0.5), and one underdog +1.25 (Racing). This is not simply a “favorites versus underdogs” issue. The common failure is insufficiently validated margin-distribution/handicap pricing, with no calibrated cover probabilities.
3. Total has one win, three losses and one conflict. The recorded unders on Brentford–Newcastle, Sassuolo–Parma and Sevilla–Racing all lost; Leverkusen–Frankfurt OVER 4 won. The Man City record contains both “大3/3.5” and “小3/3.5” as competing directions, so it is not scored. Do not choose whichever side fits the result.
4. Leverkusen–Frankfurt was revised from an earlier direction set (Frankfurt +1.5 / UNDER 4) to Leverkusen -1.5 / OVER 4. The final revision is the scored version; retain the superseded version as audit history, not as a second independent match.
5. Model provenance is mixed: these are page-analysis, shadow, provisional Poisson-proxy or corrected-direction records. Only the Sevilla event records a 100,000-run independent-Poisson proxy; it is not the repository's V11 production bivariate-Poisson pipeline. No claim of five production V11 simulations is valid.

## Cross-sample failure themes — hypotheses, not proven causes

- **Totals:** unders were overrepresented among misses across these small samples. The likely audit targets are pace/tempo priors, scoring-rate inputs, lineup/availability uncertainty, game-state tails, and market-line/price comparison. Do not “fix” this by automatically flipping future totals to OVER.
- **Asian handicap:** football cover selections were poor (1/5), while CBA was 2/3 and NBA 1/4. This argues against one shared handicap rule. Each sport needs its own line normalization, margin distribution, and calibration.
- **Direction coupling:** several old analyses risked treating market movement as a directional command. A rise in handicap or total is not itself evidence that the favorite or OVER has value. Evaluate movement, price, and model distribution independently.
- **PASS handling:** PASS must not erase a directional lean from diagnostics. Conversely, a PASS with no explicit side (or a conflict with both sides stated) must not be silently scored as a win or loss.
- **Probability quality:** manual scenario probabilities and proxy simulations are not production probabilities. Hit-rate outcomes alone cannot validate probability calibration; retain Brier/log-loss and market baseline comparisons when probability labels and odds are recoverable.

## Concrete corrective actions to feed into the separate sport pipelines

### NBA
- Audit normalized spread sign against actual historical ATS settlement before fitting.
- Rebuild total distribution using pace × possession efficiency, player availability branches, and empirically estimated variance; specifically investigate the 273-point Boston–Utah outcome relative to the 223.5 line.
- Store all alternate directions, but designate one frozen primary selection per market and record its timestamp/line.

### CBA
- Verify Titan007 raw handicap sign mapping for each event using page labels and settlement fixtures.
- Add blowout-tail and mismatch calibration for large spreads; evaluate spread residuals by line bucket.
- Review total projection residuals and avoid relying on recent scoring averages without pace/possession adjustment.

### Football
- Replace handicap heuristics with a calibrated scoreline/margin distribution; settle Asian quarter-lines with explicit half-win/half-loss/push accounting.
- Recalibrate totals by league and line bucket; evaluate under/over probabilities against market-implied probabilities and closing lines.
- Add an immutable revision chain so Leverkusen and other corrected analyses cannot overwrite or double-count earlier versions.
- Reject conflicting market directions as unresolved conflicts until a single pre-match selection is frozen; preserve the conflict as an audit finding.

## Source records

- NBA: `nba-quant-system-v10/data/training/analysis-feedback-2026-12-18.jsonl` and `nba-quant-system-v10/data/history/prediction-ledger.jsonl`.
- CBA: `cba-quant-system-v10/data/predictions/cba-v11-predictions.jsonl`.
- Football: `football-quant-system-v10/data/events/predictions/F-V11-20261219-3004001-001.json`, `...-2993912-001.json`, `...-3018904-001.json`, `...-3004006-001.json`, `...-3013810-001.json`.
- Daily inventory: `HISTORICAL_AUDIT/2026-12-19_PREDICTION_INVENTORY.md`.

## Result-source verification

- Brentford 1–4 Newcastle: Brentford FC official report and Premier League report.
- Sassuolo 4–1 Parma: match report.
- Leverkusen 4–1 Frankfurt: Bundesliga official report.
- Man City 2–1 Hull: Manchester City official match page and Sky Sports report.
- Sevilla 4–0 Racing Santander: Sevilla FC official highlights description.
- NBA results: recovered from repository feedback, pending independent cross-check.
- CBA results: recorded from user-provided final-scoreboard screenshots.


## Independent result verification and match-context audit (added 2026-12-20)

The recovered scores have now been independently cross-checked against official NBA game pages, the CBA schedule/results table, and same-day football result pages. This replaces the earlier provisional note that NBA scores were conversation-recovered only.

### Verified NBA score and context checks

| Match | Independently verified result | Observable match context relevant to the miss |
|---|---:|---|
| Toronto Raptors–Golden State Warriors | Toronto 115–112 Golden State | NBA official recap confirms Curry returned and scored 19, while Toronto missed Barnes and lost Poeltl at halftime. Warriors started 13–0 down and could not hit the potential tying three. This does not explain away the +1.5 miss; it flags that the prediction's player-availability branches and late-game variance need review. |
| Boston Celtics–Utah Jazz | Boston 144–129 Utah | NBA official recap: Boston made a season-high 28 threes (28/57), Tatum scored 35; Boston had led by as many as 39. The 273-point total explains the UNDER miss via extreme shooting output, but the model's total distribution should have represented upper-tail shooting variance better. Utah +12.5 also failed because the 15-point loss cleared the line by 2.5. |
| Minnesota Timberwolves–Los Angeles Lakers | Lakers 131–116 Minnesota | NBA official game page confirms score and highlights Luka Dončić 42 and Austin Reaves 35. No archived market direction exists, so this remains unscored. |
| Memphis Grizzlies–Houston Rockets | Houston 131–104 Memphis | NBA official recap: Houston led wire-to-wire, reached +32; Memphis shot 41% and committed 21 turnovers that became 34 Houston points. This is a concrete blowout/turnover mismatch the Memphis +4.5 diagnostic failed to anticipate. OVER 222.5 won (235 total). |
| San Antonio Spurs–Chicago Bulls | Chicago 111–107 San Antonio | NBA official page confirms score. Chicago won outright, so +12.5 covered comfortably; total was 218, so OVER 223.5 missed by 5.5. The total miss was not a close-line settlement issue. |

### Verified CBA scores and fixture identity

The CBA result table confirms:
- 福建 83–89 浙江稠州金租
- 广东 103–98 北京控股
- 浙江浙商证券 101–79 四川锦城

The third fixture's “浙江浙商证券” label is the exact home-team label in the official CBA schedule; do not silently rename it to “广厦” in the canonical archive. The 22-point home win explains why 四川 +20.5 missed by 1.5 points. The total was 180, so OVER 173.5 won by 6.5. For 福建–浙江, the actual total was 172, so OVER 175.5 missed by 3.5; the home underdog +7.5 covered because it lost by 6. For 广东–北控, total 201 exceeded 178.5 by 22.5; the Guangdong +5.5 covered because Guangdong lost by 5, while Beijing moneyline lost.

### Verified football event context

- Brentford 1–4 Newcastle: Brentford's official report confirms goalkeeper Caoimhín Kelleher was sent off after Brentford had taken the lead. Newcastle scored three after the break. This is a major in-game state shock relevant to the UNDER 3 and Brentford -0.5 misses; it is context, not grounds to remove either losing pre-match direction.
- Leverkusen 4–1 Frankfurt: Reuters confirms Frankfurt defender Elias Baum was sent off in the 63rd minute; Leverkusen scored three late goals after the dismissal. The OVER 4 selection won with five goals, but this result was materially influenced by the red card and should be tagged as game-state-sensitive.
- Man City 2–1 Hull: contemporary match report confirms City won by one; therefore Man City -2.5 lost. The match had three goals, but the stored total record explicitly contains both OVER and UNDER 3/3.5. At 3 goals, if the frozen line was 3.25, OVER would be half-loss and UNDER half-win; because the original direction is contradictory, retain it as conflict and do not score it.
- Sassuolo 4–1 Parma and Sevilla 4–0 Racing Santander: final scores independently confirmed. Both UNDER selections lost decisively; Parma +0.5 and Racing +1.25 also failed.

### Revised root-cause ranking (evidence-based, not asserted as proven)

1. **Football AH margin calibration is the clearest systematic weakness in this batch:** only Leverkusen -1.5 covered; the other four selections missed. Rebuild team goal-difference distributions and quarter/half-line settlement logic. Do not use 1X2 probability as a substitute for cover probability.
2. **Totals need tail and state sensitivity, not a blanket side flip:** NBA UNDER misses include 227 and 273 points, while another OVER won at 235 and the Spurs–Bulls OVER missed at 218. CBA totals missed on opposite sides across different matches. Football UNDER misses included 5, 5 and 4 goals; two matches featured red cards that materially altered game state. Audit pre-match expected pace/rates, lineup uncertainty, dispersion, and in-play shocks separately.
3. **NBA spread diagnostics require a stronger margin prior and player/turnover matchup features:** Memphis +4.5 lost by 27 amid 21 turnovers and 34 opponent points off turnovers; Utah +12.5 lost by 15; Warriors +1.5 lost by 3; only Chicago +12.5 won. This is not evidence of a single global home/away bias.
4. **CBA large-spread tails need calibration:** Sichuan +20.5 missed by 1.5 points in a 22-point defeat. Preserve exact event team labels and raw line semantics to prevent fixture/handicap parser errors.
5. **Prediction provenance is itself a data-quality failure:** most records are manual/shadow estimates, not production runner outputs. The audit can diagnose those decisions, but cannot honestly label the resulting hit rates as V11 production-model accuracy.

### Cross-check sources

- NBA official game pages: Warriors–Raptors (0022600390), Jazz–Celtics (0022600387), Lakers–Timberwolves (0022600393), Rockets–Grizzlies (0022600391), Bulls–Spurs (0022600395), plus NBA's Dec. 18 results page.
- CBA schedule/result table: Sina CBA results for Dec. 18–19 and CBA official fixture listing for Dec. 19.
- Football final scores: LiveScore / BetExplorer Dec. 19 result pages; Brentford FC official report for the red-card context; Reuters for Frankfurt's dismissal; CNA for Manchester City–Hull.
