---
name: graphical-abstract
description: >
  Turn a real research paper or research material into a single-page, editable
  scientific graphical abstract (研究问题 → 方法 → 核心结果 → 结论): native SVG with
  selectable text, stable ids and semantic layers, real PNG/PDF exports,
  table-driven charts with cell-level provenance, editable PPTX when the contract
  asks for it, source-preserving edits of provided figures, and a verification
  record (verbatim quotes + locators, per-element coverage, honest status).
  Use when the task asks to create, revise or export a graphical abstract,
  visual abstract, one-page research summary, mechanism diagram or paper figure
  from actual source material (paper PDF, figure, table/CSV, case description).
---

# Graphical Abstract Skill

把真实科研材料压缩成一页**结构清晰、科学准确、可继续编辑、来源可核验**的图形摘要。
科学内容（实体、关系、数字、结论）由你从材料中抽取；版式、图表、导出与校验由本 Skill 的
确定性脚本完成 —— 同一份 `spec.json` 必然得到逐字节一致的 SVG。

## 1. 运行约定

- 输入 `/input/case.json`（`case_id`、`output_contract`、材料清单）+ `/input/task.md`；工作目录 `/app/work`；交付 `/app/output`。
- 脚本在 `/skills/weekly-skill/src/`（找不到时 `find /skills -name runner.py -path '*weekly-skill*'`）。
- PDF 是事实依据：必须解析真实文件，不按文件名或领域标签臆测内容。

## 2. 工作流（10–16 次模型请求）

**Step 0 — 先落盘（≤1 次请求）**：把 `result.json` 骨架（`case_id` + 原样回显 `output_contract` 全字段 + `status:"partial"`）写进 `/app/output`，空 `spec.json` 写进 `/app/work`。任何后续失败都不会丢交付。

**Step 1 — 判型并读材料（1–3 次）**：读 `case.json` 与 `task.md`，按 `references/workflow.md` §1 路由：

| 材料/任务 | 分支 |
|---|---|
| 提供可编辑源文件且要求修改 | 保源编辑 `edit_source`（字节级最小改动，fail-closed） |
| 点名某 Figure（如 figure03） | figure 重绘（逐子图核对，显微镜面板写比例尺） |
| 给数据表/数值 | 表驱动图表（`source_file` + 列绑定，禁止手抄） |
| 机制/通路描述 | 机制图（`compartments` + 关系词表） |
| 其余 | 通用四要素 |

读每个材料文件；PDF 用 `pdftotext -layout` / `pdftoppm`，数值只采自真实文件。

**Step 2 — 写 `/app/work/spec.json`（2–4 次）**：schema 见 `references/spec-schema.md`。要点：
- 四要素 `question/method/results/conclusion` **各带 `sources[{quote, locator}]`**（优先用 `facts.json` 台账，spec 里只写 `{"ref":"F3"}`）。
- 实体/关系/数字同样带来源；相关关系不得画成因果箭头。
- 图表一律表驱动；契约要求 Office 时加 `"deliverables":["pptx"]`。
- 上图文字控制在 ~180 词当量内（`layout_metrics.words_on_canvas` 会报）；显微镜/解剖面板写 `scale_bar`（长度与单位取自材料）。

**Step 3 — 一条命令渲染**：
```bash
python3 /skills/weekly-skill/src/runner.py --case /input/case.json --task /input/task.md \
  --spec /app/work/spec.json --work /app/work --out /app/output
```
产出：`graphical_abstract.svg`（可编辑源）、`.png`/`.pdf`（真实渲染）、`result.json`、`provenance.json`、`source_check.json`、`preflight.json`、`gain_report.json` + `baseline/`（同一次运行内的基线对照）、`visual_inspection.json`；契约要求时另有 `graphical_abstract.pptx` + `office_preview.pdf`；编辑案例另有 `edited_<原名>` + `edit_report.json`。

**Step 4 — 目检（1–2 次）**：打开 `graphical_abstract.png` 看阅读顺序、重叠、截断、图例、单位、比例尺、箭头方向；把观察写进 `visual_inspection.json`（`status:"performed"` + `notes`）。

**Step 5 — 检查-修复（≤3 轮）**：读 `result.json` 的 `status_reasons`、`limits`、`warnings`、`coverage`、`layout_metrics`，按 `references/workflow.md` §3 的「code → 改哪里」表修 spec 后重跑 Step 3。

**Step 6 — 收尾**：确认 `status` 与实际一致、`output_contract` 无未填字段、文件都在 `/app/output`。

## 3. 校验（脚本自动执行，结果写进 result.json）

1. **来源逐字回证**：每条 `quote` 必须能在材料中逐字找到（含 PDF 断词连字符容错），否则 `unanchored_source`。
2. **数字回证**：图上每个数字（含比例尺长度）都要在材料或台账/数据单元格中命中，否则 `unanchored_number`。
3. **四要素来源覆盖**：`coverage.four_elements` 逐项给出 present/sources/anchored；缺来源或未回证即 blocking。
4. **辅助信息**：`coverage.auxiliary` 检查图例条目 vs 数据系列、单位覆盖、比例尺、灰度双编码、DOM id 可追溯、阅读顺序。
5. **图表回读**：渲染后从 SVG 的 `data-cell`/`data-value` 逐格核对源表（`chart_value_mismatch` = error）。
6. **版面与导出**：碰撞/溢出/字号审计；PNG 逐块校验到 IEND 与 `pHYs`，PDF 校验 `%%EOF`/`/MediaBox`/字体嵌入；同一 spec 两次渲染必须逐字节一致。
7. **状态判定**：只有「契约字段齐全 + 无 error + 无 blocking warning + SVG 与至少一个导出件有效」才是 `success`；咨询性 warning 只进 `warnings`。

## 4. 失败处理

| 症状 | 动作 |
|---|---|
| 数字/引文回证不到 | 改成原文逐字片段，或删掉该主张（不要改校验） |
| 材料缺关键数值 | 降级为定性表述并写 `uncertainty`，不补造数字 |
| 文字溢出/碰撞/字号过小 | 压缩措辞、删整块；不要缩小字号到不可读 |
| 数据文件缺失或列名错 | 修 `source_file`/列名；缺失时如实报 error |
| 渲染器缺失 | 走 LibreOffice+poppler/gs，仍失败用 matplotlib 回退并记录渲染器 |
| 编辑 op 未命中 | 修 id/pattern；fail-closed，绝不静默跳过 |
| 契约键无法映射 | 进 `unfilled_output_contract`，不静默丢键 |
| 任何异常 | runner 顶层兜底写 `result.json`（`status:"failed"` + error） |

## 5. 预算熔断

模型请求 ≥48 次或运行 ≥700 秒：停止新步骤、落盘收尾（64 次 / 900 秒为硬上限）。剩余 <300 秒不再启动渲染。
先交付完整四要素，再锦上添花。

## 6. 最小示例（自建材料，非官方案例）

```bash
cd /skills/weekly-skill
python3 src/runner.py --spec examples/spec_flow_signal.json --input examples --work /tmp/w --out /tmp/o
python3 src/runner.py --selfcheck
```

## 7. 参考文件（按需读）

- `references/spec-schema.md` — 完整 spec schema、角色词表、关系→箭头映射、表驱动图表、台账、保源编辑、模板。
- `references/workflow.md` — 案例路由细节、预算相位、检查-修复对照表、异常回退。
- `references/checks-and-status.md` — 状态模型、blocking vs 咨询性 code 清单、可核验字段、基线对照、契约形状。

## 8. 局限

布局是确定性计算（实测字体度量 + 包围盒审计），复杂拓扑可能仍需 `edits` 微调；只有文本材料（含可提取文本的 PDF）能做逐字回证，扫描件由 Agent 解析并如实登记；比例尺长度必须来自材料，材料没有就记缺失而不是估算。
