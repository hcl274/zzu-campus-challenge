# SUBMISSION — challenge-20870c35 学术汇报内容组织

作品：`audience-timed-talk` Skill（安装根即本目录，`SKILL.md` 在顶层）。

## 这是一道什么任务

给定论文/研究材料与固定约束（听众、总时长、是否含问答、页数上限、模板/起始稿、
output_contract），组织一场**可上台**的学术汇报：确定报告目标与听众定位，安排叙事顺序，
为每页写一条可讲的主张、支撑证据、讲解备注与时间预算，准备问答，并交付可编辑 PPTX、
真实渲染的 PDF/PNG 预览与页级证据映射。评分不看生成了多少页，而看：页面论断能否回到
源材料、叙事是否服务指定听众与时长、从材料到成稿的取舍能否被复核。

## 好作品：三件事做实

1. **闭环而非拼页**：目标 → 听众（已知/未知概念、关注点）→ 叙事顺序 → 逐页主张/证据/
   备注 → 问答 → 结论强度，全部写入 `plan.json` 这一个事实源，再由确定性代码推导时间、
   PPTX、讲稿、证据矩阵与 `result.json`。
2. **证据可回溯**：每条 evidence 带 `locator` + 逐字 `quote`；claim 的数字必须出现在本页
   quote 内；`key_numbers.display` 必须逐字出现在页面可见文本；成品回读与 PDF 文本层再验一次。
3. **状态诚实**：`success` 只在「契约齐全 + 关键校验通过 + 交付物可打开」时出现；
   真实缺口（缺章节/无问答/备注不全/渲染失败/autopilot 草稿/契约未填）降 `partial`，
   advisory warning 单列不降级；任何崩溃都会留下 `result.json`。

## 好效果：可核验的证据在哪

| 量规维度 | 可核验产物 |
|---|---|
| 任务完成度（目标/听众/叙事/逐页/问答闭环） | `result.closure` 10 项 pass/warn/fail；`deliverable.md`「闭环自检」表；`plan.json` |
| 结果正确性（数字/图表引用/备注对应/结论强度） | `result.evidence_matrix`、`evidence.json`、`checks.issues`（`claim_number_not_in_quote`、`conclusion_above_evidence`、`notes_duplicate_visible` 等） |
| 完整性（主线/页结构/图表/讲解/模板/渲染） | `talk.pptx`、`talk.pdf`、`talk_p*.png`、`notes.md`、`timing.json`、`tradeoffs.md` |
| 可核验性（取舍/页级映射/导出链路） | `tradeoffs.md`、`evidence.json`、`result.render_verification`、`result.changelog`、`result.starting_deck.change_log` |
| 使用增益（质量/效率/可验证性） | `gain_report.json`（同输入 in-run A/B：朴素基线 vs 本计划，5 类植入缺陷）；`result.gain_report` 明确标注为自测对照 |
| 创新增益 | 听众画像驱动章节时长、超时按优先级移入备用、两条敌意探针、结论强度不高于最弱结果、闭环记录 |
| 可靠体验 | `init_result.py` 首调用契约骨架；最后兜底 `result.json`；缺字体/缺渲染器/缺材料回退；`references/check-codes.md` 的症状→动作表 |
| 生态贡献 | `README.md`、`references/{plan-format,check-codes,method}.md`、`assets/*.json`、`examples/` |

## 快速上手

```bash
python3 /skills/weekly-skill/init_result.py --input /input --out /app/output
python3 /skills/weekly-skill/run.py --input /input --task /input/task.md \
  --plan /app/work/plan.json --work /app/work --out /app/output
```

依赖：Python 3.8+；`python-pptx`（缺失则文本交付）；LibreOffice + poppler（缺失则跳过渲染
并如实标注）。全部为标准库 + 可选依赖，无网络调用。

## 适用边界与已知限制

- 时间预算是**语速下限估算，不是实测试讲**；有实测记录时应以实测为准（产物已标注）。
- PDF 文本提取差异会使逐字引文校验降级为 warning；此时须在 `uncertainty` 说明。
- 不做论文精读、写作成稿与科研绘图素材生产。
- 官方固定案例无法在本地运行；`examples/` 与 `tests/` 均为合成材料，示例输出已标注为示例。
- 平台评分由 LLM 评审按量规给出，本文件不声称任何官方分数。
