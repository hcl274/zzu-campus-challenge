# audience-timed-talk — 使用与方法说明

按听众、时长与报告目标把论文/科研材料组织成可编辑学术汇报的 Agent Skill。
完整字段与示例见 `references/plan-format.md`，检查码见 `references/check-codes.md`，
方法依据见 `references/method.md`。

## 用途与适用条件

- 适用：已有源材料（论文 PDF/MD 等）与固定约束（听众、总时长、是否含问答、页数上限、
  可选模板/起始稿、output_contract）的汇报组织任务。
- 不适用：论文精读、学术写作成稿、科研绘图素材生产（相邻课题负责）。
- 边界：时间预算是语速下限估算（非实测试讲）；PDF 提取差异降级为 warning 而非静默通过；
  本 Skill 只做内容组织与交付，不生产新科学数据。

## 调用方式（Harbor 运行契约）

```bash
# 第一条命令（契约镜像，幂等）：先写 result.json 骨架
python3 /skills/weekly-skill/init_result.py --input /input --out /app/output
# 主流程：Agent 写 plan.json（单一事实源），工具包确定性构建
python3 /skills/weekly-skill/run.py \
  --input /input --task /input/task.md \
  --plan /app/work/plan.json --work /app/work --out /app/output
```

- `/input/case.json` 与 `/input/task.md` 是固定输入；材料按 `case.json.materials` 读取。
- Agent 按 `SKILL.md` 工作流自写 `plan.json`，构建与校验由 `talkskill/` 确定性完成；
  Agent 读 `result.json` 的 `status / status_reason / gaps / closure` 并按 `SKILL.md`
  逐页打开渲染 PNG 检查。
- 不带 `--plan`（或 plan 损坏）时自动构建确定性种子计划（`autopilot.used=true`）：
  种子是草稿不是成品，状态为 `partial`，交付前必须按 `references/plan-format.md` 的清单改造。

## 输出

`/app/output`：`talk.pptx`（可编辑、模板继承、逐页备注）、`talk.pdf`、`talk_p*.png`、
`notes.md`、`qa.md`、`evidence.json`、`timing.json`、`timing.csv`、`tradeoffs.md`、
`gain_report.json`（in-run A/B 自测对照）、`deliverable.md`（单文件可复核报告：状态判定、
闭环自检、运行检查、增益对照）、`plan.json`、`result.json`（镜像全部 output_contract
字段与 case_id，含 status/status_reason/gaps/advisories/closure/evidence_matrix/
uncertainty/changelog/渲染回读核验）。

## 状态模型

状态由「契约齐全 + 关键校验通过 + 交付物存在且可打开」决定，不再由 warning 数量决定：

| 状态 | 条件 |
|---|---|
| `success` | 无 error、无 gap；advisory warning 单列在 `result.advisories` |
| `partial` | 存在 gap：缺必需章节、无问答、备注/占位符/渲染校验失败、plan 部分失效、使用 autopilot 种子、契约字段未填 |
| `failed` | 任一 error，或没有可打开的 PPTX |

若 case 的 `output_contract` 声明了 status 枚举，`result.status` 映射到该枚举。

## 关键方法

1. **三约束先行**：听众画像（`assets/audience_profiles.json`，6 类）、总时长（含问答）、
   报告目标推导页数、章节时长与背景比例。
2. **证据账本**：每条 evidence 带 `locator` + 逐字 `quote`；claim 数字必须在本页 quote 内；
   `key_numbers.display` 必须逐字出现在可见文本；成品回读再验一次。
3. **页级组织**：动作式标题、每页一条 ≤45 字 claim、优先级 1.0/0.7/0.4/0.0、必含局限页；
   砍掉的内容记入 `omissions`，不静默删证据。
4. **时间预算**：`8s 页开销 + 语速朗读 + 看图秒数`（中文 220 字/分、英文 130 词/分）；
   超时按优先级移入备用附录。
5. **问答准备**：覆盖 mechanism/data/control/limitation，强制两条敌意探针（混杂公平、
   泛化边界）；答案数字必须在自身 quote 内；三态可答性。
6. **闭环记录**：`result.closure` 逐项检查目标/听众/叙事/逐页/备注/问答/结论强度/
   证据绑定/渲染/时间预算（pass/warn/fail + 修复建议）。
7. **确定性构建与渲染**：模板母版继承、EMU 宽度估算 + 字号阶梯（18→12pt）、
   zip 归一化双跑一致、LibreOffice→PDF→PNG（独立 profile 重试）、成品回读校验。
8. **异常兜底**：任何崩溃都由最后兜底写出 `result.json`（status=failed + traceback）；
   缺材料、缺字体、缺渲染器均有回退与记录。

## 失败处理与自查

| 情况 | 行为 |
|---|---|
| case.json/task.md 读不到 | 继续并记录；assumptions 进 result.uncertainty |
| 模板/起始稿缺失 | `template_missing` error；起始稿不可编辑则重建并记录 change_log |
| quote/数字与材料不符 | 文本材料 error 级；PDF 提取差异降 warning 并要求写 uncertainty |
| 缺字体 | 按 `talkskill/fonts.py` 候选链回退（`TALK_CJK_FONT` 可覆盖） |
| 缺 python-pptx/LibreOffice | 交付计划与文本产物，如实 partial/failed |
| 超预算/页数超限/阶段截止线 | 按优先级压缩、移入备用、超时降级并记录 |

自查（仓库 `tests/`）：

```bash
python3 tests/run_tests.py && python3 tests/test_v2.py && python3 tests/test_gain_check.py \
  && python3 tests/test_adapt.py && python3 tests/test_autopilot.py \
  && python3 tests/test_skill_consistency.py && python3 tests/test_status_closure.py
```

## 最小调用示例

见 `examples/`：`input/` 为一组虚构材料的完整输入，`output/` 为同一输入运行后的示意文本
产物（`result.json`/`notes.md`/`qa.md`/`timing.json`/`gain_report.json`/`deliverable.md`）。
**示意输出仅为示例**，不是正式案例结果；正式三个案例、白板与评测由平台提供。

## 依赖与来源

- Python 3.8+；`python-pptx>=0.6`（缺失时降级为文本交付，不崩溃）；渲染依赖 LibreOffice
  （缺失时跳过并如实标注）。
- 全部代码为独立实现，未复制任何公开参赛作品；调研参考见题目录 `RESEARCH.md`。
- 资源：`assets/audience_profiles.json`（6 类听众画像与时间占比）、
  `assets/section_templates.json`（分节版式参数）、`references/*.md`（按需读）。
