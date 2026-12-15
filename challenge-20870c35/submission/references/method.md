# 方法与设计依据

## 1. 为什么是「听众 + 时长 + 目标」三约束

同一份研究，组会要讲清方法与进度，答辩要讲清创新点与边界，评审要讲清结论与证据强度。
因此先固定三个数：**谁在听**（先验知识、关注点、会追问什么）、**有多长**（含不含问答）、
**散场时听众应能相信什么**（goal）。页数、章节时长、背景比例、结论强度都由这三个数推导，
而不是按论文目录搬运。

- `usable_seconds = total_minutes×60 − qa_minutes×60 − 60`（不含问答则不减 qa_minutes）
- 目标页数 ≈ `usable_seconds ÷ 90`
- 听众画像 `assets/audience_profiles.json` 给出 6 类听众的 `section_time_ratios`、
  `recommended_sec_per_slide` 与 `cut_first_when_short`。

## 2. 时间预算模型（估算，非实测）

每页 `est_seconds = 8s 页开销 + 中文 220 字/分 + 英文 130 词/分 + reading_seconds + 4s/图`。
这是**下限估算**：讲稿写多少字就至少需要多少时间。`timing.json` 同时给出
`content_budget_seconds`、逐页累计秒数与 `overtime_plan`（kept / cut_to_backup / drop）。
超时先压缩低优先级长页，再移入备用附录；**绝不删除证据**。产物与 result.json 均标注
`is_estimate: true`。

## 3. 证据闸门（防编造）

- 每条 evidence 必须有 `locator` 与逐字 `quote`；文本材料逐字校验（不匹配即 error），
  PDF 提取差异降为 warning 并要求写入 uncertainty。
- claim 中的每个数字必须出现在本页某条 quote 内（`claim_number_not_in_quote`）。
- `key_numbers.display` 必须逐字出现在页面可见文本（`key_number_not_visible`），成品回读再查一次
  （`deck_key_number_missing`）。
- 提取的来源条目必须被页面或 QA 引用，否则记入 omissions（`source_item_unused`）。

## 4. 页级组织

- 一条主张一页：claim ≤45 字，标题动作式，bullets ≤3。
- 每页 evidence 带 `strength`（strong/moderate/weak）；弱证据不得使用「证明/首次/显著优于」。
- 结论页强度不得高于最弱结果页（`conclusion_above_evidence`）。
- 必含 limitation 页：主动交代边界是可信度来源。
- 讲解备注写「页面没说的话」：为什么重要、如何读图、怎么过渡；复读页面会被
  `notes_duplicate_visible` 拦截。

## 5. 问答准备

- 至少 3 条，覆盖 mechanism / data / control / limitation；
- 必含两条敌意探针：混杂与基线公平（`adversarial_confounding`）、泛化与分布外
  （`adversarial_generalization`）；
- 答案数字必须在自身 quote 内；不可答的问题写明「未报告什么」；
- 听众 `focus_questions` 应有对应问答（`audience_concern_uncovered` 提示）。

## 6. 确定性构建与渲染

- 真实模板继承：遍历全部母版/布局选择 title+body 版式；无模板则用空白 16:9 母版。
- 全部文字为可编辑文本 run（CJK east-asian 字体），KPI 卡与主张条为原生形状。
- EMU 宽度估算 + 字号阶梯（18→12pt 地板），仍溢出的页如实记入 `deck.overflow`。
- 字节级确定性：zip 归一化（固定时间戳、排序、DEFLATE），同一 plan 两次构建字节一致。
- 渲染：LibreOffice → PDF → pdftoppm → PNG；失败时用独立 profile 重试一次。
  缺字体时按候选链回退（`talkskill/fonts.py`，可用 `TALK_CJK_FONT` 覆盖）。
- 成品回读：页数、占位符残留、逐页备注、关键数字、PDF 文本层与字体（pdffonts）。

## 7. 状态模型与闭环记录

状态由「契约齐全 + 关键校验通过 + 交付物可打开」决定（见 `check-codes.md`）。
`result.closure` 逐项记录 10 个量规闭环检查：

| 项 | 检查什么 |
|---|---|
| goal | 报告目标是否明确 |
| audience | 听众画像、已知/未知概念、关注点 |
| narrative | 标题页在最前、问题→方法→结果→结论、含局限页 |
| page_claim | 每页一条 claim + locator/quote 证据 |
| notes | 每页有备注且不复读页面 |
| qa | 问答覆盖与两条敌意探针 |
| conclusion_strength | 结论不強于最弱结果 |
| evidence_binding | 数字/引文可回溯 |
| render | PDF/PNG 可打开 |
| timing | 估算 ≤ 预算 |

## 8. 增益对照（in-run，自测）

同一运行内把同一份材料交给「朴素基线规划器」（无闸门：粘贴句子、数字无出处、备注复读、
无局限页），再对两份计划跑同一套检查，输出 `gain_report.json`：
`baseline_caught` vs `skill_caught`（5 类植入缺陷）。这是**自测对照**，不是平台白板分数；
报告与 deliverable.md 均明确标注。

## 9. 已知边界

- 时间是语速估算，不是实测试讲；有实测记录时应以实测为准。
- PDF 提取差异会降低逐字校验的严格度（降级为 warning，不静默通过）。
- 本 Skill 不做论文精读、写作成稿与科研绘图素材生产。
- 无法在本地运行官方固定案例；示例与测试均为合成材料。
