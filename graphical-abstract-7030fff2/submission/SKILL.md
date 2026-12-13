---
name: graphical-abstract
description: >
  Turn a real research paper or research material into a single-page, editable
  scientific graphical abstract (研究问题 → 方法 → 核心结果 → 结论) with native
  SVG (selectable text, stable ids, semantic layers, compartment/membrane bands,
  source-preserving edits of provided figures), real PNG/PDF exports,
  table-driven charts with cell-level provenance and printed value labels,
  an editable Office (PPTX) deliverable built with pure stdlib, an evidence
  ledger (ref-by-id verbatim facts), and a provenance/source-anchoring +
  geometry audit trail. Trigger whenever the task asks to create, revise, or
  export a graphical abstract, visual abstract, one-page research summary,
  mechanism diagram, or paper figure from actual source material (paper PDF,
  figure, table/CSV, or case description), or to edit a provided editable
  figure while preserving the source. Deterministic Python tooling does
  layout/charts/export/editing; the agent's job is the semantic part: extract
  entities, relations, numbers and conclusions that are actually supported by
  the material. Never invent entities, values, units, or arrows.
---

# Graphical Abstract Skill（制作可编辑的科研图形摘要）

把一个真实科研材料压缩成一页**结构清晰、科学准确、视觉专业、可继续编辑、来源可核验**的图形摘要。科学内容由推理 Agent 提取，版式/图表/导出由本 Skill 的确定性脚本完成 —— 同一份 `spec.json` 一定得到结构一致的图稿。

## 1. Runtime contract（不要改动）

- 输入：`/input/case.json` 与 `/input/task.md`，以及 `case.json` 里列出的真实材料文件（PDF 是事实依据，必须解析真实 PDF，不依据文件名或领域标签臆测）。
- 工作目录：`/app/work`（中间产物，含 `spec.json`）。
- 输出目录：`/app/output`（可编辑 SVG + PNG + PDF + `result.json` 等）。
- Skill 脚本安装于 `/skills/weekly-skill/src/`。若路径不同，用 `find /skills -name runner.py -path '*weekly-skill*'` 定位。
- 预算：64 次模型请求、900 秒、单次回复 16384 tokens（含推理）。尽早写出 `spec.json` 与 `result.json` 草稿，再增量改进。熔断点前置：模型请求 ≥48 次或运行 ≥700 秒时停止新步骤、落盘收尾；64/900 为硬上限。每次步骤后都保证 `result.json` 是合法 JSON。

## 2. 工作流（按预算相位执行，总目标 10–16 次模型请求）

### Step A — 案例路由（先判型，再分流）
读 `/input/case.json` 与 `/input/task.md`，判案例类型：
1. **提供可编辑源文件且任务要求修改** → 走 Step B′ 保源编辑分支（`edit_source`）。
2. **任务点名某论文的 Figure（如 figure03）** → 走 Step B″ figure 重绘分支。
3. **任务给数据表/数值** → 表驱动图表分支（`source_file` + 列绑定，禁止手抄数值）。
4. **材料为机制描述** → 机制图分支（区室/关系词表）。
5. 否则走通用四要素流程（Step B–E）。

### Step A′ — Phase 0：立即落盘骨架（≤1 次请求）
把 `result.json` 骨架（`case_id` + 原样回显 `output_contract` 全部字段 + `status:"partial"`）写入 `/app/output/`，`spec.json` 空骨架写入 `/app/work/`。任何后续失败都不会丢交付。

### Step B — 读真实材料（1–3 次请求）
1. 读 `/input/case.json`：拿 `case_id`、`output_contract`（务必原样保留所有字段）、材料文件清单；**若清单里有可编辑源文件（SVG/PPTX/PDF/Office），记下路径——编辑案例以此为准**。
2. 读 `/input/task.md` 与每个材料文件。PDF 用 `pdftotext`/`pdftoppm`/OCR 解析正文、图表与图注；数值只采自真实文件。

### Step B′ — 保源编辑分支（编辑案例）
- 编辑对象是**提供的源文件本身**（不是重画）：读源文件，定位要改的元素。
- 写 `spec.json` 顶层 `edit_source`（见 §3.6）：每条 op 带 `reason` 与 `evidence`（quote+locator 逐字取自材料）。修改必须有来源；**匹配 0 次的 op 会被 runner 硬报错（fail-closed）**。
- runner 用字节级最小改动：未修改部分与原文逐字节一致；产出 `edited_*` 文件 + `edit_report.json`（before/after、未命中清单）+ 真实渲染预览。
- 编辑完成后仍按 Step B 提取四要素（若材料齐备），一并交付图稿与编辑件。

### Step B″ — figure 重绘分支（figure 工作单）
- 在材料中**定位任务点名的 Figure（如 Figure 3）及其图注**，逐子图（3A/3B/…）核对内容；不得按序号臆测。
- 逐字记录每个子图的实体/关系/数值；子图字母与阅读顺序保留在图面上。
- 显微镜/解剖类面板必须写比例尺；机制通路面板省略比例尺但要完整区室带。

### Step C — 写 `/app/work/spec.json`（2–4 次请求）
按第 3 节 schema 写。**优先使用证据台账**（§3.4）：先把逐字引文写入 `facts.json`（F1..Fn），spec 里只写 `{"ref": "F3"}`；没有台账时用内联 `sources[].quote`（逐字摘录 + `locator`）。图表一律走 `source_file` 表驱动（§3.5）。

### Step D — 确定性渲染 + 目检（1–2 次请求）
```bash
python3 /skills/weekly-skill/src/runner.py \
  --case /input/case.json --task /input/task.md \
  --spec /app/work/spec.json --work /app/work --out /app/output
```
产出 SVG/PNG/PDF + `result.json` + `provenance.json` + `source_check.json` + `preflight.json`（契约要求 Office 时另出 `graphical_abstract.pptx` + `office_preview.pdf`）。

**必须目检 PNG**：打开 `graphical_abstract.png` 检查图面（重叠、截断、缺图例、方向反了），而不是只看 JSON。

### Step E — 检查-修复循环（≤3 轮，每轮 1–2 次请求）
读 `result.json` 的 `checks.issues`/`number_check`/`source_check`/`chart_check`：修正未锚定数字、缺单位、因果夸大、面板溢出、碰撞告警 → 重跑 Step D。**退出条件**：无 error/warning，或剩余问题已如实写入 `uncertainty`/`limits`。

### Step G — 交付
确认 `/app/output/result.json` 含 `case_id`、全部原始 `output_contract` 字段、诚实 `status`、`sources`、`uncertainty`、`changelog`、`auto_changes`、`gain_evidence`。真实 SVG/PNG/PDF（+PPTX 如有）都在。部分结果要写明限制。

### 预算熔断（硬规则）
- 模型请求 ≥48 次或运行 ≥700 秒：停止新步骤，落盘收尾；64 次 / 900 秒为硬上限。
- 每次步骤后都保证 `result.json` 是合法 JSON（Phase 0 骨架兜底）。
- 剩余时间 <300 秒：只做落盘与诚实收尾，不再启动渲染。
- 「一张完整的简单图胜过一张未完成的复杂图」：先交付完整四要素，再锦上添花。

## 3. spec.json schema

```json
{
  "schema": "2",
  "title": "一句话标题",
  "layout": "flow | center | staged | panel",
  "canvas": {"width": 1600, "height": 900, "dpi": 300},
  "style": {},                       // 可选，覆盖字体/字号/配色
  "facts_file": "facts.json",        // 证据台账（可选，见 3.4）
  "question": {"heading": "研究问题", "text": "...", "sources": [{"ref": "F1"} | {"quote": "...", "locator": "..."}]},
  "method":   {"heading": "方法", "text": "...", "steps": [{"label": "...", "sources": [...]}], "sources": [...]},
  "results":  {
    "heading": "核心结果",
    "findings": [{"label": "...", "value": "18", "unit": "%", "baseline": "对照组 42%", "sources": [...]}],
    "charts": [
      {"id": "c1", "kind": "bar|line|points", "title": "...",
       "categories": ["A", "B"],
       "series": [{"label": "...", "values": [1, 2], "unit": "...", "error": [0.1, 0.2]}],
       "sources": [...]},
      {"id": "c2", "kind": "bar|line|points", "title": "...", "unit": "%",
       "source_file": "data/table1.csv",
       "category_column": "Group", "value_column": "Mean", "error_column": "SD",
       "sources": [...]}
    ],
    "sources": [...]
  },
  "conclusion": {"heading": "结论", "text": "...", "qualification": "...(适用条件/局限)", "sources": [...]},
  "compartments": [
    {"id": "extracellular", "label": "Extracellular", "order": 0},
    {"id": "membrane", "label": "Plasma membrane", "order": 1, "style": "membrane"},
    {"id": "cytoplasm", "label": "Cytoplasm", "order": 2},
    {"id": "nucleus", "label": "Nucleus", "order": 3}
  ],
  "entities":  [{"id": "X", "label": "X 蛋白", "role": "protein", "compartment": "cytoplasm", "sources": [...]}],
  "relations": [{"id": "r1", "source": "X", "target": "Y", "kind": "phosphorylates", "label": "...", "sources": [...]}],
  "numbers":   [{"value": 18, "unit": "%", "context": "X 组增殖率", "sources": [{"ref": "F2"}]}],
  "edits":     [{"op": "set_label|recolor|move", "id": "X", "value": "...", "dx": 0, "dy": 0}],
  "edit_source": {
    "file": "input/figure.svg",        // 提供的可编辑源（编辑案例）
    "ops": [
      {"op": "set_text|set_text_strip|recolor", "id": "panel-result", "pattern": "42%",
       "value": "18%", "reason": "修正主结果数值",
       "evidence": [{"quote": "增殖率由 42% 降至 18%", "locator": "material.txt p2"}]}
    ],
    "evidence": [...]
  },
  "deliverables": ["pptx"],             // 可选；契约要求 Office 件时启用
  "materials": ["relative/path.txt"]   // 可省略；runner 会从 case.json 自动补
}
```

### 3.1 实体角色（受控词表）
`gene/mrna/mirna/species` 自动斜体（排印即声明）；`receptor/transporter` 强制放入 membrane 区室（双层膜带，节点跨膜）；其余：`protein/kinase/phosphatase/enzyme/complex/family/ligand/ion/small_molecule/tf/cell/tissue/organism/process/stimulus/material/device/sample/drug/inhibitor/antibody/target/biomarker/phenotype/outcome`。词表外的 role 会记 `unknown_role` 警告。

### 3.2 关系类型（箭头语义，自动映射）
- 实线箭头：`causes/promotes/activates`、`transforms`
- T 型抑制：`inhibits`
- 虚线（**非直接因果，绝不画实线箭头**）：`correlates/associates`（双端点圆点=无向）、`translocation`（虚线箭头=易位）、`transcription_up/down`（虚线箭头/T=转录调控）
- 修饰徽标（边中点白底圆 + 字母）：`phosphorylates`→P、`dephosphorylates`→−P、`ubiquitinates`→Ub
- 无箭头线：`contains/member/binds`；空心箭头：`regulates/recruits/converts`（方向未明/转化）

图中底部图例说明这些语义。非因果关系标签含因果词会被 `causal_overstatement` 拦截。

### 3.3 区室与膜带
声明 `compartments` 后，机制带按区室自上而下画**虚线区室带**；`style:"membrane"` 画双层膜线（浅黄填充），膜内受体/转运体跨膜居中。未声明 `compartment` 的实体会被放入置顶的「定位未说明」虚线带（显式标注，不静默假定）。未声明区室的旧式 spec 保持原有平铺布局。

### 3.4 证据台账 facts.json（ref-by-id）
```json
{ "facts": [ {"id": "F1", "text": "≤30 词的逐字引文", "locator": "p3 或 [p3:M]", "source": "material.txt", "note": "可选"} ] }
```
（也支持扁平格式 `{"F1": {...}}`。）spec 的 `sources` 用 `{"ref": "F3"}` 或字符串 `"F3"` 引用，runner 渲染前展开为逐字引文并回证。规则：
- **未解析的 id → error `unresolved_fact_ref`（绝不静默放行）**。
- 文本材料可读时，台账引文本身必须与材料逐字一致，否则记 `fact_not_verbatim` 并降级；没有可提取文本（二进制/隐藏来源）时，台账是唯一证据，`result.json.facts` 会如实登记这一点。
- 引文超过 30 词会在 stderr 提醒拆分重编号。

### 3.5 表驱动图表（图表数据案例的默认做法）
图表数据**直接从真实数据文件读取，绝不手抄**：`source_file`（CSV/TSV/JSON/XLSX，相对 `/input`）+ `category_column`/`value_column`/`error_column`（±误差）/`lower_column`/`upper_column`（置信界）。runner 会：
- 逐格读值并写 `data-cell`/`data-value` 溯源属性，渲染后回读逐格核对（`chart_value_mismatch` 即 error）；
- 把每个柱值**印在柱顶**（`bar_values_in_svg` 检查），非数值单元格渲染「N/A」标记绝不杜撰；
- 支持 `significance: [{"a": "组A", "b": "组B", "label": "**"}]` 显著性括线，`lower/upper` 画非对称须线，折线图画置信带。

### 3.6 保源编辑 edit_source（编辑案例）
- `file`：提供的可编辑源（SVG/PPTX），相对 `/input`。
- `ops`：`set_text`（整段替换）/`set_text_strip`（`pattern` 正则只替换匹配片段，可按文本内容定位目标）/`recolor`（元素级换色）；每条 op 必须有 `reason` + `evidence`（逐字 quote + locator）。
- 实现为字节级最小改动：**未修改部分与原文逐字节一致**；未命中的 op 记 error `edit_op_missed`（fail-closed，绝不静默部分编辑）。
- 产出 `edited_<原名>` + `edit_report.json`（ops_applied/missed/changed/字节数）+ 真实渲染预览（SVG→PNG；PPTX→soffice PDF）。

### 3.7 可编辑 Office 交付（PPTX）
当 `output_contract` 含 office/pptx/slide/diagram 键或 `deliverables` 含 `pptx` 时，runner 用**纯标准库 OOXML 生成器**产出 `graphical_abstract.pptx`（原生可编辑文本框 + 矩形图形，四面板 + 柱图原生形状），并用 soffice 生成 `office_preview.pdf` 供检查。评测沙箱**没有 pip/python-pptx**，所以不用第三方库。

### 布局模板- `flow`：标题下机制带（若有实体）+「问题|方法|结果|结论」四栏左→右（默认）。
- `center`：中央视觉区（机制图/图表）+ 四角紧凑面板。
- `staged`：四栏纵向堆叠（自上而下阅读，各栏高度按内容自适应）。
- `panel`：2×2 网格。

选模板原则：单条通路/流程用 `flow`；一个中心发现带数据图、或双条件对照用 `center`（两实体+中心图表）；分阶段时序用 `staged`；要素较均衡用 `panel`。不提供「comparison/双列对照」模板：spec 只有单套四要素，无法机械拆出双臂，对照场景交给 `center` 或 `staged`。面板高度按内容自适应，画布高度不足时自动加高（上限 2600 px），不做静默溢出。

## 4. 科学诚信硬规则（脚本强制 + Agent 遵守）

1. **数字严格回证**：图中出现的每个数字（值、坐标、单位内数字）都要在文本材料中逐字命中；追不到的在 `number_check` 标 `unanchored` 不擅自补造，且**文本材料下未回证会记 `unanchored_number` 使状态降为 `partial`**，页脚同时列出未回证数字清单。
2. **来源逐字锚定**：每个实体/关系/结论的 `sources[].quote` 必须能在材料中逐字找到（连字/连字符/全半角归一后匹配）；文本材料下找不到记 `unanchored_source` → `partial`，二进制/隐藏材料则标「agent 解析，仅机器不可复核」。
3. **台账不自证**：`facts.json` 的引文不是锚定语料本身——文本材料可读时台账引文必须与材料逐字一致（`fact_not_verbatim` 否则降级）；材料不可提取时才以台账为唯一证据并如实登记。
4. **表格零手抄**：表驱动图表的每个数据点都从真实数据文件单元格读出，渲染后回读 SVG `data-cell`/`data-value` 逐格核对（`chart_value_mismatch` 即 error）；非数值单元格渲染为「N/A」标记（`table_non_numeric` 警告），数据文件缺失/不可读记 error，绝不杜撰数值。
5. **因果 vs 相关**：非因果关系的标签若含因果词（导致/促进/驱动/上调…）会被 `causal_overstatement` 拦截。
6. **单位与基准**：有数值必带单位；双条件/对照场景每个发现必写比较基准，缺失标 `unclear_baseline`；有基准却无数值标 `missing_value`。
7. **四要素覆盖**：问题/方法/结果/结论缺一标 `missing_*`。
8. **诚实状态**：`success`（无 error/warning）/`partial`（有 warning）/`failed`（无实质内容）。渲染失败、材料缺失都要如实写入 `result.json`。
9. **确定性锁**：spec 归一化后取 sha256，写入 SVG 根 `data-spec-hash` 与 `provenance.json`/`result.json`；同一 spec 必须逐字节复现 SVG，两次渲染不一致记为 error（`non_deterministic_render`）。
10. **只信磁盘二进制**：PNG 逐块走到 IEND、从 `pHYs` 读真实 DPI、校验宽高；PDF 校验 `%PDF` 头、尾部 `%%EOF`、`/MediaBox`、字体嵌入（`/FontFile`/`FontFile2`/`FontFile3`）与文本算子（含 zlib 解压流）；SVG 校验 `<text>`、分层、无位图嵌入。
11. **契约缺省即失败**：`output_contract` 的每个键都必须有值来源；无法映射的键记入 `unfilled_output_contract`，不静默丢键、不默认通过。
12. **编辑不静默**（fail-closed）：`edits` 工单未命中对象记 error `edit_not_applied` 并降级，SVG diff 的 `removed` 非空即失败；`edit_source` 保源编辑同样 fail-closed（未命中 op 记 `edit_op_missed`），且**未修改部分必须与源文件逐字节一致**（`edit_report.json` 记录前后字节数）。

## 5. 输出文件

- `graphical_abstract.svg`：分层（`layer-title/mechanism/charts/panels/footer`）、稳定 id、文字为 `<text>`、`data-spec-hash`/`data-entity-id`/`data-relation-id`/`data-cell`/`data-value`/`data-full-label` 溯源属性、无位图嵌入、全画布不透明背景；机制图含区室带与膜带、关系修饰徽标；柱状图叠加 hatch 图案、折线加 dash 做灰度双编码；图表分类标签过窄时自动缩小字号并省略号截断（完整标签保留在 `data-full-label`）；若有数字未逐字回证，页脚会显式列出「⚠ 数字未逐字回证」。
- `graphical_abstract.png`：真实渲染（300 dpi；回退链 cairosvg→rsvg→inkscape→LibreOffice+poppler/gs→matplotlib，`result.json.exports` 记录实际渲染器）；逐块校验 IHDR 宽高、`pHYs`→DPI、IEND 完整性。
- `graphical_abstract.pdf`：矢量 PDF（真实渲染，1 页，物理尺寸=画布/dpi）；校验 `%%EOF`、`/MediaBox`、字体嵌入与文本算子。
- `result.json`：`case_id`、`status`、四要素、实体/关系、`sources`、`numbers`、`files`、`checks`（含几何碰撞审计：`text_collision`/`text_over_entity`/`canvas_overflow`/`font_floor` 为 warning，`edge_text_collision`/`line_pierces_entity` 为 info）、`chart_check`、`facts`、`tables`、`rubric16`（16 点评分自检）、`exports`、`source_check`、`number_check`、`changelog`、`diff`、`auto_changes`（本 agent 相对基线输出做了什么的结构化清单）、`gain_evidence`（新增/方法/证据三类增益证据）、`uncertainty`、`limits`、`output_contract`（回填全部原始字段）与 `unfilled_output_contract`。
- 编辑案例额外产出：`edited_<原名>`（字节级最小改动的源文件）、`edit_report.json`（applied/missed/changed/bytes_before/bytes_after）、`graphical_abstract.png/pdf`（编辑后真实渲染预览）。
- Office 契约额外产出：`graphical_abstract.pptx`（原生可编辑 OOXML，纯标准库生成）、`office_preview.pdf`（soffice 渲染预览；沙箱无 soffice 时如实标注跳过）。
- `provenance.json`：元素→来源映射 + 数字清单 + 材料文件可读性。
- `source_check.json`：逐条来源与数字的回证结果。
- `preflight.json`：打包与导出自检。

## 6. 最小示例（自建非正式材料，非官方案例）

`examples/material_signal.txt` 与 `examples/spec_flow_signal.json` 是随提交自带的可运行示例（明确标注为自建材料，非官方正式案例）。复现：

```bash
cd <submission根目录>
python3 src/runner.py --spec examples/spec_flow_signal.json --input examples --work /tmp/w --out /tmp/o
python3 src/runner.py --selfcheck
```

预期 `/tmp/o` 下生成 `graphical_abstract.svg/png/pdf` + `result.json` + `provenance.json` + `source_check.json` + `preflight.json`。

## 7. 局限与失败处理

- 布局是确定性计算：文字宽度用沙箱实测字体度量（matplotlib FT2Font，CJK 回退 Noto Sans CJK），几何碰撞用包围盒相交比审计；复杂拓扑可能仍需 `edits` 微调。
- 文本材料才能做逐字回证；二进制 PDF 由 Agent 解析，runner 会如实登记「binary pdf (agent parses)」。
- 无 cairosvg/rsvg/inkscape 时走 LibreOffice+poppler/gs；仍失败才用 matplotlib 回退（预览，字体可能不同），并如实记录渲染器。
- 文字过多会触发 `panel_overflow`/`text_density_high`：压缩措辞、删辅助细节，而不是缩小字号到不可读。
- 图例/分类标签按实测宽度自适应（精简图例、截断加 `data-full-label`），保证可读不重叠。
- 任何异常都写进 `result.json.limits` 与 `uncertainty`，不要静默截断或伪造成功。
- 回归保障：仓库 `tests/` 下含 21 个用例（含两篇真实论文 PMC1483830 / PMC6171875、置信区间+显著性图表、保源编辑、PPTX 契约与 6 个负例：表格缺失、非数值单元格、台账引用未解析、台账引文伪造、未知关系类型、编辑未命中），`ga-dev/run_tests.py` 一键全量回归，改动前先跑。
