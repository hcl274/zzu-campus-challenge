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

## 工作流（产物优先，亲眼看成品；单案例 300 秒）

先出产物、再审查精修：本工具包**不带 --plan 也会自动生成确定性种子计划并构建完整
产物**（autopilot），所以永远先跑构建，模型时间只花在改判断字段上。

| 时点 | 动作 |
|---|---|
| 5s | 读 `case.json` 与 `task.md`。**契约先行**：记下 output_contract 的全部键（最终 result.json 逐一镜像）；case 固定约束（听众/总时长/是否含问答/页数上限/模板/起始稿）不可更改，字段别名鲁棒（`duration_min`/`slide_limit`/`starting_deck` 等）。 |
| 60s | 跑兜底构建：`python3 /skills/weekly-skill/run.py --input /input --task /input/task.md --work /app/work --out /app/output`。读 `/app/output/result.json` 的 `checks.issues`。 |
| 150s | 审查种子计划：读材料核对关键句子与数字；按听众画像改 `/app/work/plan.json` 的判断字段。**只改判断字段**（标题/claim/bullets/优先级/note/qa/audience_analysis），证据 `quote` 与 `key_numbers.display` 必须保持与材料逐字一致；数字要在自己的 quote 里。**每步最多 1–2 次模型响应，禁止逐页对话**。 |
| 210s | 重建：再次运行上面的命令。error 级问题必须修（见下方对照表）；warning 逐条判断。 |
| 275s | **亲眼看成品**：用 read_image 逐页打开 `/app/output/talk_p-*.png`，检查文字溢出/截断、对比度、重复标题、KPI 数字与材料一致、每页有备注。发现问题改 plan 重建，最多 2 轮。 |
| 300s | 时间到即交付：产物已完整，把未精修项写进 result.uncertainty，绝不空耗。 |

## plan.json 结构要点（字段默认见下方示例）

- `constraints`：total_minutes / qa_included / qa_minutes / max_slides / template ——
  **case 覆盖 plan**。case 提供 `starting_deck` 时**必填 `edit_map`**：
  `[{source: 原页号, plan_slide}]`，系统在副本上原地编辑并写 change_log，绝不覆盖原文件。
- `source`：title/authors/material_files/problem/motivation/methods/results/
  contributions/limitations，每项 `{text, locator, quote}`；results 带 id。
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
  - note.core 是「讲出来的话」，不得复读页面文字。
  - 结果页 `layout_hint:"kpi"`（关键数字卡片）；**必含 limitation 页**
    （`layout_hint:"limitation"`）。
- `qa[]`：id/question/answer/evidence[]/slides[]/confidence/answerability/kind。
  **必含两条敌意问题**：`kind=adversarial_confounding`（问题或答案必须提到基线/对照/公平）
  与 `kind=adversarial_generalization`（必须提到泛化/其它条件/分布外）。answer 里的数字
  必须在自身 evidence.quote 内；`answerability=not_answerable` 必须写明缺什么证据。
- `omissions[]`：{item, why, disposition: dropped|moved_to_backup|merged}。

最小可用示例（其余字段取默认）：

```json
{
  "case_id": "case-1", "goal": "convince_committee", "audience": "committee",
  "language": "zh", "constraints": {"total_minutes": 15, "qa_included": true,
  "qa_minutes": 3, "max_slides": 12},
  "source": {"title": "论文标题", "material_files": ["paper.pdf"],
    "problem": {"text": "一句话问题", "locator": "paper.pdf §1", "quote": "逐字引文"},
    "methods": [{"text": "一句话方法", "locator": "paper.pdf §2", "quote": "逐字引文"}],
    "results": [{"id": "r1", "claim": "结果一句话", "locator": "paper.pdf §3", "quote": "逐字引文"}],
    "limitations": [{"text": "边界", "locator": "paper.pdf §6", "quote": "逐字引文"}]},
  "audience_analysis": {"profile": "committee", "known_concepts": [],
    "unknown_concepts": [{"term": "术语", "gloss": "一句话解释", "source_locator": "paper.pdf §1"}],
    "focus_questions": ["创新点与边界"]},
  "slides": [
    {"id": "s1", "section": "title", "title": "动作式标题", "claim": "一句话结论",
     "bullets": [], "evidence": [{"locator": "paper.pdf §1", "quote": "逐字引文",
     "strength": "strong"}], "priority": 1.0, "tradeoff_reason": "必讲",
     "note": {"core": "讲出来的话，不复读页面", "reminder": "", "transition": "",
     "compressible": "", "glossary": []}},
    {"id": "s2", "section": "results", "title": "结果：28.4 BLEU", "claim": "达到 28.4 BLEU",
     "bullets": ["比此前最优高 2.0 BLEU 以上"], "layout_hint": "kpi",
     "evidence": [{"locator": "paper.pdf §3", "quote": "逐字含 28.4 的引文",
     "strength": "strong", "key_numbers": [{"display": "28.4 BLEU", "value": 28.4, "unit": "EN-DE"}]}],
     "priority": 1.0, "tradeoff_reason": "核心数据必讲",
     "note": {"core": "讲出来的话", "reminder": "", "transition": "", "compressible": "", "glossary": []}}
  ],
  "qa": [
    {"id": "q1", "question": "与对照组的基线比较是否公平？", "answer": "对照口径见引文。",
     "evidence": [{"locator": "paper.pdf §3", "quote": "逐字引文"}], "slides": ["s2"],
     "confidence": "medium", "kind": "adversarial_confounding", "answerability": "answerable"},
    {"id": "q2", "question": "结论能否泛化到其它任务？", "answer": "未验证范围不能推断。",
     "evidence": [{"locator": "paper.pdf §6", "quote": "逐字引文"}], "slides": ["s2"],
     "confidence": "high", "kind": "adversarial_generalization", "answerability": "partially_answerable"}
  ],
  "omissions": [{"item": "被砍内容", "why": "理由", "disposition": "moved_to_backup"}]
}
```

## 时间预算模型

- `est_seconds(页) = 8s 页开销 + 朗读(title+claim+bullets+note.core+reminder+
  transition+glossary) + reading_seconds + 4s×图表数`；中文 220 字/分、英文 130 词/分。
- 下限估算，非实测试讲。超预算：保留 1.0 页，低优先级+长页移入备用（不删证据）；
  仍超时如实报 `still_over_budget`。

## 检查码 → 修复动作

| 检查码（error） | 修复 |
|---|---|
| `quote_not_verbatim` | 回材料逐字复制（大小写/空白/全角容差；PDF 提取差异为 warning） |
| `claim_number_not_in_quote` | 数字补进本页 quote，或软化 claim |
| `locator_file_unknown` | locator 改成真实材料文件名 |
| `template_missing` | 按 case 约束记录偏离后空白底版重建，写明 result.uncertainty |
| `slide_count_over_limit` | 按优先级合并页到上限 |
| `still_over_budget` | 压缩保留页的 note/bullets，不删证据 |
| `deck_build_failed` | 交付全部文本产物，deck 标记缺失，诚实 partial |

| 检查码（warning，逐条判断） | 含义 |
|---|---|
| `key_number_not_visible` / `deck_key_number_missing` | key number 未逐字上屏——改 display 或补到 claim/bullets |
| `notes_duplicate_visible` | 备注复读页面——改写为口头补充 |
| `qa_not_answerable_no_reason` | 不可答未写明缺什么证据 |
| `qa_missing_adversarial` / `qa_adversarial_*_weak` | 敌意问题缺失或未真正问到公平性/泛化 |
| `claim_too_long` | 一页塞了两个主张——拆分 |
| `weak_evidence_strong_claim` | 弱证据用了「证明/首次/显著优于」——措辞与证据强度对齐 |
| `slide_content_overflow` | 渲染仍溢出——删 bullet 或拆页 |
| `pdf_claims_missing` / `pdf_cjk_glyphs_missing` | 导出丢失文字/字形——看 PNG 并修复 |
| `constraint_mismatch` | case 覆盖 plan，确认记录即可 |

## 输出契约与失败处置

- `result.json` 镜像 output_contract 全部键：已知键映射产物文件名，未知键填 null 并列
  `unfilled_output_contract`；status = success(0 error) / partial(有 warning) /
  failed(有 error)。`deliverable.md` 单文件汇总目标/听众适配/页面时间表/证据映射/问答。
- 读不到 case.json/task.md → 写 assumptions 继续；模板/起始稿不可用 → 记录后降级；
  python-pptx/LibreOffice 缺失 → 文本产物全交付、deck 标记缺失；时间耗尽 → partial。
