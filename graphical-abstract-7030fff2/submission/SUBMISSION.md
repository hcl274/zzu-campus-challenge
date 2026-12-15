# SUBMISSION — graphical-abstract（制作可编辑的科研图形摘要）

## 1. 好任务（这道题在考什么）

给定真实科研材料（论文 PDF、图稿、数据表、案例描述），产出一页**「研究问题 → 方法 → 核心结果 →
结论」**的图形摘要，并交付**可继续编辑的源文件**与**真实导出件**。判分不看图有多精美，看三件事：

1. 图中每个实体、关系与数值能否追到来源材料；
2. 同样输入能否稳定复现出结构一致的图稿；
3. 交付的是不是可编辑源文件，而不是一张无法修改的位图。

常见失败：实体张冠李戴、通路方向与因果相反、图例颜色与数据编码不对应、数字在材料里找不到、
只留 PNG 截图说不清来源、字体被替换后只能整张重画。

## 2. 好作品（本 Skill 怎么解）

**分工**：推理 Agent 负责语义（读材料 → 写 `spec.json`：四要素、实体、关系、数字、逐字来源），
确定性脚本负责几何与导出（版式、图表、SVG、PNG/PDF、全部校验）。同一份 spec 逐字节复现。

**关键机制**

| 机制 | 作用 |
|---|---|
| 关系类型 → 箭头语义自动映射 | `correlates/associates` 只画虚线无箭头，`inhibits` 画 T 型端；相关绝不画成因果（`causal_overstatement` 拦截） |
| 证据台账 `facts.json`（ref-by-id） | 引文集中管理；未解析 id 硬报错；台账引文还要与材料逐字核对（台账不能自证） |
| 数字严格回证 | 图上每个数字（含比例尺长度）都要在材料/台账/数据单元格中逐字命中 |
| 表驱动图表 | 数据直接读 CSV/TSV/JSON/XLSX 单元格，写 `data-cell`/`data-value`，渲染后回读逐格核对；非数值单元格画 N/A |
| 区室带 + 膜带 + 修饰徽标 | `receptor/transporter` 自动跨膜；基因/miRNA/物种名自动斜体；P/−P/Ub 徽标 |
| 保源编辑 `edit_source` | 对提供的 SVG/PPTX 做字节级最小改动，未命中 op 记 error（fail-closed），未修改字节逐字节一致 |
| 四要素来源覆盖 + 辅助信息检查 | `coverage.four_elements`（present/sources/anchored/complete）+ 图例/单位/比例尺/灰度双编码/DOM id 可追溯/阅读顺序 |
| 版面度量 | 上图词数、最大元素面积占比、最小字号（px 与印刷 pt）、缩略图可读性 |
| 真实导出校验 | PNG 逐块到 IEND + `pHYs`→DPI；PDF `%%EOF`/`/MediaBox`/字体嵌入；两次渲染字节一致 |
| 同运行基线对照 | 同一 spec 再渲染一个朴素基线，用同一套函数测两边，出 `gain_report.json` + 并排预览 |
| 诚实状态 | `success` 仅当契约齐全 + 无 error + 无 blocking warning + 交付物有效；咨询性 warning 只记录不降级 |

## 3. 好效果（证据在哪）

### 量规 → 证据索引

| 评分维度 | 可核验证据 |
|---|---|
| 任务完成度 15 | `result.json.status` + `files`（svg/png/pdf/pptx）+ `status_reasons`；`coverage.four_elements` 四要素齐全 |
| 结果正确性 15 | `source_check.json`（逐条 quote + page + anchored）、`number_check`、`chart_check`（逐格核对）、`checks.issues` 中的 `causal_overstatement`/`unanchored_*` |
| 结果完整性 5 | `coverage.four_elements`（每项 complete）、`coverage.auxiliary`（图例/单位/比例尺）、`layout_metrics` |
| 结果可核验性 5 | `provenance.json`、`source_check.json`、`preflight.json`、`exports`、`spec_sha256`、`visual_inspection.json` |
| 质量增益 15 | 同输入确定性复现（`deterministic`）+ `gain_report.json` 的并排对照（图例/柱值/分层/碰撞） |
| 效率增益 5 | 单命令管线（`runner.py`）一次产出全部交付物；`auto_changes` 记录迭代差异 |
| 增益可验证性 5 | `gain_report.json`（指标定义 + 两边实测值 + artifacts）、`baseline/gain_compare.png` |
| 新增能力 5 | 表驱动图表逐格溯源、区室/膜带、台账、保源编辑、PPTX 纯标准库生成 |
| 方法改进 5 | 关系语义映射、数字回证、渲染回读核对、版面度量与状态模型 |
| 创新证据 5 | `references/` 方法说明 + `tests/`（含两篇真实论文 PMC1483830 / PMC6171875 与 6 个负例） |
| 调用与易用性 3 | `SKILL.md`（7KB）+ `README.md` + `--selfcheck` + 固定 CLI |
| 运行稳定性 4 | `deterministic`（两次渲染字节一致）、`non_deterministic_render` 自检、纯标准库核心 |
| 异常处理 3 | 负例回归（表格缺失/非数值/台账伪造/编辑未命中）、渲染回退链、顶层兜底 `result.json` |
| 文档完整性 3 | `SKILL.md` + `references/`（schema / workflow / checks-and-status）+ `README.md` |
| 资源可复用性 4 | `src/` 13 个模块、模板/调色板/关系词表、`examples/` 最小可运行示例 |
| 分享推广价值 3 | 公开仓库 + `GITHUB_URL.txt` |

### 实测（本地，非官方案例）

- 回归：`python3 run_tests.py` → 21/21（19 个用例 + 变异测试 + 字节保持断言），含 6 个负例。
- 端到端：把 `submission/` 复制到临时目录按 SKILL.md 命令运行，产出 SVG/PNG/PDF + `result.json`
  + `gain_report.json` + 并排预览，状态与校验一致（见 `REPORT.md`）。

## 4. 适用边界与已知限制

- 布局是确定性计算（实测字体度量 + 包围盒审计），复杂拓扑可能仍需 `edits` 微调。
- 逐字回证只适用于可提取文本的材料（含 PDF）；扫描件由 Agent 解析，runner 如实登记「机器不可复核」。
- 比例尺长度必须来自材料；材料没有就记缺失，绝不估算。
- 无 cairosvg/rsvg/inkscape 时走 LibreOffice+poppler/gs，仍失败用 matplotlib 回退（字体可能不同），渲染器如实记录。
- 评测沙箱无 pip：核心纯标准库，PPTX 亦为手写 OOXML，不依赖 python-pptx。
- 本仓库不含官方 3 个固定案例的任何预生成答案；`examples/` 与 `tests/` 均为自建或公开论文材料。
