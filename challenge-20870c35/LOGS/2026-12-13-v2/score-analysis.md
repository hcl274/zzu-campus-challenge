# 得分分析（attempt 159804 vs 最佳 vs 榜首，2026-12-13）

## 分数与榜单

| 项 | 值 |
|---|---|
| 新提交 attempt 159804 | **71.6667**（harbor_reward 0.7167，harbor_errors=0，outcome=partial） |
| 我的最佳（158323，榜单保留最佳） | **75.6667**，rank **52 / 167** |
| 榜首 | **83.0**（殇，35 次提交；Kevin，16 次提交） |
| 第 3/4 | 78.67（存在，4 次；jiang，10 次）；第 5-10 名集中在 78.0-78.33 |
| 差距 | 距榜首 **-7.33**（按最佳 75.67）；新提交距榜首 **-11.33**；新提交比自己的旧版 **-4.0** |

## 核心结论

1. **v2 是一次净回归（-4.0）**：榜单仍按最佳分（75.67）排名，所以公开排名没掉，
   但新提交本身比旧版差。trace 无问题（CLI validate valid、无 trace_factor 惩罚迹象），
   harbor_errors=0，失分全部在三个隐藏案例的产物质量。
2. 失分点平台不开放逐维/逐案例明细，只能做归因分析；下述证据来自新旧提交包的
   逐行 diff（全部可复核）。

## v2 回归的四条证据（旧 14.4KB SKILL vs 新 6.3KB SKILL）

1. **删掉了 §3 的完整 plan.json JSON 示例**（约 50 行骨架，含全部字段的合法取值）。
   worker 用的是平台固定模型，完整示例是最有效的少样本引导；新版只留散文式字段表，
   模型产出的 plan 质量与字段规范性直接下降。
2. **删掉了「读 assets/audience_profiles.json」的指令**。旧版 Step C 明确要求按 6 类
   听众画像选 profile 并引用其章节时间占比（听众适配是本题 40 分实际效果维度的核心
   差异点）；新版 SKILL.md 通篇未提这两个 asset 文件，资源成了死文件。
3. **删掉了 §7 的 12 行「检查码→修复动作」对照表**和 §9 的按听众差异化示例
   （interdisciplinary 背景 25%/方法 15%；committee 方法 20%/结论 26%）。
4. **新增的强制字段没有给足防错指引**：key_numbers.display 逐字上屏、answerability
   标记词、adversarial kind——模型写错任何一个都会触发 error 级闸门（
   `key_number_not_visible`/`deck_key_number_missing`/`qa_not_answerable_no_reason`），
   单个案例 status=failed 的惩罚远大于闸门本身的价值。jiang 的「SKILL 越长 token 越少」
   结论适用于冗余文案，不适用于「完整 schema 示例 + 听众画像索引」这类高价值内容。

## 距榜首 7.33 分还差什么（按 40/25/15/10/10 权重推断）

- 榜一双雄都是多轮迭代（殇 35 次、Kevin 16 次），迭代密度本身是当前最大外部差距；
  78.0 分段密集（6 人挤在 78.0-78.67），说明「听众画像引用 + 完整 schema 示例 +
  模板/起始稿适配」是 78 分线的入场券，83 分线另有契约先行、阶段截止线与
  preservative editing 的组合（调研已证）。
- 我方已在 78 分线能力上齐备但 SKILL 里没写全：听众画像、起始稿 edit_map 触发条件、
  渲染亲眼看——都应在 SKILL 中显式化而不是留给模型推断。

## 建议修正方向（待确认后实施）

1. **合并式重写 SKILL.md（目标 10-12KB）**：恢复完整 plan.json 示例、资产读取指令、
   错误对照表、按听众差异化示例；删除与代码重复的机制描述，而不是删除引导。
2. **闸门降级**：key_numbers 两个 error 级检查降为 warning（保留成品回读），
   避免模型小失误导致整案例 failed；qa_not_answerable_no_reason 保留 error。
3. **起始稿分支显式化**：SKILL 写明「case 提供 starting_deck 时必填 edit_map」。
4. 新增「马虎模型」fixture（模拟 worker 模型的典型瑕疵计划）跑回归，确认 0 error。
5. 本地全量回归 + dry-run 后，经确认再提交。
