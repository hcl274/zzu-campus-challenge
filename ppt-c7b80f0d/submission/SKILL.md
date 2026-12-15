---
name: paper-to-academic-ppt
description: >-
  把一篇真实科研论文（PDF/文本）转成可讲、可核、可编辑的学术 PPT：抽取论文主线，规划「一页一主张」，
  为每页绑定论文页码/章节/图表/逐字引文证据，在给定模板内生成原生可编辑 PPTX 与讲稿备注，
  真实渲染 PDF/PNG 做版面复核，并产出 result.json 与页级证据映射。适用于组会/答辩/会议汇报的
  「论文转学术汇报」任务（含给定模板或起始 deck 的编辑模式）；不用于凭空生成实验数据或科研绘图。
---

# 论文转学术 PPT

论文是连续叙述，PPT 是页级离散表达。本 Skill 把转换做成**结构重写**：主线取自论文自身贡献，每页一个主张并挂上可回溯证据，成品在指定模板中可打开、放映、编辑，且留下真实渲染预览与核验记录。

## 一、运行时约定

- **输入**：`/input/case.json`（`case_id`、论文/模板/起始 deck 路径、听众、时长、页数上限、`output_contract`）与 `/input/task.md`；**事实依据是实际文件**，不依据标签补造。
- **工作目录** `/app/work`（`paper.json`、`deck_spec.json`、`assets/`）；**交付目录** `/app/output`（`deck.pptx`、`deck.pdf`、`preview_p*.png`、`evidence_map.json`、`qa_report.json`、`result.json`）。
- **预算**：≤64 次模型请求、≤900 秒、单次 ≤16384 tokens。**第一步就写出 `result.json` 骨架**（全部契约字段 + 诚实 `status`），随后逐步回填；任何异常都要留下 `result.json`。
- **脚本负责确定性部分**（解析/生成/渲染/核验/组装），**模型只推理主线与页级内容**；禁止手写 `result.json`。

## 二、工作流（编号步骤）

1. **读题**：读 `case.json` + `task.md`，记下论文路径、模板路径、听众、时长、页数上限、`output_contract` 字段名与 `status` 枚举。若任务包附带 `environment/resources.yaml`（声明平台预装工具），读它确认可用的渲染器与 PDF 工具；没有则按 `scripts/render_qa.py` 的探测与回退执行。用一句话写下主线：**问题 → 方法 → 证据 → 贡献 → 限制**。
2. **解析论文**：
   ```bash
   python3 /skills/weekly-skill/scripts/pdf_extract.py --pdf <论文.pdf> --out /app/work/paper.json --assets-dir /app/work/assets
   ```
   产出逐页文本、章节、图/表/公式编号与图注、块锚点 `pNN-bMMM`、裁好的 `assets/Fig_*.png`。加密/损坏会如实报 `encrypted`/`unparseable`。
3. **写页级规划 `/app/work/deck_spec.json`**（字段见 `references/workflow.md`，示例见 `examples/deck_spec.example.json`）：每页 `role` + `narrative_role` + 结论式 `title` + 唯一 `claim` + 3–5 条 `bullets` + `assets`/`table` + `evidence[]`（`page`/`section`/`figure`/`table`/`quote`/`anchor`、`attribution`、`strength`）+ `notes`（spoken/transition/qna）+ `duration_sec`。**叙事角色必须覆盖论文自己的主线**（问题/方法/结果/局限/结论），缺角色会被 `missing_role` 拦下。
4. **生成可编辑 PPTX**：
   ```bash
   python3 /skills/weekly-skill/scripts/build_pptx.py --spec /app/work/deck_spec.json \
     --template <模板.pptx> --assets-dir /app/work/assets \
     --theme /skills/weekly-skill/templates/fallback_theme.json --out /app/output/deck.pptx
   ```
   复用模板母版/版式/占位符/配色/页脚；每个元素都是原生可编辑对象（run/图片/原生表格），禁止整页图片冒充可编辑页；python-pptx 缺失时自动标准库兜底。起始 deck 案例用 `inspect_deck.py` 先速览，`meta.mode="edit"` 原位改写（保留/改写/删除/新增必须全映射）。
5. **渲染与版面复核**（可迭代）：
   ```bash
   python3 /skills/weekly-skill/scripts/render_qa.py --pptx /app/output/deck.pptx --out-dir /app/output \
     --spec /app/work/deck_spec.json --template <模板.pptx>
   ```
   产出 `deck.pdf`、`preview_p*.png`、`contact_sheet.png`（一次看全册）与 `qa_report.json`；检查越界/丢字/空白页/页数/标题/讲稿泄漏/模板 fit_audit/字体替换。
6. **证据核验**：
   ```bash
   python3 /skills/weekly-skill/scripts/verify_evidence.py --paper /app/work/paper.json \
     --spec /app/work/deck_spec.json --out /app/work/verify_report.json \
     --task /input/task.md --case /input/case.json [--starting-deck <起始deck.pptx>]
   ```
   逐页检查引文逐字、数字+单位有据、图表引用可解析、无证据页、密度、示意图冒充数据、讲稿复制、前人归属、强度膨胀、页数/时长、**主线角色齐全**、题面要求与起始稿关键 token 保全。**只修 `severity=fail`**；`review` 级写入 `uncertainty`。
7. **组装交付**：
   ```bash
   python3 /skills/weekly-skill/scripts/assemble_result.py --case /input/case.json \
     --spec /app/work/deck_spec.json --paper /app/work/paper.json --pptx /app/output/deck.pptx \
     --qa /app/output/qa_report.json --verify /app/work/verify_report.json \
     --build /app/work/deck.build.json --gain /app/work/gain_report.json --out-dir /app/output
   ```
   产出 `result.json`（契约字段逐字回填 + 主题字段内联内容 + `status`/`status_detail`/`warnings`/`uncertainty` + 逐项 `compliance_checks.checklist` + 绑定 `deck_spec`/pptx/pdf 的 sha256）、`evidence_map.json`（三态 + 锚点 + `locator_rate`）、`content_map.json`、`render_and_version_log.json`。

## 三、质量硬约束（每页自查）

1. **主线 = 论文自身贡献**：取「提出/构建/验证/旨在」的贡献句，**不按段落顺序切页**；结论页取论文自己的结论章节。
2. **一页一主张**：`title` 结论式（强度不超过原文证据），支撑细节进 `bullets`；禁止「Results (continued)」这类空标题。
3. **证据可回溯**：每个数字/图表/结论都能回到具体 `page`/`section`/`figure`/`table`/`quote`/块锚点。
4. **本文 vs 前人严格区分**：baseline/已有方法/他人数值标 `attribution=prior_work`；示意图不得承载实验数据。
5. **备注讲「页面没说的」**：`spoken` 写口头解释（不重复页面文字），另给 `transition` 与 `qna`。
6. **诚实降级**：材料缺失 / 无法判断 / 运行失败分别写 `blocked` / `uncertainty` / `failed`，绝不谎报完成。

## 四、交付前校验（Validation）

| # | 检查 | 通过标准 |
|---|---|---|
| 1 | 契约回填 | `output_contract` 每个字段都有真实值，`output_contract_unmapped` 为空 |
| 2 | 逐页证据 | `verify_report.fail_count == 0`，`locator_rate ≥ 0.9`，无 `unmapped_slides` |
| 3 | 主线齐全 | `narrative_coverage.missing_roles == []`（问题/方法/结果/局限/结论按论文实际情况） |
| 4 | 版面可放 | `qa_report.fail_count == 0`；`rendered == true` 且 PDF/PNG 存在 |
| 5 | 数字与引用 | 无 `numeric_unbacked` / `dangling_ref`；图号与正文引用对得上 |
| 6 | 状态诚实 | 只有 1–5 全过才 `complete`；咨询性 `review`/`font_substitutions`/`unchecked` 只进 `warnings` |
| 7 | 增益自证 | `gain_check.py` 跑过，`gain_report.json` 记录同输入 naive 基线对照（可选但建议） |

## 五、失败模式（症状 → 动作）

| 症状 | 动作 |
|---|---|
| PDF 加密/无法解析/扫描件 | `pdf_extract` 报 `encrypted`/`unparseable`/`needs_ocr` → `status=blocked`，写明原因，不补造文本 |
| 图表裁切失败 | 脚本整页渲染兜底，页面用文字 + 整页引用并标注来源 |
| 公式为图片 | 引用编号与页码，不手抄公式 |
| 模板占位符不足 | 文本框回退，记录并尽量保留母版/配色 |
| 字体缺失 | fallback 主题字体，`qa_report` 记 `font_substitutions`（warning，不降级状态） |
| 长标题/宽表格 | 标题自动缩号；表格溢出由渲染 QA 发现后拆分/精简 |
| 页数超限 | `slide_limit` 拦下后合并支撑页，只留主线必需页 |
| 预算紧张 | 先跳过 `gain_check` 与反复视觉迭代，保留 verify + render QA + 组装 |
| 无渲染器 | 交付文本级成果，`rendered=false` 且 `export_render=unverified` → 状态不高于 `partial` |

## 六、状态与降级（详见 `references/status-and-contract.md`）

`status` 由校验决定，不由措辞决定：**契约字段齐全 + 关键校验通过 + 必需交付物存在且可打开** 才是完成态。状态值必须取自 case 的 `output_contract` 枚举（脚本 `status_policy.py` 自动映射并记录 `status_detail`），不得自造。`warnings`（咨询性）与 `uncertainty`（真实局限）分开写。

## 七、按需阅读

- `references/workflow.md` — 各阶段细节、`deck_spec` 字段、编辑模式、时间预算。
- `references/quality-gates.md` — 每个闸门查什么、`fail`/`review` 判定、怎么修。
- `references/status-and-contract.md` — 状态判定、枚举映射、契约形态、warnings/uncertainty。
- `references/failures.md` — 异常矩阵、依赖回退、预算熔断与已知局限。
