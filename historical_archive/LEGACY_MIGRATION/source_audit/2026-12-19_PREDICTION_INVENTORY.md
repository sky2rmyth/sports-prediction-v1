# Complete 2026-12-19 prediction and match inventory

Audit date: 2026-12-20  
Canonical repository: `sky2rmyth/nba999`  
Canonical branch: `main`

> This document supersedes the earlier incomplete inventory. The previous claim that no NBA prediction records existed for 2026-12-19 was wrong: the NBA V11 files use UUID filenames and were missed by date-in-filename searching.

## Scope and search method

The inventory was reconstructed by examining the canonical `main` tree, relevant V10/V11 independent branches, V11 integrated and maintenance branches, the NBA/CBA/football prediction directories, page-capture directories, daily ledgers, feedback files, legacy archives, and GitHub Actions run/artifact metadata.

Relevant branches checked:
- `v10/nba-independent`
- `v10/cba-independent`
- `v10/football-independent`
- `v11/nba-experiments`
- `v11/cba-experiments`
- `v11/football-experiments`
- `v11/integrated`
- `maintenance/canonical-main-workflows`

The inventory separates:
1. prediction/capture timestamp (when the analysis was recorded),
2. scheduled match time (when the game was due to start),
3. game date (which may be the next local calendar day),
4. legacy V10 records captured the previous day.

A bookmaker-specific market row is not a separate match. Duplicate revisions and provider-specific rows are counted as records, not as additional fixtures. PASS/NO_BET/SHADOW does not erase an explicitly stored direction.

## A. Records captured/predicted on 2026-12-19

<text>Unique fixtures found: NBA 4; CBA 3; Football 10 (9 event-level V11 fixtures plus one separate shadow archive).</text>

### NBA — 4 fixtures, 180 UUID prediction files

Source folders:
- `nba-quant-system-v10/data/page-captures/`
- `nba-quant-system-v10/data/events/predictions/`

The NBA prediction directory contains 186 files: six legacy named V10 files and 180 UUID-named V11 files. The 180 UUID files were individually read and grouped by fixture. They represent four games and multiple bookmaker/market rows, not 180 games.

| Fixture | Page/event ID | Captured | Scheduled tipoff | Recorded directional candidates |
|---|---:|---|---|---|
| Denver Nuggets vs Los Angeles Lakers | 729036 | Dec 19 21:23 +08 | Dec 20 10:00 +08 | Moneyline AWAY (Lakers); spread HOME (Denver home-underdog side; raw sign still unverified); total UNDER. Spread rows range about HOME +2.5 to +5.5; totals about 230.5–234.0. |
| Dallas Mavericks vs Chicago Bulls | 729035 | Dec 19 21:23 +08 | Dec 20 09:00 +08 | Moneyline HOME (Dallas); spread AWAY (Chicago); total UNDER. Spread rows about AWAY -5.5 to -7.5; totals about 227.5–229.0. |
| Charlotte Hornets vs Portland Trail Blazers | 728438 | Dec 19 22:35 +08 | Dec 20 07:00 +08 | Moneyline HOME (Charlotte); spread AWAY (Portland); total OVER. Spread rows about AWAY -3.5 to -5.5; totals about 208.5–213.5. |
| Atlanta Hawks vs Orlando Magic | 728439 | Dec 19 22:45 +08 | Dec 20 08:00 +08 | Moneyline HOME (Atlanta); spread AWAY (Orlando); totals mostly OVER, but some bookmaker-specific rows select UNDER. Preserve the total-direction disagreement. Spread rows about AWAY -4.5; totals about 215.5–219.5. |

Important NBA caveats:
- The UUID records use `NBA-V11-RIDGE-ELO-EXPERIMENTAL` and carry NO_BET / BASELINE_HOLD gating. Their diagnostic directions still belong in post-match review.
- Moneyline candidates are score-derived; the page capture says there is no official moneyline price in the main table.
- Spread direction mapping is explicitly provisional/unverified in the records. Do not treat the signed line as independently validated.
- The 180 files are bookmaker/market records for the four fixtures above. Do not count each row as a separate match.
- Exact files include `prediction_*.json` under `nba-quant-system-v10/data/events/predictions/`; the four corresponding snapshots are `729036.json`, `729035.json`, `728438.json`, and `728439.json`.

### CBA — 3 fixtures

Source: `cba-quant-system-v10/data/predictions/cba-v11-predictions.jsonl`; matching result/error feedback is in `data/training/error-analysis-2026-12-19.jsonl` and `two-day-feedback-2026-12-18_19.jsonl`.

| Event | Fixture | Captured / scheduled | Recorded directions | Final score already stored |
|---|---|---|---|---:|
| 743767 | 福建晋江文旅 vs 浙江稠州金租 | Dec 19 16:00 / 19:35 +08 | 浙江胜；福建 +7.5；大175.5 | 83–89 |
| 743768 | 浙江浙商证券 vs 四川锦城 | Dec 19 16:00 / 19:35 +08 | 浙江胜；四川 +20.5；大173.5 | 101–79 |
| 743769 | 广东东阳光 vs 北京控股 | Dec 19 19:00 / 19:35 +08 | 北控胜；广东 +5.5；小178.5 | 103–98 |

CBA caveats:
- Only three 2026-12-19 event predictions are present in the V11 prediction JSONL. The previously mentioned six-game slate is not fully represented here; the other three have not been found in this canonical prediction file.
- These are manual/shadow/research estimates, not confirmed production runner outputs or calibrated probabilities.
- Event 743767 raw handicap sign remains a parser audit item. Keep raw source sign and selected side together.
- The six CBA feedback games in `two-day-feedback-2026-12-18_19.jsonl` dated Dec 18 are not additional Dec 19 predictions.

### Football — 10 unique fixtures represented in Dec 19 capture/analysis records

#### Five named V11 event records for games scheduled on Dec 19

Source folder: `football-quant-system-v10/data/events/predictions/`

| Prediction ID | Fixture | Scheduled time (+08) | Recorded directions |
|---|---|---:|---|
| F-V11-20261219-3004001-001 | 布伦特福德 vs 纽卡斯尔 | Dec 19 20:30 | 布伦特福德胜；布伦特福德 -0.5；小3 |
| F-V11-20261219-2993912-001 | 萨索洛 vs 帕尔马 | Dec 19 22:00 | 萨索洛胜；帕尔马 +0.5；小2.5 |
| F-V11-20261219-3018904-001 | 勒沃库森 vs 法兰克福 | Dec 19 22:30 | 勒沃库森胜；勒沃库森 -1.5；大4 |
| F-V11-20261219-3004006-001 | 曼城 vs 赫尔城 | Dec 19 23:00 | 曼城胜；曼城 -2.5（PASS但方向仍保留）；大小3/3.5同时出现大/小冲突 |
| F-V11-20261219-3013810-001 | 塞维利亚 vs 桑坦德 | Dec 19 21:00 | 塞维利亚胜；桑坦德 +1.25（PASS）；小3.25（PASS） |

These five files are page-analysis/shadow/proxy records with mixed provenance; they must not be described as five verified production V11 executions.

#### Four additional fixtures captured Dec 19 for games scheduled early Dec 20

The folder `football-quant-system-v10/data/page-captures/2026-12-19/` contains these additional page snapshots. The V11 prediction directory contains 82 UUID-named 1X2 records across these four fixtures (30 + 30 + 13 + 9). These are provider-specific rows, not 82 independent matches. No corresponding AH/total direction record was found in this group.

| Fixture | Event ID | Captured | Scheduled time (+08) | 1X2 directions represented in UUID files |
|---|---:|---|---:|---|
| AC Milan vs Como 1907 | 2993905 | Dec 19 21:59 | Dec 20 01:00 | AWAY (Como) in all 30 records |
| RB Leipzig vs Borussia Dortmund | 3018909 | Dec 19 22:14 | Dec 20 01:30 | AWAY (Dortmund) in all 30 records |
| AS Roma vs Juventus FC | 2993906 | Dec 19 22:30 | Dec 20 03:45 | AWAY (Juventus) in 7; DRAW in 6 |
| FC Barcelona vs Real Sociedad | 3013806 | Dec 19 21:47 | Dec 20 04:00 | HOME (Barcelona) in 4; DRAW in 3; AWAY (Real Sociedad) in 2 |

These UUID records use the V11 time-decayed bivariate-Poisson family, but the recommendation gate remains `DIRECTIONAL_LEAN_ONLY` because market calibration is not promoted. Keep provider-level disagreements; do not collapse Roma or Barcelona into one false consensus.

#### One separate legacy shadow archive

- `data/archive/football/FB-00000005.md`: Leeds United vs Fulham, Premier League, scheduled Dec 19 23:00 +08, captured Dec 19 21:53.
- Stored directions: Leeds win; Leeds -0.5; UNDER 2.25.
- This is a V11 shadow experimental markdown archive; no production inference or Monte Carlo run was executed. It is a real directional record and belongs in the review inventory, but it is not one of the five named JSON event records above.

## B. Games scheduled on Dec 19 but captured/predicted on Dec 18 (separate prior-day capture set)

These are not Dec 19 capture-time predictions. They are listed here so they are not lost when the user asks for all games played on Dec 19.

### NBA — 5 fixtures from Dec 18 capture/feedback

Source: `nba-quant-system-v10/data/training/analysis-feedback-2026-12-18.jsonl`, `data/archive/nba/predictions.jsonl`, `nba-quant-system-v10/data/page-captures/`.

- Toronto Raptors vs Golden State Warriors
- Boston Celtics vs Utah Jazz
- Minnesota Timberwolves vs Los Angeles Lakers
- Memphis Grizzlies vs Houston Rockets
- San Antonio Spurs vs Chicago Bulls

Minnesota–Lakers has no explicit direction in the recovered feedback. The other four have diagnostic directions. All five must remain labelled Dec 18 capture / Dec 19 scheduled game, not Dec 19 capture.

### Football — four V10 fixtures from Dec 18 capture

Source: `football-quant-system-v10/data/events/predictions/` and `football-quant-system-v10/data/history/prediction-ledger.jsonl`.

- 弗洛西诺尼 vs 拉齐奥 — event 2993909 (two revisions; preserve both)
- 特尔斯达 vs 威廉二世 — event 2996249
- 拜仁慕尼黑 vs 不莱梅 — event 3018905
- 科特布斯 vs 荷尔斯泰因 — event 3019228

These are V10-era records captured Dec 18 for Dec 19 fixtures; do not merge them into the Dec 19 V11 capture count.

## C. Branch, workflow, and artifact reconciliation

- The V11 NBA branch contains 186 prediction files: six named legacy V10 files plus 180 UUID records. The 180 UUID files were read and resolve to the four Dec 19-captured NBA fixtures above.
- The V11 football branch contains 370 event prediction files. The Dec 19 V11 search resolves to five named event records plus 82 UUID 1X2 records for the four Dec 20 fixtures above; Leeds–Fulham is separately stored as `FB-00000005.md`.
- The V11 CBA branch contains the CBA V11 prediction JSONL with three Dec 19 records.
- The integrated and maintenance branches contain the same relevant sport prediction paths; do not count branch copies as additional games.
- GitHub Actions metadata includes NBA, CBA and Football V11 page-capture prediction runs on Dec 19. Some runner attempts failed and some succeeded on experiment branches. The inspected prediction-run endpoints had no separate run-specific artifacts; the committed event JSON/page-capture files are the recovered match records. A workflow success is not proof that every record is production-calibrated.

## D. Correct interpretation

For the Dec 19 capture/analysis set, the current recovered unique-match inventory is:
- NBA: 4
- CBA: 3
- Football: 10 (five named V11 event records, four next-day 1X2 fixtures, one Leeds–Fulham shadow archive)
- Total: 17 unique fixtures

For games scheduled on Dec 19 but captured Dec 18, separately add:
- NBA: 5
- Football: 4
- CBA: Dec 18 feedback has six results, but not six Dec 19 predictions.

These are inventory counts, not hit rates. All explicit directions remain eligible for later diagnostic review regardless of PASS/NO_BET/SHADOW status. Do not infer a direction where none was recorded, and do not count bookmaker-specific files or revisions as independent matches.
