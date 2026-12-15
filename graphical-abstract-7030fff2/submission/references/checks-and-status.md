# 状态模型、检查项与可核验记录

## 1. 状态由校验决定（不是由警告数量决定）

`status` 只看三件事：**契约字段齐全 + 关键校验通过 + 必需交付物存在且可打开**。

| status | 条件 |
|---|---|
| `success` | `output_contract` 每个键都有值；无 error；无 blocking warning；SVG 有效且至少一个真实 PNG/PDF 有效 |
| `partial` | 有 error / blocking warning / 未填契约键 / 交付物缺失或打不开；原因逐条写进 `limits` |
| `failed` | 没有实质内容（无问题、无发现、无实体、无图表） |

**咨询性 warning 不降级**：排版、密度、碰撞、图层命名等只出现在 `warnings` 与 `uncertainty`，
`result.json` 同时给出 `status_policy`、`status_reasons`、`status_counts`，评审可以直接核对判定依据。

### blocking warning（会让状态停在 partial）

`unanchored_source`、`unanchored_number`、`fact_not_verbatim`、`causal_overstatement`、
`missing_source`（四要素/发现/图表缺来源）、`missing_value`、`missing_conclusion`、
`table_non_numeric`、`canvas_overflow`、`unfilled_output_contract`、`export_failed`、
`pptx_failed`、`scale_bar_missing`、`legend_missing`。

### 咨询性 warning（只记录，不降级）

`text_collision`、`text_over_entity`、`font_floor`、`small_font_at_print`、`thumbnail_illegible`、
`panel_overflow`、`text_density_high`、`word_budget_exceeded`、`entity_text_overflow`、
`element_source_missing`（次要实体/关系缺来源）、`unknown_role`、`dangling_compartment`、
`bad_compartment`、`unknown_chart_kind`、`ambiguous_entity`、`dom_id_untraceable`、
`missing_layer`、`no_provenance_attrs`、`opaque_canvas`、`bar_values_in_svg`、
`material_not_text_extractable`、`placeholder_text`、`pptx_failed`（仅在契约未要求 Office 时不会出现）。

所有 error（`missing_question/method/results`、`dangling_relation`、`unknown_relation_kind`、
`unresolved_fact_ref`、`table_file_missing`、`chart_value_mismatch`、`edit_op_missed`、
`edit_not_applied`、`non_deterministic_render`、`raster_embedded`、`bad_canvas` …）都是 blocking。

## 2. result.json 里的可核验记录

| 字段 | 内容 |
|---|---|
| `status` / `status_policy` / `status_reasons` / `status_counts` | 状态与判定依据 |
| `output_contract` / `unfilled_output_contract` / `output_contract_raw` | 契约每个原字段的回填值与原始契约 |
| `coverage.four_elements` | 问题/方法/结果/结论各自的 `present`、`sources`、`quoted`、`anchored`、`complete` |
| `coverage.auxiliary` | 图例（entries vs series）、单位覆盖、比例尺（required/present）、灰度双编码、DOM id 可追溯性、阅读顺序、图层 |
| `layout_metrics` | 上图词数、最大元素面积占比、最小字号（px 与印刷 pt）、缩略图可读性、面板数 |
| `checks.issues` / `checks.summary` | 全部检查项（level/code/msg/hint）与计数 |
| `warnings` / `limits` | 咨询性 / 阻塞性问题分列 |
| `source_check` / `number_check` | 逐条来源与数字的回证结果（含 PDF 页码） |
| `chart_check` / `tables` / `facts` | 表驱动图表逐格核对、表读取摘要、台账解析统计 |
| `gain_evidence_report` | 同一次运行内的基线对照（见 §4） |
| `visual_inspection` | 目检记录（pending / performed + 观察笔记 + 预览 sha256） |
| `exports` | SVG/PNG/PDF 的真实校验结果与实际渲染器 |
| `rubric16` | 16 个评分点的机械自检（pass/partial/fail + 证据指针，**不是**平台分数） |
| `changelog` / `diff` / `auto_changes` | 编辑工单结果、SVG diff、相对上次 spec 的结构差异 |
| `uncertainty` / `human_confirm` | 未决问题与需要人工确认的清单 |

## 3. 导出校验（读磁盘上的二进制，不看扩展名）

- PNG：逐块走到 IEND，`pHYs` → 真实 DPI，IHDR 宽高。
- PDF：`%PDF` 头、尾部 `%%EOF`、`/MediaBox`、字体嵌入（`/FontFile*`）、文本算子（含 zlib 解压流）。
- SVG：`<text>` 存在、分层 id、无 base64 位图、`data-spec-hash`。
- 同一 spec 渲染两次必须逐字节一致（`non_deterministic_render` = error）。

## 4. 同一次运行内的基线对照（自测，不是平台分数）

runner 用**同一份 spec** 额外渲染一个朴素基线（单页文字、无 schema、无逐元素溯源、无图例、
无柱值、无检查），再用**同一套函数**测量两边：

`gain_report.json`：`metrics[]`（provenance_attributes、legend_entries、printed_value_labels、
layers、text_elements、four_element_panels、min_font_px、text_collisions、words_on_canvas）
+ `verified_only_by_skill`（数字回证数、来源回证数、执行的检查数）
+ `artifacts`（`graphical_abstract.svg`、`baseline/baseline.svg`、`baseline/gain_compare.svg|png` 并排预览）。

`baseline_definition` 明确写了它是 pipeline baseline 而非模型基线；`scope` 写明不是平台分数。
`baseline/baseline/gain_compare.png` 可直接打开对比。

## 5. 契约形状兼容

`output_contract` 可能是：字段→要求的映射、字段名数组、`{"required_fields": [...]}`、
`{"fields": {...}}`、`{"properties": {...}}`。runner 统一解析出必需字段名（`contract_keys`），
逐个回填；无法映射的键进 `unfilled_output_contract` 并阻断 success。原始契约整体回显在
`output_contract_raw`，不改动、不缩减。

## 6. 目检记录

`visual_inspection.json`（交付目录）初始为 `pending`，含 PNG/PDF 的 sha256。
Agent 打开预览后把 `status` 改为 `performed` 并写 `notes`；下次运行会读入并写进 `result.json`。
runner 不会自称「已目检」——这是诚实性要求。
