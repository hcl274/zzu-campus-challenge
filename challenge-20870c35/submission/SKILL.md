---
name: audience-timed-talk
description: >
  按听众、时长与报告目标组织学术汇报：读论文/材料，先定目标与听众，再规划叙事顺序、
  逐页主张/证据/讲解备注与问答，产出可编辑 PPTX（真实模板继承）、PDF/PNG 预览、讲稿、
  时间预算与页级证据映射。适用于组会、答辩、评审、期刊俱乐部等「已有材料 + 固定听众/
  时长/页数/模板」的汇报组织任务；不用于论文精读、代写论文或绘图素材生产。
---

# 按听众与时长组织学术汇报（audience-timed-talk）

## 底线

- 输入 `/input/case.json`（约束 + output_contract）+ `/input/task.md` + 材料；输出 `/app/output`。
- 上屏数字与引文逐字来自材料；时间预算是语速估算（**非实测试讲**），产物必须注明。

## 工作流（单案例 900 秒；每一步都落盘）

| 时点 | 动作 |
|---|---|
| 5s | **第一条命令**：`python3 /skills/weekly-skill/init_result.py --input /input --out /app/output`（写 result.json 契约骨架，幂等；中途死亡也有 result.json） |
| 60s | 读 `case.json`/`task.md`：记下 output_contract 全部键；case 的听众/时长/问答/页数/模板不可改；字段别名鲁棒 |
| 300s | 通读材料（PDF 用 `pdftotext -layout <文件> -`），建**证据台账**：来源→关键句/数字/图表（文件+页码），含局限与未报告项；数字抄原文 |
| 480s | 写 `/app/work/plan.json`（**先读 `references/plan-format.md`**）。`usable = 总分钟×60 − 问答×60 − 60`；页数 ≈ usable÷90；`reading_seconds` 总和 ≤ usable |
| 600s | `python3 /skills/weekly-skill/run.py --input /input --task /input/task.md --plan /app/work/plan.json --work /app/work --out /app/output`；读 `result.json` 的 `status / status_reason / gaps / closure` |
| 780s | **error 与 gap 必改**；advisory 逐条判断。改 plan 后重跑同一命令（构建确定性） |
| 860s | **亲眼看成品**：用 read_image 逐页打开 `talk_p-*.png`，检查溢出/截断、对比度、重复标题、KPI 数字与材料一致、每页有备注 |
| 900s | 时间到即交付；未精修项写进 `plan.assumptions`（自动镜像为 `result.uncertainty`），不要直接改 result.json |

## plan.json 要点（全字段与完整示例见 `references/plan-format.md`）

- `constraints`：total_minutes / qa_included / qa_minutes / max_slides / template；**case 覆盖 plan**。case 给 `starting_deck` 时必填 `edit_map:[{source, plan_slide}]`，系统在副本上原地编辑并写 change_log，绝不覆盖原文件。
- `source`：title/authors/material_files + problem/motivation/methods/results/contributions/limitations，每项 `{text, locator, quote}`，quote 逐字。
- `audience_analysis`：profile（**先读 `assets/audience_profiles.json`**）、known/unknown_concepts`[{term,gloss,source_locator}]`、focus_questions。按画像的 `section_time_ratios` 分配章节时长、`recommended_sec_per_slide` 控制页密度。
- `slides[]`：id/section/title（动作式，禁「方法/结果」裸标题）/claim（**一条，≤45 字**）/bullets(≤3)/figure_refs/layout_hint/evidence[]/priority(1.0/0.7/0.4/0.0)/tradeoff_reason/note{core,reminder,transition,compressible,glossary,reading_seconds}。
  - evidence：`{locator, quote(逐字), strength(strong|moderate|weak), kind, key_numbers:[{display,value,unit}]}`；claim 的每个数字必须出现在本页某条 quote 内；`key_numbers.display` 必须逐字出现在可见文本。
  - note.core 是「讲出来的话」，不得复读页面；**必含 limitation 页**；结果页用 `layout_hint:"kpi"`。
- `qa[]`：id/question/answer/evidence/slides/confidence/answerability/kind；**必含两条敌意探针**（混杂公平 `adversarial_confounding`、泛化边界 `adversarial_generalization`）；答案数字须在自身 quote 内。
- `assumptions[]` / `omissions[]`：不确定与取舍（镜像到 uncertainty 与 tradeoffs.md）。

## 最小 plan.json 骨架（完整示例见 references/plan-format.md）

```json
{"case_id":"<case_id>","goal":"听众散场时应能相信/复述什么","audience":"committee","language":"zh",
 "constraints":{"total_minutes":12,"qa_included":true,"qa_minutes":3,"max_slides":10},
 "source":{"title":"","authors":"","material_files":["material.md"],
   "problem":{"text":"","locator":"material.md · 背景","quote":"逐字原句"},
   "results":[{"id":"r1","text":"","locator":"material.md · 结果","quote":"含数字的逐字原句"}],
   "limitations":[{"text":"","locator":"material.md · 局限","quote":"逐字原句"}]},
 "audience_analysis":{"profile":"committee","known_concepts":["ORR"],
   "unknown_concepts":[{"term":"E1/2","gloss":"半波电位","source_locator":"material.md · 结果"}],
   "focus_questions":["听众会追问什么？"]},
 "slides":[{"id":"s1","section":"results","title":"动作式标题：半波电位高出对照 60 mV",
   "claim":"一条 ≤45 字的主张，数字须在 quote 内。","bullets":["≤3 条"],"figure_refs":[],
   "layout_hint":"kpi","priority":1.0,"tradeoff_reason":"",
   "evidence":[{"locator":"material.md · 结果","quote":"逐字原句","strength":"strong","kind":"text",
                "key_numbers":[{"display":"0.91 V","value":0.91,"unit":"vs RHE"}]}],
   "note":{"core":"讲出来的话，不复读页面","reminder":"","transition":"下一页讲什么","compressible":"",
           "glossary":[],"reading_seconds":45}}],
 "qa":[{"id":"q1","kind":"adversarial_confounding","question":"…","answer":"…",
        "evidence":[{"locator":"material.md · 结果","quote":"逐字原句"}],"slides":["s1"],
        "confidence":"high","answerability":"answerable"}],
 "assumptions":["时间预算为语速估算，非实测试讲"],
 "omissions":[{"item":"…","why":"材料未报告","disposition":"dropped"}]}
```

## 校验与状态（完整 40+ 码见 `references/check-codes.md`）

状态由「**契约齐全 + 关键校验通过 + 交付物存在且可打开**」决定，warning 不再一律降级：

- `failed`：任一 error（页数超限、仍超预算、模板缺失、构建/写文件失败）或没有可打开的 PPTX。
- `partial`：存在 gap——缺必需章节、无问答、备注/占位符/渲染校验失败、plan 部分失效或使用 autopilot 种子、契约字段未填。
- `success`：无 error、无 gap；advisory warning 单列在 `result.advisories`，不降级。
- `result.closure` 逐项记录 10 项闭环检查：目标 / 听众定位 / 叙事顺序 / 逐页主张 / 备注对应 / 问答覆盖 / 结论强度 / 证据绑定 / 渲染 / 时间预算。

error 与 gap 必改；advisory 按性价比修。`result.gain_report` 是同输入的 in-run A/B 自测对照（非平台基线）。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| 没有 result.json / status=running | 立刻重跑 `init_result.py`（幂等，不覆盖真结果） |
| `autopilot.used=true` / 备注带「（autopilot 草稿）」 | 种子只代表闸门通过：按 `references/plan-format.md` 的 8 条清单重写标题、claim、note、audience、QA 后重跑 |
| `template_missing` / 起始稿不可编辑 | 核对文件名；去掉 plan.template 用空白母版重建，并在 uncertainty 说明非模板合规 |
| 页数超限 / 仍超预算 | 按 priority 砍页到 max_slides 内；压缩低优先级页，不删证据 |
| 数字不在 quote / quote 不逐字 | 回材料抄原句；PDF 提取差异降 warning，但要在 uncertainty 说明 |
| 缺章节 / 缺局限页 / 无问答 | 补 problem/method/results/conclusion 与 limitation 页；补 mechanism/data/control/limitation 与两条敌意问答 |
| 渲染失败 / 无 PNG / 中文字形缺失 | 确认 soffice、pdftoppm、中文字体（`TALK_CJK_FONT` 可覆盖）；仍失败则交付 PPTX+文本并如实 partial |
| 材料缺失或 PDF 无文本 | 不臆造：记录 `material_missing`，用可读部分组织并在 uncertainty 写明边界 |
| 时间将尽 | 先保证 result.json + PPTX + notes 完整；渲染可跳过并记录 `phase_deadline_skipped_render` |

## 交付前自查（30 秒）

- result.json 有 case_id 与 output_contract 全键；`status` 与 `gaps/advisories` 一致。
- talk.pptx 可编辑、逐页有备注；talk.pdf 与 PNG 已亲眼看过；每个上屏数字在本页 quote 内。
- `result.closure` 十项逐条看过，fail 项已修或写入 uncertainty。

## 参考资料（按需读）

- `references/plan-format.md` — 全字段、完整示例、autopilot 改造清单
- `references/check-codes.md` — 全部检查码与修复动作
- `references/method.md` — 方法与设计依据
