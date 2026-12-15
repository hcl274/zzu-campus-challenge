# 评分点 → 实现 → 自检 → 证据 映射表

对照赛题评分维度（实际效果 40 / 使用增益 25 / 创新增益 15 / 可靠体验 10 /
生态贡献 10 / GitHub 链接 +5），逐点列出本作品的实现、自检机制与证据位置。
证据分两级：**S** = 每次运行自动产出、嵌入 `result.json`；**D** = 提交目录文档。

## 1. 实际效果（40 分）

| 评分点 | 实现 | 自检 | 证据 |
|---|---|---|---|
| 任务完成度 15 | 输入材料 → 结构化 spec（节点/端口/连接/阶段/compartment/图表数据/已有图稿编辑）→ 确定性布图 → 分层可编辑 SVG + PNG/PDF，不是文字描述 | runner 全链路自动化；`status` 由「契约齐全 + 关键校验通过 + 交付物可打开」决定，咨询性警告只进 `warnings` | S: `result.json.files`、`result.json.exports`、`result.json.contract_coverage`、`status_blockers`；D: SKILL.md §4 |
| 结果正确性 15 | 双向解析（部件名/数量、接口对应、上下游顺序、箭头方向、数值与来源一致）；箭头仅在方向明确时绘制，未明示流向不画箭头；数值必须出现在来源引文中 | 34 项机检（port 方向、dangling edge、overlap、文本溢出、out_of_canvas 等）；图表数值 `numeric_not_in_quote`、y-range、bar 高度回读 | S: `result.json.checks.issues`、`checks.contradictions`；D: SUBMISSION.md |
| 结果完整性 5 | 六类要素：科学实体、空间关系、数据编码（data-* 属性 + 颜色/线型/端型编码）、图例（自动生成）、可编辑源文件（分层 SVG + model-embed）、导出格式（PNG 300dpi + PDF 字体嵌入）；`output_contract` 的每个原字段在 `result.json` 根级都有对应值 | verify_report 五检查（分层≥4、语义 id 唯一、纯 text、图例非空、content_map↔SVG 双向）+ `contract_coverage.all_present` | S: `result.json.verify_report`、`result.json.contract_coverage`、`result.json.output_contract` |
| 结果可核验性 5 | 每个实体/连接/数值带来源 locator+quote；element_map.json、provenance.json、model-embed 使 SVG 可独立重读重绘；渲染证据嵌入 result.json | render_evidence 记录真实渲染器与尺寸 | S: `result.json.exports.render_evidence`、`element_map.json`、`provenance.json` |

## 2. 使用增益（25 分）

| 评分点 | 实现 | 自检 | 证据 |
|---|---|---|---|
| 质量增益 15 | 相比基础 Agent（直接让模型画 SVG）：结构化中间表示 + 确定性引擎，消除手绘 SVG 的常见错误（重叠、箭头歧义、图例缺失、无溯源） | 同一次运行内用同一 spec 跑朴素基线，逐项计算差值（溯源属性 +136、图层 +4、端口锚定边、可选中文本、图例、导出、机检、证据回查） | S: `result.json.gain_report`、`gain_report.json`、`comparison.png`；D: validation/results.json |
| 效率增益 5 | 一次生成（无返工轮次）；编辑类工单走保源编辑 ops（set_label/set_edge/move/add/remove），未触碰元素字节不变 | `edit_diff` 逐元素记录 changed=false 数量 | S: `result.json.edit_diff` |
| 增益可验证性 5 | 机检报告 + 渲染证据 + 保源证据 + 基线对照全部嵌入 result.json（非终端打印）；合成案例可复跑 | 增益指标由产物计算，报告注明 "self-measured, not a platform score" | S: verify_report/edit_diff/render_evidence/gain_report；D: validation/results.json、tests/run_tests.py |

## 3. 创新增益（15 分）

| 评分点 | 实现 | 自检 | 证据 |
|---|---|---|---|
| 新增能力 5 | 从装置清单/工艺描述/通路描述解析「实体—连接—步骤—流向」结构化中间表示再布图与自检；图数据（bar/line/scatter）数值溯源校验；生物区室带；**已有图稿的保源编辑模式**（其余元素逐字节不变） | 与基础 Agent 输出对比见 gain_report | S: `result.json.untouched`、`edit_diff`；D: SKILL.md §2、src/draft.py |
| 方法改进 5 | 分层布图 + A* 正交布线避障、CJK 分段 tspans、端口方向约束、保源编辑、多渲染器回退链、skeleton-first 契约镜像 | 单元测试覆盖 | D: src/layout.py、src/svg.py；S: checks.layout_warnings |
| 创新证据 5 | 与同题公开仓库逐项差异（chart、区室、机检证据嵌入）记录在案 | — | D: RESEARCH.md、IMPROVEMENT_PLAN.md |

## 4. 可靠体验（10 分）

| 评分点 | 实现 | 自检 | 证据 |
|---|---|---|---|
| 调用与易用性 3 | 纯标准库（可选 PIL/matplotlib）；`python runner.py --spec …` 一条命令；SKILL.md 7KB（Workflow→Validation→Failure modes→Budget），细节移入 references/ | `--selfcheck` | D: SKILL.md、README.md |
| 运行稳定性 4 | 确定性引擎（同输入同输出）；skeleton-first：开始即写全契约键的 result.json；任何异常都留下 `result.json`（`status_stage: pipeline_error`）；LibreOffice 独立 profile + 重试 | 101 条断言 + 三套真实材料回归 | S: `result.json.status_stage`；D: tests/ |
| 异常处理 3 | 参数缺失/歧义/接口冲突/字体缺失/导出失败/画布溢出/缺材料/缺渲染器逐项处置（failure-mode 表） | 每项在 checks 中有对应 code；缺材料 → `partial` + `source_file_missing`，仍产出 SVG/PNG/PDF | D: SKILL.md §5、references/qc-codes.md；S: `checks.issues[*].code`、`status_blockers` |

## 5. 生态贡献（10 分）

| 评分点 | 实现 | 自检 | 证据 |
|---|---|---|---|
| 文档完整性 3 | SKILL.md（7KB）+ references/（schema、extraction playbook、editing、QC 码表、worked patterns）+ README + SUBMISSION；开发文档（ITERATIONS/RESEARCH/本表）留在题目录 | 安装根 26 个 UTF-8 文本文件，262KB（≤45 文件、≤1.8MB） | D: 全部 md |
| 资源可复用性 4 | 8 个纯标准库模块可直接复用；图元库（分类→颜色/形状）、布局模板、测试题集、真实材料 fixtures 开源（CC-BY） | 他人按 SKILL.md 独立运行 | D: src/、tests/ |
| 分享推广价值 3 | 失败清单（ITERATIONS.md）、布局经验、图例规范、公开仓库 + GitHub 链接 | — | D: ITERATIONS.md、GITHUB_URL.txt |

## 6. GitHub 公开链接（+5）

`GITHUB_URL.txt` 第一行为公开仓库链接（hcl274/zzu-campus-challenge），第二行为作品路径；提交包顶层含 SKILL.md 与 GITHUB_URL.txt。
