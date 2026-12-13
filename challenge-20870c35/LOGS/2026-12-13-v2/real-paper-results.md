# 真实论文多轮测试记录（v2 闸门，2026-12-13）

管线确定性运行；以下为本次实施轮的实际运行结果（同计划重跑结果一致，
结果亦记录于本仓库 `agent-trace.json` 的对应 step）。

## arXiv:1706.03762 — Attention Is All You Need（跨学科听众，12 分钟不含问答，9 页）

| 轮次 | 结果 | 拦截/修复 |
|---|---|---|
| Round 1 | status=partial，0 error / 1 warning / 1 info | warning `qa_answer_number_not_in_quote`：q3 答案含数字 2014，其证据 quote 未含该数字；info `source_item_unused`：source.problem 条目未闭合（页面 quote 是来源 quote 的超集） |
| 修复 | — | q3 证据 quote 换为含 "WMT 2014" 的 §6.1 整句；s5 bullets 补 "WMT 2014 英德任务"；`build_evidence_matrix` 支持长引文双向子串匹配 |
| Round 2 | **success，0 error / 0 warning / 0 info** | 确定性 true，render ok，9 页 9 条备注，talk.pptx 58 820 B |

## Energies 10.3390/en16176328 — Denoising Transformer 锂电池 RUL（评审听众，8 分钟含 2 分钟问答，7 页）

| 轮次 | 结果 | 拦截/修复 |
|---|---|---|
| Round 1 | status=success，0 error / 0 warning / 1 info | info `suggest_key_numbers`：s5 可见文本含 70% 但未声明 key_number |
| 修复 | — | s5 evidence 补 `key_numbers: [{display: "70%", value: 70}]` |
| Round 2 | **success，0 error / 0 warning / 0 info** | 确定性 true，render ok，7 页 7 条备注，talk.pptx 52 753 B |

## A/B 增益实测（tests/test_gain_check.py，两轮运行决策一致）

同一虚构材料注入 5 类缺陷（d1 编造数字 99.9% / d2 引文改写 / d3 数字 12 无出处 /
d4 缺局限页 / d5 备注复读页面）：无检查基线 0/5，本 Skill 检查器 **5/5**。
报告：`LOGS/2026-12-13-v2/gain_report.json`。

## 回归矩阵（4 套，55 项 PASS，提交前全部通过）

`test-suite-outputs.txt` 同目录存档：run_tests（8 组，含超时/页数上限/缺章节/数值无出处/
缺模板故障注入）、test_v2（10 组，key_numbers 闸门/备注隔离/敌意问答/三态可答性/
矩阵闭合/泛标题/非有限 timing）、test_gain_check（A/B）、test_adapt（起始稿原地编辑）。
