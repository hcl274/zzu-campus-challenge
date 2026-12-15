# References — SKILL.md 的后备表格（纯参考）

本文件收纳 SKILL.md 中的大表格全文。SKILL.md 正文只留一行指针；写 spec 拿不准
字段时回来查本文件。所有内容与 `src/*.py` 实现保持一致（迭代7）。

## 1. 关系措辞对照表（EN/中文措辞 → type → 箭头）

| 来源措辞（EN / 中文） | type | 箭头 |
|---|---|---|
| activates / promotes / induces / 激活、促进、诱导 | `activates` | → |
| inhibits / blocks / suppresses / 抑制、阻断、下调 | `inhibits` | ⊣（T-bar 在 target 端） |
| binds / interacts with / 结合、相互作用 | `interacts` | — |
| phosphorylates / ubiquitinates 等修饰（依声明的符号） | `activates` 或 `regulates` | → |
| transports / secretes / 转运、分泌（路径未显示时） | `causes` (+uncertainty) | → |
| contains / is part of / 包含、组成 | **区室，不是边** | 容器框 |
| before / after / then / 先、随后 | `precedes` / `follows` | → |
| A 与 B 并列/同一层级 | `parallel` | —（虚线） |
| 物理相邻 | `spatial` | —（点线） |
| 图例映射/对应 | `corresponds_to` | —（点线） |
| 有调节但符号未知 | `regulates` (+uncertainty) | →（无符号） |

全量类型集（`src/model.py:RELATION_TYPES`）：`precedes`、`follows`、`causes`、
`activates`、`inhibits`、`regulates`、`interacts`、`part_of`、`contains`、
`parallel`、`spatial`、`corresponds_to`。方向规则（被动语态、否定句、反馈环、
区室住所 vs 目的地）见 `workflow.md` §3.1-C，方向错了图上必错。

## 2. 字段速查表

### 机制图

| 字段路径 | 必填 | 最小样例 | 常见写错→后果 |
|---|---|---|---|
| entities[].id | 是 | `"kinase_x"` | 中文/空格/重复 → 自动改名或 `duplicate_id` |
| entities[].label | 是 | `"Kinase X"` | 改写来源词 → `label_not_in_quote` |
| entities[].category | 否 | `"protein"` | 乱写 → 配色/图例失真（默认 concept） |
| entities[].panel | 否 | `"a"` | 漏标 → 多面板子图无法区分 |
| entities[].attrs{} | 否 | `{"EC50":{"value":1.2,"unit":"nM"}}` | value 无依据 → `numeric_not_in_quote`；无 unit → `missing_unit`(info 不降级) |
| entities[].sources[] | 是 | `{"locator":"x.pdf p2","quote":"..."}` | 缺/改写 quote → `missing_source`/`quote_not_anchored` |
| relations[].source/target | 是 | `"ligand_l"` | 不存在的 id → error `unresolved_endpoint`/`dangling_relation` |
| relations[].type | 是 | `"activates"` | 错类型 → `unknown_relation_type`/方向错图 |
| relations[].strength | 否 | `"established"` | 乱值 → 线型回退实线 |
| relations[].sources[] | 是 | 同上 | 措辞与 type 矛盾 → `relation_type_wording_mismatch` |
| compartments[].members[] | 否 | `["tf_y"]` | 成员 id 不存在 → `compartment_unknown_member` |
| style.preset / style.title | 否 | `"nature_single"` | 乱写 → 不合并、用默认样式 |
| layout_type | 否 | `"flow"` | 可省略（自动规则见 SKILL.md §5） |

### 图表

| 字段路径 | 必填 | 最小样例 | 常见写错→后果 |
|---|---|---|---|
| chart.type | 否 | `"bar"` | 未知 → 回落 bar + `chart_type_fallback`(advisory) |
| chart.y_scale | 否 | `"log"` | 非正值 → 回落 linear + `chart_log_scale_dropped`(advisory) |
| chart.x_label/y_label、x_unit/y_unit | 否 | `"Group"`/`null` | 单位无依据 → 不写 |
| chart.title | 否 | `"SOD activity"` | 缺 → 无图题（不报错） |
| series[].name | 是 | `"SOD-x activity"` | 与图例不一致 → `legend_mismatch` |
| rows[].x / y | 是 | `"Control"` / `10.0` | 缺失 → `chart_missing_value`(error)；数值改写 → `numeric_not_in_quote`/`chart_reverse_mismatch` |
| rows[].err / err_minus / err_plus / n | 否 | `0.8` / `0.5` / `1.1` / `3` | 非对称误差写 err_minus/err_plus；来源没有硬写 → 与 quote 不符 |
| chart.axes{} | 否 | `{"x":{"min":0,"max":100,"ticks":[0,25,50,75,100]},"y":{...}}` | 显式坐标域/刻度；min≥max → 忽略 + advisory `chart_axis_override_dropped` |
| chart.x_order | 否 | `"sorted"`(默认)/`"source"` | `"source"` 保持材料行序不重排数值 x |
| rows[].source{} | 是 | `{"locator":"data.csv L2","quote":"Control,10.0,0.8,3"}` | quote 改写 → `quote_not_anchored` |

### 编辑与视觉复核

| 字段路径 | 必填 | 最小样例 | 常见写错→后果 |
|---|---|---|---|
| edits[].op | 是 | `"set_label"` | 未知 op → changelog `missing_field` |
| edits[].id / tag+index / from+to | 三选一 | `"node-a"` | 找不到 → `edit_not_found`；多匹配 → `edit_ambiguous` |
| edits[].expected | 否 | `"old label"` | 与当前值不符 → `edit_stale_op` 停该 op |
| edits[].source{} | 建议 | `{"locator":"m.txt L2","quote":"..."}` | 无依据编辑 |
| source_svg（spec 顶层，kind:edit） | 是* | `"材料中的 .svg 路径"` | 找不到源 → `no_source_svg` → blocked（*或 materials 中的 .svg） |
| source_sha256（spec 顶层，kind:edit） | 否 | 源文件 sha256 | 不符 → 中止编辑（`edit_stale_source`） |
| visual_review[].source | 是 | `"figure03.pdf"` | 不在材料图清单 → `visual_review_unknown_source` |
| visual_review[].page/sha256 | PDF 图 | 照抄 rendered_pages | 编造 → `visual_review_bad_page`/`_bad_sha256` |
| sources[].observation | 图源专用 | `"OBS_R1"`（逐字出现在 findings） | 没有逐字箭头句时使用；未出现在 visual_review findings → `quote_not_anchored` |
| visual_review[].findings[] | 是 | 见 `workflow.md` §3.1-E3 模板 | 空且双维未过 → `visual_review_no_findings` |
| visual_review[].source_relationship_review / rendered_preview_review | 是 | `"passed"` | 缺/乱值 → `visual_review_dual_dim_*`(advisory) |
| visual_review[].preview_files[] | 否（可省略） | `"previews/fig3.png"` | 列出但不存在 → `visual_review_preview_missing`(advisory) |

## 3. output_contract 契约别名表（`src/runner.py:_contract_value`）

每个原始 `output_contract` 键都会镜像到 result.json 根（键名不变），并按别名/类型
容错填充。判定优先级（kl = 小写键名）：

- `status|state` → `result.status`；`case_status|completion_status|final_status` →
  `result.case_status`；`parse|parse_status` → `result.parse`；`case_id|id` →
  `result.case_id`
- `files|artifacts|outputs`（dict 形态）→ 逐键填充；list 形态 → `[svg,png,pdf,
  result.json]` 中存在的项；`exports|export_files|exported_files|rendered_exports`
  → `[png,pdf]` 中存在的项
- 可编辑源：`editable_source|editable_svg|editable_source_file|svg_path|figure_svg|
  source_svg|editable|svg|svg_file|vector_file` → `files.svg`
- 预览：`png|preview|preview_file|preview_image|raster` → `files.png`；
  `pdf|pdf_file` → `files.pdf`
- 证据：`evidence|sources|citations|provenance_items|source_register|references|
  source_records` → `evidence`；校验：`verification|checks|validation|checks_report|
  validation_report|verification_report` → `verification`
- 变更：`change_log|modification_log|changelog|edit_log|edit_history` → `change_log`；
  `edit_provenance|edit_report|preservation` → `edit_provenance`
- 缺口/不确定：`missing_information|null_reasons|missing|missing_evidence` →
  `missing_information`；`uncertainty|uncertainties|uncertainty_notes` → `uncertainty`
- 图表：`data_map|data_mapping|chart_data|data_table` → `data_map`
- 视觉复核：`visual_review|review|visual_checks|source_review` → `visual_review`
- 合规：`contract_compliance|compliance_checks` → `contract_compliance`；
  `export_attempts|render_attempts` → `export_attempts`；`preflight` → `files.preflight`
- 兜底：键名直接等于 result 根字段则镜像；全部不中 → null（记入
  `unfilled_output_contract`）。`{"type":"string|array|object"}` 描述符形态按
  type 语义填充。

## 4. 11+1 种编辑 op 参数全表（`src/svg.py:apply_edits`）

| op | 必填字段 | 行为 | 备注 |
|---|---|---|---|
| set_label | id, label | 改 data-label 与可见文字 | 先匹配 `<text>` 内容；无可见文本节点时诚实 noop |
| set_text | id, text | 同上（别名） | 与 set_label 等价路径 |
| move | id, (x,y) 或 (dx,dy) | 改/加 translate | 未知 transform 形式（matrix/rotate）时拒绝 dx/dy |
| recolor | id, fill 和/或 stroke | 替换 `<rect>` 的 fill/stroke | 无 rect 时 not_found |
| set_attribute | id, attr, value | 补丁属性 | 白名单：x y width height rx ry fill stroke stroke-width font-size font-family opacity text-anchor transform |
| set_style | id, style | 覆盖 style 属性 | 也接受 dict 形式的 props |
| set_edge | id 或 from+to, type | 换 marker-end（arrowhead/teehead） | **只换箭头类型，不改变几何**；结构性翻转必须改模型重渲染 |
| replace_text | tag, index, find, replace | 按 tag+1-based index 定位文本批量替换 | 可选 expected_counts（允许区间）、一次性 swap_with |
| group | ids, group_id | 把成员节点包进 `<g id=group_id>` | 字节级 cut-and-wrap |
| add_node | id, label, x, y | 在 layer-nodes 末尾插入新节点 | category 可选（默认 concept），w/h 可选 |
| remove | id | 删除元素字节区间 | 结构性删除 |
| （前置校验） | spec.source_sha256 | 源 sha256 不符 → 中止全部编辑 | 编辑案例顶层字段 |

每个 op 可带 `expected`（前置值不符 → `edit_stale_op` 停该 op）与 `reason`。
科学内容操作必须带 `source`/`evidence`（逐字 `{locator, quote}`，或实际看图后的
`{locator, observation}`）；缺失记 `edit_missing_evidence`，无法重锚定记
`quote_not_anchored`。纯样式/移动操作只需 reason。
`group`/`add_node` 之外全部是字节级最小补丁；未触碰元素重哈希证明
（`preservation_proof`），被改 → error `preservation_violated`。

## 5. 六类失败形态 × 运行时守卫（题面 → 机制）

| 题面失败形态 | 运行时守卫（checks.issues code / 证据字段） |
|---|---|
| 机制图画成自由配图（无材料依据） | `quote_not_anchored`/`label_not_in_quote`/`missing_source`；`evidence[]`、`source_check.json` |
| 实体画错：抑制→激活、上下游颠倒、包含画并列 | `relation_type_wording_mismatch`/`contradiction`/`marker_geometry_reversed`/`unresolved_endpoint`/`isolated_entity`/`unknown_relation_type` |
| 图里出现材料没有的基因名/数值/单位 | `numeric_not_in_quote`；`missing_unit`(info)；`source_anchoring{problems[]}` |
| 图例与数据对不上、颜色映射错 | `legend_mismatch`/`chart_legend_unused`/`chart_reverse_mismatch`/`chart_glyph_trace_missing`；`checks.chartverify` |
| 只有位图、文字不可选、改标签要重画 | `raster_embedded`(error)、`no_text`(error)；`exports.svg.valid`；`edit_provenance{changed_ids,preserved_ids,preservation_ok}` |
| 导出不满足期刊要求（分辨率/字体/线宽/色彩） | `png_dpi_low`/`png_blank`/`pdf_blank`/`pdf_no_text_layer`/`pdf_font_not_embedded`；`checks.figeye`、`checks.readback` |

运行期 `result.json.failure_mode_matrix` 按上表自动落 state（ok/attention）；
完整对照见 `../README.md`。
