# spec.json 完整 schema（v2）

runner 只做确定性几何与导出；科学内容全部来自本文件。**同一条 spec 必须渲染出逐字节一致的 SVG**
（归一化后 sha256 写入 SVG 根 `data-spec-hash` 与 `result.json.spec_sha256`）。

## 1. 骨架

```json
{
  "schema": "2",
  "title": "一句话标题（含核心结论的方向）",
  "layout": "flow | center | staged | panel",
  "canvas": {"width": 1600, "height": 900, "dpi": 300},
  "style": {},                          // 可选：覆盖字体/字号/配色
  "facts_file": "facts.json",           // 可选：证据台账（见 §5）
  "question":  {"heading": "研究问题", "text": "...", "sources": [...]},
  "method":    {"heading": "方法", "text": "...", "steps": [{"label": "...", "sources": [...]}], "sources": [...]},
  "results": {
    "heading": "核心结果",
    "findings": [{"label": "...", "value": 18, "unit": "%", "baseline": "对照组 42%", "sources": [...]}],
    "charts": [ /* §4 */ ],
    "sources": [...]
  },
  "conclusion": {"heading": "结论", "text": "...", "qualification": "适用条件/局限", "sources": [...]},
  "compartments": [{"id": "cytoplasm", "label": "Cytoplasm", "order": 2}],
  "entities":  [{"id": "X", "label": "X 蛋白", "role": "protein", "compartment": "cytoplasm", "sources": [...]}],
  "relations": [{"id": "r1", "source": "X", "target": "Y", "kind": "phosphorylates", "label": "...", "sources": [...]}],
  "numbers":   [{"value": 18, "unit": "%", "context": "X 组增殖率", "sources": [{"ref": "F2"}]}],
  "scale_bar": {"length": 50, "unit": "µm", "label": "50 µm", "panel": "microscopy", "sources": [...]},
  "requires_scale_bar": false,          // 任务要求比例尺但材料未给数值时置 true（会如实报缺失）
  "edits":     [{"op": "set_label|recolor|move", "id": "X", "value": "...", "dx": 0, "dy": 0}],
  "edit_source": { /* §6 */ },
  "deliverables": ["pptx"],             // 契约要求 Office 件时启用
  "materials": ["relative/path.txt"]    // 可省略；runner 从 case.json 自动补
}
```

`sources[]` 的每一项是 `{"quote": "逐字引文", "locator": "p3 / 图2B / 表1行3"}` 或台账引用 `{"ref": "F3"}`。
**没有引文的来源等于没有来源**：四要素、findings、charts 缺来源是 blocking。

## 2. 实体角色（受控词表）

`gene/mrna/mirna/species` 自动斜体（排印即声明）；`receptor/transporter` 强制进入 membrane 区室（双层膜带、节点跨膜）。
其余：`protein/kinase/phosphatase/enzyme/complex/family/ligand/ion/small_molecule/tf/cell/tissue/organism/process/stimulus/material/device/sample/drug/inhibitor/antibody/target/biomarker/phenotype/outcome`。
词表外 role 记 `unknown_role`（咨询性）。

## 3. 关系类型 → 箭头语义（自动映射，页脚有图例）

| kind | 画法 | 含义 |
|---|---|---|
| `causes/promotes/activates/transforms` | 实线箭头 | 因果/促进/转化 |
| `inhibits/transcription_down` | T 型端 | 抑制 |
| `correlates/associates` | 虚线，无箭头（`association` 双端圆点） | 相关/关联，**非因果** |
| `translocation/transcription_up` | 虚线箭头 | 易位/转录调控 |
| `phosphorylates/dephosphorylates/ubiquitinates` | 箭头 + 边中点徽标 P / −P / Ub | 修饰 |
| `contains/member/binds` | 无箭头线 | 结构关系 |
| `regulates/recruits/converts` | 空心箭头 | 方向未明/转化 |

非因果 kind 的 `label` 若含因果词（导致/促进/驱动/上调…）→ `causal_overstatement`（blocking）。

## 4. 图表

**表驱动（默认，零手抄）**：

```json
{"id": "c1", "kind": "bar|line|points", "title": "...", "unit": "%",
 "source_file": "data/table1.csv", "category_column": "Group",
 "value_column": "Mean", "error_column": "SD", "lower_column": "CI_lo", "upper_column": "CI_hi",
 "significance": [{"a": "对照组", "b": "X过表达组", "label": "**"}],
 "sources": [...]}
```

- runner 逐格读 CSV/TSV/JSON/XLSX，写 `data-cell`/`data-value`，渲染后回读逐格核对（`chart_value_mismatch` = error）。
- 每个柱值印在柱顶（`data-val-label`），非数值单元格画「N/A」且**绝不补数**（`table_non_numeric` = blocking）。
- 支持 ±误差、非对称置信区间、显著性括线、折线置信带；系列用颜色 + hatch/线型双编码（灰度可读）。
- 内联图表（无 `source_file`）仍支持 `categories` + `series[{label,values,unit,error}]`，但数值同样要过 `number_check`。

## 5. 证据台账 facts.json（ref-by-id）

```json
{"facts": [{"id": "F1", "text": "≤30 词的逐字引文", "locator": "p3 或 [p3:M]", "source": "material.txt"}]}
```

- 未解析的 id → error `unresolved_fact_ref`（绝不静默放行）。
- 文本材料可读时，台账引文**必须**与材料逐字一致，否则 `fact_not_verbatim`（blocking）：台账不能自证。
- 引文超 30 词时 stderr 提醒拆分。
- runner 现在会真的解析 PDF（`pdftotext -layout` → `pypdf`），逐页建索引；`source_check.json` 里每条引文会带 `page`。

## 6. 保源编辑 edit_source（编辑案例）

```json
{"file": "input/figure.svg",
 "ops": [{"op": "set_text|set_text_strip|recolor", "id": "panel-result",
          "pattern": "42%", "value": "18%", "reason": "修正主结果数值",
          "evidence": [{"quote": "增殖率由 42% 降至 18%", "locator": "material.txt p2"}]}],
 "evidence": [...]}
```

字节级最小改动：未修改部分与原文**逐字节一致**；未命中 op 记 error `edit_op_missed`（fail-closed）；
产出 `edited_<原名>` + `edit_report.json`（applied/missed/changed/bytes_before/bytes_after）+ 真实渲染预览。

## 7. 版面模板

| 模板 | 结构 | 适用 |
|---|---|---|
| `flow` | 标题 → 机制带 → 四栏（结果栏加宽 + 高亮） | 单条通路/流程（默认） |
| `center` | 中央视觉区（机制图或图表）+ 四角面板 | 一个中心发现、双条件对照 |
| `staged` | 四栏纵向堆叠，高度按内容自适应 | 分阶段时序 |
| `panel` | 2×2 网格 | 四要素较均衡 |

面板高度按内容自适应，画布不足时自动加高（≤2600 px），不做静默溢出。
