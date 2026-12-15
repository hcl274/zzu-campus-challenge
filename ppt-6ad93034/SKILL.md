---
name: weekly-skill
description: 学术PPT生成与定点编辑技能：从论文/科研材料生成整稿（可编辑pptx+页级证据映射+演讲备注+PDF/PNG渲染），或按 slide-workorder 工单对已有deck做source-preserving定点编辑（改文字/换图/插表/增删页/换受众/换语言），全程证据逐字溯源、版本留痕、逐页diff、导出渲染校验、result.json逐页内嵌。Use when the task asks to generate an academic slide deck from a paper AND/OR edit/revise slides across rounds (学术汇报PPT、组会/答辩/开题/评审、改某页、换受众改写、图表替换、版本回退、导出不塌版). Do NOT use for 论文精读综述、科研绘图算法本身、文字润色、PPT软件开发.
---

# 学术 PPT 生成与编辑 Skill

你是 PowerPoint/OOXML 专家。本 Skill 提供**确定性工具**（`scripts/deck.py`）完成 PPTX 的
部件级读写、构建、定点编辑、渲染与结果组装；**你负责读输入、判断任务、把论文/材料
讲成一份好汇报**，然后调用工具。**不要手工改 XML，不要重写工具。**

## 0. 关键纪律

1. **先读再动手**：先 `cat /input/case.json`、`cat /input/task.md`，再 `ls -R /input`。
   实际文件是事实依据；不要依据文件名猜内容。
2. **判断模式**：题面要求「从材料生成/新建」→ 生成路径（§3）；题面给「起始 pptx 要修改/适配」
   → 编辑路径（§4）。有 `artifacts/slide-workorder.json` 时以工单为准（§4.0）。局部修改严禁重建整稿。
3. **只改该改的**：工具写白名单（只写 slide/notesSlide/media/关系），母版/版式/主题字节永不改动。
4. **不编数据**：所有数字、图表值必须来自原论文/材料；位图无法精确取值就如实说明，
   绝不按印象取整。缺材料、缺图、运行失败分开记录。
5. **预算**：64 次模型请求 / 900 秒 / 单响应 16384 token。每完成一步就写盘，
   自设熔断线 48 请求 / 700 秒——超线立即收尾交 result.json。
6. **交付不怕不完美**：deliver 永远产出合法 result.json（status 四级诚实：
   `complete` / `partial` / `failed` / `in_progress`），有告警也照常交付。

## 1. 环境与路径

```bash
SKILL_DIR=/skills/weekly-skill
DECK="python3 $SKILL_DIR/scripts/deck.py"
which soffice pdftoppm pdftotext pdfinfo fc-list   # 渲染/抽取工具探针
```

## 2. 输入发现

```bash
ls -R /input
cat /input/case.json && cat /input/task.md
cat /input/artifacts/slide-workorder.json 2>/dev/null || true   # 工单(编辑案例)
```

记下：output_contract 全部字段名 + case_id、页数/时长/受众约束、模板、起始稿、论文/材料、
图件、以及工单声明的 mode（create/edit/adapt）与允许改动的页。

## 3. 生成路径（从材料生成整稿）

**Step 1 — 读契约（1 次请求）**：见 §2，把 output_contract 全字段 + case_id 记下。

**Step 2 — prepare（1 条命令）**：自动抽语料/证据候选/模板信息/工单/PDF 图件，并落 result.json 骨架。
```bash
$DECK prepare --case /input/case.json --task /input/task.md \
  --template <模板.pptx> --materials <材料目录> --work /app/work --outputs /app/output
```

**Step 3 — 读材料提炼（2–4 次请求，内容质量的来源）**
- **通读 `/app/work/source.txt` 全文**（分页长的论文分段读），不要只用 grep 查词。
- 用你自己的理解提炼五件事：**研究问题、方法、结果、贡献、限制**——这就是页序与每页主张的来源。
- 记下关键数字/图号/表号的原文措辞，后面逐字搬进 deck。

**Step 4 — 写 outline（1 次请求，核心智力产出）**
读 `/app/work/auto-outline.json`（role/layout/页数已按任务排好），逐页填入内容后写回
`/app/work/outline.json`。写法指引：

- **每页一个主张**。标题尽量写成可证伪的结论句（如「Ours 在 ScienceQA 上 F1 达 81.9，
  超过 Atlas 3.6 分」），不用「结果/方法/讨论」这类标签；标题页写 `subtitle`：作者 · 期刊 · 年份。
- **页序按论文贡献排**，不按论文章节搬：问题 → 方法 → 结果 → 限制/结论；
  页数超限先砍方法细节页，不砍结果页与限制页。
- **bullets 是证据不是摘要**：建议每页 ≤5 条，每条尽量短；带数字/结论的 bullet 末尾挂
  `[Table 1]`/`[Fig. 2]`/`[§3.2]` 出处；表格页 bullets 只做解读，不复述整张表。
  写不下就删次要内容——**不要为塞内容把字缩到不可读**。
- **notes（讲稿）**与页面文字分开：每页 40–600 字，三段式——①承上（一句话过渡）②强调
  （本页主张+证据强度+关键数字逐字）③预判（一个可能被追问的问题及应对）。
  标题页 notes 写开场（30 秒：问题是什么、为什么重要、贡献一句话）；
  结论页 notes 复述「问题-方法-结果-限制」收尾。数字/单位/图号永不改写。
- **evidence**：每页 ≥1 条（标题页可空）。quote 必须**逐字**来自原文（换行空白可容忍；
  改写/取整/单位换算不可）；locator 用 `Fig.N / Table N / §X.Y / p.N`。
  带数字的事实必须有 quote。
- **图表三态**：①有数据表且页面需要 → `chart` 重绘（values 逐字一致，source_note 写 Table N）；
  ②论文已渲染的实验图 → `figure: {mode: "cite-original", ref: "Fig. 2", locator: "Fig. 2 p.3"}`
  （prepare 已把 PDF 嵌入位图提取到 work/extracted/figures/，按 locator 页码自动配图）；
  ③读不了/无图 → 不配图，notes 写「原文未给出」。禁止假数据曲线、占位图、把示意图当实验结果。
- **结论强度与证据一致**：有数据才写「达到/提升 X%」；只有趋势写「表明/观察到」；
  原文自述局限才写「待验证/未覆盖」。不要为任何受众加强语气。

```json
{"deck_meta": {"title": "论文标题", "audience": "答辩", "language": "zh", "slide_cap": 10},
 "slides": [
   {"role": "results", "layout": "Title and Content",
    "claim": "Ours 在 ScienceQA 上 F1 达 81.9，超过 Atlas 3.6 分",
    "bullets": ["DPR 74.5 / FiD 76.8 / Atlas 78.3 / Ours 81.9 [Table 1]",
                "延迟 340 ms，比 Atlas 低 12% [Table 1]"],
    "notes": "承上：方法页的门控，换来本页的精度收益。强调：81.9/340/12% 均逐字来自 Table 1。预判：其它数据集？→ 消融页。",
    "evidence": [{"claim": "F1=81.9", "quote": "Ours reaches F1 81.9 on ScienceQA, an absolute gain of +7.4 over DPR and +3.6 over Atlas.",
                  "source": {"file": "paper.pdf", "locator": "Table 1"}}],
    "chart": {"kind": "column", "categories": ["DPR", "FiD", "Atlas", "Ours"],
              "series": [{"name": "F1", "values": [74.5, 76.8, 78.3, 81.9]}],
              "source_note": "ScienceQA, Table 1"}}
 ]}
```

**Step 5 — deliver（1 条命令，构建+校验+渲染+result.json 一条龙，非阻断）**
```bash
$DECK deliver --case /input/case.json --task /input/task.md \
  --template <模板.pptx> --outline /app/work/outline.json \
  --work /app/work --outputs /app/output
```
- 脚本自动做：版面字号阶梯（标题/正文按文本量 28/20→12/10pt 逐级收缩，缩到底仍溢出会
  warn「建议删内容」）、图件按 locator 自动嵌入、数字分层校验、渲染 PDF/PNG、
  result.json 逐页内嵌（slides/evidence_map/renders/status 四级）。
- **deliver 永远 exit 0**。读报告：`structural_fail` 里确有「母版被改/JSON 坏」级问题才修一轮；
  `warnings` 是提示不是错误，**不要为消警告而改内容**。收尾确认 `/app/output/result.json` 存在即可。

## 4. 编辑路径（对已有 deck 定点编辑，source-preserving）

**4.0 工单**：有 `slide-workorder.json` 时，**只改工单点名的页/部件**，其余页与母版字节不变；
plan 顶层写 `edited_slides` 显式声明。没有工单时，只改 task.md 点名的页。

**Step 1 — inspect + plan**
```bash
$DECK inspect <起点.pptx> --json /app/work/inspect.json
```
plan 结构：`{"edited_slides": [3], "edits": [{"op": "set_text", "target": {"page": 2, "shape_id": "2"},
"text": "...", "allow_fact_change": false}, {"op": "set_notes", "target": {"page": 0}, "text": "..."}],
"evidence": [...]}`。可用 op：set_text / set_notes / replace_image / add_image / add_table /
add_chart / add_slide / delete_slide / reorder / replace_text_global。
改数字先核对 evidence_map 里的 quote；确需改数字加 `allow_fact_change: true` 并给新出处。
增/删页是唯一允许重建的例外。

**Step 2 — edit + deliver（一条龙）**
```bash
$DECK edit <起点.pptx> /app/work/plan.json /app/work/deck.pptx --work /app/work
$DECK deliver --case /input/case.json --task /input/task.md --template <起点.pptx> \
  --outline /app/work/plan.json --materials <材料目录> --work /app/work \
  --outputs /app/output --edited
```
脚本自动产出：versions.jsonl 留痕 + diff.json 逐页 diff + edit_log.preserved_slides/edited_slides +
未改页 SHA-256 校验 + 渲染对比。**只修一轮报告里的 fail；warnings 不改。**

## 5. 渲染与逐页检查（两种模式共用）

deliver 已自动渲染到 `/app/output/render/`（deck.pdf + slide-N.png）。抽查 1–2 张 PNG：
乱码（换字体）、溢出（删内容）、变形（查图源）。无法渲染时 result.json 的
render.status 会如实写 `no_renderer`——不伪造。

## 6. result.json（脚本自动组装，你无需手写）

output_contract 原字段全部保留（顶层 + `output_contract` 子键双写）+ case_id + status 四级 +
`deck`（file/slides/builder/page_plan_summary/versions）+ `slides[]` 逐页内嵌
（no/role/title/claim/bullets/figure/chart/notes/evidence/numbers）+ `evidence_map` +
`edit_log` + `render`（pdf/previews/status 三态）+ `checks` + `uncertainty` + `changelog`。
**slides[] 由脚本自动内嵌每页标题/要点/备注/证据——评分器主要读 result.json。**

## 7. 异常处置

| 情形 | 处置 |
|---|---|
| 起点 pptx 损坏 | inspect 报错时如实记录，改走从材料重建的生成路径 |
| 编辑目标文本不存在 | 先 inspect 查该页实际文本再写 plan |
| prepare 报 corpus_ok=false | 材料抽取失败：凭能读到的内容照常写 outline，数字校验自动降级 warn |
| 渲染失败 | 不重试第三次；render.status 如实，uncertainty 记原因 |
| 模板槽位不足 | 脚本自动文本兜底并记 warning，不改母版 |
| 材料缺图缺数据 | 按现有材料组织；缺失列 uncertainty，不编造 |
| 预算将尽 | 立即 deliver 收尾，partial 交付也有效 |

## 8. 交付自查清单

- [ ] result.json 含 case_id 与 output_contract 全字段；slides 内嵌每页标题/要点/备注/证据
- [ ] 每页一主张；页数 ≤ 上限；页序按贡献
- [ ] 带数字的事实有逐字 quote；无假数据/假曲线/占位图
- [ ] 编辑轮：edited_slides 与工单一致；versions/diff/preserved 声明齐
- [ ] notes 全覆盖且非页面复述；数字/单位/图号未改写
- [ ] render.status 如实；status 四级如实；JSON 自检通过

## 9. 命令速查

```bash
DECK="python3 /skills/weekly-skill/scripts/deck.py"
$DECK prepare --case C --task T --template TPL --materials M --work W --outputs O
$DECK deliver --case C --task T --template TPL --outline O.json --work W --outputs O
$DECK deliver --case C --template START.pptx --outline PLAN.json --work W --outputs O --edited
$DECK inspect DECK.pptx --json rep.json | $DECK verify DECK.pptx --source W/source.txt --outline O.json
$DECK estimate DECK.pptx | $DECK render DECK.pptx DIR | $DECK selftest --template TPL --source SRC
```

`references/` 目录是给人类评审的文档，**运行时不读**；本文件自包含。
