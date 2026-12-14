# 按听众与时长组织学术汇报的 Skill（challenge-20870c35）

本题作品：一个 **audience- and time-aware academic talk** Skill，把真实论文/科研材料组织成结构清楚、证据可追溯、可编辑、符合模板约束的学术汇报。

- 提交目录：`submission/`（`SKILL.md` + `talkskill/` 工具包 + `assets/` + `GITHUB_URL.txt`）
- 本地自测：`tests/`（虚构材料，非正式案例）
- 示意输出：`examples/`（同一份虚构材料、跨学科听众条件下的完整产物）

## 设计：spec-first，语义与机制分离

Agent 负责语义判断（读题、抽证据、取舍、写 plan.json），确定性工具包负责机制计算与校验：

```
材料 → 来源抽取(证据账本) → 听众分析 → 内容取舍 → 页级主张+证据+key_numbers
     → 时间预算(下限估算) → 可编辑 PPTX(模板继承+分节版式+字号阶梯) + 逐页备注
     → 问答(含敌意探针) → 渲染检查(亲眼看成品) → result.json(契约镜像)
```

## 关键能力（v4）

0. **自写 plan 主循环 + autopilot 兜底**：Agent 按 900s 时点表自写 plan.json
   （单一事实源），构建后读 checks.issues 并逐页亲眼看 PNG。不带 `--plan` 时
   autopilot 生成确定性种子（`autopilot.used=true`+「（autopilot 草稿）」= 任务
   未开始的负面信号，SKILL 附 8 条必改清单）；plan 单页校验失败只删坏页
   （`plan_partially_invalid`），绝不整体丢弃模型工作。
1. **契约先行**：第一条命令 `init_result.py` 写 result.json 骨架（幂等），中途
   死亡也有 case_id + output_contract 全键回显。
2. **真实模板继承 + 分节版式**：遍历所有 slide master 选版式（partname 消歧）；标题/议程/证据/KPI 卡片/对比/局限/结论七种版式；抗溢出字号阶梯（18→16→14→12pt 地板，行高 1.32）+ 溢出如实上报；zip 归一化保证**字节级确定性重建**。
3. **关键数字三重闸门**：`key_numbers.display` 必须逐字来自材料 → 逐字出现在页内可见文本（构建时检查）→ 成品回读复核（`key_number_not_visible` / `deck_key_number_missing`）。
4. **证据矩阵闭合**：`page→sources` 与 `source→uses` 双向对账；被提取却未被引用的来源条目报 `source_item_unused`。
5. **问答三态可答性 + 敌意探针**：`answerable/partially_answerable/not_answerable`；强制 `adversarial_confounding`（混杂/基线公平）与 `adversarial_generalization`（泛化）两条；答案数字必须在自身证据 quote 内。
6. **讲稿-页面隔离**：备注与页面文字的 4-gram 包含率 ≥0.8 即报 `notes_duplicate_visible`（备注必须补充讲法，不得复读页面）。
7. **起始稿 preservative editing**：在副本上原地改写（keep/modify/append + change_log），绝不覆盖原文件；不可编辑则降级重建并记录。
8. **时间诚实**：语速下限估算（中文 220 字/分、英文 130 词/分 + 页开销/看图秒数），显式标注「估算、非实测试讲」；数值有限性检查（NaN/Inf 拒绝）；超时按优先级重排、不删证据；阶段截止线超时诚实降级 partial。
9. **case.json 别名鲁棒 + 契约镜像**：容忍 `duration_min`/`slide_limit`/`starting_deck` 等别名；case 固定约束覆盖 plan；output_contract 键逐一镜像、未知键填 null 并列 `unfilled_output_contract`，绝不编造。
10. **实测增益（A/B）**：`talkskill/gain_check.py` 用同一材料对「无 Skill 基线」与「本 Skill 检查器」注入 5 类缺陷（编造数字/引文改写/数字无出处/缺局限页/备注复读），实测 **基线 0/5，本 Skill 5/5**（`tests/test_gain_check.py`，两次运行结果一致）。

## 运行（Harbor 契约）

```bash
# 输入 /input/case.json、/input/task.md 及材料；工作目录 /app/work
python3 /skills/weekly-skill/run.py \
  --input /input --task /input/task.md \
  --plan /app/work/plan.json --work /app/work --out /app/output
```

产物（`/app/output`）：`talk.pptx`（可编辑+备注）、`talk.pdf`、`talk_p*.png`、
`notes.md`、`qa.md`、`evidence.json`、`timing.json`、`timing.csv`、
`tradeoffs.md`、`deliverable.md`（单文件可复核报告）、`plan.json`、
`result.json`（含 `evidence_matrix`、`phase_seconds`、`render_verification`）。

## 本地自测矩阵

`tests/run_tests.py`（8 组）+ `tests/test_v2.py`（新闸门）+ `tests/test_gain_check.py`（A/B 增益）+ `tests/test_adapt.py`（起始稿）：

| 条件 | 测试 |
|---|---|
| 跨学科/评审听众、含/不含问答 | `plan_interdisciplinary.json` / `plan_committee.json`（9 页含 KPI 与局限页） |
| 短时/超时 | 1 分钟预算 → 检测超时并保留 must 页 |
| 固定页数 / 缺章节 / 数值无出处 / 缺模板 | `slide_count_over_limit` / `missing_section` / `claim_number_not_in_quote` / `template_missing` |
| key_numbers / 备注复读 / 敌意问答 / 三态可答性 / 矩阵闭合 / 泛标题 | `test_v2.py` |
| 缺陷注入 A/B / 起始稿原地编辑 | `test_gain_check.py` / `test_adapt.py` |
| autopilot 兜底（无 plan / 损坏 plan / sloppy plan / 部分坏页救援） | `test_autopilot.py` |
| SKILL.md↔代码一致性（检查码表级别、示例 plan、init_result） | `test_skill_consistency.py` |

```bash
cd tests && python3 run_tests.py && python3 test_v2.py && python3 test_gain_check.py && python3 test_adapt.py && python3 test_autopilot.py && python3 test_skill_consistency.py
```

### 真实材料多轮测试

- **arXiv:1706.03762（Attention Is All You Need）**：第 1 轮闸门拦截两处真实错误（「2 BLEU」应为「2.0 BLEU」；「The」vs 原文「the」大小写）→ 修复后 success；4 分钟超时场景 must 页全保留、低优先级移入备用并诚实报 `still_over_budget`；评审听众+含问答契约全键镜像。
- **arXiv:2203.15556（Chinchilla）**：autopilot 兜底 8 页（0 error），标题/问题/方法/结果/结论结构正确，结果页为真实指标句（Chinchilla vs Gopher）。
- **autopilot 三材料验证**：Attention 8 页（0 error/3 warning，仅 claim 超长提示）、Chinchilla 8 页（0 error）、中文合成材料 6 页（0 error/0 warning，status=success）；PDF 回读核验 claims 8/8、CJK 字形正常。
- **Energies 10.3390/en16176328**：作为第二份真实材料跑通全链路（见 RESearch 记录）。

## 原创性与许可

本目录代码为独立实现，未复制任何公开参赛作品；调研中的开源项目仅作方法参考（详见 RESEARCH.md，引用方许可证见原文）。建议为本仓库补充 LICENSE（如 MIT）后再对外推广。
