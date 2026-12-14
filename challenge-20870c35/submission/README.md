# audience-timed-talk Skill — 使用与方法说明

按听众、时长与目标把论文/科研材料组织成可编辑学术汇报的 Agent Skill。
本文件与 `SKILL.md` 同版本提交；完整设计、调研与自测记录见同仓库
`README.md`、`RESEARCH.md`、`PLAN_v4.md` 与 `LOGS/`。

## 用途与适用条件

- 适用：已有源材料（论文 PDF/MD 等）与固定约束（听众、总时长、是否含问答、
  页数上限、可选模板/起始稿、output_contract）的汇报组织任务。
- 不适用：论文精读、学术写作成稿、科研绘图素材生产（相邻课题负责）。
- 边界：时间预算是语速下限估算（非实测试讲）；PDF 提取差异会降级为警告而非
  静默通过；本 Skill 只做内容组织与交付，不生产新科学数据。

## 调用方式（Harbor 运行契约）

```bash
# 第一条命令（契约镜像，幂等）：先写 result.json 骨架
python3 /skills/weekly-skill/init_result.py --input /input --out /app/output
# 主流程：Agent 写 plan.json（单一事实源），工具包确定性构建
python3 /skills/weekly-skill/run.py \
  --input /input --task /input/task.md \
  --plan /app/work/plan.json --work /app/work --out /app/output
```

- `/input/case.json` 与 `/input/task.md` 是组织方固定输入；材料按
  `case.json.materials` 读取。
- Agent 按 `SKILL.md` 工作流自写 `plan.json`，随后全部构建与校验由
  `talkskill/` 确定性完成，Agent 读 `result.json.checks.issues` 并按
  `SKILL.md` 逐页打开渲染 PNG 检查。
- 不带 `--plan`（或 plan 损坏）时自动构建**确定性种子计划**（result.json 标
  `autopilot.used=true`、备注带「（autopilot 草稿）」）：它是保底起点，不是
  成品；plan 仅个别页面校验失败时只移除坏页、保留其余内容
  （`plan_partially_invalid`），不会整体丢弃。

## 输入输出

- 输入：case.json（约束 + output_contract）、task.md、材料文件。
- 输出（`/app/output`）：`talk.pptx`（可编辑、模板继承、逐页备注）、`talk.pdf`、
  `talk_p*.png`、`notes.md`、`qa.md`、`evidence.json`、`timing.json`、
  `timing.csv`、`tradeoffs.md`、`deliverable.md`（单文件可复核报告，含运行检查
  明细）、`plan.json`、`result.json`（镜像全部 output_contract 字段与 case_id，
  含状态/证据矩阵/不确定性/变更记录/渲染回读核验）。

## 关键方法

1. 证据账本先行：每个上屏数字/论断绑定 `locator` + 逐字 `quote`；
   `key_numbers.display` 必须逐字来自材料并逐字出现在页内可见文本
   （三重机械闸门，error 级）。
2. 页级取舍：动作式标题、每页单一 claim、优先级 1.0/0.7/0.4/0.0、必含局限页；
   砍掉的内容记入 `omissions`，绝不静默删证据。
3. 时间预算：`8s 页开销 + 语速朗读 + 看图秒数`，中文 220 字/分、英文 130 词/分；
   超时按优先级移入备用附录，不删页。
4. 问答准备：三态可答性 + 强制两条敌意探针（混杂公平/泛化），答案数字必须在
   自身证据 quote 内。
5. 确定性构建：模板母版继承、EMU 文本宽度测量 + 字号阶梯（18→12pt 地板）、
   zip 归一化双跑一致性、成品回读校验（页数/占位符/备注/key numbers/PDF 文本
   回读/pdffonts 字体核对）。
6. 兜底与救援：无 plan 时 autopilot 生成种子（真实页码 locator、KPI 只保留
   实测数字、讲稿成句）；plan 部分失效只删坏页。

## 失败处理与自查

| 情况 | 行为 |
|---|---|
| case.json/task.md 读不到 | 写 assumptions 继续，assumptions 进 result.uncertainty |
| 模板/起始稿缺失 | error `template_missing`；起始稿不可编辑则重建并记录 change_log |
| quote/数字与材料不符 | error 级闸门，回材料逐字修；PDF 提取差异降 warning |
| python-pptx/LibreOffice 缺失 | 交付计划与全部文本产物，诚实 partial |
| 超预算/页数超限/阶段截止线 | 按优先级压缩、移入备用、超时降级 partial |

自查：`python3 tests/run_tests.py && python3 tests/test_v2.py &&
python3 tests/test_gain_check.py && python3 tests/test_adapt.py &&
python3 tests/test_autopilot.py && python3 tests/test_skill_consistency.py`
（仓库 `tests/`；test_skill_consistency 自动核对 SKILL.md 检查码表与代码级别、
示例 plan.json 可归一化）；A/B 增益：`python3 -m talkskill.gain_check`
（基线 0/5 vs Skill 5/5）。

## 最小调用示例

见 `examples/`：`input/` 为一组虚构材料的完整输入，`output/` 为示意文本产物
（`result.json`/`notes.md`/`qa.md`/`timing.json`）。**示意输出仅为示例**，
不是正式案例结果；正式三个案例、白板与评测由平台提供。完整渲染产物
（talk.pptx/talk.pdf/PNG）在 GitHub 仓库 `examples/output/`。

## 依赖与来源

- Python 3.8+，`python-pptx>=0.6`（缺失时降级为文本交付，不崩溃）；
  渲染依赖 LibreOffice（缺失时跳过渲染并如实标注）。
- 全部代码为独立实现，未复制任何公开参赛作品；调研参考见 RESEARCH.md。
- 资源文件：`assets/audience_profiles.json`（6 类听众画像与时间占比）、
  `assets/section_templates.json`（分节版式参数）。
