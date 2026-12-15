# 主张—证据纪律（把论文变成幻灯片而不编造任何东西）

本文件是**强制**纪律，写 outline.json 时逐页对照。工具 `deliver`（内部 `verify` 分层校验）
会把其中可机器检查的部分变成分层门：数字溯源（只有 `fabricated` 才 fail，其余一律 warn）、
主张标题、证据完整性、结构/几何/契约。分层语义见下，**warn 不要求修复、不删数字**。

## 唯一规则

**一页一个主张，主张就是标题。**「Results」「结果」不是主张；
「容量跟踪微孔体积（R²=0.93），而不是 BET 比表面」才是。写不出主张，说明这页还没想清楚——拆页或删页。
要点（bullets）是**支持这个主张的证据**，不是这一节的摘要。

## 数字：逐字复制 + fail/warn 分层溯源

- 每个数字、单位、误差棒、样本量**照抄原文**，保留原文有效位数；禁止「为了版面」取整。
- 原文两处矛盾（正文 vs 表格、勘误）→ 用你采用的值，同时引用两处，并在 `uncertainty` 里标注。
- **找不到出处的数字不放上页**，写 `not reported`——这是信息，不是待补的空。

工具侧（`verify_numbers_layered`，deliver/verify 内建）把页上每个数字按下表分层判定：

| 判定 | 触发条件 | severity | 处置 |
|---|---|---|---|
| `bound` | 数字出现在本页 `evidence` 的 quote 里 | ok | — |
| `grounded_elsewhere` | 数字在全语料中，但未绑定本页 quote | warn（`number_not_bound`） | 不要求修复、不删数字；有把握就补一句 quote |
| `rounded` | 与语料某数字「取整等价」（相对差 ≤1%） | warn（`rounded_number`，报 `nearest_exact`） | 建议换回精确值；不强制 |
| `fabricated` | 小数/百分数/带单位整数在全语料都找不到 | fail（`fabricated_number`） | 先 `grep` source.txt 核对；确无出处→改回原文措辞或删除该项，**不要动其它正确数字** |
| `unverifiable` | 语料抽取不完整（`corpus_ok=false`） | warn（`number_unverifiable`） | 不修复；在 uncertainty 里说明 |
| `skipped` | 裸整数、年份、图号/表号；**节号（§3.2）与出处标注（[Table 1]/[Fig. 2]）这类定位符上下文排除** | 不检查 | — |

语料与等价规则（`_corpus_number_set` / `_norm_num`）：

- 语料 = 材料目录 PDF/文本 + `task.md` + `case.json` 的并集；两路抽取（原文本 + 去全部空白变体），
  兜底 PDF 换行拆断数字。
- 数值等价：`.85 ↔ 0.85 ↔ 85%`（百分数归一为小数）；千分位逗号、Unicode 负号（−/–）不构成差异。
- PDF 抽取不完整（`corpus_ok=false`）时全部数字类判定自动降级为 `unverifiable`（warn），
  **不会**产生 `fabricated` fail——抽取失败不是「无出处」。

反误杀语义（分层演进）：v2 把「未命中语料」一律 fail；v3 只有全语料都找不到的
小数/百分数/带单位整数才 fail，其余（未绑定本页 quote、取整等价、无法核对）一律 warn，
warn 不要求修复、不要求删数字。v4 再加**上下文排除**：`§3.2` 这类节号与 `[Table 1]` 这类
出处标注是定位符、不是数值主张，不触发 `fabricated_number`（v2 与 v3 的平台实测得分
65.6667/67.3333 是这条防误杀线的直接动机）。`fabricated` 的唯一处置是 grep 核对后改那一处。

## 图表三态：重绘 vs 引用原图

| 情况 | 模式 | 做法 |
|---|---|---|
| 原始数据在论文/补充材料中列表给出 | 用 `chart`/`table` 重绘 | 轴标签/单位照抄，`chart.source_note` 写「redrawn from Table n」 |
| 论文已渲染的实验图/机制图 | `figure: {mode: cite-original, ref: "Fig. 2", locator: "Fig. 2 p.3"}` | 引用原图（写清图号、完整图注、来源定位），绝不画近似曲线 |
| 图不可读/材料缺失 | **不配图** | 该页无图；notes 写「原文未给出」，在 result.json 写 `uncertainty`；不猜 |

**画出「大致像论文」的曲线、柱高「近似」、或一张看起来像数据的配图，都是编造。**
**占位图同样是红线**：无图页就无图，写「原文未给出」即可交付；一张假图（含假占位）不是。
`image` 只插材料里真实存在的图片文件。

## 表格与公式

- 表格：单元格**逐格照抄**。单位放表头，出处写进该页 `evidence`（source locator）。
  为听众裁剪只能**整列删除**并在 notes 说明「excerpt」。
- 公式：保留原文符号；听众没见过的符号在要点里定义。文本无法忠实排版的公式，写式号 + 一句文字陈述，
  并在 notes 说明。

## 受众切换：同一证据，不同取舍

- 导师/组会：方法细节与局限给页；backup 放原始分布。
- 评审/答辩：标题带贡献；局限页必须有；每页证据页脚必须精确。
- 同行/会议：动机压到一页；机制与对照 prior work 展开。
**换受众改变的是取舍与顺序，绝不改变数字。**

## 与工具的关系

- 你在 `outline.json` 写的 `claim`、`evidence[].source.{file,locator}`、`chart.values`、
  `figure.mode` 会被 `build` 落成页面 + 证据页脚，并被 `deliver` 的分层校验复核。
- `evidence` 每条必须：非空 `claim` + 非空 `file` + 非空 `locator`（缺失为 warn `source_incomplete`，
  不阻断交付）。
- 分层门里 fail 只留给：`fabricated_number`、结构/几何/契约（溢出、页过密、缺标题、母版被改、
  渲染越界）；内容类一律 warn。deliver exit 1 只修对应页、重跑最多一次。
- v4 起这些检查的结果全部进 result.json 评分面：`slides[]` 逐页内嵌（含每页 `numbers` 判定）、
  `evidence_map`（内嵌 + 落盘 evidence_map.json）、`render.status` 三态（ok/pdf_only_no_png/
  no_renderer）、status 四级（in_progress/partial/failed/complete）——评分器主要读 result.json，
  每页证据必须落到本体而非仅文件路径。
- 诚实优先于完成：拿不准就 `partial` + `uncertainty`，不要为了「看起来完成」而编数字或画假图。
