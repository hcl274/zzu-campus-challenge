# 调研记录：实验装置图与技术路线图（challenge-9034312d）

> 拉取/调研时间：2026-12-12　·　题目：https://play.bohrium.com/challenge/challenge-9034312d

## 1. 结论摘要

- GitHub 上存在若干与本题同名的公开仓库，属于**其他参赛者作品**。经作者允许后，
  本作品**研读了其中 7 个仓库的实现**（SKILL.md、数据模型、布局、SVG、校验、
  结果契约），提取了可借鉴的**方法思想**并**在自有代码中重新实现**，未逐字复制
  任何文件、未采用其许可证不明的代码。
- 可借鉴的**开源图布局/绘图组件**（下述）均为成熟通用工具，本 Skill 只借鉴其
  **算法思想**（分层布局、正交布线、端口锚定），全部代码在本仓库内独立实现，
  不引入其运行时依赖，以满足 Harbor 环境「离线、确定性、仅 Python 标准库 +
  已装库」的要求。
- 本作品的代码基线是作者**本人已有**的 `challenge-98e5a474`（科研示意图）与
  `challenge-1bd90d8a`（科研数据图）两份提交，属于同一作者的持续工作。

## 2. 同名/相似参赛作品（已研读，思想级借鉴，未复制）

| 仓库 | 可借鉴点（均已自行重写实现） | 主要缺陷（本作品规避） |
|---|---|---|
| `zgongzhang674-dotcom/apparatus-route-skill` | claims→edges 台账、带方向/介质的命名端口、逐子图哈希保真编辑、SVG 安全校验 | 全手动坐标、无自动布局、result.json 不自动回填 |
| `lishenginzzu/apparatus-route-figure-skill` | Sugiyama 分层 + 通道正交布线、SVG+draw.io 双输出、XML 读回审计、契约自动回填、不确定性降级 | 端口只到边、无 in/out 方向校验、编辑非字节级 |
| `shufushiwuzuide/apparatus-technical-route-skill` | 单入口管线、`<metadata>` 内嵌模型、箭头几何读回、状态枚举、早期诚实骨架 | 无真正正交布线、端口非几何锚点、证据未机器核验 |
| `asdggjskd/bohrium-apparatus-route-skill` | A* 正交布线（避障+转弯惩罚+重试）、几何接口、真实证据核验、7 层 SVG + element_map | 无生物/figure03 支持、无 PPTX、逐字证据较脆弱 |
| `jiachaodong1/apparatus-route-draw-skill` | 端口锚定 + `_distribute_ports`、A* 网格布线、CJK/Latin 分脚本 `<tspan>`、显式多边形箭头 | lxml 整文档重写、无真实字体度量 |
| `tjyyy3/bohrium-contest-skills`（p3/p4） | span+逐字引文锚定、字节级 SVG 编辑 + 逆校验、导出失败显式回退 | 无自动布局、无 result.json 生成器、PDF 路径自述有损 |
| `CFZWzsc/bohr-p4-challenge-9034312d` | 运行时契约（dict/list 两种 output_contract、状态枚举、逐字引文≤300字、产物清单） | 非官方 harness，仅作者重构的契约说明 |

> 本作品最终采纳并重写了：A* 正交布线（避障）、端口 in/out 方向校验、生物机制
> 关系（`activates/inhibits/binds/...`）、契约 dict/list/schema 三态解析、
> `<metadata>` 模型内嵌 + `element_map.json`、CJK/Latin 分脚本文字、诚实状态与
> 状态原因。均未照搬任何仓库的代码或素材。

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
