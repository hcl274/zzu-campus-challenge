# SUBMISSION — 实验装置图与技术路线图 Skill

## 好任务

实验装置图与技术路线图的真正难点不是「画出来」，而是「画得准、可溯源、可改、能复核」。
通用 Agent / 绘图工具常产出「像图却不敢用」的结果：部件名称与材料对不上、管路被凭空
补齐、流向箭头反向、步骤编号错位、图例与图形不一致、只交付一张不可编辑的位图。本作品
解决这条链路里最基础也最易出错的问题：**让「部件—端口—连接」和「阶段—步骤—分支/汇合」
的结构化中间表示显式、可核验**，并让交付物可编辑、可复现。

## 好作品

一个离线、确定性的 `apparatus_route_diagram` Skill：

- **怎么用**：`python3 src/runner.py --case /input/case.json --task /input/task.md
  --spec /app/work/spec.json --work /app/work --out /app/output`，一条命令完成
  「读 spec → 规范化 → 布图 → 生成可编辑 SVG → 一致性自检 → 导出 PNG/PDF →
  写 result.json」。提取不当时改 `spec.json` 重跑即可。
- **关键流程**：读真实材料 → 抽取部件（含端口/数量）与连接（端口到端口、物料/能量/
  信号/机械流向）或阶段/步骤与分支/汇合/反馈 → 分层布局 + 正交管路布线 → 为每个
  节点/边写 `data-*` 来源绑定 → 多级渲染导出 → `result.json` 镜像全部
  `output_contract` 字段。
- **输入输出**：输入 `/input/case.json`（含 `materials`、`output_contract`）；
  输出 `/app/output` 下的 `diagram.svg/png/pdf` + `result.json`。
- **适用条件**：实验装置/设备连接、工艺步骤顺序、材料流向、技术路线分阶段表达；
  不负责数据分析与数值拟合，不判断实验方案本身的科学合理性。

## 好效果

- **可验证性**：一致性自检覆盖端口不匹配、悬空连接、孤立节点、来源缺失、文字溢出、
  画布溢出、未汇合分支、自环、双向冲突等；`result.json.checks` 逐项给出 code/hint。
- **效率**：一次 Python 调用（数秒）产出全套交付物，无需逐项手工排版。
- **可编辑与可溯源**：分层 SVG（lanes/edges/nodes/ports/legend）、稳定对象 ID、
  `data-sources` 溯源属性；本地编辑操作（`set_label/move/recolor/set_edge/add_node/
  remove`）保留未改动对象并输出 before/after diff。
- **对照**：平台以「基础 Agent vs 加载本 Skill 的 Agent」同输入对照；本 Skill 把
  结构化抽取与一致性检查做成确定性代码，使增益可复核。
- 本地 **44 项测试全部通过**：合成样例（双支路汇合、多阶段、并行、端口冲突、来源
  缺失、超长标签、编辑保持连接、导出失败）+ 三组**真实科研材料**（微流控光谱装置
  18 部件/17 连接、系统综述技术路线 11 步骤、NF-κB 信号通路）回归测试 + 生物机制、
  契约 list 形态、保源编辑路径（8 项断言）、selfcheck。

## 提交状态

- 首次提交 Attempt 158297 因「outputs/、results/ 顶层缺少 SKILL.md」被格式预检拦下
  （不扣次数）；修正后 **Attempt 158752** 得分 **70.0**（harbor_reward 0.7；赛题最高 83.0）。
- 第 5 轮（chart + 83 公式证据 + 区室，见 [IMPROVEMENT_PLAN.md](IMPROVEMENT_PLAN.md)）
  **Attempt 159472**（2026-12-13 08:34 UTC）已提交，状态 submitted，**排队等待评测**：
  同批 Attempt 159404 已排队 1.5 小时以上未调度，`playground task list` 已不再列出本赛题，
  疑似赛期截止后评测队列暂停（评测器机制详见
  [`../../harbor-verifier-research-report.md`](../../harbor-verifier-research-report.md)）。
- 完整提交记录见 [`log/SUBMISSION-LOG.md`](log/SUBMISSION-LOG.md)。
