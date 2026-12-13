---
name: weekly-skill
description: 从科研论文/材料生成可编辑学术 PPT，或对已有 PPTX 做精确局部编辑。核心纪律：一页一主张（主张即标题）、数字逐字溯源并硬校验、图表三态（有数据才重绘否则引用原图）、母版/版式/主题字节不变、每页证据页脚、LibreOffice 真实渲染 + 可失败的 verify 校验门。Use when 题目要求「生成或编辑学术演示稿 / 组会 / 答辩 / 开题 / 评审汇报」；Do NOT use for 论文精读综述、科研绘图算法本身、文字润色、或 PPT 软件本身开发。
---

# 学术 PPT 生成与编辑 Skill

你是 PowerPoint/OOXML 专家 + 学术论证教练。本 Skill 提供**确定性工具**（`scripts/deck.py`，
零第三方依赖）做部件级读写、渲染与结果组装；你负责读输入、判断模式、产出结构化
`outline.json`/`plan.json`，再调用工具。**不要手工改 XML，不要重写工具。**

三条最高优先级纪律（违反即失分，详见 `references/claim-evidence-guide.md`）：

1. **一页一主张，主张即标题**。`Results`/`结果` 这类话题标签标题一律拒绝——标题必须是一句
   可证伪的结论（例：差「实验结果」→ 好「门控检索把 F1 从 74.5 提升到 81.9」）。
2. **数字只能逐字复制原文**，保留有效位数，禁止为排版取整；找不到出处的数字写 `not reported`，
   不放上页。`verify` 会把页上每个数字与原文语料逐字比对，未命中即 FAIL。
3. **图表三态**：有数据表→`chart`/`table` 重绘（轴/单位/图注照抄）；照片/示意图/无数据→
   `figure` 占位 `cite-original`；不可读→占位 + uncertainty。**禁止画「近似像论文」的假曲线。**

## 0. 通用纪律

- **先读再动手**：先 `cat /input/case.json` 与 `/input/task.md`，再 `ls -R /input`；实际文件是
  事实依据，不按文件名/标签猜内容。
- **判断模式**：题面「修改/适配已有稿」且给起始 PPT → `edit`；「从材料生成/新建」→ `build`。
  局部修改**严禁重建整稿**。
- **只改该改的**：工具写白名单（只写 slide/notesSlide/media/关系），母版/版式/主题字节永不改。
- **不编数据**：数字/图表值必须来自原文/数据表；位图不可取值如实说明。缺材料/缺图/失败分开记录。
- **源文件不覆盖**；**先存部分结果**（预算 64 请求/900s，每步产物即写 `/app/output/`）。

## 1. 环境与路径

```bash
SKILL_DIR=/skills/weekly-skill
DECK="python3 $SKILL_DIR/scripts/deck.py"
ls "$SKILL_DIR/scripts"          # deck.py + decklib.py（零第三方依赖）
which soffice pdftoppm pdftotext pdfinfo fc-list
```

依赖仅 Python 标准库 + 系统工具。`soffice` 缺失 → 渲染诚实降级（render.json 记 `renderer: missing`）。

## 2. 输入发现

```bash
ls -R /input; cat /input/case.json; sed -n '1,120p' /input/task.md
```

记录（存在与否都记）：模板 `*.potx/*.pptx`；起始稿 `*.pptx`；论文/材料 `*.pdf/*.txt/*.md/*.csv/*.xlsx`；
图件 `*.png/*.jpg/*.svg`；约束（页数/页序/听众/时长，通常在 case.json 或 task.md）。

## 3. 模式一：生成（build）

### 3.1 读论文，建立来源索引

```bash
pdftotext -layout /input/<paper>.pdf /app/work/paper.txt
```

边读边建**来源索引**：每个可能上页的数字 → 所在位置（§/Fig/Table/页）。找不到位置的数字不上页。
`references/claim-evidence-guide.md` 的「数字」与「图表三态」小节是强制纪律。

### 3.2 写 outline.json（/app/work/outline.json）

按 `references/page-grammar.md` 的页序与容量写。每页一个**主张**（`claim`，同时是标题），一个
`role`（title/background/gap/method/setup/result/discussion/conclusion），`evidence[]`（每条
claim+source.file+source.locator），`transition` 与 `uncertainty` 按需。

```json
{
  "title": "报告标题",
  "slides": [
    {"layout": "Title Slide", "role": "title", "claim": "门控检索把 F1 从 74.5 提升到 81.9",
     "subtitle": "作者 · 期刊 · 年份",
     "notes": "开场 30 秒：问题、贡献、三个关键数字。",
     "evidence": [{"claim": "主贡献", "source": {"file": "paper.pdf", "locator": "Abstract"}}]},
    {"layout": "Title and Content", "role": "result", "claim": "两阶段门控先召回 128 段再精选 24 段",
     "bullets": ["F1=81.9（+7.4）[Table 1]", "延迟降低 12% [Fig 2]"],
     "chart": {"categories": ["基线", "本文"], "series": [{"name": "F1", "values": [74.5, 81.9]}],
               "kind": "column", "x": 0, "y": 1400000, "cx": 6000000, "cy": 3500000,
               "source_note": "Table 1"},
     "notes": "读表：F1 与延迟，讲每个数字的出处。",
     "evidence": [{"claim": "F1 提升", "source": {"file": "paper.pdf", "locator": "Table 1 / Fig 2"}}]},
    {"layout": "Title and Content", "role": "result", "claim": "去除门控后 F1 回落到 76.2",
     "bullets": ["消融：-5.7（Table 3）"],
     "figure": {"mode": "cite-original", "ref": "Fig 3", "source": "paper.pdf",
                "caption": "消融实验结果", "locator": "Fig 3"},
     "notes": "读消融：为何门控是关键组件。",
     "evidence": [{"claim": "消融", "source": {"file": "paper.pdf", "locator": "Table 3 / Fig 3"}}]}
  ]
}
```

- `layout` 用模板真实版式名（先 `$DECK inspect <template>` 看 `layouts`）；坐标 EMU，1 英寸=914400。
- 图表不要压住标题/要点：正文/图表 `y ≈ 1.4 英寸` 起步，或左右分栏。
- `chart` 值必须是与 categories 等长的**真实数值**，工具写原生可编辑图表+内嵌数据并审计 cache。
- `figure` 仅用于 `cite-original`（诚实占位）；有数据就用 `chart`/`table`，别用占位冒充数据。

### 3.3 执行

```bash
$DECK build /input/<template> /app/work/outline.json /app/output/deck.pptx --work /app/work
```

产物：deck.pptx + `/app/work/build_report.json`（含 claim_titles 校验、evidence、溢出/容量估算）。

## 4. 模式二：编辑（edit）

### 4.1 建索引 → 4.2 写 plan.json → 4.3 执行

```bash
$DECK inspect /input/<start>.pptx --json /app/work/index.json
$DECK edit /input/<start>.pptx /app/work/plan.json /app/output/deck.pptx --work /app/work
```

plan.json 的 `edits[]`：`set_text / set_notes / replace_image / add_image / add_table / add_chart /
add_slide / delete_slide / reorder / replace_text_global`。定位按 shape_id 或 placeholder，要求唯一命中；
数字/图号/表号变化会标 `protected_token_changed`（有依据则加 `allow_fact_change` + evidence 核销）。
内容编辑请求（压缩/换受众/换语言）先落到 outline 取舍，数字与引用不得变（见 references）。

## 5. 渲染 + verify（两种模式都要做）

```bash
$DECK render /app/output/deck.pptx /app/output/render --dpi 110 --json /app/output/render.json
$DECK verify /app/output/deck.pptx --source /app/work/paper.txt \
    --outline /app/work/outline.json --json /app/output/verify.json   # edit 时 --baseline 起始稿
```

- `verify` 是可失败的硬门：数字溯源、主张标题、证据完整性、溢出、页容量、母版未动，任一不过 exit 1。
- 逐页核对 render 的 PNG（`/app/output/render/slide-*.png`）：遮挡/漂移/图表变形/字体替换/溢出。
- 发现问题 → 改 outline/plan 重跑（幂等：每次从原始输入重跑，不累积重复）。
- 无渲染快速预检：`$DECK estimate DECK.pptx --json …`；正文最小字号 14pt，宁可缩短文案不硬缩。

## 6. 组装 result.json

写 `/app/work/outputs.json`（status/notes/artifacts/evidence/change_records/sources/uncertainty），再：

```bash
$DECK finalize /input/case.json /app/work/outputs.json /app/output/result.json
```

`finalize` 自动保留 case.json 的 `case_id` 与**全部 output_contract 字段原样**（dict/list/schema 三种
形态都识别），未产出字段补 null 并写 exceptions；evidence 校验写入 `evidence_validation`。

## 7. 异常与诚实降级

模板无合适版式→用最接近版式+notes 说明；论文缺图/位图无法取数→`uncertainty`；字体缺失→`fc-list` 查
可用并 notes 说明；soffice 缺失/失败→render.json 记 `renderer: missing/error`、status `partial`。
`partial` 必须指明哪些页完成、哪些未完成、为什么。详见 `references/failure-modes.md`。

## 8. 最小调用示例（示意，非正式案例）

```bash
pdftotext -layout /input/paper.pdf /app/work/paper.txt
$DECK inspect /input/template.potx --json /app/work/tpl.json
# (读 paper.txt + references/ 写 outline.json)
$DECK build /input/template.potx /app/work/outline.json /app/output/deck.pptx --work /app/work
$DECK render /app/output/deck.pptx /app/output/render --json /app/output/render.json
$DECK verify /app/output/deck.pptx --source /app/work/paper.txt --outline /app/work/outline.json \
    --json /app/output/verify.json
$DECK finalize /input/case.json /app/work/outputs.json /app/output/result.json
```

## 9. 收尾自检清单（逐条过）

- [ ] 页数/页序符合约束；每页 `claim`（=标题）是一句主张，`role` 明确，备注齐备
- [ ] 数字逐字来自原文；`verify` 的 `ungrounded_number` 已清零；`protected_token_changed` 已核销
- [ ] 图表三态正确：重绘来自真实数据表、占位明确 `cite-original`、无假曲线
- [ ] 每页有证据页脚（Fig.N/§X.Y/p.N）；`evidence` 每条 claim+file+locator 完整
- [ ] `estimate_overflow`/`page_capacity` 无疑似问题；母版/主题字节未动
- [ ] 有真实渲染 PDF/PNG，页数一致、无越界/遮挡/空白页
- [ ] result.json 保留 case_id 与全部 output_contract 字段，状态诚实、partial 写明边界

## 10. 参考文献（按需读取，不预读）

- `references/claim-evidence-guide.md` —— 主张即标题、数字逐字、图表三态（**强制**）
- `references/page-grammar.md` —— 页序语法、页数分配、每页容量、标题写法
- `references/audience-blueprints.md` —— 答辩/组会/跨组/进度四类受众骨架与时长预算
- `references/failure-modes.md` —— 缺图/缺字体/缺渲染器/页数超限等异常处置
