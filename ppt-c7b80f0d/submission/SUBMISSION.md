# SUBMISSION.md — 论文转学术 PPT（ppt-c7b80f0d）

## 好任务

科研人员每隔一段时间就要把同一份研究材料「翻译」成幻灯片：组会、开题、答辩、评审。难点不在把论文段落复制进页面，而在**结构重写**——论文是连续叙述，PPT 是页级离散表达：一页一个主张，主张背后挂着某张图、某张表或某段结论，还要在给定模板里排得下、讲得通、打开能放映、改得动。

现有 Agent 在这一步的失败很集中：按段落顺序贴文本导致主线丢失；图表编号与正文引用错位（讲到第三页引用的其实是不存在的图）；示意图被当成实验数据；数值与单位被改写；长句溢出或缩成看不清的字号；模板字体/配色/页脚被覆盖；备注缺失或只是重复页面文字；换机打开字体替换、版面崩坏；多轮迭代后说不清哪一版是交付版。

本作品把这条链路做成可被 Agent 调用、且**每一步都能机器核验**的 Skill。

## 好作品

**怎么用**：平台把 `submission/` 装到 `/skills/weekly-skill`；Agent 按 `SKILL.md` 的七步流程执行，脚本负责确定性部分（解析、生成、渲染、核验、组装），模型负责主线取舍与页级内容。输入 `/input/case.json` + `/input/task.md` + 论文 PDF + 模板（或起始 deck），输出可编辑 `deck.pptx`、`deck.pdf`、`preview_p*.png`、`evidence_map.json`、`content_map.json`、`qa_report.json`、`result.json`。

**关键流程**：

1. `pdf_extract.py` — PyMuPDF（缺则 `pdftotext`）抽取逐页文本、章节、图/表/公式编号与图注、参考文献，裁出 `assets/Fig_*.png`，并给每页文本块稳定锚点 `pNN-bMMM`；加密/损坏如实报错。
2. 主线提取 — 八要素（背景/问题/不足/方法/结果/贡献/局限/结论）+ 数字的数值/单位/条件/样本量/方向。
3. `deck_spec.json` — 页级规划：`role` + `narrative_role` + 结论式 `title` + 唯一 `claim` + 3–5 条 `bullets` + `assets`/`table` + `evidence[]`（page/section/figure/table/quote/anchor、`attribution`、`strength`）+ `notes`（spoken/transition/qna）+ `duration_sec`。
4. `build_pptx.py` — 复用模板母版/版式/占位符/配色/页脚生成**原生可编辑** PPTX（run/图片/原生表格），中文写 `a:ea` 并标 `lang="zh-CN"`；`mode=edit` 支持起始 deck 原位改写（保留/改写/删除/新增全映射 + 未点名页哈希核验）；python-pptx 缺失时标准库兜底。
5. `render_qa.py` — WPS/LibreOffice 渲染 PDF → 逐页 PNG + `contact_sheet.png`；检查越界/丢字/空白页/页数/标题/讲稿泄漏/模板 fit_audit/字体替换，每项带 `fail|review` 级别。
6. `verify_evidence.py` — 证据与结构闸门：引文逐字、数字+单位有据（整 token，`9%` 不会误配 `19%`）、图表引用可解析、无证据页、密度、示意图冒充数据、讲稿复制、前人归属、强度膨胀、页数/时长、**主线角色齐全**（`missing_role`）、题面要求、起始稿关键 token 保全。
7. `gain_check.py` — 增益自证：8 类缺陷种植（基线 0 vs Skill 8/8）+ 干净夹具 0 个 fail 级误报 + **同输入 naive 基线 A/B**（同一份 `paper.json`，段落贴页式 deck vs 本 Skill 的 deck_spec，用同一组检测器打分，8 项指标对照），可另渲染并排预览图。
8. `assemble_result.py` + `status_policy.py` — 产出 `result.json`（契约字段逐字回填、主题字段内联、逐项 `compliance_checks.checklist`、`status_detail` 记录内部判定与枚举映射、`warnings` 与 `uncertainty` 分离、绑定 `deck_spec`/pptx/pdf 的 sha256）与三态 `evidence_map.json`（verbatim/rewritten/unmatched + 锚点 + `locator_rate`）。

**状态语义**：`status` 取自 case 的 `output_contract` 枚举并自动映射；只有「契约字段齐全 + fail 级校验通过 + PPTX/PDF/PNG 存在且可打开」才写完成态；咨询性发现只进 `warnings`。这避免了「因为字体替换或缺库未检查就被判 partial」的系统性失分。

**适用条件**：结构化研究型论文（有摘要/章节/图表的 PDF）或起始 deck 改写任务。综述、无图纯文本、加密 PDF、扫描件需按 `references/failures.md` 降级处理。

## 好效果

**本地可复现的自证**（合成素材，不冒充官方案例）：

- 端到端链路跑通：解析（4 页合成论文，章节/图表/块锚点定位）→ 7 页 deck 生成 → LibreOffice 渲染 7 张 PNG + `contact_sheet.png` → `verify_report` 0 个 fail 级问题 → `result.json` 状态 `complete`、`locator_rate=1.0`、`narrative_coverage.missing_roles=[]`、10 项 checklist 全 pass。
- 降级路径实测：无 `--pptx`/`--qa` 时状态为 `partial`/`failed`，契约字段填结构化对象（非 `""`/`null`）；`unchecked`（缺 PyMuPDF）只进 `warnings`，不降级。
- 增益自证 `gain_check.py`：8/8 缺陷拦截、干净夹具 0 个 fail 级误报、合成 naive A/B 13 vs 0 缺陷；同输入 in-run A/B 8 项指标全部优于 naive（证据覆盖 0→1.0、locator_rate 0→1.0、角色覆盖 3→6、已核验引文 0→7、fail 16→0）。
- 状态映射实测：`["complete","partial","blocked","failed"]` 与 `["success","partial","failed","cannot_determine"]` 两种枚举都正确映射；`["success","failed"]` 这种「没有 partial 词」的枚举会把内部 `partial` 报成非成功值并在 `mapping_note` 说明，绝不夸大。

**未完成（诚实声明）**：本题的 3 个正式固定案例、基础 Agent 对照与白板由平台提供，本作品**没有**做正式案例对比，也没有平台评分数据，不伪造任何 benchmark 分数。相对基础 Agent 的质量/效率增益需在平台固定案例上实测；当前以本地端到端可运行、可渲染、可复核 + 确定性缺陷拦截 + 同输入 naive 对照作为自证。

**可预期的相对增益**（方法判断，非实测成绩）：相对「按段落贴文本」的基础做法，本 Skill 强制「一页一主张 + 结论式标题 + 页级证据映射 + 主线角色齐全」，减少主线丢失与图表张冠李戴；相对「整页截图/图片 PDF」，输出原生可编辑对象；相对「无备注或备注重复页面」，把口头解释/过渡/追问分离进 notes；相对「只贴来源标签」，产出机器可校验的 `evidence_map.json` 与逐项 checklist。

## 量规 → 证据索引

| 评分维度 | 可核验的产物 / 文件 |
|---|---|
| 任务完成度（主线成立、页序可讲） | `result.json.compliance_checks.narrative_coverage`（必需角色/每页角色判定依据/章节覆盖）、`content_map.json`、`deck_spec.json` |
| 结果正确性（数字/单位/图表引用） | `verify_report.json` 的 `unverified_quote`/`numeric_unbacked`/`dangling_ref` 闸门、`evidence_map.json` 的 `quote_verified` |
| 结果完整性（六类要素覆盖） | `compliance_checks.checklist`（10 项逐条 pass/fail/unverified）、`verify_report.gates` |
| 结果可核验性（页级金标准/源文件/导出） | `evidence_map.json`（page/section/figure/table/anchor + 三态）、`render_and_version_log.json`、`compliance_checks.hashes`（sha256 绑定计划=成品） |
| 质量增益 | `gain_report.json`：8 类缺陷拦截 + 同输入 naive A/B 的 8 项指标对照 |
| 效率增益 | `contact_sheet.png`（一次请求巡检全册）、脚本化确定性步骤、`duration_sec` 预算 |
| 增益可验证性 | `gain_report.json.in_run_ab`（同 paper.json、同检测器、naive vs skill、含 `honesty` 声明） |
| 新增能力 / 方法改进 | `narrative_role` + `missing_role` 主线闸门、`refs_text_verified`（索引缺失时的图表引用核验）、`status_policy` 枚举映射、同输入基线 A/B |
| 创新证据 | `references/quality-gates.md`（闸门定义与修复动作）、`tests/`（开发回归，不随包提交） |
| 调用与易用性 | `SKILL.md`（七步工作流 + 校验表 + 失败模式表）、`README.md`（一条命令链） |
| 运行稳定性 | `references/failures.md`（依赖回退矩阵）、`pptx_minimal.py`（标准库兜底）、任何路径都留 `result.json` |
| 异常处理 | `verify_report` 的 `severity` 分级 + `status_policy` 的 `blocked/partial/failed/complete` 判定 + `warnings`/`uncertainty` 分离 |
| 文档完整性 | `SKILL.md` + 4 个 `references/*.md` + `README.md` + 本文件 |
| 资源可复用性 | `schema/deck_spec.schema.json`、`templates/fallback_theme.json`、`examples/deck_spec.example.json`、可独立调用的脚本 CLI |
| 分享推广价值 | 本文件的方法说明、闸门表、失败矩阵；`gain_check.py` 可用于任何论文→PPT 方案的自检 |

## 适用边界与已知限制

- 不负责论文精读结论的生成、科研绘图的图形设计、学术写作润色；只对「论文内容如何变成可讲、可核验、可编辑的 PPT」负责。
- 图/表裁切是启发式（多图同页、跨页大图、矢量图可能漏配，裁切失败整页渲染兜底）；表格不做单元格级结构化；块锚点依赖 PyMuPDF。
- 版面复核以越界/丢字/字体替换/空白页/模板 fit_audit/讲稿隔离为主，像素级重叠检测有限，需 agent 看 `contact_sheet.png`。
- 增益对照是本地同输入自测，不是平台基准分；平台白板与基础 Agent 结果对 Skill 不可见。
- 提交包不含测试、夹具、二进制与凭据；`GITHUB_URL.txt` 只含公开仓库链接。
