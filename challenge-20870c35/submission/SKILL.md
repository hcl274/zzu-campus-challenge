---
name: audience-timed-talk
description: >
  按听众、时长与目标组织学术汇报：读论文/材料，规划内容取舍，产出可编辑 PPTX
  （真实模板继承）、逐页讲稿与时间预算、问答准备。给定听众、时长与目标，先规划
  证据与取舍，再确定性构建并亲眼看成品。
---

# 按听众与时长组织学术汇报（audience-timed-talk）

## 目标与底线

- 输入：`/input/case.json`（固定约束）+ `/input/task.md` + 材料（论文 PDF/MD 等）。
- 输出（`/app/output`）：可编辑 `talk.pptx`（真实模板继承、逐页备注）、`talk.pdf`、
  `talk_p*.png`、`notes.md`、`qa.md`、`evidence.json`、`timing.json/csv`、
  `tradeoffs.md`、`deliverable.md`（单文件可复核报告）、`result.json`（镜像全部
  output_contract 字段 + case_id）。
- 底线：上屏数字与引用逐字来自材料；时间预算是语速估算（**非实测试讲**，产物注明）；
  不编造、不静默删证据、不掩盖研究限制。

## 工作流（先写 plan，再构建；单案例 900 秒）

| 时点 | 动作 |
|---|---|
| 5s | **第一条命令**：`python3 /skills/weekly-skill/init_result.py --input /input --out /app/output`（写 result.json 契约骨架，幂等；中途死亡也有 result.json）。 |
| 60s | 读 `case.json` 与 `task.md`。契约先行：记下 output_contract 全部键（最终 result.json 逐一镜像）；case 固定约束（听众/总时长/是否含问答/页数上限/模板/起始稿）不可更改；字段别名鲁棒（`duration_min`/`slide_limit`/`starting_deck` 等）。 |
| 300s | 通读材料正文（PDF 用 `pdftotext -layout <文件> -`），建**证据台账**：来源 → 关键句/数字/图表（文件+页码），正反两面都记（含局限与未报告项）。数字抄原文。 |
| 480s | 写 `/app/work/plan.json`（结构见下，含**最小完整示例**）。时间预算：`usable_seconds = total_minutes×60 − qa_minutes×60 − 60`（不含问答则不减 qa_minutes），目标页数 ≈ usable_seconds ÷ 90；每页 `note.reading_seconds` 按字量填写，总和 ≤ usable_seconds。 |
| 600s | 构建：`python3 /skills/weekly-skill/run.py --input /input --task /input/task.md --plan /app/work/plan.json --work /app/work --out /app/output`。读 `/app/output/result.json` 的 `checks.issues`。 |
| 780s | error 必改（对照表见下）；warning 逐条判断，能改就改。改 plan.json 后**重跑同一命令**（构建是确定性的，可重复）。 |
| 860s | **亲眼看成品**：用 read_image 逐页打开 `/app/output/talk_p-*.png`，检查文字溢出/截断、对比度、重复标题、KPI 数字与材料一致、每页有备注。发现问题改 plan 重建。 |
| 900s | 时间到即交付：产物已完整；未精修项写进 **plan.assumptions**（自动镜像为 result.uncertainty），不要直接改 result.json。 |

## 兜底（autopilot）与它的正确用法

不带 `--plan` 构建时，工具包会用材料自动生成**确定性种子计划**并构建完整产物
（result.json 出现 `autopilot.used=true`、页面备注带「（autopilot 草稿）」字样）。
**种子只代表闸门通过，不代表任务完成**：其听众分析为空、标题是章节名、claim 是
截断的原文碎片、QA 是模板句。如果用了种子，交付前必须逐条改造：

1. 删掉所有「（autopilot 草稿）」占位语；
2. 标题改成动作式（禁「背景/方法/结果」裸标题）；
3. 每条 claim 重写为 ≤45 字的一条主张，数字保留且须在自身 evidence.quote 内；
4. 用材料核对关键数字补漏（grep 每个数字）；删掉与页面主张无关的垃圾 key_numbers；
5. 补 `audience_analysis`（按 `assets/audience_profiles.json` 选画像）；
6. 重写每条 note.core；7. 补证据 locator 页码；8. 检查 QA 两条敌意探针的关键词（见下）。

正常路径应**自写 plan**，不依赖种子；种子只是材料缺失/时间耗尽时的保底。

## plan.json 结构要点（字段默认见下方示例）

- `constraints`：total_minutes / qa_included / qa_minutes / max_slides / template ——
  **case 覆盖 plan**。case 提供 `starting_deck` 时**必填 `edit_map`**：
  `[{source: 原页号, plan_slide}]`，系统在副本上原地编辑并写 change_log，绝不覆盖原文件。
- `source`：title/authors/material_files/problem/motivation/methods/results/
  contributions/limitations，每项 `{text, locator, quote}`；quote 逐字，results 带 id。
- `audience_analysis`：profile / known_concepts / unknown_concepts[{term, gloss,
  source_locator}] / focus_questions。**先读 `assets/audience_profiles.json`**：选最接近
  的画像，按其 `section_time_ratios` 分配章节时长、按 `recommended_sec_per_slide`
  控制页密度、超时时按 `cut_first_when_short` 先砍。
- `slides[]`：id / section(title|intro|background|problem|method|results|conclusion|
  qa_ready) / title(动作式，禁「方法/结果/结论」裸标题) / claim(**一条主张，≤45 字**) /
  bullets(≤3) / figure_refs / layout_hint(title|agenda|kpi|comparison|limitation|
  conclusion) / evidence[] / priority(1.0/0.7/0.4/0.0，砍页顺序) / tradeoff_reason /
  note{core, reminder, transition, compressible, glossary, reading_seconds}。
  - evidence[]：`{locator, quote(逐字), strength(strong|moderate|weak), kind,
    key_numbers:[{display(逐字), value(有限数值), unit}]}`。claim 里的每个数字必须出现在
    本页某条 evidence.quote 内；key_numbers.display 必须逐字出现在本页可见文本
    （title+claim+bullets）。**不确定能否逐字时宁可不声明 key_numbers**。
  - note.core 是「讲出来的话」，不得复读页面文字（4-gram 包含率 ≥0.8 会告警）。
  - 结果页 `layout_hint:"kpi"`（关键数字卡片）；**必含 limitation 页**
    （`layout_hint:"limitation"`）。
- `qa[]`：id/question/answer/evidence[]/slides[]/confidence/answerability/kind。
  **必含两条敌意问题**：`kind=adversarial_confounding`（问题或答案必须提到基线/对照/公平）
  与 `kind=adversarial_generalization`（必须提到泛化/其它条件/分布外）。answer 里的数字
  必须在自身 evidence.quote 内；answerability=not_answerable 时 answer 必须写明
  「未报告」及原因（否则告警）。
- `assumptions[]` / `omissions[]`：记录不确定与取舍（镜像到 result.uncertainty 与
  tradeoffs.md）；直接改 result.json 无效。

## 检查码 → 修复（与代码同源；error 必改）

| 码 | 级 | 修复 |
|---|---|---|
| slide_count_over_limit | error | 按 priority 砍页到 max_slides 内 |
| still_over_budget | error | 删低优先级页/压缩 note，使估算 ≤ usable_seconds |
| template_missing | error | case 指定模板不存在：核对文件名，或去掉 plan.template |
| deck_build_failed / write_outputs_failed / deck_slide_count_mismatch | error | 按 message 修 plan 后重建 |
| claim_number_not_in_quote | warning | 把数字写进本页 evidence.quote，或删掉该数字 |
| locator_file_unknown | warning | locator 文件名必须是材料文件名 |
| key_number_not_visible / deck_key_number_missing | warning | 把 display 逐字写进 title/claim/bullets，或删除该 key_number |
| claim_too_long | warning | 拆成一条主张 + bullets |
| generic_slide_title | warning | 标题动作化（例「半波电位高出对照 60 mV」） |
| missing_section | warning | 补 problem/method/results/conclusion 页 |
| notes_duplicate_visible | warning | note.core 改写讲法，不复读页面 |
| qa_missing_adversarial / qa_answer_number_not_in_quote / qa_without_evidence / qa_not_answerable_no_reason / qa_adversarial_confounding_weak / qa_adversarial_generalization_weak | warning | 按上面 qa[] 规则补全 |
| slide_too_dense / slide_content_overflow | warning | 减 bullets/缩短文字，或拆页 |
| weak_evidence_strong_claim | warning | 弱证据页删「证明/首次/显著优于」类强词 |
| pdf_claims_missing / pdf_cjk_glyphs_missing | warning | 检查字体设置与文本溢出后重建 |
| plan_invalid_autopilot_fallback / plan_partially_invalid | warning | plan.json 语法/校验问题：按 message 修复再跑 |
| over_budget_resolved / constraint_mismatch / starting_deck_unavailable / phase_deadline_skipped_render / deck_placeholder_residue / deck_notes_incomplete | warning | 读 message 逐条处置 |
| talk_under_budget / suggest_key_numbers / number_repeated_across_claims / source_item_unused / qa_new_number / qa_adversarial_partial / autopilot_plan_used | info | 质量信号：under_budget→可加深内容；suggest_key_numbers→按 message 补 key_numbers；number_repeated→同一数字只留一页；source_item_unused→引用它或写进 omissions |

## 最小完整 plan.json 示例

```json
{
  "case_id": "<echo case.json 的 case_id>",
  "goal": "convince_committee",
  "audience": "committee",
  "language": "zh",
  "constraints": {"total_minutes": 12, "qa_included": true, "qa_minutes": 3, "max_slides": 10},
  "source": {
    "title": "低温盐模板合成高密度 Fe–N–C 氧还原催化剂",
    "authors": "",
    "material_files": ["material.md"],
    "problem": {"text": "传统热解需 900°C 以上，能耗高", "locator": "material.md · 背景", "quote": "传统高温热解需要在 900°C 以上进行，能耗高且易团聚"},
    "motivation": {"text": "如何低温合成高密度活性位", "locator": "material.md · 背景", "quote": "如何低温合成高密度 Fe–N4 活性位"},
    "methods": [{"text": "650°C 氯化锌盐模板", "locator": "material.md · 方法", "quote": "以氯化锌为牺牲模板，650°C 热解"}],
    "results": [{"id": "r1", "text": "半波电位 0.91 V", "locator": "material.md · 结果", "quote": "半波电位 E1/2 = 0.91 V（vs RHE），比对照组高 60 mV"}],
    "contributions": [{"text": "低温高密度合成路线", "locator": "material.md · 贡献", "quote": "提出 650°C 盐模板辅助合成路线"}],
    "limitations": [{"text": "长期耐久未知", "locator": "material.md · 局限", "quote": "稳定性只测试到 500 圈，长期耐久（>5000 圈）未知"}]
  },
  "audience_analysis": {
    "profile": "committee",
    "known_concepts": ["ORR 半波电位"],
    "unknown_concepts": [{"term": "E1/2", "gloss": "半波电位：评价氧还原活性的电位指标", "source_locator": "material.md · 结果"}],
    "focus_questions": ["为什么 650°C 能抑制铁团聚？"]
  },
  "slides": [
    {"id": "s1", "section": "problem", "title": "高温热解能耗高且铁易团聚", "claim": "传统热解需 900°C 以上，能耗高且易团聚。",
     "bullets": ["高温下铁原子迁移团聚，活性位减少"], "figure_refs": [], "layout_hint": "",
     "priority": 1.0, "tradeoff_reason": "",
     "evidence": [{"locator": "material.md · 背景", "quote": "传统高温热解需要在 900°C 以上进行，能耗高且易团聚", "strength": "strong", "kind": "text"}],
     "note": {"core": "先讲背景：现有工艺的瓶颈是高温与团聚，由此引出低温思路。", "reminder": "", "transition": "下面讲方法。", "compressible": "可压缩到一句", "glossary": [], "reading_seconds": 40}},
    {"id": "s2", "section": "method", "title": "650°C 盐模板合成路线", "claim": "以氯化锌为牺牲模板，650°C 热解得到高密度 Fe–N4 活性位。",
     "bullets": [], "figure_refs": [], "layout_hint": "",
     "priority": 1.0, "tradeoff_reason": "",
     "evidence": [{"locator": "material.md · 方法", "quote": "以氯化锌为牺牲模板，650°C 热解", "strength": "strong", "kind": "text"}],
     "note": {"core": "讲清模板的作用：氯化锌占位并隔离铁原子，抑制团聚。", "reminder": "", "transition": "", "compressible": "", "glossary": [], "reading_seconds": 40}},
    {"id": "s3", "section": "results", "title": "半波电位高出对照 60 mV", "claim": "半波电位 E1/2 = 0.91 V（vs RHE），比对照组高 60 mV。",
     "bullets": [], "figure_refs": [], "layout_hint": "kpi",
     "priority": 1.0, "tradeoff_reason": "",
     "evidence": [{"locator": "material.md · 结果", "quote": "半波电位 E1/2 = 0.91 V（vs RHE），比对照组高 60 mV", "strength": "strong", "kind": "text",
                   "key_numbers": [{"display": "0.91 V", "value": 0.91, "unit": "vs RHE"}, {"display": "60 mV", "value": 60, "unit": "mV"}]}],
     "note": {"core": "先给结论：0.91 V 且高出对照 60 mV；再说明测量条件（0.1 M KOH，RDE）。", "reminder": "", "transition": "", "compressible": "", "glossary": [], "reading_seconds": 45}},
    {"id": "s4", "section": "conclusion", "title": "已知边界：长期耐久未测", "claim": "稳定性只测试到 500 圈，长期耐久（>5000 圈）未知。",
     "bullets": [], "figure_refs": [], "layout_hint": "limitation",
     "priority": 1.0, "tradeoff_reason": "",
     "evidence": [{"locator": "material.md · 局限", "quote": "稳定性只测试到 500 圈，长期耐久（>5000 圈）未知", "strength": "strong", "kind": "text"}],
     "note": {"core": "主动交代边界：500 圈之后的行为没有数据，不夸大结论。", "reminder": "", "transition": "", "compressible": "", "glossary": [], "reading_seconds": 30}}
  ],
  "qa": [
    {"id": "q1", "kind": "mechanism", "question": "为什么 650°C 就能抑制铁团聚？",
     "answer": "氯化锌牺牲模板在热解时占位并隔离铁原子。",
     "evidence": [{"locator": "material.md · 方法", "quote": "以氯化锌为牺牲模板，650°C 热解"}], "slides": ["s2"], "confidence": "high", "answerability": "answerable"},
    {"id": "q2", "kind": "adversarial_confounding", "question": "与对照组的基线比较是否公平？",
     "answer": "论文报告比对照高 60 mV，但未逐一说明对照样品的制备差异，公平性需核对原始数据。",
     "evidence": [{"locator": "material.md · 结果", "quote": "比对照组高 60 mV"}], "slides": ["s3"], "confidence": "medium", "answerability": "partially_answerable"},
    {"id": "q3", "kind": "adversarial_generalization", "question": "这一结果能否泛化到其它热解温度或长期使用条件？",
     "answer": "不能直接泛化。材料只报告 500 圈，长期耐久（>5000 圈）与其它条件下的行为未知，需进一步测试。",
     "evidence": [{"locator": "material.md · 局限", "quote": "稳定性只测试到 500 圈，长期耐久（>5000 圈）未知"}], "slides": ["s4"], "confidence": "high", "answerability": "answerable"}
  ],
  "assumptions": ["时间预算为语速下限估算，非实测试讲"],
  "omissions": [{"item": "长期耐久数据", "why": "材料未报告", "disposition": "dropped"}]
}
```

## 交付前自查（30 秒）

- result.json 有 case_id 与 output_contract 全键（首条命令已建骨架）。
- talk.pptx 可编辑且逐页有备注；talk.pdf 与 talk_p*.png 已生成并亲自看过。
- 页面上每个数字都能在材料里找到（且在自己的 quote 内）。
- 时间预算 ≤ 总时长且标注「估算」；不确定与取舍已写 assumptions/omissions。
