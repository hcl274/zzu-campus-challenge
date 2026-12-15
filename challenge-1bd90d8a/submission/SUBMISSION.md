# SUBMISSION — 科研数据图表生成与编辑 Skill

## 好任务

科研图表真正的难点不是「画出来」，而是「画得准、可溯源、可改、能投稿」。通用
Agent/绘图工具常产出「看起来像图、却不敢用」的结果：柱高与源表对不上、图例与系列
错配、单位或量级写错、误差线含义不明、科学实体名拼错、导出的是转曲位图、改样式时
数值被悄悄改动、改他人图时误伤无关元素。本作品把**数据表到图元的映射显式、可复核、
可反向验证**，让交付物可编辑、可复现，并让「编辑已有图」同样有据可查。

## 好作品

一个离线、确定性的 `source-value-chart` Skill（绘制 + 编辑双模式）：

- **怎么用**：`python3 -m figskill.run --input /input --work /app/work --out /app/output`
  一条命令完成「读数据 → 审计 → 推断图型 → 渲染 → 绑定来源 → 校验 → 写结果」；
  `--init` 只写诚实的早期 `result.json`。自动推断不当时写 `spec.json` 覆盖后重跑。
  素材含 SVG 且任务要求改动时自动进入编辑模式。PDF 中的表格自动复原。
- **输入**：CSV/TSV/XLSX/JSON 数据表、注记文本、PDF 表格（pypdf → `pdftotext -layout`）
  或一张待修改的 SVG。
- **输出**：`result.json`（镜像全部 `output_contract` 字段）+ 可编辑 SVG + PNG/PDF/PPTX +
  `mapping.csv/json` + `cell_index.json` + `checks.json` + `spec.json`/`chart_data.csv`/
  `run_command.txt` + `gain_report.json` + `caption.txt`/`report.md`/`reproduce.json`。
- **适用条件**：表格驱动或「报告值 + 误差 + 注记」驱动的科研数据图，以及「改标签/改
  颜色」式图件编辑；不负责统计方法本身是否成立，也不负责实验方案设计。

## 好效果

- **28 项自动审计，六类全覆盖**：每项标注六大考点之一（科学实体/空间关系/数据编码/
  图例标注/可编辑源文件/导出格式）与严重级（hard/soft），`result.json` 的
  `checkpoint_audit` 按类汇总。
- **状态由校验决定**：`complete` 需要「hard 检查全过 + 每个 `output_contract` 字段都有
  真实值 + 交付物存在且真的能打开」三条同时成立，`status_reason` 逐条说明未达标原因；
  `warn`/`unverified` 只进 `uncertainty`，绝不因为提示性警告降级。运行抛异常时仍写出
  `status=failed` 的 `result.json`。
- **数据编码（核心）**：数值↔源格、分类标签↔源行、误差线↔源列逐格比对
  （`rel_tol=1e-9`）；并且**不信任渲染器**——从交付 SVG 自身刻度反推标定（最小二乘；
  线性与 `10^n` 对数刻度）后反解柱高、散点/折线点圆心、箱线四分位，几何层
  `rel_tol=1e-3, abs_tol=0.5 pt`。折线/散点/热图单元格以矢量 `<circle>/<rect>` 存在并
  挂 `data-*` 绑定（matplotlib 默认会坍缩为单路径，本 Skill 逐个补回）。
- **双向映射**：`mapping.csv` 记录图元 → `file:row:column`（含列字母、单元格原文、
  sha256），`cell_index.json` 记录源单元格 → 图元 id；`bidirectional_mapping_resolvable`
  对任何没有源单元格的已绘制图元判 fail。
- **可编辑源文件与导出**：标签为真 `<text>`，SVG 无内嵌位图；PDF 字体内嵌、无 Type3；
  PNG dpi 达标且非空白；另交付可编辑 PPTX（标题 + 图 + 原生表格 + 内嵌 SVG 部件）。
  四类交付物在 `deliverables` 中逐个「真的打开」验证（XML 解析 / 解码 / 头尾 / zip 完整性）。
- **诚实统计**：素材含原始重复值时图注附 Welch t / Mann–Whitney U 对照检验与 Cohen's d
  （纯标准库精确 p 值，`statistics.json` 附数）；仅有均值±误差时不造假检验。
- **同输入增益证据（自测）**：每次绘图都在同一份冻结数据上渲染朴素 matplotlib 基线，
  从两侧真实文件机测：可编辑文本 false→true、来源绑定 0→N、语义 id 0→N、映射行 0→N、
  自动检查 0→28、补齐差距所需手工改动 0→数十；写入 `gain_report.json` 并附并排预览
  `baseline/baseline.png` vs `figure.png`。明确标注为自测对照，不是官方基准分数。
- **可复现**：`spec.json` + `chart_data.csv` + `run_command.txt` 可精确重跑同一张图；
  `reproduce.json` 记录库版本与每个导出的 sha256；SVG `hashsalt` 固定使 id 稳定。
- **本地回归**：20 项合成数据端到端测试全部通过（含 PDF 表格、对数轴、截尾/缺失、
  中文显著性、箱线、热图、编辑往返、PPTX+中文、y 量程诚实裁剪）。

## 量规 → 证据索引

| 评分维度 | 可核验证据 |
|---|---|
| 任务完成度（15） | `result.json` 契约字段 + `status_reason`；`SKILL.md` 工作流一条命令跑通链路 |
| 结果正确性（15） | `checks.json` 的 28 项（数值/图元高度、刻度与单位量级、误差线、显著性、图例与系列、科学实体字形）；`mapping.csv` 逐格引文 |
| 完整性（5） | 六类考点齐备：`checkpoint_audit.checkpoint_classes`；`deliverables` 四类文件 |
| 可核验性（5） | `mapping.csv` + `cell_index.json` 双向映射；`spec.json`/`chart_data.csv`/`run_command.txt`；`reproduce.json` 哈希 |
| 质量增益（15） | `gain_report.json`：可编辑文本、来源绑定、语义 id、映射行、自动检查数的同输入对照 |
| 效率增益（5） | `gain_report.json.metrics.runtime_seconds`；单次调用产出全套交付物 |
| 增益可验证性（5） | 同一份冻结数据、同一导出集、两侧文件机测；并排预览 `baseline/baseline.png` vs `figure.png` |
| 新增能力（5） | 双向映射校验、几何反解标定、保数据改样式、来源保持式编辑的字节级证明、PDF 表格复原 |
| 方法改进（5） | `references/method.md` 的数据层/几何层双层校验与容差依据；`checklist.md` |
| 创新证据（5） | `gain_report.json` 的量化对照；`tests/` 20 项回归；`COMPARISON.md` 并排验证记录（仓库内） |
| 调用与易用性（3） | `README.md` 快速上手；`SKILL.md` 工作流与 `--spec` 纠错路径 |
| 运行稳定性（4） | 确定性输出（`reproduce.json` 哈希）、字体/渲染器回退、`--init` 早期落盘 |
| 异常处理（3） | 异常仍写 `status=failed` 的 `result.json`；截尾/缺失/未知误差语义的显式隔离与说明 |
| 文档完整性（3） | `README.md`、`SKILL.md`、`references/method.md`、`checklist.md` |
| 资源可复用性（4） | 7 套期刊样式预设、可复用审计清单、基线与对照脚本、可编辑 SVG/PPTX |
| 分享推广价值（3） | 方法与检查项与具体数据无关，可直接用于其他表格驱动图件 |

## 适用边界与已知限制

- 只处理表格/报告值驱动的数据图与「改标签/改颜色」式编辑；不做统计方法选择、实验设计
  或机制示意图。
- 源表只有汇总均值时不会计算显著性检验；显著性标记只能来自素材注记。
- PDF 表格复原依赖文本层，扫描件或复杂合并单元格无法可靠复原时会如实报告而非猜测。
- 无 CJK 字体时记录替换并输出拉丁文本；无 SVG 渲染器时编辑模式只交付 SVG 与说明。
- 增益数字是同一台机器上的自测对照，不是平台或第三方基准分数。
