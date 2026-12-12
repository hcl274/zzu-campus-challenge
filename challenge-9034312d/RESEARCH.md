# 调研记录：实验装置图与技术路线图（challenge-9034312d）

> 拉取/调研时间：2026-12-12　·　题目：https://play.bohrium.com/challenge/challenge-9034312d

## 1. 结论摘要

- **没有检索到本仓库之外可合法直接复用的「完整答案」**；GitHub 上存在若干与本
  题同名的公开仓库，属于**其他参赛者作品**，本作品**未读取其实现、未复制其内容**，
  仅以仓库描述确认了竞争态势，避免重复劳动与无意抄袭。
- 可借鉴的**开源图布局/绘图组件**（下述）均为成熟通用工具，本 Skill 只借鉴其
  **算法思想**（分层布局、正交布线、端口锚定），全部代码在本仓库内独立实现，
  不引入其运行时依赖，以满足 Harbor 环境「离线、确定性、仅 Python 标准库 +
  已装库」的要求。
- 本作品的代码基线是作者**本人已有**的 `challenge-98e5a474`（科研示意图）与
  `challenge-1bd90d8a`（科研数据图）两份提交，属于同一作者的持续工作，非第三方答案。

## 2. 同名/相似参赛作品（仅作竞争态势记录，未采用）

| 仓库 | 说明 | 结论 |
|---|---|---|
| `lishenginzzu/apparatus-route-diagram-skill` | 描述与本题目高度重合，为其他选手公开作品 | 未读取、未复制 |
| `lishenginzzu/apparatus-route-figure-skill` | 同上 | 未读取、未复制 |
| `zgongzhang674-dotcom/apparatus-route-skill` | 同上 | 未读取、未复制 |
| `asdggjskd/bohrium-apparatus-route-skill` | 同上 | 未读取、未复制 |
| `jiachaodong1/apparatus-route-draw-skill` | 同上 | 未读取、未复制 |
| `shufushiwuzuide/apparatus-technical-route-skill` | 同上 | 未读取、未复制 |

> 这些仓库多数未标注许可证（`license: None`），即使有许可证也**不构成**可照搬的
> 依据；为避免「冒用其他参赛者答案」的风险，本作品刻意不从其中读取任何文件。

## 3. 可借鉴的开源组件（算法思想来源）

| 项目 | 许可证 | 可借鉴点 | 适用边界 / 缺陷 |
|---|---|---|---|
| [Graphviz](https://graphviz.org) | EPL-1.0 | 分层（Sugiyama）布局、rank/minlen/权重、正交边 | 输出 DOT 而非可编辑 SVG；运行时依赖 dot 二进制，Harbor 环境不可控 |
| [dagre](https://github.com/dagrejs/dagre) | MIT | 分层布局 + 边路由，Mermaid 的布局内核 | JS 库，需 Node 运行时；对多端口/管路语义无原生支持 |
| [ELK](https://github.com/eclipse-elk/elk) | EPL-2.0 | 端口锚定 + 正交布线 + layered 布局，最贴近本题 | Java/JS 运行时重；配置复杂，离线引入成本高 |
| [Mermaid](https://github.com/mermaid-js/mermaid) | MIT | flowchart 语法、分支/汇合/反馈的可读 DSL | 渲染依赖浏览器/CLI，产物编辑粒度粗，不适合「部件—端口—连接」装置语义 |
| [draw.io / mxGraph](https://github.com/jgraph/drawio) | Apache-2.0 | 可编辑图元、连接点（port/waypoint）模型 | 前端编辑器，服务端自动化出图链路重；SVG 复用需解析 mxfile |
| [TikZ / CircuiTikZ](https://github.com/circuitikz/circuitikz) | LPPL / GPL | 节点锚点（`.east/.west`）、正交电路布线、精准坐标 | LaTeX 编译链重；面向电路而非通用实验装置 |
| [ComponentLibrary / GW Optics](https://www.gwoptics.org/ComponentLibrary) | CC 授权 | 光学元件矢量库（图元资产思路） | 仅光学元件；素材授权需逐项核对 |

**落地方式**：本 Skill 在 `src/layout.py` 内实现了「有向分层 + 端口锚定 + 正交
肘形布线 + 分支/汇合/反馈路由」，在 `src/svg.py` 内实现「分层可编辑 SVG + 稳定
对象 ID + 流向线型/配色 + 图例」，不依赖上表任何运行时库。

## 4. 本作品相对通用工具的新增能力

1. **部件—端口—连接的结构化中间表示**：从材料提取 `parts`（含 `ports`、`qty`）、
   `connections`（端口到端口、`flow_type`）后，再由确定性代码布图，避免「把机制图当配图」。
2. **流向语义入图**：物料/能量/信号/机械四类流用线型+颜色区分并进入图例，箭头方向
   由 `directed` 决定，缺失方向记录为 `uncertainty` 而非臆造。
3. **装置图的正交管路布线**：连接只在两端端口之间走肘形折线，不穿过节点。
4. **技术路线的阶段带 + 分支/汇合/反馈**：阶段以纵向色带分组，`branch/merge/feedback`
   显式成图并做汇合完整性检查。
5. **可追溯与可核验**：每个节点/边带 `sources`（定位+引文），`result.json` 输出
   完整 `output_contract`、`content_map`、`checks`、`uncertainty`、`changelog`。

## 5. 已知边界与缺陷

- 布局为确定性启发式，**复杂回环/多级嵌套装置**可能仍需一次 `move` 编辑。
- 正交布线为 4 段肘形，密集端口群可能产生折线交叉；不做全局布线优化。
- 不负责实验方案本身的科学合理性判断、数值拟合、期刊排版。
- 字体依赖运行环境已有 CJK 字体；缺失时回退 `sans-serif` 并在 `human_confirm` 注明。
