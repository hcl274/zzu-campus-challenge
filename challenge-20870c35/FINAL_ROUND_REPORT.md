# REPORT — challenge-20870c35（audience-timed-talk）

## 对照表（量规 → 现状 → 对手 → 动作）

| 量规点 | 改前 | 对手做法 | 本轮动作 |
|---|---|---|---|
| 状态诚实 | 任何 warning 即 partial（成功路径实测 partial） | EXIST-D：success 仅当检查全过+真实渲染 | 新增 `status.py`：error→failed；gap（缺章节/无问答/备注或渲染校验失败/autopilot 种子/契约未填）→partial；advisory 不降级 |
| 目标-听众-叙事-逐页-问答闭环 | 有产物无逐项记录 | jiang123asad：brief+ledger+editorial-check；EXIST-D：BRIEF/CONCLUSION_ABOVE_EVIDENCE | 新增 `closure.py` 10 项 pass/warn/fail，写入 result.json 与 deliverable.md；新增 arc_order、qa_missing、qa_category_missing、conclusion_above_evidence、audience_profile_mismatch 等检查 |
| 备注对应/结论强度 | 仅查备注复读 | EXIST-D：STRENGTH_OVERSTATED、CONCLUSION_ABOVE_EVIDENCE | 新增 notes_missing_key_number、conclusion_above_evidence |
| 增益可验证 | 仅离线 gain_check | 多数无 in-run 对照 | 把 A/B 对照接入主流程：`gain_report.json` + result.gain_report，标注自测 |
| SKILL 长度 | 15.3KB | 榜首 7.3KB | 压到 8.7KB，细节移入 references/{plan-format,check-codes,method}.md，新增 Failure modes |
| 异常处理 | 崩溃无 result.json | 多数有 exceptions | 最后兜底写 failed result.json；缺字体回退、渲染独立 profile 重试、缺材料记录 |

## 对手能力点评估（迁移/不迁移）

- 迁移：jiang123asad 的 brief+editorial-check 思路 → `closure.py` 逐项记录；EXIST-D 的 CONCLUSION_ABOVE_EVIDENCE → `conclusion_above_evidence`；其 strength 分级 → 已有 evidence.strength 并接入闭环。
- 迁移：shaxiaoguang 的「目标/听众先验/散场应能回答什么」→ `goal_vague` 检查与 closure.goal；EXIST-D 的 QA_COVERAGE/SELECTION_UNACCOUNTED → `qa_category_missing`、`source_item_unused`。
- 不迁移：pslide 式增量 ingest（与 plan.json 单一事实源冲突，且 64 请求预算下更脆）；pymupdf/cairosvg 等运行时硬依赖（官方环境未必有）；预制答案式模板填充（违反不得预制答案）。
- 不迁移：对手的 success 需「所有检查全过」——会把 advisory 也变成 partial，正是本题失分点。

## 验证（真实输出）

- 7 套测试 178 PASS / 0 FAIL：run_tests 25、test_v2 11、test_gain_check 17、test_adapt 10、test_autopilot 26、test_skill_consistency 67、test_status_closure 22。
- 端到端（复制到 /tmp/e2e-20870c35/weekly-skill）：status=success，契约 7/7，closure 9 pass/1 warn/0 fail，gain 5/5（基线 0/5），PPTX 9 页 9 条备注，PDF 1018 字符含中文，9 张 PNG。
- 故障注入：autopilot→partial（autopilot_seed_not_rewritten）；qa=[]→partial；契约缺字段→partial；TALK_DEADLINE=abc→failed 且 result.json 含 traceback。
- py_compile 全过；41 个 UTF-8 文本文件、295,546 B、SKILL.md 8,716 B，无二进制/符号链接。

## 预期收益与风险

- 预期 +2~6 分（状态不再误降 partial、闭环记录可核验、SKILL 更聚焦），置信度中（60%）：依据是本地合成案例与规则对照，无法运行官方固定案例。
- 风险：gap 判定过严会把可接受交付降为 partial（已限定为真实缺口）；PDF 文本层缺失会触发 pdf_claims_missing；平台评审对 closure 表的偏好未知。
