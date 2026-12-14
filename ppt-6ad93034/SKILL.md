---
name: weekly-skill
description: 学术PPT生成与定点编辑技能：从论文/科研材料生成整稿（可编辑pptx+页级证据映射+演讲备注+PDF/PNG渲染），或对已有deck做source-preserving定点编辑（改文字/压缩/扩写/换受众/换语言/换图/改备注），全程主张即标题、数字逐字溯源、版本留痕、逐页diff、导出渲染校验、result.json逐页内嵌。Use when the task asks to generate an academic slide deck from a paper AND/OR edit/revise slides across rounds (学术汇报PPT、组会/答辩/开题/评审、改某页、换受众改写、图表替换、版本回退、导出不塌版). Do NOT use for 论文精读综述、科研绘图算法本身、文字润色、PPT软件开发.
---

# 学术 PPT 生成与编辑 Skill

产出三件套缺一不可：①可编辑 deck.pptx；②页级证据映射 evidence_map.json；③渲染与版本记录
（deck.pdf + render/*.png + result.json 逐页内嵌 + deck.v1.json 快照 + versions.jsonl）。

## 0. 强制执行协议（置顶，每案例最先做，顺序不可换）

1. **第 1 步**：`cat /input/case.json`，把 `output_contract` 的**全部字段名原样抄下** + `case_id`。
   最终 result.json 必须包含所有这些字段（保留原字段名）+ `case_id`，一个不缺。
2. **第 2 步**：立即落盘 result.json 骨架（prepare 命令自动做），`status="in_progress"`。
   即使中途超时/失败，`/app/output` 里也必须有 result.json。
3. **广度优先**：先打通「准备→大纲→成稿→渲染→result.json」全链路，交出部分成果，再回头加深质量。
   禁止在单页措辞上反复打磨而全链路未通。
4. **自熔断**：预算 64 请求/900 秒/单响应 16384 token。**自设熔断线：48 请求/700 秒**——超线立即收尾。
5. **写盘自检**：写 result.json 前用 `python3 -c "import json;json.load(open('/app/output/result.json'))"`
   自检；JSON 非法会丢失全部评分。
6. **状态四级诚实**：`in_progress`/`partial`（写明缺什么为什么）/`failed`（写明原因，也要交）/`complete`。
   不编造渲染状态、论文数据或软件状态。

## 1. 五步主流程（每步 1 次响应 + 1 条命令；核心 ≤12 次请求）

**Step 1 — 读契约（1 次请求）**
```bash
ls -la /input/ && cat /input/case.json && cat /input/task.md
```
记下：case_id、output_contract、页数上限、时长、受众、模板与材料路径、是否有起点 pptx。

**Step 2 — prepare（1 条命令，自动抽材料 + 落骨架）**
```bash
python3 /skills/weekly-skill/scripts/deck.py prepare \
  --case /input/case.json --task /input/task.md \
  --template <模板.pptx> --materials <材料目录> \
  --work /app/work --outputs /app/output
```
产出：`/app/work/source.txt`（原文语料）、`evidence-candidates.json`（句子级候选带 quote+locator）、
`template-map.json`、`auto-outline.json`（已按 task 页数排好角色序的草稿）、`/app/output/result.json` 骨架。

**Step 3 — 读材料提炼（2–4 次请求，这是内容质量的来源）**
- **通读 `/app/work/source.txt`**（全文理解，不要只用 grep 查关键词）。分页长的论文分段读。
- 用你自己的理解提炼五件事：**研究问题、方法、结果、贡献、限制**——这就是页序与每页主张的来源。
- 记下关键数字的原文措辞（有效位数、单位、图号/表号），后面逐字搬进 deck。

**Step 4 — 写 outline（1 次请求，核心智力产出）**
读 `/app/work/auto-outline.json`，就地逐页填入内容后写回 `/app/work/outline.json`。schema 见 §2。

**Step 5 — deliver（1 条命令，构建+校验+渲染+result.json 一条龙）**
```bash
python3 /skills/weekly-skill/scripts/deck.py deliver \
  --case /input/case.json --task /input/task.md \
  --template <模板.pptx> --outline /app/work/outline.json \
  --work /app/work --outputs /app/output
```
读报告按类别处置（**修复只一轮**）：
- `structural_fail`（溢出/页过密/缺标题/母版被改）→ 只改对应页重跑一次。
- `fabricated_number` → 先 `grep` source.txt 核对：PDF 抽取不完整不算无出处；确无出处才改该项，不动其它数字。
- `warnings`（数字未绑定 quote/取整/讲稿与页面雷同…）→ 不改也能收尾，有把握顺手补 quote。

**收尾（1 次请求）**：确认 `/app/output/` 有 result.json、deck.pptx、deck.v1.json、evidence_map.json、render/ 后结束。

## 2. outline schema 与页面内容写法（Step 4 逐页照此写）

```json
{"deck_meta": {"title": "论文标题", "audience": "答辩", "language": "zh",
               "slide_cap": 10, "template": null},
 "slides": [
   {"role": "results", "layout": "Title and Content",
    "claim": "Ours 在 ScienceQA 上 F1 达 81.9，超过 Atlas 3.6 分",
    "bullets": ["DPR 74.5 / FiD 76.8 / Atlas 78.3 / Ours 81.9 [Table 1]",
                "延迟 340 ms，比 Atlas 低 12% [§6.1]"],
    "notes": "承上：方法页的两阶段门控，换来本页的精度收益。强调：81.9/74.5/340 三个数均为原文逐字，未取整。预判：提升是否只在长文档上成立？→ 下一页的分组结果。",
    "evidence": [{"claim": "F1=81.9", "quote": "Our model achieves an F1 of 81.9 on ScienceQA.",
                  "source": {"file": "paper.pdf", "locator": "Table 1"}}],
    "chart": {"kind": "column", "categories": ["DPR","FiD","Atlas","Ours"],
              "series": [{"name": "F1", "values": [74.5, 76.8, 78.3, 81.9]}],
              "source_note": "ScienceQA test, Table 1"}}
 ]}
```

**标题（claim）**：可证伪的结论句，≤40 字，最好含数字与对照；禁止「结果/方法/讨论」这类标签。
标题页另写 `subtitle`：作者 · 期刊 · 年份。

**页序**：按**论文贡献**排，不按论文章节搬：问题 → 方法 → 结果 → 限制/结论。
页数超限先砍方法细节页，**不砍结果页与限制页**，取舍写进 notes。

**bullets**：≤5 条，每条 ≤40 字。bullets 是**证据不是摘要**：每条带数字/结论的 bullet 末尾挂
`[Table 1]`/`[Fig. 2]`/`[§3.2]` 出处标注；表格页的 bullets 只做解读，不复述整张表。

**notes（讲稿）**：每页 40–600 字，**三段式**——①承上（一句话过渡自上一页）②强调（本页主张+
证据强度+关键数字逐字）③预判（一个可能被追问的问题及应对）。**不得复述页面文字**。
标题页 notes 写开场（30 秒：问题是什么、为什么重要、贡献一句话）。结论页 notes 复述
「问题-方法-结果-限制」四件事收尾。按听众调整取舍，**数字/单位/图号永不改**。

**evidence**：每页 ≥1 条（标题页可空）。quote 必须**逐字**来自原文（换行空白可容忍；
改写/取整/单位换算不可）；locator 用 `Fig.N / Table N / §X.Y / p.N`。带数字的事实必须有 quote。

**图表三态**：①有原始数据表且页面需要 → `chart` 重绘（values 逐字一致，source_note 写 Table N）；
②论文已渲染的实验图/机制图 → `figure: {mode:"cite-original", ref:"Fig. 2", locator:"Fig. 2 p.3"}` 引用原图；
③读不了/无图 → 不配图，notes 里写「原文未给出」。**禁止假数据曲线、占位图、把示意图当实验结果**。
`image` 只插材料里真实存在的图片文件。

**结论强度与证据一致**：有原文数据才写「达到/提升 X%」；只有趋势写「表明/观察到」；
原文自述局限才写「待验证/未覆盖」。不要为任何受众加强语气。

**字数与版式红线**：每页文字总量 ≤420 字符；正文 ≥14pt（内容放不下就删次要 bullets，不缩字号）；
坐标 EMU（1 英寸 = 914400）；图片/图表放在标题下方、页脚上方，不压标题与页脚。

## 3. 受众矩阵

| 受众 | 保留 | 压缩 | notes 侧重 |
|---|---|---|---|
| 导师/组会 | 方法细节、进度、数据口径 | 背景铺垫 | 下一步计划与风险 |
| 评审/答辩 | 创新点、证据强度、限制 | 实现细节 | 预判追问+备用页 |
| 跨领域听众 | 直觉解释、类比、结论 | 公式与内部机制 | 术语白话解释 |
| 同行 | 与 SOTA 对比、消融 | 通识背景 | 可复现细节 |

## 4. 编辑模式（起点 deck 定点编辑，source-preserving）

两步一条龙：先 `inspect` 定位，写 `/app/work/plan.json` 后：

```bash
DECK="python3 /skills/weekly-skill/scripts/deck.py"
$DECK inspect <起点.pptx> --json /app/work/inspect.json
$DECK edit <起点.pptx> /app/work/plan.json /app/work/deck.pptx --work /app/work
$DECK deliver --case /input/case.json --task /input/task.md \
      --template <起点.pptx> --outline /app/work/plan.json \
      --materials <材料目录> --work /app/work --outputs /app/output --edited
```

纪律：
- **只改任务指令点名的页**；其余页与母版/版式/主题字节不变（plan 顶层 `edited_slides` 显式声明改哪些页）。
- 改数字前先核对 evidence_map 里该数字的 quote；改数字加 `"allow_fact_change": true` 并在 plan 顶层
  `evidence` 给新出处。改错数字 = 事故。
- plan 结构：`{"edited_slides": [3], "edits": [{"op":"set_text","target":{"page":2,"shape_id":"3"},
  "text":"...","allow_fact_change":true}, {"op":"set_notes","target":{"page":0},"text":"..."}],
  "evidence": [...]}`。可用 op：set_text / set_notes / replace_image / add_image / add_table /
  add_chart / add_slide / delete_slide / reorder / replace_text_global。
- 编辑后 deliver 自动产出 versions.jsonl 行 + diff.json + `edit_log.preserved_slides/edited_slides`。
- 增/删页是唯一例外 → 允许重建：改 outline 走生成路径。

## 5. result.json 终稿（脚本自动组装，output_contract 原字段全部保留 + 以下扩展）

```json
{"case_id": "...", "status": "complete|partial|failed",
 "...output_contract 原字段逐个填...": {},
 "deck": {"file": "deck.pptx", "slides": 8, "builder": "decklib-stdlib",
          "page_plan_summary": "问题x3页-方法x1页-结果x2页-限制x1页-结论x1页", "versions": ["deck.v1.json"]},
 "slides": [{"no": 1, "role": "results", "title": "Ours 在 ScienceQA 上 F1 达 81.9...",
             "claim": "...", "bullets": ["..."], "figure": {"kind": "chart", "caption": "ScienceQA test, Table 1"},
             "chart": {"kind": "column", "categories": [...], "series": [...], "source_note": "..."},
             "notes": "承上：...强调：...预判：...",
             "evidence": [{"type": "quote", "locator": "Table 1", "quote": "原文逐字"}],
             "numbers": [{"token": "81.9", "verdict": "bound"}]}],
 "evidence_map": [{"slide_no": 1, "claim": "...", "type": "quote", "locator": "Table 1", "quote": "..."}],
 "edit_log": {"versions": [...], "diffs": ["diff.json"], "preserved_slides": [1,2], "edited_slides": [3]},
 "render": {"pdf": "render/deck.pdf", "previews": ["render/slide-1.png", ...], "status": "ok|pdf_only_no_png|no_renderer"},
 "checks": [{"id": "number_not_bound", "severity": "warn", "page": 3, "token": "74.5"}],
 "uncertainty": ["未能核验/被砍掉的内容与原因"], "changelog": ["每轮取舍记录"]}
```

**slides 数组由脚本自动完整内嵌每页标题/要点/备注/证据**——评分器主要读 result.json，不得只给文件路径。

## 6. 异常处置

| 情形 | 处置 |
|---|---|
| prepare 报 corpus_ok=false | 材料抽取失败：凭能读到的内容照常写 outline，数字校验自动降级 warn |
| deliver exit 1 structural_fail | 读 structural_fail 列表只修对应页，重跑一次 |
| fabricated_number | grep 核对；确无出处才改该项，不动其它数字 |
| 渲染失败 render.error | 不重试第三次；result.json render.status="no_renderer"，uncertainty 记原因 |
| 起点 pptx 损坏 | inspect 报错时如实记录，改走从材料重建的生成路径 |
| 模板槽位不足/无标题占位符 | 脚本自动文本兜底并记 warning，不改母版 |
| 编辑目标文本不存在 | 先 inspect 查该页实际文本再写 plan |
| 页数要求冲突 | 以 task.md 为准；auto-outline 已按 task 解析，不要自行改页数 |
| 材料缺图缺数据 | 按现有材料组织；缺失列 uncertainty，不编造 |

## 7. 交付自查清单

- [ ] result.json 含 case_id 与 output_contract 全字段；slides 内嵌每页标题/要点/备注/证据
- [ ] 每页一主张；页数 ≤ 上限；bullets ≤5 条/页；正文 ≥14pt、≤420 字符/页
- [ ] 带数字的事实都有逐字 quote；无 fabricated_number；warnings 已评估
- [ ] 编辑轮：versions.jsonl + diff.json + preserved/edited_slides 如实
- [ ] 无占位图/假曲线；图注用原文；图表 source_note 有出处
- [ ] notes 全覆盖且非页面复述（三段式）
- [ ] deck.pdf/PNG 与 pptx 一致；render.status 如实
- [ ] status 四级如实；失败也交了合法 result.json（JSON 自检通过）

## 8. 命令速查

```bash
DECK="python3 /skills/weekly-skill/scripts/deck.py"
$DECK prepare --case C --task T --template TPL --materials M --work W --outputs O
$DECK deliver --case C --task T --template TPL --outline O.json --work W --outputs O
$DECK deliver --case C --template START.pptx --outline PLAN.json --work W --outputs O --edited
$DECK inspect DECK.pptx --json rep.json | $DECK verify DECK.pptx --source W/source.txt --outline O.json --baseline TPL
$DECK estimate DECK.pptx | $DECK render DECK.pptx DIR | $DECK selftest --template TPL --source SRC
```

`references/` 目录是给人类评审的文档，**运行时不读**；本文件自包含。
