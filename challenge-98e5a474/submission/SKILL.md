---
name: scientific-diagram
description: >
  Generate and edit publication-grade, fully editable scientific diagrams
  (mechanism/pathway maps, flowcharts, hierarchy diagrams, concept maps, and
  data-driven charts) as native SVG with selectable text, stable object IDs,
  per-element source anchors (verbatim quotes), source-preserving local edits
  with byte-level preservation proof, machine-readable scientific-consistency
  checks, and verified PNG/PDF export. Trigger whenever the task asks to
  draw, revise, or export a scientific schematic, mechanism, pathway,
  structure, or figure from real research material (paper, figure, table,
  data file, or an existing SVG draft).
---

# scientific-diagram — publication-grade editable diagrams with evidence anchors

Pipeline: `材料 → 实体/关系抽取 → 布局 → 分层可编辑 SVG → 质检 → PNG/PDF → result.json`.
The deterministic toolkit (`src/`) does layout, rendering, validation, export. The
agent does the *semantic* work: read the actual source files and extract only what
the material supports. Never invent entities, values, units, or arrow directions.

## 1. 触发与最短成功路径

**运行时契约（不变）**：Agent 读 `/input/case.json`、`/input/task.md` 与 `/input`
下的材料（PDF 是真实来源，解析它，不信任文件名）→ 在 `/app/work/spec.json` 写规格 →
用固定命令运行 → 产物落 `/app/output`。预算：64 模型请求 / 900 s / 单响应 16384 token。
工具链安装于 `/skills/weekly-skill/src/`（找不到时：
`find /skills -name runner.py -path '*weekly-skill*' 2>/dev/null`）。

**4 步最短成功路径**：

1. **读材料** — 读 `case.json`（`case_id`、`materials`、`output_contract`）、`task.md`、
   每个材料文件。PDF 用 `pdftotext` 读文本 + 渲染页看图（`/app/work/source-page-N.png`）。
   记录每个发现的 locator（真实材料路径+页码/行号）与逐字 quote。不按标签/文件名脑补。
2. **写 spec** — 按案例类型（机制图 / 图表 / 编辑，见 §3）写 `/app/work/spec.json`。
   合法 JSON：无注释、无尾逗号；大 spec 分两次写（先 entities/relations 主骨架落盘，
   再追加 visual_review 段，防 16K 截断出非法 JSON）。
3. **运行（唯一正确调用，原样执行，不得加任何参数）**：
   ```bash
   python3 /skills/weekly-skill/src/runner.py --case /input/case.json --task /input/task.md --input /input --work /app/work --out /app/output
   ```
4. **读结果并修复** — runner 打印 `status`。非 `success` 时读
   `/app/output/result.json` → `checks.issues[]`，按 code 修 spec（速查表见 §2），
   **同一条命令**重跑（幂等）。最多 3 轮；之后保留 `partial` + `limits` 交付。

**红线（违反=失败）**：给 runner 加任何参数；手写/篡改 result.json（只能由 runner 生成）；
编造 findings、sha256、数值、quote 换 success；`materials` 写 `[]`（会覆盖 case.json
真实材料清单，导致 PDF 不渲染、引文无法重锚定——要么整键省略由 runner 自动取
case.json 清单，要么逐字照抄 case.json 的 materials 列表）。

## 2. 迭代7 门禁政策与修复循环

**status 判定**（result.json `status` ∈ `failed`/`blocked`/`partial`/`success`）：
存在任何 error 或 warning → `partial`；`failed`=无有效实体或崩溃；`blocked`=编辑案例
无源 SVG/无 edits。`success` = 零 error 零 warning。**advisory 级 issue 不降级**，
照常记入 `checks.issues`/`verification`/`limits`（法官可见）。

**warning（会降级，必须清零）**：

| 类 | code |
|---|---|
| 证据 | `quote_not_anchored`、`label_not_in_quote`、`numeric_not_in_quote`、`no_quote_anchored`、`missing_source`、`unresolved_endpoint`、`unknown_relation_type`、`isolated_entity`、`contradiction`、`relation_type_wording_mismatch` |
| 视觉复核结构 | `visual_review_missing`（有图无记录）、`visual_review_unknown_source`、`visual_review_bad_page`、`visual_review_bad_sha256`、`visual_review_no_findings` |
| 编辑 | `edit_stale_op`、`edit_postcondition_failed`、`edit_ambiguous`、`edit_not_found`、`edit_bad_value`、`preservation_violated`、`runtime_proof_failed` |
| 图表一致性 | `chart_missing_value`、`chart_reverse_mismatch`、`legend_mismatch`、`chart_legend_unused` |
| 导出 | `png_blank`、`pdf_no_text_layer`、`pdf_blank` 等 error/warning（机器自动产生） |

**advisory（不降级，但尽量按规范写好）**：`visual_review_dual_dim_missing` /
`_bad_value` / `dim_not_passed`（诚实写 failed/unavailable）；`visual_review_preview_missing`；
`visual_evidence_missing`（图源元素在 findings 中未逐一提及——覆盖率记入 result.json）；
`chart_blank_cell`、`chart_type_fallback`、`chart_log_scale_dropped`；`missing_unit`；
布局类（`node_overlap`/`text_overflow` 等机器检查）；印刷密度提示。

**code→修法速查**：`quote_not_anchored`→quote 改为材料原文逐字摘录；`label_not_in_quote`→
sources 引文里含标签词；`numeric_not_in_quote`→数字照抄材料且格式一致；`unresolved_endpoint`→
from/to（source/target）改指向已有实体 id；`visual_review_*`→按 §3.1-E3 两段式照抄；
`isolated_entity`→补一条有依据的关系或删除该实体；`contradiction`→保留有依据的一条、
另一条降级为 uncertainty 说明，绝不编造。**修不动就诚实交付**：绝不靠编 findings/hash/
数值换 success；保留 partial 与 limits。

**spec.json 硬规则**：合法 JSON；`materials` 省略或逐字照抄 case.json，绝不 `[]`；
大 spec 两次落盘；不加 CLI 参数；不手写 result.json。

**预算纪律**：约 40% 预算（请求数与时间）前完成第一版合规交付并落盘 partial；最后
120 秒留给导出与 result.json 核验；达到 45 请求或 700 秒立即收尾交付现状（诚实
partial 好过超时无产出）。

## 3. 分案例流程

### 3.1 机制图（PDF 材料）——figure03 类生物论文机制图抽取

**A. 读材料**：读 `task.md` + `case.json` + 实际材料。PDF：`pdftotext -layout <pdf> -`
读文本；渲染页用 `read_image`/平台看图工具逐张查看 `/app/work/source-page-N.png`
（首次运行后由 runner 生成，见 E3）。文本里没有的箭头/框/分支只能看图得到。
不确定的内容记 `uncertainty`，不脑补。

**B. 实体清单**：`{id, label, category, panel?, attrs?, sources[], uncertainty?}`。
`id` 唯一稳定 ASCII（`kinase_x`、`step1`，不重编号）；`label` 用来源原词（含单位则保留）；
`category` ∈ `protein/gene/rna/metabolite/process/condition/treatment/structure/organelle/
cell/tissue/concept/group`（驱动配色与图例）；`sources[].locator` 用真实材料路径+页码/行号，
`quote` 逐字摘录。每个实体至少 1 条 source，缺 source 是缺陷。

**C. 关系（11 类型表 + 方向规则）**：

| 来源措辞（EN / 中文） | type | 箭头 |
|---|---|---|
| activates / promotes / induces / 激活、促进、诱导 | `activates` | → |
| inhibits / blocks / suppresses / 抑制、阻断、下调 | `inhibits` | ⊣（T-bar 在 target 端） |
| binds / interacts with / 结合、相互作用 | `interacts` | — |
| phosphorylates / ubiquitinates 等修饰（依声明的符号） | `activates` 或 `regulates` | → |
| transports / secretes / 转运、分泌（路径未显示时） | `causes` (+uncertainty) | → |
| contains / is part of / 包含、组成 | **区室，不是边**（见下） | 容器框 |
| before / after / then / 先、随后 | `precedes` / `follows` | → |
| A 与 B 并列/同一层级 | `parallel` | —（虚线） |
| 物理相邻 | `spatial` | —（点线） |
| 图例映射/对应 | `corresponds_to` | —（点线） |
| 有调节但符号未知 | `regulates` (+uncertainty) | →（空心/无符号） |

方向规则（最常见失败点，每条箭头查两遍）：
- "A activates B" ⇒ `source=A, target=B`；"B is activated by A" 同样 `A→B`。
- 被动语态："Y is phosphorylated by X" / "Y 被 X 磷酸化" ⇒ `source=X, target=Y`。
  "by/被" 后是箭尾，前面是箭头。
- 否定句："X does not activate Y" ⇒ 不画正向箭头，记入 `uncertainty`；
  仅在来源明确说抑制时用 `inhibits`。
- 来源未说方向 ⇒ `interacts` + `uncertainty: "direction not stated in source"`，不猜。
- 表格 A→B→C 转录链 ⇒ 拆成 A→B 与 B→C 两条，不写三元组。
- T-bar：每条 `inhibits` 必须渲染成 target 端平头 T-bar；渲染后逐条复查。
- 反馈环：来源有反馈（如负反馈）→ 保留；布局自动画虚线下方回环（DFS 回边检测），
  不要为"整洁"删反馈边。
- **区室住所 vs 目的地**："X is in the nucleus" ⇒ X 的住所（compartment 成员）；
  "X translocates into the nucleus" ⇒ 目的地（一条 directed 边，不要嵌套 X 进核）。
  包含关系一律用 `compartments: [{id, label, members[], sources[]}]` 画虚线圆角容器
  （成员写实体 id，实体上可加 `"compartment": "<cid>"`），**不要画 contains/part_of 边**。
- 图例↔符号双向 1:1：每个图例项恰对一个绘制符号，每个绘制符号必入图例；缺项是缺陷。
- 多面板：实体用 `panel` 标子图徽章 a/b/c，面板内关系留在面板组内。
- 无法辨认的图元：画虚线并写 `uncertainty`；最多两轮修复后按 partial 交付。

**D. spec 模板**（合成示例，非任何正式案例答案）——两阶段：先写主骨架，运行一次后按
E3 补 visual_review：

```json
{
  "synthetic_example": true,
  "layout_type": "flow",
  "figure_title": "Synthetic: Kinase X signalling cascade (illustrative only)",
  "materials": [
    {"type": "pdf", "path": "synthetic-figure03.pdf"},
    {"type": "text", "path": "synthetic-figure03.txt"}
  ],
  "entities": [
    {"id": "ligand_l", "label": "Ligand L", "category": "metabolite", "panel": "a",
     "attrs": {"EC50": {"value": 1.2, "unit": "nM", "source": {"locator": "synthetic-figure03.txt L3", "quote": "EC50 = 1.2 nM"}}},
     "sources": [{"locator": "synthetic-figure03.pdf p2", "quote": "Ligand L binds Kinase X"}]},
    {"id": "kinase_x", "label": "Kinase X", "category": "protein", "panel": "a",
     "sources": [{"locator": "synthetic-figure03.pdf p2", "quote": "Kinase X phosphorylates TF Y"}]},
    {"id": "tf_y", "label": "TF Y", "category": "protein", "panel": "b",
     "compartment": "nucleus",
     "sources": [{"locator": "synthetic-figure03.pdf p3", "quote": "TF Y accumulates in the nucleus"}]}
  ],
  "relations": [
    {"id": "r1", "source": "ligand_l", "target": "kinase_x", "type": "activates",
     "strength": "established",
     "sources": [{"locator": "synthetic-figure03.pdf p2", "quote": "Ligand L activates Kinase X"}]},
    {"id": "r2", "source": "kinase_x", "target": "tf_y", "type": "inhibits",
     "strength": "proposed",
     "sources": [{"locator": "synthetic-figure03.pdf p3", "quote": "Kinase X inhibits TF Y"}]}
  ],
  "compartments": [
    {"id": "nucleus", "label": "Nucleus", "members": ["tf_y"],
     "sources": [{"locator": "synthetic-figure03.pdf p3", "quote": "TF Y accumulates in the nucleus"}]}
  ],
  "style": {"preset": "nature_single"},
  "visual_review": []
}
```

**E. 运行与修复循环**：运行 §1 固定命令（不加参数）→ 读 `/app/output/result.json`
`checks.issues[]` → 按 §2 速查表修 spec → 同一条命令重跑（幂等，runner 每次覆盖产物）。
≤3 轮。

**E3. 两段式视觉复核（关键流程，机制图必做）**：
- 第一段：spec 可含 `"visual_review": []`，运行一次。从 `/app/output/materials.json`
  的 `rendered_pages`（键=材料路径，每页含 `page`/`path`/`sha256`；结构为
  `files[].rendered_pages[]` 形态时同义）与 `result.json.rendered_source_pages`
  获取渲染页清单，逐张查看 `/app/work/source-page-N.png`（Agent 有看图能力；长 PDF
  选页由 `src/review.py:select_pdf_pages` 按任务文本中的 Fig N/图 N/panel 提及打分选取，
  无提及取前 8 页）。
- 第二段：把 visual_review 记录补全后重跑：`source` **逐字照抄** rendered_pages 的键名，
  `page`/`sha256` **逐字照抄**其值。**无法照抄时宁可整字段省略，绝不编造**。
  材料里的栅格图（png/jpg/tiff）同样需要记录（无需 page/sha256）。
- findings 模板：每个关系一句 `<实体A> <type> <实体B>`（一句话同时覆盖关系与其两端点
  实体），再补箭头/T-bar/区室成员/图例观察。这样 `visual_evidence_missing` 覆盖率为 0。
- 双维字段都写且 ∈ `passed`/`partial`/`failed`/`unavailable`：`source_relationship_review`
  （箭头方向是否与图一致）、`rendered_preview_review`（渲染预览质量）。图不可用时诚实写
  `failed`/`unavailable` 并在 findings 说明——这是诚实行为，仅 advisory 不降级。
- `preview_files` 可省略（省略最安全；若列出则文件必须真实存在）。

```json
{"visual_review": [
  {"source": "synthetic-figure03.pdf", "page": 2,
   "sha256": "<verbatim copy from materials.json rendered_pages>",
   "findings": ["Ligand L activates Kinase X (arrowhead at Kinase X)",
                "Kinase X inhibits TF Y (T-bar at TF Y)",
                "TF Y inside Nucleus compartment",
                "protein legend swatch matches node fill"],
   "source_relationship_review": "passed",
   "rendered_preview_review": "passed"}
]}
```

**新字段（迭代7）**：`figure_title` 图题；`entity.panel` 子图徽章 a/b/c；
`entity.attrs{name,value,unit}` 数值与单位上画面（value 必须来自材料）；
`relation.strength` ∈ `established|proposed|inferred|uncertain|putative|conflicting`，
线型：established 实线、proposed 长虚线、inferred/uncertain/putative 短虚线、
conflicting 点线；图例自动补线型说明行。

### 3.2 图表（真实数据材料）——bar/line/scatter/grouped_bar/stacked_bar

spec：`{"kind": "chart", "chart": {...}}`。要点：
- `chart.type` ∈ `bar|line|scatter|grouped_bar|stacked_bar`；未知类型自动回落 `bar` +
  advisory `chart_type_fallback`（诚实回落，不假装成功）。
- `y_scale: "log"` 可写；非正值自动回落 `linear` + advisory `chart_log_scale_dropped`。
- `x_unit`/`y_unit` 轴单位、`x_label`/`y_label` 轴名、`title` 图题。
- 每行 `{"x":..., "y":..., "err":..., "n":..., "source": {"locator":..., "quote":...}}`：
  quote 逐字照抄材料（如 CSV 行），**数值格式与材料一致**（`1.2` 不写成 `1.20`）。
  可选轴/系列级 evidence。err/n 来源里有才写。
- 缺失值写 `null` 并省略该 mark 或说明（advisory `chart_blank_cell`，不降级）；
  y 缺失但 err/n 已声明、或 x 缺失而 y 存在 → error `chart_missing_value`（不发明数值）。
- 同一 rows 驱动 marks/轴/图例/`data_map.json`；每个 mark 带
  `data-x/data-y/data-source/data-source-records`，可追溯到来源行。
- 图例与已绘制系列双向集合相等（`legend_mismatch` 会降级）；反向回读
  `chart_reverse_mismatch` 会降级。

```json
{"synthetic_example": true, "kind": "chart",
 "chart": {"type": "bar", "title": "Synthetic: SOD-x activity by group",
           "x_label": "Group", "x_unit": null, "y_label": "Activity", "y_unit": "U/mg",
           "y_scale": "linear",
           "series": [{"name": "Synthetic SOD-x activity", "rows": [
             {"x": "Control", "y": 10.0, "err": 0.8, "n": 3,
              "source": {"locator": "synthetic-data.csv L2", "quote": "Control,10.0,0.8,3"}},
             {"x": "Treated", "y": 14.0, "err": 1.1, "n": 3,
              "source": {"locator": "synthetic-data.csv L3", "quote": "Treated,14.0,1.1,3"}}
           ]}]}}
```

### 3.3 编辑（已有 SVG 保源编辑）

spec：`{"kind": "edit", "edits": [...], "source_svg": "<材料中的 .svg 路径>"}`
（`source_svg` 或 `materials` 中的 .svg 均可定位源）。**不要带 entities**（带 entities
会走机制图分支）。要点：
- op 全集：`set_label`、`set_text`、`move`（绝对 `x/y` 或 `dx/dy`）、`recolor`、
  `set_attribute`（白名单 x/y/width/height/rx/ry/fill/stroke/stroke-width/font-size/
  font-family/opacity/text-anchor/transform）、`set_style`、`set_edge`（by `id` 或
  `from`/`to`）、`replace_text`（`tag`+1-based `index` 定位、`find/replace`、
  `expected_counts`、一次性 `swap_with`）、`group`、`add_node`、`remove`。
- 每个 op 可带 `reason` 说明与 `source`/evidence（`{locator, quote}`，quote 逐字）证明
  依据；`expected` 前置值不符 → `edit_stale_op` 停该 op（绝不 patch 过期计划）。
- `group`/`add_node` 是字节级 cut-and-wrap：未触碰元素保持字节一致（ElementTree 回退
  会被诚实标注）。runner 写 `original.svg`（字节级源副本）、`changes.json`
  （source/output sha256 + 操作链）、`edit_provenance`（source_sha256/changed_ids/
  preserved_ids/preservation_ok）。
- `spec.source_sha256` 可作前置校验：源变了 → 中止编辑。
- **警告：结构性翻转（如把 A→B 改成 B→A、重排区室归属）必须改模型重渲染，不要用
  `set_edge` 只改属性伪造翻转**——属性级补丁改变不了几何。`set_edge` 只用于换箭头类型
  （如 → 改 ⊣）。
- 源 SVG 含 `<script>`/外部引用时，先复制为工作副本再编辑，避免污染原件。
- 保源证明：runner 对未触碰元素重哈希，字节一致才算 `preservation_ok`；重渲染证明
  （runtime proof）验证补丁后 SVG 仍可渲染 PNG；失败即 `warning`（`runtime_proof_failed`）。

## 4. 字段速查表（紧凑）

**机制图**：

| 字段路径 | 必填 | 最小样例 | 常见写错→后果 |
|---|---|---|---|
| entities[].id | 是 | `"kinase_x"` | 中文/空格/重复 → 自动改名或 `duplicate_id` |
| entities[].label | 是 | `"Kinase X"` | 改写来源词 → `label_not_in_quote` |
| entities[].category | 否 | `"protein"` | 乱写 → 配色/图例失真（默认 concept） |
| entities[].panel | 否 | `"a"` | 漏标 → 多面板子图无法区分 |
| entities[].attrs{} | 否 | `{"EC50":{"value":1.2,"unit":"nM"}}` | value 无依据 → `numeric_not_in_quote`；无 unit → `missing_unit`(advisory) |
| entities[].sources[] | 是 | `{"locator":"x.pdf p2","quote":"..."}` | 缺/改写 quote → `missing_source`/`quote_not_anchored` |
| relations[].source/target | 是 | `"ligand_l"` | 不存在的 id → error `unresolved_endpoint` |
| relations[].type | 是 | `"activates"` | 错类型 → `unknown_relation_type`/方向错图 |
| relations[].strength | 否 | `"established"` | 乱值 → 线型回退 |
| relations[].sources[] | 是 | 同上 | 措辞与 type 矛盾 → `relation_type_wording_mismatch` |
| compartments[].members[] | 否 | `["tf_y"]` | 成员 id 不存在 → `compartment_unknown_member` |
| style.preset | 否 | `"nature_single"` | 乱写 → 不合并、用默认样式 |
| layout_type | 否 | `"flow"` | 可省略（自动：含区室优先容器布局） |

**图表**：

| 字段路径 | 必填 | 最小样例 | 常见写错→后果 |
|---|---|---|---|
| chart.type | 否 | `"bar"` | 未知 → 回落 bar + `chart_type_fallback`(advisory) |
| chart.y_scale | 否 | `"log"` | 非正值 → 回落 linear + `chart_log_scale_dropped`(advisory) |
| chart.x_label/y_label、x_unit/y_unit | 否 | `"Group"`/`null` | 单位无依据 → 不写 |
| series[].name | 是 | `"SOD-x activity"` | 与图例不一致 → `legend_mismatch` |
| rows[].x / y | 是 | `"Control"` / `10.0` | 缺失 → `chart_missing_value`(error)；数值改写 → `numeric_not_in_quote`/`chart_reverse_mismatch` |
| rows[].err / n | 否 | `0.8` / `3` | 来源没有硬写 → 与 quote 不符 |
| rows[].source{} | 是 | `{"locator":"data.csv L2","quote":"Control,10.0,0.8,3"}` | quote 改写 → `quote_not_anchored` |

**编辑与视觉复核**：

| 字段路径 | 必填 | 最小样例 | 常见写错→后果 |
|---|---|---|---|
| edits[].op | 是 | `"set_label"` | 未知 op → `edit_unknown_op` |
| edits[].id / tag+index / from+to | 三选一 | `"node-a"` | 找不到 → `edit_not_found`；多匹配 → `edit_ambiguous` |
| edits[].expected | 否 | `"old label"` | 与当前值不符 → `edit_stale_op` |
| edits[].source{} | 建议 | `{"locator":"m.txt L2","quote":"..."}` | 无依据编辑 |
| visual_review[].source | 是 | `"figure03.pdf"` | 不在材料图清单 → `visual_review_unknown_source` |
| visual_review[].page/sha256 | PDF 图 | 照抄 rendered_pages | 编造 → `visual_review_bad_page`/`_bad_sha256` |
| visual_review[].findings[] | 是 | 见 §3.1-E3 模板 | 空且双维未过 → `visual_review_no_findings` |
| visual_review[].source_relationship_review / rendered_preview_review | 是 | `"passed"` | 缺/乱值 → `visual_review_dual_dim_*`(advisory) |
| visual_review[].preview_files[] | 否（可省略） | `"previews/fig3.png"` | 列出但不存在 → `visual_review_preview_missing`(advisory) |

## 5. 写完 spec 的自检（5 项，逐条执行）

1. **合法 JSON**（无注释、无尾逗号）：
   ```bash
   python3 -c "import json; s=json.load(open('/app/work/spec.json',encoding='utf-8')); assert isinstance(s,dict)"
   ```
2. **顶层键按案例**：机制图有 `entities`+`relations`（可含 compartments/visual_review）；
   图表 `kind:"chart"`+`chart`；编辑 `kind:"edit"`+`edits`（且**无** entities）。
3. **每个元素 sources+quote**：
   ```bash
   python3 -c "import json; s=json.load(open('/app/work/spec.json',encoding='utf-8')); \
   assert all(e.get('sources') and e['sources'][0].get('quote') for e in s.get('entities',[])); \
   assert all(r.get('sources') and r['sources'][0].get('quote') for r in s.get('relations',[]))"
   ```
4. **rendered_source_pages 每键一条 VR 记录**（材料中的栅格图也要覆盖）：
   ```bash
   python3 -c "import json; r=json.load(open('/app/output/result.json',encoding='utf-8')); \
   s=json.load(open('/app/work/spec.json',encoding='utf-8')); \
   need=set(r.get('rendered_source_pages',{})); have={v.get('source') for v in s.get('visual_review',[])}; \
   print('missing VR:', sorted(need-have))"
   ```
5. **用原命令运行**（不加任何参数、不手写 result.json），读
   `result.json.checks.issues` 与 `status`。

## 6. 输出物与法官复核

`/app/output` 下：`figure.svg`（可编辑分层源文件：layer-containers/edges/nodes/legend，
真实 `<text>`、稳定 id、data-* 溯源属性）、`figure.png`（300 DPI）、`figure.pdf`
（矢量+文本层）；`result.json`、`provenance.json`（元素→来源映射）、`preflight.json`
（检查汇总）、`source_check.json`（逐字重锚定）、`materials.json`（材料索引+
rendered_pages）、`probe.json`（环境+代码哈希）、`REPORT.md`（人读摘要）、
`contract_check.json`（output_contract 填充审计）；编辑案例另有 `original.svg`、
`edit_provenance.json`、`changes.json`；图表案例另有 `data_map.json`。

`result.json` 关键字段：`status`/`case_status`、`parse`、`artifact`、`files`、
`checks{issues,summary,contradictions,figeye,readback}`、`evidence`、`verification`、
`change_log`、`visual_review`、`rendered_source_pages`、`source_versions`、
`source_anchoring`、`all_pass`/`all_anchored`/`counts`、`limits`、`contract_check`、
`artifact_hashes`、`spec_sha256`、`output_contract` 逐键镜像。

法官如何复核（可核验性）：读 `status` 与 `limits`；对任一 claim 用 `sources[].locator`
定位材料、`quote` 在材料里 grep 逐字命中；SVG 里 `data-entity-id`/`data-relation-id`/
`data-type` 与 spec 一一对应；编辑案例 diff `original.svg` 与 `figure.svg` 仅允许
`changed_ids` 变化；`artifact_hashes` 与文件 sha256 一致。

## 7. 异常与失败处置矩阵

| 情况 | 行为 | status |
|---|---|---|
| 材料缺失/不可读 | 记录 uncertainty，用可得材料继续；缺失部分在 limits 说明 | partial |
| 来源描述矛盾 | 双方都提取，保留 uncertainty，让 `contradiction` 检查标记 | partial |
| 内容无法辨认（图元/方向） | 画虚线 + uncertainty；两轮修复后交付 | partial |
| 字体缺失 | 回落通用 `sans-serif`，记 human_confirm | partial |
| 导出渲染器缺失 | SVG 照常交付；png/pdf 记缺失原因（诚实，不造假） | partial |
| 图表类型未知 | 自动回落 bar + `chart_type_fallback` advisory | 不因 advisory 降级 |
| log 刻度遇非正值 | 自动回落 linear + `chart_log_scale_dropped` advisory | 不因 advisory 降级 |
| 编辑定位失败 | `edit_not_found`/`edit_ambiguous` → 修 id/tag 或删该 op 重跑 | partial |
| 编辑破坏未触碰元素 | `preservation_violated`(error) → 简化 op 集重跑 | partial |
| 视觉复核无法照抄 hash/页码 | 整字段省略，双维写 failed/unavailable + findings 说明 | 仅 advisory |
| 无有效实体 | 不编造，明确解释 | failed |
| 编辑案例无源 SVG/无 edits | 明确说明缺什么 | blocked |
| 预算将尽（45 请求/700 s） | 立即收尾交付现状（partial + limits） | partial |

## 8. 期刊预设与导出

`JOURNAL_PRESETS`（`src/model.py`）：`nature_single` 89 mm、`nature_double` 183 mm、
`science` 88 mm、`cell` 85 mm、`elsevier` 90 mm；各设 min font 5 pt / min stroke 0.5 pt /
base font 7 pt（`style.preset` 合并进样式；低于阈值的 text/stroke 被 readback 标记）。
导出：svg（可编辑源）/ png（300 DPI）/ pdf（矢量、字体嵌入、可检索文本层）；
可选 tiff（RGB，注明无 CMYK）/ eps（需 inkscape）。印刷密度提示：单栏 ≤89 mm、
正文 ≥5 pt、线宽 ≥0.5 pt、栅格 ≥300 DPI。配色细节见 `resources/style-guide.md`，
导出矩阵与字体安装见 `resources/export-presets.md`。

## 9. 提交包资源索引

- `README.md` — 能力×题面六类失败形态对照、依赖与字体安装、导出参数、调用示例、
  边界与维护。
- `resources/style-guide.md` — category 色板、激活绿/抑制红约定、色盲友好备注、
  图例规范（双向 1:1、线型行）、字号层级（title 15 / 节点 13 / attrs 9）、期刊预设速查。
- `resources/export-presets.md` — JOURNAL_PRESETS 全表、导出矩阵
  （格式×分辨率×字体嵌入×色彩空间）、字体栈与安装命令。
- `examples/example_mechanism_spec.json` / `example_chart_spec.json` /
  `example_edit_spec.json` — **合成最小示例（带 `synthetic_example: true` 标记），
  仅演示结构，非任何正式案例答案**；edit 示例不含 SVG 源文件（运行时用真实材料）。
- `LICENSE` — MIT（Copyright (c) 2026 bohrfb7d83）。

## 10. 边界与诚信声明

本 Skill 为 ZZU campus challenge `challenge-98e5a474` 独立开发，`src/*.py` 为原创实现；
参考公开仓库（Alita-xky MIT 等）仅借鉴接口思想，未复制代码或文案。渲染器
（cairosvg/rsvg-convert/inkscape/LibreOffice/poppler/ghostscript/matplotlib/Pillow）为
运行时第三方工具，按其自身许可证调用，不随包分发。范围：科研流程/结构/概念图、
数据驱动图表、已有 SVG 保源编辑；不含统计分析、海报/封面美学、正文写作。布局为
确定性自动布局，特殊拓扑可用 move 编辑微调。无法辨认的内容最多两轮修复，整体修复
循环最多 3 轮，之后诚实交付 partial + limits；绝不编造 findings/hash/数值/quote 换取
success。
