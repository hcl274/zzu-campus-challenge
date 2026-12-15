---
name: scientific-diagram
description: Generate or locally edit source-bound scientific diagrams, mechanism/pathway maps, flowcharts, hierarchies, concept maps, and data-driven charts from supplied papers, tables, images, or SVG. Use when a task requires editable layered SVG, correct entity/relation semantics, real PNG/PDF exports, per-element evidence, or source-preserving edits.
---

# scientific-diagram

管线：**实际材料 → 语义 spec → 分层可编辑 SVG → 逐项校验 → PNG/PDF → result.json**。
实体、数值、单位和方向只能来自实际材料；不得用领域常识、文件名或模板补造。

## Workflow

1. **先清点并落盘**。读 `/input/case.json`、`/input/task.md` 和每个实际材料；记录原
   `case_id`、`output_contract`、目标图号/面板、保留对象、文件名、尺寸、DPI、字体和格式。
   随即执行一次下面的固定命令：spec 尚不存在时也会留下诚实的 partial `result.json`。
   ```bash
   python3 /skills/weekly-skill/src/runner.py --case /input/case.json --task /input/task.md --input /input --work /app/work --out /app/output
   ```
2. **按图法抽取，不套模板**。流程/上下游用 `flow`，包含/层级用 `compartments`+
   `hierarchy`，无向关系用 `concept`。每个实体和关系先写成“对象 A｜谓词｜对象 B｜条件｜
   出处”；箭头方向、抑制 T-bar、并列和包含必须各有依据。大图先写骨架，分两次落盘。
3. **写 `/app/work/spec.json` 后运行同一命令**（不加参数、不手改 `result.json`）。
   - 机制图：`entities[]`、`relations[]`，可含 `compartments[]`、`style`、`visual_review`。
   - 图表：`kind:"chart"` + `chart.series[].rows[]`；同一 rows 驱动图元、轴、图例和 data map。
   - 编辑既有 SVG：`kind:"edit"` + `edits[]` + `source_svg`，**不要带 entities**；保留原
     viewBox、ID、图层、defs 和未触碰对象。自己生成的图可另带 `edits[]` 做局部补丁。
   最小结构见 `examples/example_*_spec.json`；完整字段和大图模板按需读
   `resources/workflow.md`，关系词表/op 表读 `resources/references.md`。
4. **PDF/图源必须实际看图**。首跑后读 `materials.json.rendered_pages`，逐张查看
   `/app/work/source-page-N.png`。把 `source/page/sha256` 逐字抄回 `visual_review[]`，
   findings 写清每条箭头端点、T-bar、区室和图例；无法照抄就省略，绝不编造。文本实体仍用
   逐字 `sources[].quote`。图源专属箭头可在实际观察后用
   `sources[].observation:"OBS_R1"`，且 OBS_R1 必须逐字出现在同次 findings 中。
5. **读结果并修复**。打开最终 SVG、PNG/PDF，逐项核对实体、方向、数值单位、图例、
   分组、裁切和文字溢出。非 success 时读 `result.json.checks.issues[]` 与 `limits`，
   修 spec 后用同一命令重跑，最多 3 轮；修不动就保留 partial，不造证据换绿。
6. **交付前复核**。确认 `case_id` 正确、原契约字段齐全、SVG 有真实 `<text>`/稳定 ID/
   语义图层，PNG/PDF 可打开，所有引用文件真实存在。查看 `gain_report.json` 与
   `gain_comparison.png`，它们是同 spec 朴素控制的机器实测，不是官方基线或评分。

## 关系与编辑硬规则

- `activates/causes/precedes` 的 source 是因/上游，target 是果/下游；被动句“Y is
  phosphorylated by X”仍是 X→Y。`inhibits` 必须画 target 端 T-bar。
- 否定句不画正向边；方向未说明用 `interacts` 并记 uncertainty。`contains/part_of`
  用容器成员关系，不画普通边。有依据的反馈环保留；反向边不自动等于矛盾。
- 每个数值和单位都保留来源格式；图例、颜色、标记和分类与数据同源。缺值留空并说明，
  不补零、不算未要求的统计量。
- 科学编辑（改字、替换文字、换边、删除、加节点）必须带逐字 source 或实际视觉观察；
  样式/移动可只写 reason。`expected` 防止套用过期计划；未触碰元素必须有保源证明。

## Validation

- `case_id` 和每个原始 `output_contract` 字段均镜像到 `result.json`；缺值记
  `unfilled_output_contract`。契约声明 status 枚举时按枚举映射，内部状态不篡改。
- 实体、关系、区室、数据行和科学编辑均有可重锚定证据；`source_check.json` 保存逐项结果。
- 箭头端点/符号、包含边界、反馈和图例已从最终 SVG 回读；图表 mark 与 `data_map.json`
  可反向核对，缺失值没有被静默补造。
- 最终 SVG 可编辑且非 base64 贴图；PNG/PDF 真实存在、魔数/页面/非空检查通过。
  task 指定的格式、DPI、宽度、色彩空间以实际导出值检查，不能用请求值冒充实测值。
- 编辑后 `original.svg`、`changes.json`、`edit_provenance.json` 齐全；changed IDs 与
  操作一致，未触碰对象字节保持，补丁后连接关系仍成立。
- **完成态**：只有“契约字段齐全 + 关键 error/warning 为零 + SVG/PNG/PDF 存在且可打开 +
  请求参数匹配”才是 `success/complete`。advisory 以及 `isolated_entity`、
  `pdf_font_not_embedded`、`pdf_no_text_layer`、`runtime_proof_failed`、
  `chart_glyph_trace_missing` 等咨询性 warning 不单独降级，单列 `warnings`/`uncertainty`。
  其他 warning 仍会降级；材料缺失、证据冲突或关键导出失败必须如实 partial/blocked。

## Failure modes

| 症状（主要 code） | 动作 |
|---|---|
| `quote_not_anchored` / `numeric_not_in_quote` | 换成实际材料中的逐字引文；图源观察按两段式流程补齐 |
| `negated_relation` / `relation_type_wording_mismatch` | 去掉无依据正向边或修正关系类型；不要改引文迁就图 |
| `unresolved_endpoint` / `dangling_relation` / `contradiction` | 修端点；同向激活+抑制保留有依据项并记 uncertainty |
| `visual_review_missing` / `visual_review_bad_sha256` | 实际看页，照抄 rendered_pages 的页码和哈希 |
| `edit_missing_evidence` / `edit_stale_op` / `preservation_violated` | 补科学依据、修 expected/id，或缩小 op 集；绝不重画替代保源编辑 |
| `chart_reverse_mismatch` / `legend_mismatch` | 用同一 rows 重建图元与图例，核对空值、系列名和数值格式 |
| 字体缺失 / 渲染器缺失 | 使用发现到的字体和 `sans-serif`；导出走 CairoSVG→rsvg→Inkscape→LibreOffice→matplotlib。仍失败则保留 SVG 并 partial |
| 材料缺失/损坏、描述矛盾 | 记录缺什么或双方证据，交付可得部分；无源 SVG/无 edits 的编辑用 blocked |
| 请求 DPI/宽度/格式不符 | 从最终 SVG 重导出并读回实际值；不可用时如实 partial，不改扩展名 |

## Budget 与输出

约 40% 预算前得到第一版；最后 120 秒留给导出和契约核验。达到 45 次模型请求或 700 秒
就停止新增工作并交付现状。总上限 64 请求 / 900 秒 / 单响应 16384 token。

`/app/output` 主产物：`figure.svg`、`figure.png`（默认 300 DPI）、`figure.pdf`、
`result.json`、`provenance.json`/`data_map.json`（按案例）、`source_check.json`、
`preflight.json`、`contract_check.json`、`probe.json`、`REPORT.md`；编辑另有
`original.svg`、`changes.json`、`edit_provenance.json`。每次运行还生成
`baseline.svg/png`、`gain_report.json`、`gain_comparison.png`，仅证明本工具链相对朴素
控制的差异，语义抽取由 Agent 共享，不能冒充平台基础 Agent 对照。

依赖与字体见 `resources/export-presets.md`；配色/图例见 `resources/style-guide.md`。
离线复核（可选）：`python3 /skills/weekly-skill/self_check.py`，三个合成案例均应 success。
