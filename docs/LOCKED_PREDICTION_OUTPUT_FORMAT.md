# Locked prediction output contract

This format is mandatory for every NBA, CBA, and football pre-game prediction. Keep the three model pipelines and their training data independent.

## Required visible output

1. **比赛**：赛事、开赛时间、主队 vs 客队。
2. **编号**：one canonical match ID, allocated once per unique fixture:
   - NBA: `NBA-0001`, `NBA-0002`, ...
   - CBA: `CBA-0001`, `CBA-0002`, ...
   - Football: `FOOTBALL-0001`, `FOOTBALL-0002`, ...
3. **胜平负**:
   - Football: exactly one of `主胜` / `客胜` / `平局`.
   - NBA/CBA: exactly one of `主胜` / `客胜`; a final basketball game cannot end in a draw.
4. **让分**: exactly one directional side, named with team and exact line: `主队让分 -x.x` or `客队受让 +x.x` (reverse wording when the market favorite is away). Always preserve the source's home/away line sign and bookmaker label.
5. **大小分**: NBA/CBA only; exactly one of `大分` / `小分`, with the exact total line.
6. **模拟双方得分**: NBA/CBA only; show predicted home score and away score, plus simulated total.
7. **总进球数**: Football only; show predicted home goals, away goals, and total goals. When a football goal-total market line is present, also show the directional `大球` / `小球` selection with its exact line.

## Probability and simulation disclosure

- Show each market's model probability beside its direction.
- Show simulation count and reproducible seed.
- If a market line is absent or cannot be verified from the captured page, write `盘口缺失，方向暂不生成`; never invent a line.
- If page extraction has conflicting home/away or opening/current lines, expose the conflict and do not silently normalize it.
- Every match still receives the model's directional 1X2 lean. Label low confidence honestly; do not hide the direction behind PASS.
- Model status must remain `CANDIDATE` until that sport and market pass chronological out-of-sample validation, calibration, and market-baseline checks. A directional forecast is not a claim of betting edge.

## Canonical numbering and revision rules

- Allocate IDs independently by sport, monotonically from the highest existing canonical record ID plus one.
- One unique fixture gets one canonical ID, containing all markets and the model output for that forecast. Do not allocate separate IDs for 1X2, handicap, and totals, or for different bookmakers' rows.
- A repeated capture or corrected pre-match analysis for the same provider event ID appends a revision to the same canonical fixture record. Never overwrite the original forecast.
- A genuinely different fixture gets a new ID. Keep the provider event ID, source URL, capture timestamp, and kickoff as deduplication evidence.
- Preserve legacy IDs as aliases/mappings; do not silently renumber historical records.
- Numbering is based on the canonical match-record store, not the legacy prediction-library source-row index. The legacy index can contain multiple bookmaker rows, revisions, and shadow records for one match.

## Fixed display template

### [CANONICAL_ID] [赛事] — [主队] vs [客队]

- 胜平负：[主胜 / 客胜 / 平局]（概率：xx%）
- 让分：[明确球队 + 让分/受让 + 精确盘口]（概率：xx%）
- 大小分：[大分 / 小分 + 精确盘口]（NBA/CBA；概率：xx%）
- 模拟双方得分：[主队 xx : xx 客队]；模拟总分：[xxx]（NBA/CBA）
- 总进球数：[主队 x : x 客队]；预测总进球：[x.x]（足球）
- 足球大小球：[大球 / 小球 + 精确盘口]（盘口已核验时）
- 模拟次数：[n]；随机种子：[seed]
- 模型版本：[version]；状态：[CANDIDATE / VALIDATED]
- 页面核验：[通过 / 部分缺失 / 存在冲突]
- 归档：[canonical ID + record path]
