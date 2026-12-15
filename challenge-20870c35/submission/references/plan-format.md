# plan.json 全字段说明与完整示例

plan.json 是**唯一事实源**：Agent 写它，工具包确定性推导时间、PPTX、讲稿、证据映射与
result.json。字段默认值见 `talkskill/model.py`；本文件给出完整字段、规则与可运行示例。

## 顶层

| 字段 | 必填 | 说明 |
|---|---|---|
| case_id | 建议 | 回显 case.json 的 case_id |
| goal | 是 | 报告目标：听众散场时应能相信/复述的一句话（不是「介绍论文」） |
| audience | 是 | 画像 id，取自 `assets/audience_profiles.json` |
| language | 是 | `zh` 或 `en` |
| constraints | 是 | total_minutes / qa_included / qa_minutes / max_slides / template；case 覆盖 plan |
| source | 是 | 材料抽取：title / authors / material_files / problem / motivation / methods / results / contributions / limitations |
| audience_analysis | 是 | profile / known_concepts / unknown_concepts / focus_questions |
| slides | 是 | 页面数组，至少 4 页 |
| qa | 是 | 问答数组，至少 3 条，含两条敌意探针 |
| assumptions / omissions | 否 | 不确定与取舍，镜像到 result.uncertainty 与 tradeoffs.md |

## constraints 与起始稿

- `total_minutes`（数字，必填）、`qa_included`、`qa_minutes`、`max_slides`、`template`。
- case 提供 `starting_deck` 时**必填 `edit_map`**：`[{source: 原页号, plan_slide}]`；
  系统在副本上原地编辑并写 change_log，绝不覆盖原文件。未映射的原页保持原样。

## source（证据台账）

每项 `{text, locator, quote}`；`quote` 逐字来自材料，`results` 额外带 `id`。
`locator` 形如 `material.md · 结果` 或 `paper.pdf p7`。

## audience_analysis

- `profile`：先读 `assets/audience_profiles.json` 选最接近的画像。
- `known_concepts[]`：听众已知，可不解释。
- `unknown_concepts[]`：`{term, gloss, source_locator}`，需在页内或备注解释。
- `focus_questions[]`：听众最可能追问的 2–3 个问题，QA 应覆盖。
- 按画像的 `section_time_ratios` 分配章节时长、`recommended_sec_per_slide` 控制页密度；
  超时按 `cut_first_when_short` 先砍。

## slides[]

| 字段 | 说明 |
|---|---|
| id / section | section ∈ title/intro/background/problem/method/results/conclusion/qa_ready |
| title | 动作式标题（禁「背景/方法/结果/结论」裸标题） |
| claim | **一条主张，≤45 字**；每个数字必须出现在本页某条 evidence.quote 内 |
| bullets | ≤3 条支撑要点 |
| figure_refs | 图/表引用（材料中的编号） |
| layout_hint | title/agenda/kpi/comparison/limitation/conclusion |
| evidence[] | `{locator, quote(逐字), strength(strong/moderate/weak), kind, key_numbers:[{display,value,unit}]}` |
| priority | 1.0 必须 / 0.7 建议 / 0.4 可压缩 / 0.0 备用 |
| tradeoff_reason | 取舍理由 |
| note | `{core, reminder, transition, compressible, glossary, reading_seconds}`；core 是「讲出来的话」，不得复读页面 |

规则：

- 结果页建议 `layout_hint:"kpi"`（关键数字卡片）；**必含 limitation 页**。
- `key_numbers.display` 必须逐字出现在本页可见文本（title+claim+bullets）。
- `note.core` 与页面文字 4-gram 包含率 ≥0.8 会告警（`notes_duplicate_visible`）。
- 备注应提到声明的关键数字（`notes_missing_key_number` 为 info 提示）。

## qa[]

`{id, kind, question, answer, evidence[], slides[], confidence, answerability}`

- `kind` 建议：mechanism / data / control / limitation / adversarial_confounding /
  adversarial_generalization。
- **必含两条敌意探针**：`adversarial_confounding`（问题或答案提到基线/对照/公平）与
  `adversarial_generalization`（提到泛化/其它条件/分布外）。
- 答案里的数字必须在自身 evidence.quote 内。
- `answerability=not_answerable` 时答案必须写明「未报告」及原因。

## 完整示例（可直接归一化运行）

```json
{
  "case_id": "<echo case.json 的 case_id>",
  "goal": "让评委认可低温盐模板路线的创新性与边界",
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
    "focus_questions": ["为什么 650°C 能抑制铁团聚？", "结论能否泛化到其它体系？"]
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

## 用了 autopilot 种子后的必改清单

种子只代表闸门通过，不代表任务完成。交付前逐条改造：

1. 删掉所有「（autopilot 草稿）」占位语；
2. 标题改成动作式（禁「背景/方法/结果」裸标题）；
3. 每条 claim 重写为 ≤45 字的一条主张，数字保留且须在自身 evidence.quote 内；
4. 用材料核对关键数字补漏（grep 每个数字）；删掉与页面主张无关的垃圾 key_numbers；
5. 补 `audience_analysis`（按 `assets/audience_profiles.json` 选画像）；
6. 重写每条 note.core；
7. 补证据 locator 页码；
8. 检查 QA 两条敌意探针的关键词。
