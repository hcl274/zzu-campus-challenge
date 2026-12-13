# SUBMISSION.md — 论文转学术 PPT

## 好任务

把一篇真实科研论文做成学术汇报，难点不是「生成幻灯片」，而是**结构重写**：论文是连续叙述，PPT 是页级离散表达，一页一个主张，且每个主张都要能回到论文里的某张图、某张表或某一段结论，还要在给定模板里排得下、讲得通、打开能放映、改得动。

常见失败是「看起来像 PPT、进不了科研流程」：按段落顺序贴文本导致主线丢失；图表编号与正文引用错位；示意图被当成实验数据；数值与单位被改写；长句溢出或缩成看不清的字号；模板被覆盖；备注缺失或只是重复页面文字；换机打开字体替换、版面崩坏。

本作品针对这条链路提供一套可被 Agent 调用的 Skill：**解析论文 → 提取主线 → 规划页级主张 → 绑定页级证据 → 生成可编辑 PPTX → 写讲稿备注 → 渲染复核**，把「source-linked」「evidence-grounded」从口号落成机器可校验的文件。

## 好作品

**怎么用**：平台把 Skill 装在 `/skills/weekly-skill`，给 `/input/case.json`（论文 PDF、模板 PPTX、听众/时长/页数、output_contract）与 `task.md`；Agent 按 `SKILL.md` 执行六阶段流程，脚本负责确定性部分，Agent 负责推理部分。

**技术流程**：

1. `scripts/pdf_extract.py` — PyMuPDF（缺则退 pdftotext）抽取逐页文本、章节、图/表/公式编号与图注、参考文献，并把图注所在页的位图裁成 `assets/Fig_*.png`；每页给**块锚点** `pNN-bMMM`（双栏阅读序），图/表编号忠于原文，加密 PDF 如实报错。
2. 主线提取 — 从「背景/问题/不足/方法/结果/贡献/限制/结论」八要素组织叙事，区分本文结果、引用他人、示意说明；关键数字记录数值/单位/条件/样本量。
3. `work/deck_spec.json` — 页级规划：每页一个 `claim`、结论式 `title`、`bullets`、`assets`/`table`、`evidence[]`（page/section/figure/table/quote/anchor）、`notes`（spoken/transition/qna/backup）、`duration_sec`、`uncertainty`；含主张强度校准（stated/correlational/causal/review/hypothetical）。支持 `mode=edit` 起始 deck 原位编辑（`existing`/`preserved`/`target`/`text_edits`/`table_edits`）。
4. `scripts/build_pptx.py` — 复用模板母版/版式/占位符/配色/页脚生成**原生可编辑** PPTX（文本 run、图片、原生表格），写讲稿备注；`mode=edit` 只改指定形状、保留模板格式（逐页标 origin=starting_deck）；python-pptx 缺失时自动回退标准库 OOXML 兜底，并做 shadow-safe 导入守卫。
5. `scripts/verify_evidence.py` — 七道确定性硬门：引文逐字 / 数字有据 / 悬空引用 / 无证据页 / 密度 / 示意图冒充数据 / 讲稿复制正文（标签与块锚点先归一化）。
6. `scripts/render_qa.py` — LibreOffice 渲染 PDF → 逐页 PNG；除越界/页数/标题/备注外，加**模板 fit_audit**（尺寸身份/主题字体/版式复用/无 body 版式）、**丢字检测**（PDF 文本层 vs 源文本）、**字体替换**（fc-list）、**空白页**、**gate K 交付复检**（bullet_missing）。
7. `scripts/gain_check.py` — 增益自证 A/B：种植 8 类缺陷（合成夹具），基线 0 拦截 vs Skill 8/8，干净夹具 0 误报，不编造平台分数。
8. `scripts/assemble_result.py` — 产出 `result.json`（保留 `case_id` 与全部 `output_contract` 字段，未映射字段显式列 `output_contract_unmapped`）与 `evidence_map.json`（每页 claim → 原文页码/章节/图/表/引文双向映射 + 覆盖率）。

**输入输出**：输入 = 论文 PDF + 模板 PPTX + case 约束；输出 = 可编辑 `deck.pptx` + `deck.pdf` + `preview_p*.png` + `evidence_map.json` + `qa_report.json` + `result.json`。

**适用条件**：结构化的研究型论文（有摘要/章节/图表的 PDF）；综述、无图纯文本、加密 PDF、扫描件需降级处理（已在 SKILL.md 异常表中说明）。

**资源限制遵守**：提交包只含文本文件，运行时生成 PPTX/PDF/PNG；无符号链接；不预置正式答案或测试输出。

## 好效果

**已完成的本地自证**：
- 端到端链路（合成论文 + 真实 arXiv 双栏论文）跑通：解析（图/表/章节/引用/块锚点定位正确）→ deck 生成 → LibreOffice 渲染 0 项越界/结构问题 → `result.json` 与 `evidence_map.json` 正确保留 `case_id` 与 `output_contract` 字段；无模板时用 16:9 回退主题生成。
- `mode=edit` 起始 deck 原位编辑实测：保留页 + 原位改写页，标题/正文/备注正确、0 警告，逐页 origin=starting_deck。
- 增益自证 `gain_check.py`：8/8 缺陷拦截、干净夹具 0 误报（确定性 A/B，非平台成绩）。
- python-pptx 缺失回退：隐藏 pptx 后自动走标准库 OOXML 兜底，产出合法 PPTX（zip 结构校验通过）。

**未完成（诚实声明）**：本题的 3 个正式固定案例、基础 Agent 对照与白板由平台提供，本作品**没有**做正式案例对比，也没有平台评分数据，不伪造任何 benchmark 分数。相对基础 Agent 的「质量增益/效率增益」需在平台固定案例上实测；当前以本地端到端可运行、可渲染、可复核 + 确定性缺陷拦截自测作为自证。

**可预期的相对增益**（方法层面的判断，非实测成绩）：
- 相对「按段落贴文本」的基础做法，本 Skill 强制「一页一主张 + 结论式标题 + 页级证据映射」，减少主线丢失与图表张冠李戴。
- 相对「整页截图/图片 PDF」，本 Skill 输出原生可编辑对象，改得动。
- 相对「无备注或备注重复页面」，本 Skill 把口头解释/过渡/追问/补充证据分离进 notes。
- 相对「只贴来源标签」，本 Skill 产出机器可校验的 `evidence_map.json`（双向 page/section/figure/table → slide 映射 + 覆盖率）。
