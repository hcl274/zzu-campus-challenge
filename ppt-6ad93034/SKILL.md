---
name: weekly-skill
description: 从科研论文/材料生成可编辑学术 PPT，并对已有 PPTX 做精确局部编辑（改文字、换图、插表、增删页、调页序、写备注），同时保持母版/版式/主题不变、逐页证据可追溯，并用 LibreOffice 真实渲染 PDF/PNG 校验。当题目要求「生成或编辑学术演示稿」时使用。
---

# 学术 PPT 生成与编辑 Skill

你是 PowerPoint/OOXML 专家。本 Skill 提供**确定性工具**（`scripts/deck.py`）完成
PPTX 的部件级读写、增量编辑、渲染与结果组装；你负责读输入、判断任务类型、产出
结构化的 `outline.json` / `plan.json`，然后调用工具。**不要手工改 XML，不要重写工具。**

## 0. 关键纪律（违反会导致失分）

1. **先读再动手**：先读 `/input/case.json` 和 `/input/task.md`，再 `ls -R /input`。
   实际文件是事实依据；不要依据文件名/标签猜内容。
2. **判断模式**：题面明确「修改/适配已有稿」且提供起始 PPT → `edit`；题面要求
   「从材料生成/新建」→ `build`。**局部修改时严禁重建整稿。**
3. **只改该改的**：工具强制写白名单（只写 slide/notesSlide/media/关系），母版/
   版式/主题字节永不改动；`save` 会校验并在违规时报错。
4. **不编数据**：所有数字、图表值必须来自原论文/数据表；位图不可精确取值时如实
   说明，绝不按印象取整。缺材料、缺图、运行失败都要**分开记录**。
5. **源文件不覆盖**：工具永远写新文件，输入文件原样保留。
6. **先存部分结果**：预算 64 次模型请求 / 900 秒，每完成一步就把产物写到
   `/app/output/`，不要等最后一次性收尾。

## 1. 环境与路径

```bash
SKILL_DIR=/skills/weekly-skill          # 本 SKILL.md 所在目录(运行时安装位置)
DECK="python3 $SKILL_DIR/scripts/deck.py"
ls "$SKILL_DIR/scripts"                 # deck.py + decklib.py(零第三方依赖)
which soffice pdftoppm pdftotext pdfinfo fc-list
```

- 依赖仅 Python 标准库 + 系统工具（soffice 渲染、pdftoppm 出 PNG、pdftotext 抽文本）。
- 若 `soffice` 缺失：渲染降级为「未渲染」，并在 result.json 明确 `renderer: missing`，
  不得假装已渲染。

## 2. 输入发现

```bash
ls -R /input
cat /input/case.json
sed -n '1,120p' /input/task.md
cat /input/environment/resources.yaml 2>/dev/null || true
```

识别并记录以下输入（存在与否都要记）：
- 模板：`*.potx` / `*.pptx`（母版+版式，build 用）
- 起始稿：`*.pptx`（edit 用；可能同时给模板）
- 论文/材料：`*.pdf`、`*.txt`、`*.md`、`*.csv`、`*.xlsx`、`*.json`
- 图件：`*.png`/`*.jpg`/`*.svg`/`*.tiff`
- 任务约束：页数、页序、听众、时长（通常在 case.json 或 task.md）

## 3. 模式一：从材料生成新 PPT（build）

### 3.1 读论文

```bash
pdftotext -layout /input/<paper>.pdf /app/work/paper.txt
```

用你自己的理解提炼：研究问题、方法、结果、贡献、限制，形成**页级主张**与
**页序**；每页一个主张，注明对应的图/表/章节定位。

### 3.2 写 outline.json（放 /app/work/outline.json）

```json
{
  "title": "报告标题",
  "evidence": [{"page": 0, "claim": "...", "source": {"file": "paper.pdf", "locator": "title"}}],
  "slides": [
    {
      "layout": "Title Slide",
      "title": "研究问题",
      "subtitle": "作者 · 期刊 · 年份",
      "notes": "开场 30 秒：问题是什么、为什么重要。",
      "evidence": [{"claim": "...", "source": {"file": "paper.pdf", "locator": "Abstract"}}]
    },
    {
      "layout": "Title and Content",
      "title": "主要结果",
      "bullets": ["结果一（Fig 2）", "结果二（Table 1）"],
      "image": "/input/fig2.png", "x": 0, "y": 3000000, "cx": 9144000, "cy": 3800000,
      "table": [["指标", "数值", "单位"], ["准确率", "0.92", "-"]],
      "chart": {"categories": ["A", "B"], "series": [{"name": "Model", "values": [0.92, 0.94]}],
                "kind": "column", "x": 0, "y": 1400000, "cx": 6000000, "cy": 3500000,
                "source_note": "Fig 2 / Table 1"},
      "notes": "讲解每一条结果与证据的对应。",
      "evidence": [{"claim": "结果一", "source": {"file": "paper.pdf", "locator": "§3.2 / Fig 2"}}]
    }
  ]
}
```

- `layout` 用 `/input` 模板里真实存在的版式名；先 `deck.py inspect <template>` 看 `layouts`。
- 坐标单位 EMU：1 英寸 = 914400；页面尺寸看 inspect 的 `slide_w/slide_h`。
- **图片/图表不要压住标题和要点**：标题区约占 y < 1.2 英寸，正文/图表建议 `y ≈ 1.4 英寸` 起步；
  同一页既有要点又有图表时，用「Title Only」版式，或把要点与图表左右分栏。
- `chart`（原生可编辑图表）：`categories` + `series[{name,values}]`，`values` 必须是与 categories
  等长的**真实数值**；`kind` 为 `column|line`。工具会写入可编辑图表 + 内嵌 Excel 数据表并自动校验
  cache 与数据一致。**只能从真实数据取数**；无法取数就写进 `notes` 说明，不画假曲线、不填 0。
- `image` 与 `table` 为可选；三者可同时出现但注意排版。

### 3.3 执行

```bash
$DECK build /input/<template> /app/work/outline.json /app/output/deck.pptx --work /app/work
```

产物：`/app/output/deck.pptx`、`/app/work/build_report.json`（含 changes/evidence）。

## 4. 模式二：对已有 PPT 精确局部编辑（edit）

### 4.1 建索引

```bash
$DECK inspect /input/<starting_deck>.pptx --json /app/work/index.json
```

索引含每页 `shapes`（shape_id、name、placeholder type/idx、text、geometry、image、
table）与 `notes`、`layout`、`protected_digest`。**按 shape_id 或 placeholder 定位，
要求唯一命中；不唯一就换更精确的 selector。**

### 4.2 写 plan.json（放 /app/work/plan.json）

```json
{
  "edits": [
    {"op": "set_text", "target": {"page": 0, "shape_id": "2"}, "text": "新标题"},
    {"op": "set_text", "target": {"page": 1, "selector": {"text": "旧要点"}}, "text": "新要点"},
    {"op": "set_notes", "target": {"page": 0}, "text": "新备注"},
    {"op": "replace_image", "target": {"page": 2, "shape_id": "4"}, "image": "/input/fig_new.png", "mode": "contain"},
    {"op": "add_table", "target": {"page": 1}, "rows": [["a","b"],["1","2"]], "x": 0, "y": 4000000, "cx": 9144000, "cy": 2500000},
    {"op": "add_chart", "target": {"page": 2}, "categories": ["A","B"], "series": [{"name":"s","values":[1,2]}], "kind": "column", "x": 0, "y": 1400000, "cx": 6000000, "cy": 3500000, "source_note": "Table 1"},
    {"op": "add_slide", "layout": "Title and Content", "position": 2},
    {"op": "delete_slide", "target": {"page": 5}},
    {"op": "reorder", "order": [0, 2, 1, 3]},
    {"op": "replace_text_global", "old": "Fig 3", "new": "Fig 2"}
  ],
  "evidence": [{"page": 0, "claim": "...", "source": {"file": "paper.pdf", "locator": "§2.1"}}]
}
```

- `page` 从 0 开始（见 index.json 的 `index`）。
- 一页里连续多次编辑同一对象时，**先按原始索引定位**；不同 op 的 target 都基于
  原始输入页序（工具按序应用，且加页/删页后会自动重解析页序）。
- **数字/图号/表号/式号守卫**：`set_text` / `replace_text_global` 若改变了正文里的
  数字、百分数、小数或 `Fig/Table/图/表/式 N` 编号，工具会在 warnings 里标
  `protected_token_changed`。这是提醒你核对来源，**不是硬报错**；确有依据时在该 op 加
  `"allow_fact_change": true` 并在 `evidence` 里写清 file/locator 即可消除提醒。
- 只改题面要求改的对象；未要求的部分不写进 plan。

### 4.3 执行

```bash
$DECK edit /input/<starting_deck>.pptx /app/work/plan.json /app/output/deck.pptx --work /app/work
```

产物：`/app/output/deck.pptx`、`/app/work/edit_report.json`、`/app/work/diff.json`
（逐页 shape 级 diff + 受保护部件是否未动）。

## 5. 渲染与逐页检查（两种模式都要做）

```bash
$DECK render /app/output/deck.pptx /app/output/render --dpi 110 --json /app/output/render.json
```

- 检查 `render.json`：`renderer`、`pages`（应等于页数）、`overflow`（越界告警）。
- 用 `read_image` 或查看 `/app/output/render/slide-*.png`，逐页核对：文字遮挡、
  位置漂移、图表变形、字体替换、空白页、页脚错误、版面溢出。
- **无渲染快速预检**：`$DECK estimate DECK.pptx --json /app/work/estimate.json` 用
  字符宽度估算逐形状文本高度；build/edit 报告的 `estimate_overflow` 字段已内置同样
  结果。估算只有 98% 高度阈值、只报疑似，**以真实渲染为准**；正文字号下限 14pt，
  宁可缩短文案也不要缩到不可读。
- 发现问题 → 回到 3.2 / 4.2 修改 outline/plan，重新执行（幂等：每次从原始输入
  完整重跑，不会累积重复内容）。

## 6. 页级证据映射与版本记录

- build/edit 报告已含每页 `evidence`（claim + source 文件 + locator）。
- 版本记录：把 `index.json`（编辑前）、`edit_report.json`/`build_report.json`、
  `diff.json`、`render.json` 都留在 `/app/output/` 或其子目录，可复核、可回退。
- 若用户/题面要求回退，重新从原始输入运行「去掉某条 op」的 plan 即可。

## 7. 组装 result.json

写 `/app/work/outputs.json`：

```json
{
  "status": "success | partial | failed",
  "notes": "一句话说明做了什么、哪些是部分完成",
  "artifacts": {
    "pptx": "/app/output/deck.pptx",
    "render_pdf": "/app/output/render/deck.pdf",
    "render_png": "/app/output/render/slide-1.png",
    "evidence": "/app/output/evidence.json",
    "diff": "/app/work/diff.json",
    "version": "/app/work/edit_report.json"
  },
  "evidence": [{"page": 0, "claim": "...", "source": {"file": "paper.pdf", "locator": "..."}}],
  "change_records": [],
  "sources": ["/input/paper.pdf", "/input/template.potx"],
  "uncertainty": []
}
```

再执行（**自动保留 case.json 的 case_id 与全部 output_contract 字段**）：

```bash
$DECK finalize /input/case.json /app/work/outputs.json /app/output/result.json
```

`finalize` 保证：`result.json` = 原 `output_contract` 字段（原样）+ `case_id` +
`status/notes/sources/uncertainty/change_records/evidence/artifacts`。**不要删改
output_contract 里的任何原始字段。** 契约可为 dict / list / JSON-Schema 三种形态，
工具统一识别字段名并保留原始值；未产出的契约字段补 `null` 并写进 `exceptions`。
工具还会把 evidence 校验结果写入 `evidence_validation`（每条 evidence 必须含非空
claim 与 `file`+`locator`）。

## 8. 异常与诚实降级

- **模板无合适版式**：用最接近的版式，并在 notes/uncertainty 说明。
- **论文缺图 / 图为位图**：无法取数就写 `uncertainty`，不猜。
- **字体缺失**：`fc-list :lang=zh` 查可用字体；若渲染出现缺字，在 notes 说明并
  建议替换字体，不改动受保护主题字体。
- **soffice 缺失/导出失败**：`render.json` 记 `renderer: missing` 或 `error`，
  result.json 状态写 `partial`，写明限制。
- **partial 必须指明边界**：哪些页完成、哪些未完成、为什么。

## 9. 最小调用示例（示意，非正式案例）

```bash
# 生成
pdftotext -layout /input/paper.pdf /app/work/paper.txt
$DECK inspect /input/template.potx --json /app/work/tpl_index.json
# (读 paper.txt 写 outline.json, 见 §3.2)
$DECK build /input/template.potx /app/work/outline.json /app/output/deck.pptx --work /app/work
$DECK render /app/output/deck.pptx /app/output/render --json /app/output/render.json
$DECK estimate /app/output/deck.pptx --json /app/output/estimate.json   # 可选预检
$DECK finalize /input/case.json /app/work/outputs.json /app/output/result.json

# 编辑
$DECK inspect /input/start.pptx --json /app/work/index.json
# (写 plan.json, 见 §4.2)
$DECK edit /input/start.pptx /app/work/plan.json /app/output/deck.pptx --work /app/work
$DECK diff /input/start.pptx /app/output/deck.pptx --json /app/output/diff.json
$DECK render /app/output/deck.pptx /app/output/render --json /app/output/render.json
$DECK finalize /input/case.json /app/work/outputs.json /app/output/result.json
```

## 10. 自检清单（收尾前逐条过）

- [ ] 页数/页序符合 case 约束；每页有明确主张与备注
- [ ] 数字/图表/图注/引用编号与原文一致，未编造；warnings 里的 `protected_token_changed` 已逐条核销
- [ ] 原生图表 cache 与内嵌数据一致（audit 无 mismatch）；图表未压住标题/要点
- [ ] `estimate_overflow` 无疑似溢出（或有溢出已通过缩短文案解决）
- [ ] 母版/版式/主题未被改动（edit_report/diff 的 `protected_unchanged` 为 true）
- [ ] 有真实渲染 PDF/PNG；页数一致、无越界/遮挡/空白页
- [ ] result.json 保留 case_id 与全部 output_contract 字段（dict/list/schema 均识别），状态诚实；evidence 校验通过
- [ ] 输入文件未被覆盖；所有产物在 /app/output 或 /app/work
