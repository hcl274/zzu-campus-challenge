---
name: graphical-abstract
description: >
  Turn a real research paper or research material into a single-page, editable
  scientific graphical abstract (研究问题 → 方法 → 核心结果 → 结论) with native
  SVG (selectable text, stable ids, semantic layers, source-preserving edits),
  real PNG/PDF exports, and a provenance/source-anchoring audit trail. Trigger
  whenever the task asks to create, revise, or export a graphical abstract,
  visual abstract, one-page research summary, or paper figure from actual
  source material (paper PDF, figure, table, or case description). Deterministic
  Python tooling does layout/charts/export; the agent's job is the semantic
  part: extract entities, relations, numbers and conclusions that are actually
  supported by the material. Never invent entities, values, units, or arrows.
---

# Graphical Abstract Skill（制作可编辑的科研图形摘要）

把一个真实科研材料压缩成一页**结构清晰、科学准确、视觉专业、可继续编辑、来源可核验**的图形摘要。科学内容由推理 Agent 提取，版式/图表/导出由本 Skill 的确定性脚本完成 —— 同一份 `spec.json` 一定得到结构一致的图稿。

## 1. Runtime contract（不要改动）

- 输入：`/input/case.json` 与 `/input/task.md`，以及 `case.json` 里列出的真实材料文件（PDF 是事实依据，必须解析真实 PDF，不依据文件名或领域标签臆测）。
- 工作目录：`/app/work`（中间产物，含 `spec.json`）。
- 输出目录：`/app/output`（可编辑 SVG + PNG + PDF + `result.json` 等）。
- Skill 脚本安装于 `/skills/weekly-skill/src/`。若路径不同，用 `find /skills -name runner.py -path '*weekly-skill*'` 定位。
- 预算：64 次模型请求、900 秒、单次回复 16384 tokens（含推理）。尽早写出 `spec.json` 与 `result.json` 草稿，再增量改进。熔断点前置：模型请求 ≥48 次或运行 ≥700 秒时停止新步骤、落盘收尾；64/900 为硬上限。每次步骤后都保证 `result.json` 是合法 JSON。

## 2. 工作流（逐步执行）

### Step A — 读真实材料
1. 读 `/input/case.json`：拿 `case_id`、`output_contract`（务必原样保留所有字段）、材料文件清单。
2. 读 `/input/task.md` 与每个材料文件。PDF 用可用工具（`pdftotext`/`pdftoppm`/OCR）解析正文、图表与图注；数值只采自真实文件。

### Step B — 提取与筛选（Agent 的语义工作）
从材料提取并填入 `spec.json`：
- 研究问题、方法、核心结果、结论四要素（每项带原文定位）。
- 科学实体（分子/细胞/材料/器件/样本）、实体间关系（带方向与关系类型）。
- 核心数据（值、单位、比较基准、误差、样本量）与图表。
- **核心证据 vs 辅助细节**：只上图面放得下、有证据支持的主发现；细节进图注或删除并记录理由。
- 不得把「相关/关联」改写成「因果」，不得夸大贡献。

### Step C — 写 `/app/work/spec.json`
按第 3 节 schema 写。每个实体、关系、数值、面板结论都带 `sources`（`quote` 为逐字摘录，`locator` 为图号/章节/页码）。

### Step D — 确定性渲染
```bash
python3 /skills/weekly-skill/src/runner.py \
  --case /input/case.json --task /input/task.md \
  --spec /app/work/spec.json --work /app/work --out /app/output
```
产出 `graphical_abstract.svg`（可编辑源）、`graphical_abstract.png`、`graphical_abstract.pdf`、`result.json`、`provenance.json`、`source_check.json`、`preflight.json`。

### Step E — 复核与迭代
读 `result.json` 的 `checks.issues` 与 `number_check`/`source_check`：修正未锚定数字、缺单位、因果夸大、面板溢出，重新跑 Step D。必要时用 Step F 的编辑工单做局部修改。

### Step F — 源保真编辑（可选）
在 `spec.json` 顶层加 `edits` 数组，改标签/位置/颜色/边；runner 会生成 `graphical_abstract_edited.svg` 并给出 diff（`removed` 非空即失败）。

### Step G — 交付
确认 `/app/output/result.json` 含 `case_id`、全部原始 `output_contract` 字段、诚实 `status`、`sources`、`uncertainty`、`changelog`。真实 SVG/PNG/PDF 都在。部分结果要写明限制。

## 3. spec.json schema

```json
{
  "title": "一句话标题",
  "layout": "flow | center | staged | panel | comparison",
  "canvas": {"width": 1600, "height": 900, "dpi": 300},
  "style": {},                       // 可选，覆盖字体/字号/配色
  "question": {"heading": "研究问题", "text": "...", "sources": [{"quote": "...", "locator": "..."}]},
  "method":   {"heading": "方法", "text": "...", "steps": [{"label": "...", "sources": [...]}], "sources": [...]},
  "results":  {
    "heading": "核心结果",
    "findings": [{"label": "...", "value": "18", "unit": "%", "baseline": "对照组 42%", "sources": [...]}],
    "charts": [{"id": "c1", "kind": "bar|line|points", "title": "...",
                 "categories": ["A", "B"],
                 "series": [{"label": "...", "values": [1, 2], "unit": "...", "error": [0.1, 0.2], "source": {...}}],
                 "source": {...}}],
    "sources": [...]
  },
  "conclusion": {"heading": "结论", "text": "...", "qualification": "...(适用条件/局限)", "sources": [...]},
  "entities":  [{"id": "X", "label": "X 蛋白", "role": "蛋白", "sources": [...]}],
  "relations": [{"id": "r1", "source": "X", "target": "Y", "kind": "inhibits|causes|promotes|correlates|associates|sequence|contains|transforms|binds|regulates", "label": "...", "sources": [...]}],
  "edits":     [{"op": "set_label|recolor|move", "id": "X", "value": "...", "dx": 0, "dy": 0}],
  "materials": ["relative/path.txt"]   // 可省略；runner 会从 case.json 自动补
}
```

### 关系类型（箭头语义，自动映射）
`causes/promotes`→实线箭头；`inhibits`→T 型抑制；`correlates/associates`→虚线（**非因果，绝不画实线箭头**）；`sequence`→细箭头；`contains/member/binds`→无箭头线；`transforms`→实线箭头；`regulates`→空心箭头（方向未明）。图中底部图例说明这些语义。

### 布局模板
- `flow`：标题下机制带（若有实体）+「问题|方法|结果|结论」四栏左→右（默认）。
- `center`：中央视觉区（机制图/图表）+ 四角紧凑面板。
- `staged`：四栏纵向堆叠（自上而下阅读，各栏高度按内容自适应）。
- `panel`：2×2 网格。

选模板原则：单条通路/流程用 `flow`；一个中心发现带数据图、或双条件对照用 `center`（两实体+中心图表）；分阶段时序用 `staged`；要素较均衡用 `panel`。不提供「comparison/双列对照」模板：spec 只有单套四要素，无法机械拆出双臂，对照场景交给 `center` 或 `staged`。面板高度按内容自适应，画布高度不足时自动加高（上限 2600 px），不做静默溢出。

## 4. 科学诚信硬规则（脚本强制 + Agent 遵守）

1. **数字严格回证**：图中出现的每个数字（值、坐标、单位内数字）都要在文本材料中逐字命中；追不到的在 `number_check` 标 `unanchored` 不擅自补造，且**文本材料下未回证会记 `unanchored_number` 使状态降为 `partial`**。
2. **来源逐字锚定**：每个实体/关系/结论的 `sources[].quote` 必须能在材料中逐字找到（连字/连字符/全半角归一后匹配）；文本材料下找不到记 `unanchored_source` → `partial`，二进制/隐藏材料则标「agent 解析，仅机器不可复核」。
3. **因果 vs 相关**：`correlates/associates` 的标签若含因果词（导致/促进/驱动/上调…）会被 `causal_overstatement` 拦截。
4. **单位与基准**：有数值必带单位；双条件/对照场景每个发现必写比较基准，缺失标 `unclear_baseline`；有基准却无数值标 `missing_value`。
5. **四要素覆盖**：问题/方法/结果/结论缺一标 `missing_*`。
6. **诚实状态**：`success`（无 error/warning）/`partial`（有 warning）/`failed`（无实质内容）。渲染失败、材料缺失都要如实写入 `result.json`。
7. **确定性锁**：spec 归一化后取 sha256，写入 SVG 根 `data-spec-hash` 与 `provenance.json`/`result.json`；同一 spec 必须逐字节复现 SVG，两次渲染不一致记为 error（`non_deterministic_render`）。
8. **只信磁盘二进制**：PNG 逐块走到 IEND、从 `pHYs` 读真实 DPI、校验宽高；PDF 校验 `%PDF` 头、尾部 `%%EOF`、`/MediaBox`、字体嵌入（`/FontFile`/`FontFile2`/`FontFile3`）与文本算子（含 zlib 解压流）；SVG 校验 `<text>`、分层、无位图嵌入。
9. **契约缺省即失败**：`output_contract` 的每个键都必须有值来源；无法映射的键记入 `unfilled_output_contract`，不静默丢键、不默认通过。

## 5. 输出文件

- `graphical_abstract.svg`：分层（`layer-title/mechanism/charts/panels/footer`）、稳定 id、文字为 `<text>`、`data-spec-hash`/`data-entity-id`/`data-relation-id`/`data-value` 溯源属性、无位图嵌入、全画布不透明背景；柱状图叠加 hatch 图案、折线加 dash 做灰度双编码；若有数字未逐字回证，页脚会显式列出「⚠ 数字未逐字回证」。
- `graphical_abstract.png`：真实渲染（300 dpi；回退链 cairosvg→rsvg→inkscape→LibreOffice+poppler/gs→matplotlib，`result.json.exports` 记录实际渲染器）；逐块校验 IHDR 宽高、`pHYs`→DPI、IEND 完整性。
- `graphical_abstract.pdf`：矢量 PDF（真实渲染，1 页，物理尺寸=画布/dpi）；校验 `%%EOF`、`/MediaBox`、字体嵌入与文本算子。
- `result.json`：`case_id`、`status`、四要素、实体/关系、`sources`、`numbers`、`files`、`checks`、`exports`、`source_check`、`number_check`、`changelog`、`diff`、`uncertainty`、`limits`、`output_contract`（回填全部原始字段）与 `unfilled_output_contract`。
- `provenance.json`：元素→来源映射 + 数字清单 + 材料文件可读性。
- `source_check.json`：逐条来源与数字的回证结果。
- `preflight.json`：打包与导出自检。

## 6. 最小示例（自建非正式材料，非官方案例）

`tests/material_signal.txt` 与 `tests/spec_flow_signal.json` 是可运行示例（明确标注为自建材料）。复现：

```bash
cd <submission根目录>
python3 src/runner.py --spec tests/spec_flow_signal.json --input tests --work /tmp/w --out /tmp/o
python3 src/runner.py --selfcheck
```

预期 `/tmp/o` 下生成 `graphical_abstract.svg/png/pdf` + `result.json` + `provenance.json` + `source_check.json` + `preflight.json`。

## 7. 局限与失败处理

- 布局为确定性近似（文字宽度用 CJK/拉丁启发式估算），复杂拓扑可能需 `edits` 微调。
- 文本材料才能做逐字回证；二进制 PDF 由 Agent 解析，runner 会如实登记「binary pdf (agent parses)」。
- 无 cairosvg/rsvg/inkscape 时走 LibreOffice+poppler/gs；仍失败才用 matplotlib 回退（预览，字体可能不同），并如实记录渲染器。
- 文字过多会触发 `panel_overflow`/`text_density_high`：压缩措辞、删辅助细节，而不是缩小字号到不可读。
- 任何异常都写进 `result.json.limits` 与 `uncertainty`，不要静默截断或伪造成功。
