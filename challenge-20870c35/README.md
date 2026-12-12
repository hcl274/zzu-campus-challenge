# 按听众与时长组织学术汇报的 Skill（challenge-20870c35）

本题作品：一个 **audience- and time-aware academic talk** Skill，把真实论文/科研材料组织成结构清楚、证据可追溯、可编辑、符合模板约束的学术汇报。

- 提交目录：`submission/`（`SKILL.md` + `talkskill/` 工具包 + `assets/` + `GITHUB_URL.txt`）
- 本地自测：`tests/`（虚构材料，非正式案例）
- 示意输出：`examples/`（同一份虚构材料、跨学科听众条件下的完整产物）

## 设计：spec-first，语义与机制分离

Agent 负责语义判断，确定性工具包负责机制计算：

```
材料 → 来源抽取 → 听众分析 → 内容取舍 → 页级主张+证据 → 时间预算
     → 可编辑 PPTX + 逐页备注 + 问答 → 渲染检查 → result.json
```

- Agent 写一个 `plan.json`（单一事实源）：来源抽取、听众分析、每页 claim/证据/备注、优先级、问答。
- `talkskill/` 校验并确定性地完成：时间预算、超时重排、PPTX/备注生成、证据映射、问答口径校验、渲染、`result.json`。

## 与现有公开方案的差异（详见 RESEARCH.md）

1. **听众先验知识显式建模**：`unknown_concepts` 逐项带释义与来源定位，驱动背景占比与术语解释。
2. **逐页时间预算 + 超时自动重排**：按优先级把低优先级/长页移入备用附录，绝不静默删除证据或掩盖局限。
3. **页级证据映射**：每页 claim 的数值回验到 `locator` + 逐字 `quote`。
4. **问答口径一致性**：Q&A 答案与所引用页面做数值交叉校验。
5. **中英统一语速下限模型**，并显式标注「估算、非实测试讲」。

## 运行（Harbor 契约）

```bash
# 输入 /input/case.json、/input/task.md 及材料；工作目录 /app/work
python3 /skills/weekly-skill/run.py \
  --input /input --task /input/task.md \
  --plan /app/work/plan.json --work /app/work --out /app/output
```

产物（`/app/output`）：`talk.pptx`（可编辑+备注）、`talk.pdf`、`talk_p*.png`、
`notes.md`、`qa.md`、`evidence.json`、`timing.json`、`timing.csv`、
`tradeoffs.md`、`plan.json`、`result.json`。

预算：64 次模型请求 / 900 秒 / 单次回复 16384 tokens（含推理）。提交只含 Skill 与必要文本资源（12 个文本文件，无符号链接、无凭据）。

## 本地自测矩阵

`tests/run_tests.py` 覆盖（自建虚构材料，非正式案例）：

| 条件 | 测试 |
|---|---|
| 跨学科听众 + 含问答 | `plan_interdisciplinary.json` |
| 专业/评审听众 + 不含问答 | `plan_committee.json` |
| 短时/超时 | 1 分钟预算 → 检测超时并保留 must 页 |
| 固定页数 | `max_slides=4` → `slide_count_over_limit` 报错 |
| 缺关键章节 | 删除 results 页 → `missing_section` 告警 |
| 数值无证据出处 | claim 数字不在 quote → `claim_number_not_in_quote` 告警 |
| 缺模板文件 | `template=nope.pptx` → `template_missing` 报错 |

```bash
cd tests && python3 run_tests.py
```

## 原创性与许可

本目录代码为独立实现，未复制任何公开参赛作品；调研中的开源项目仅作方法参考（详见 RESEARCH.md，引用方许可证见原文）。建议为本仓库补充 LICENSE（如 MIT）后再对外推广。
