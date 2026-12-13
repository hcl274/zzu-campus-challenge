# 评分点 → 实现 → 自检 → 证据 映射表

对照赛题评分维度（实际效果 40 / 使用增益 25 / 创新增益 15 / 可靠体验 10 /
生态贡献 10 / GitHub 链接 +5），逐点列出本作品的实现、自检机制与证据位置。
证据分两级：**S** = 每次运行自动产出、嵌入 `result.json`；**D** = 提交目录文档。

## 1. 实际效果（40 分）

| 评分点 | 实现 | 自检 | 证据 |
|---|---|---|---|
| 任务完成度 15 | 输入材料 → 结构化 spec（节点/端口/连接/阶段/compartment/图表数据）→ 确定性布图 → 分层可编辑 SVG + PNG/PDF，不是文字描述 | runner 全链路自动化；`status` 反映完成度 | S: `result.json.files`、`result.json.exports`；D: SKILL.md §3 |
| 结果正确性 15 | 双向解析（部件名/数量、接口对应、上下游顺序、箭头方向、数值与来源一致）；箭头仅在方向明确时绘制，未明示流向不画箭头；数值必须出现在来源引文中 | 34 项机检（port 方向、dangling edge、overlap、文本溢出、out_of_canvas 等）；图表数值 `numeric_not_in_quote`、y-range、bar 高度回读 | S: `result.json.checks.issues`、`checks.contradictions`；D: SUBMISSION.md |
| 结果完整性 5 | 六类要素：科学实体、空间关系、数据编码（data-* 属性 + 颜色/形状/端型编码）、图例（自动生成）、可编辑源文件（SVG+model-embed）、导出格式（PNG+PDF） | verify_report 五检查（分层≥4、语义 id 唯一、纯 text、图例非空、content_map↔SVG 双向） | S: `result.json.verify_report` |
| 结果可核验性 5 | 每个实体/连接/数值带来源 locator+quote；element_map.json、provenance.json、model-embed 使 SVG 可独立重读重绘；渲染证据嵌入 result.json | render_evidence 记录真实渲染器与尺寸 | S: `result.json.exports.render_evidence`、`element_map.json`、`provenance.json` |

## 2. 使用增益（25 分）

| 评分点 | 实现 | 自检 | 证据 |
|---|---|---|---|
| 质量增益 15 | 相比基础 Agent（直接让模型画 SVG）：结构化中间表示 + 确定性引擎，消除手绘 SVG 的常见错误（重叠、箭头歧义、图例缺失、无溯源） | 同上 34 项机检；合成回归 60 项测试全过 | D: RESEARCH.md（对手与基础 Agent 分析）、ITERATIONS.md |
| 效率增益 5 | 一次生成（无返工轮次）；编辑类工单走保源编辑 ops（set_label/set_edge/move/add/remove），未触碰元素字节不变 | `edit_diff` 逐元素记录 changed=false 数量 | S: `result.json.edit_diff` |
| 增益可验证性 5 | 机检报告 + 渲染证据 + 保源证据全部嵌入 result.json（非终端打印）；合成案例可复跑 | 评审无需打开 SVG 即可复核 | S: verify_report/edit_diff/render_evidence；D: tests/run_tests.py |

## 3. 创新增益（15 分）

| 评分点 | 实现 | 自检 | 证据 |
|---|---|---|---|
| 新增能力 5 | 从装置清单/工艺描述/通路描述解析「实体—连接—步骤—流向」结构化中间表示再布图与自检；图数据（bar/line/scatter）数值溯源校验；生物区室带（膜/胞质/核） | 与基础 Agent 输出对比见 RESEARCH.md | D: SKILL.md §2-3、src/ 目录 |
| 方法改进 5 | 分层布图 + A* 正交布线避障、CJK 分段 tspans、端口方向约束、保源编辑、多渲染器回退链、skeleton-first 契约镜像 | 单元测试覆盖 | D: src/layout.py、src/svg.py；S: checks.layout_warnings |
| 创新证据 5 | 与同题公开仓库逐项差异（chart、区室、机检证据嵌入）记录在案 | — | D: RESEARCH.md、IMPROVEMENT_PLAN.md |

## 4. 可靠体验（10 分）

| 评分点 | 实现 | 自检 | 证据 |
|---|---|---|---|
| 调用与易用性 3 | 纯标准库（可选 PIL/matplotlib）；`python runner.py --spec …` 一条命令；SKILL.md 给 Agent 的逐步指引 | `--selfcheck` | D: SKILL.md §1、§3 |
| 运行稳定性 4 | 确定性引擎（同输入同输出）；skeleton-first：开始即写全契约键的 result.json，崩也只损失局部 | 60 项回归 + 三套真实材料回归 | S: `result.json.status`；D: tests/ |
| 异常处理 3 | 参数缺失/歧义/接口冲突/字体缺失/导出失败/画布溢出逐项处置（error table） | 每项在 checks 中有对应 code | D: SKILL.md §8；S: `checks.issues[*].code` |

## 5. 生态贡献（10 分）

| 评分点 | 实现 | 自检 | 证据 |
|---|---|---|---|
| 文档完整性 3 | SKILL.md（运行契约/图元规范/步骤/错误表/示例）、SKILL_GUIDE.md、README、SUBMISSION、ITERATIONS、RESEARCH、本表 | 提交目录自检（18 文件，≤50） | D: 全部 md |
| 资源可复用性 4 | 8 个纯标准库模块可直接复用；图元库（分类→颜色/形状）、布局模板、测试题集、真实材料 fixtures 开源（CC-BY） | 他人按 SKILL.md 独立运行 | D: src/、tests/ |
| 分享推广价值 3 | 失败清单（ITERATIONS.md）、布局经验、图例规范、公开仓库 + GitHub 链接 | — | D: ITERATIONS.md、GITHUB_URL.txt |

## 6. GitHub 公开链接（+5）

`GITHUB_URL.txt` 第一行为公开仓库链接（hcl274/zzu-campus-challenge），第二行为作品路径；提交包顶层含 SKILL.md 与 GITHUB_URL.txt。
