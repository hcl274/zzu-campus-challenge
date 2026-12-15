# outline-schema — outline.json 完整结构与逐页写法

`deliver` 只读 `outline.json`；本文是 Step 4（写 outline）的完整规范。SKILL.md §2 是压缩版。

## 1. 顶层结构

```json
{
  "deck_meta": {"title": "论文标题", "audience": "答辩", "language": "zh",
                "slide_cap": 10, "template": null},
  "slides": [ { "role": "...", "layout": "...", "claim": "...", "subtitle": "...",
                "bullets": ["..."], "notes": "...",
                "evidence": [{"claim": "...", "quote": "原文逐字",
                              "source": {"file": "paper.pdf", "locator": "Table 1"}}],
                "chart": {...}, "figure": {...}, "image": "fig1.png", "table": [[...]] } ],
  "evidence": []
}
```

- `role` 取值：`title / background / gap / setup / method / results / ablation / discussion /
  limitation / conclusion`。`page_plan_summary` 与 `page_audit` 的「论文主线」判定都用它。
- `layout` 写模板里的版式名（见 `work/template-map.json`）；写错会自动回退到内容版式并记 warning。
- `deck_meta.slide_cap` 只是备忘；实际页数以 `task.md` 解析结果为准（`auto-outline.json` 已排好）。

## 2. 逐页写法（内容纪律）

**claim（标题）= 可证伪的结论句**
- ≤40 字，最好含数字与对照（「Ours 在 ScienceQA 上 F1 达 81.9，超过 Atlas 3.6 分」）。
- 禁止「结果」「方法」「讨论」这类话题标签：`generic_title` 会被检出（warn）。
- 标题页用 `claim` 写论文一句话贡献，另给 `subtitle`：作者 · 期刊 · 年份。

**bullets = 证据，不是摘要**
- 每页 ≤5 条，每条 ≤40 字；每条末尾挂出处标注 `[Table 1]` / `[Fig. 2]` / `[§3.2]`。
- 表格页的 bullets 只做解读（谁高谁低、差多少），不复述整张表。
- 每页文字总量 ≤420 字符；放不下就删次要 bullets，**不缩字号**（正文 ≥14pt）。

**notes（讲稿）= 三段式，40–600 字**
1. 承上：一句话从上一页过渡（「方法页的两阶段门控，换来本页的精度收益」）。
2. 强调：本页主张 + 证据强度 + 关键数字**逐字**复述（不改写、不取整）。
3. 预判：一个可能被追问的问题及应对（「长文档上是否成立？→ 下一页分组结果」）。
- 不得复述页面文字（`notes_duplicate_page` 会检出，阈值 0.8）。
- 标题页写开场 30 秒（问题是什么、为什么重要、贡献一句话）；结论页复述「问题-方法-结果-限制」。

**evidence = 逐字引文 + 定位**
- 每页 ≥1 条（标题页可空）；`quote` 必须逐字来自原文（换行/空白差异可容忍，改写、取整、
  单位换算不可）；`source.locator` 用 `Fig.N` / `Table N` / `§X.Y` / `p.N`。
- 带数字的事实必须有 quote：数字校验会判定 `bound`（在本页 quote 内）/ `grounded_elsewhere`
  （在语料里但不在本页 quote）/ `rounded`（取整等价）/ `fabricated`（全语料找不到，fail）。

## 3. 图表三态（红线）

| 态 | 写法 | 适用 |
|---|---|---|
| ① 重绘 | `"chart": {"kind":"column","categories":[...],"series":[{"name":"F1","values":[...]}],"source_note":"Table 1"}` | 论文给了数据表/可读数值；values 必须与原文逐字一致 |
| ② 引原图 | `"figure": {"mode":"cite-original","ref":"Fig. 2","locator":"Fig. 2 p.3","caption":"..."}` | 论文已渲染的实验图/机制图；材料目录有同名原图（`figure2-*.png`）会自动嵌入 |
| ③ 不配图 | 不写 chart/figure/image，notes 写「原文未给出」 | 读不到图或没有数据 |

- **禁止**：假数据曲线、占位图、把示意图当实验结果、从位图猜读数值。
- `image` 只插材料里真实存在的图片文件（相对/绝对路径均可）。
- 原生图表会做 `chart_data_mismatch` 检查（cache 与内嵌 workbook 必须一致，不一致即 fail）。

## 4. 页序与页数

- 按论文**贡献**排：问题 → 方法 → 结果 → 限制/结论；不按章节搬运。
- 页数超限：先砍方法细节页，**不砍结果页与限制页**，取舍写进 notes 或 changelog。
- `role_sequence` 已按页数生成标准叙事序（8 页 = 标题/背景/缺口/方法/结果/消融/讨论/结论）。

## 5. 受众矩阵（决定保留什么、压缩什么）

| 受众 | 保留 | 压缩 | notes 侧重 |
|---|---|---|---|
| 导师/组会 | 方法细节、进度、数据口径 | 背景铺垫 | 下一步计划与风险 |
| 评审/答辩 | 创新点、证据强度、限制 | 实现细节 | 预判追问 + 备用页 |
| 跨领域听众 | 直觉解释、类比、结论 | 公式与内部机制 | 术语白话解释 |
| 同行 | 与 SOTA 对比、消融 | 通识背景 | 可复现细节 |

## 6. 结论强度与证据一致

- 有原文数据才写「达到 / 提升 X%」；只有趋势写「表明 / 观察到」；原文自述局限才写「待验证 / 未覆盖」。
- 不要为任何受众加强语气；数字、单位、图号永不改。
- 交叉页引用要写清比较对象、条件与口径（「在 ScienceQA test 上，Table 1」）。
