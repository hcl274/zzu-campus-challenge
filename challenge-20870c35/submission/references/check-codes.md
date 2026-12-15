# 检查码与状态模型（完整对照）

状态不是「有 warning 就 partial」。`result.json` 的状态由三件事决定：

1. **契约齐全**：`output_contract` 的每个字段都有真实值（`unfilled_output_contract` 为空）。
2. **关键校验通过**：没有 error，也没有 gap（真实交付缺口）。
3. **交付物存在且可打开**：`talk.pptx` 可回读、页数一致；有渲染时 PDF/PNG 可打开。

- `failed`：任一 **error**，或没有可打开的 PPTX。
- `partial`：存在 **gap**（下表标 gap 的码，或 `contract_field_missing`、`autopilot_seed_not_rewritten`）。
- `success`：无 error、无 gap；advisory warning 单列在 `result.advisories`，**不降级**。

`result.status_reason` 写明判定依据；`result.closure` 另有 10 项量规闭环检查（目标/听众/叙事/逐页/备注/问答/结论强度/证据绑定/渲染/时间）的逐项 pass/warn/fail。

## error（必须修，否则 failed）

| 码 | 触发 | 修复 |
|---|---|---|
| slide_count_over_limit | 页数超过 case 的 max_slides | 按 priority 砍页到上限内 |
| still_over_budget | 砍掉所有非必须页后仍超时长 | 压缩必讲页的 note/bullets，或如实降级并在 uncertainty 说明 |
| template_missing | case 指定模板文件不存在 | 核对文件名/路径；或去掉 plan.template 用空白母版并在 uncertainty 注明非模板合规 |
| deck_build_failed | PPTX 构建异常（多为 python-pptx 缺失或模板损坏） | 按 message 修 plan；python-pptx 缺失时交付文本产物并如实 partial |
| deck_slide_count_mismatch | 成品页数与 plan 不一致 | 检查是否被模板布局吞页，重建 |
| write_outputs_failed | 文本产物写入失败 | 检查输出目录权限/磁盘；重跑同一命令 |
| quote_not_verbatim | 文本材料的引文无法逐字匹配（error 级） | 回材料抄原句后重跑 |
| fatal_error | 管线崩溃（兜底路径） | 看 `result.fatal_error.traceback`；修复后重跑 |

## gap（真实缺口：修掉才能 success）

| 码 | 触发 | 修复 |
|---|---|---|
| missing_section | 缺 problem/method/results/conclusion 之一 | 补齐对应章节页 |
| qa_missing | 完全没有问答 | 补 5–8 条问答，含两条敌意探针 |
| deck_notes_incomplete | 成品有页面没有备注 | 为每页写 note.core 后重建 |
| deck_placeholder_residue | 成品残留占位文本 | 删除占位内容后重建 |
| pdf_claims_missing | 导出 PDF 文本层缺少页面主张 | 检查字体/文本框导出；看 PNG 确认 |
| pdf_cjk_glyphs_missing | PDF 无中文字形 | 检查 east-asian 字体设置（`TALK_CJK_FONT` 可覆盖） |
| quote_not_verbatim_pdf | PDF 材料的引文无法逐字匹配 | 回 PDF 抄原句；提取差异写入 uncertainty |
| plan_invalid_autopilot_fallback | plan.json 语法损坏，已回退种子 | 修 plan.json 语法后重跑 |
| plan_partially_invalid | plan 部分页面校验失败被移除 | 按 message 修坏页后重跑 |
| render_unavailable | 没有产出 PDF/PNG 预览 | 检查 soffice/pdftoppm/中文字体；仍失败则如实 partial |
| material_missing | 没有可读材料 | 不臆造；用可读部分组织并在 uncertainty 写明边界 |
| autopilot_seed_not_rewritten | 使用了 autopilot 种子 | 种子只是草稿：重写标题/claim/备注/听众/QA 后重跑 |
| contract_field_missing | output_contract 字段为 null | 补齐对应产物；无法产出则如实 partial |

## warning（advisory：按性价比修，不降级）

| 码 | 触发 | 修复 |
|---|---|---|
| claim_number_not_in_quote | claim 的数字不在本页任何 quote 内 | 把数字写进 quote，或删掉该数字 |
| key_number_not_visible / deck_key_number_missing | 声明的关键数字没逐字出现在可见文本 | 把 display 逐字写进 title/claim/bullets，或删除该 key_number |
| claim_too_long | claim 超过 45 字 | 拆成一条主张 + bullets |
| generic_slide_title | 标题是「背景/方法/结果」裸章节名 | 改成动作式标题 |
| notes_duplicate_visible | 备注复读页面文字（4-gram 包含率 ≥0.8） | 改写成讲出来的补充、提醒与过渡 |
| slide_too_dense / slide_content_overflow | 单页估算超 180s 或文字溢出 | 减 bullets/缩短文字，或拆页 |
| weak_evidence_strong_claim | 弱证据页使用「证明/首次/显著优于」 | 降低措辞或补更强证据 |
| conclusion_above_evidence | 结论页证据强度高于最弱结果页 | 降低结论措辞或补证据 |
| arc_order | 标题页不在最前/章节顺序颠倒/缺局限页 | 重排 section 并补 limitation 页 |
| audience_profile_mismatch | audience_analysis.profile 与 plan.audience 不一致 | 改用 case 指定的听众画像 |
| qa_missing_adversarial | 缺两条敌意探针 | 补混杂公平与泛化边界各一条 |
| qa_adversarial_confounding_weak / qa_adversarial_generalization_weak | 探针没有真正问到该轴 | 在问题或答案里写明对照/公平/泛化 |
| qa_answer_number_not_in_quote | 问答答案的数字不在自身 quote 内 | 回材料抄原句 |
| qa_without_evidence | 问答没有证据 locator | 为答案补 {locator, quote} |
| qa_not_answerable_no_reason | 标记不可答但没写缺什么 | 写明「未报告/缺少什么证据」 |
| locator_file_unknown | locator 文件名不是材料文件名 | 改成真实材料文件名 |
| over_budget_resolved | 原计划超时，低优先级页已移入备用 | 确认取舍；必要时压缩 |
| constraint_mismatch | plan 与 case 约束不一致（case 已覆盖） | 以 case 为准修改 plan |
| starting_deck_unavailable | 起始稿不可编辑，已重建 | 检查文件；在 uncertainty 说明 |
| phase_deadline_skipped_render | 时间将尽跳过渲染 | 先保证 PPTX/notes；如允许再补渲染 |

## info（质量信号）

| 码 | 含义与动作 |
|---|---|
| suggest_key_numbers | 页面有可见数字但未声明 key_numbers；按 message 补 display=逐字来源串 |
| number_repeated_across_claims | 同一数字出现在多页 claim；只留一页 |
| source_item_unused | 提取的来源条目没被引用；引用它或写进 omissions |
| talk_under_budget | 讲稿只填了不到一半预算（估算是下限）；可加深内容 |
| qa_new_number | 问答数字不在引用页面上；确认来自材料 |
| qa_adversarial_partial | 只覆盖一种敌意探针 |
| qa_category_missing | 问答缺 mechanism/data/control/limitation 类别 |
| audience_concern_uncovered | 听众关注点没有对应问答 |
| goal_vague | 目标只是「介绍论文」 | 写听众散场时应相信/决定/复述什么 |
| audience_no_focus_questions | 听众分析没有关注点 | 列 2-3 个听众会追问的问题 |
| notes_missing_key_number | 备注没提到声明的关键数字；讲出来 |
| autopilot_plan_used | 使用了 autopilot 种子（同时触发 gap） |
| gain_check_skipped | 本次运行跳过 in-run A/B 对照（通常因材料不可读） |
