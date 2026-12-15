# Submission — apparatus-route-diagram (challenge-9034312d)

## 好任务（what it solves）

科研人员写实验方案、组会汇报、基金申请和论文方法部分时，需要把"装置怎么搭、步骤怎么
走、物料从哪来到哪去、技术路线分几个阶段"画成一张别人能看懂、能修改、能复跑的图。
常见失败不是画不出来，而是画得"像"却不对：部件名称与材料对不上、管路被凭空补齐、流向
箭头反向、步骤编号与正文错位、图例颜色与图形不一致、只交一张栅格截图。

本 Skill 把这件事拆成两段：**Agent 负责语义**（读真实材料，抽取实体、端口、连接、步骤、
流向，并为每条主张写逐字引文与定位），**引擎负责确定性绘制与自检**（布局、正交布线、
分层可编辑 SVG、PNG/PDF 导出、证据回查、审计、契约镜像）。任何一方都不编造数据。

## 好作品（what was built）

- **四种图形 + 一种编辑模式**：apparatus（部件+端口+物料/能量/信号/机械流）、route
  （阶段+编号步骤+分支/汇合/反馈）、flow、chart（bar/line/scatter，引擎直接读表）、
  draft（对已有 SVG/PDF 原图做保源编辑，其余元素逐字节不变）。
- **实体—连接—步骤—流向的中间表示**：`spec.json` 是唯一的语义中间层，引擎据此布图、
  生成图例、做 40+ 项机检，并把模型嵌回 SVG `<metadata>`，可反解重绘。
- **证据链**：每个节点/端口/边带 `locator + quote`，`evidence.py` 重新打开原文件逐字回查
  （PDF 页 / 文本行 / CSV 行 / JSON 字段），并记录 SHA-256；不实引用不会静默通过。
- **诚实状态机**：`status` 由"契约字段是否齐全 + 关键校验是否通过 + 必需交付物是否可
  打开"决定；咨询性布局警告只进 `warnings`，不再把状态压成 partial。
- **同一次运行内的基线对照**：`gain_report.json` + `comparison.png` 用同一份 spec 跑朴素
  基线（纯方框+直线，无端口/图例/溯源/导出），逐项计算差值（溯源属性数、图层数、端口
  锚定边数、可选中文本数、导出有效性、机检数、证据回查数），并注明是自测对照、非平台分数。

## 好效果（how to verify it）

```bash
python3 /skills/weekly-skill/src/runner.py --selfcheck
python3 /skills/weekly-skill/src/runner.py --case /input/case.json --task /input/task.md \
  --spec /app/work/spec.json --work /app/work --out /app/output
```

`result.json` 顶层直接包含 `output_contract` 的每个原字段（如 `editable_source`、
`export_artifact`、`content_map`、`compliance_checks`、`exceptions`），并附
`contract_coverage`、`status_blockers`、`warnings`；`exports.*.valid` 与
`verify_report.items[*].passed` 可逐项复核。

## 量规 → 证据索引

| 评分维度 | 可核验证据 |
|---|---|
| 任务完成度 15 | `result.json.files`（svg/png/pdf 均存在）、`status`、`diagram_kind`；`comparison.png` 并排预览 |
| 结果正确性 15 | `checks.issues`（端口方向、悬空边、断流、编号、逆向流）、`evidence_report.json`（逐字回查）、`content_map`（每实体/连接的来源定位） |
| 结果完整性 5 | 六类要素：科学实体（nodes）、空间关系（ports/positions）、数据编码（`data-*` + 颜色/线型/箭头）、图例（自动生成）、可编辑源（分层 SVG + model-embed）、导出格式（PNG 300dpi + PDF 字体嵌入） |
| 结果可核验性 5 | `element_map.json`、`provenance.json`、`exports.render_evidence`、`verify_report`（5 项 pass/fail）、`untouched`（编辑模式保源证据） |
| 质量增益 15 | `gain_report.json`：同一 spec 下 Skill vs 朴素基线的逐项指标与 verdict |
| 效率增益 5 | 单命令生成、幂等重跑；`edit_diff` 记录未改动元素（`changed=false`） |
| 增益可验证性 5 | `gain_report.json` + `comparison.png`，指标全部由产物计算，注明"self-measured, not a platform score" |
| 新增能力 5 | draft 保源编辑模式；实体—连接—步骤—流向中间表示；chart 引擎读表 + `data_map.json` |
| 方法改进 5 | A* 正交布线避障、端口方向约束、CJK 分脚本 tspan、多渲染器回退、skeleton-first、契约根级镜像 |
| 创新证据 5 | `gain_report.json` 的量化差值；`DEFECT_LOG`（题目录）记录的失败→检测→修复链 |
| 调用与易用性 3 | `SKILL.md`（7KB，Workflow→Validation→Failure modes→Budget）、`README.md`、一条命令、`--selfcheck` |
| 运行稳定性 4 | 确定性引擎；任何异常都留下 `result.json`（`status_stage: pipeline_error`）；LibreOffice 独立 profile + 重试 |
| 异常处理 3 | 缺材料/缺字体/缺渲染器/画布溢出/端口冲突/方向未知逐项处置，见 `references/qc-codes.md` |
| 文档完整性 3 | `SKILL.md` + `references/`（schema、extraction playbook、editing、QC 码表、worked patterns）+ `README.md` + 本文件 |
| 资源可复用性 4 | 纯标准库模块（`model/extract/layout/svg/validate/export/evidence/audit/probe/gain/draft`）、图元与布局模板、QC 码表 |
| 分享推广价值 3 | 可迁移的"实体—连接—步骤—流向"抽取规则、失败清单、保源编辑流程 |
| GitHub 链接 +5 | `GITHUB_URL.txt` |

## 适用边界与已知限制

- 只处理"图上的科学实体与连接是否成立"，不判断实验方案本身是否科学，不做数据拟合。
- 布局是确定性的；极特殊拓扑可能需要一次 `move` 编辑（编辑模式支持）。
- 若官方环境没有任何 SVG 栅格化器，PNG/PDF 会以 `exports.*.note` 说明缺失，SVG 仍交付，
  状态为 `partial`（这是诚实的降级，不是崩溃）。
- PDF 草案编辑依赖 `pdftocairo`；缺失时报告 `draft_unavailable`，不会假装保源。
- `gain_report.json` 是同一运行内的自测对照，用于证明"引擎相对手绘基线增加了什么"，不是
  平台基准分，也不预测官方案例得分。
