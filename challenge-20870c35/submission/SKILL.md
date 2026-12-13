---
name: audience-timed-talk
description: >
  按听众、时长与目标组织学术汇报：读论文/材料，规划内容取舍，产出可编辑 PPTX
  （真实模板继承）、逐页讲稿与时间预算、问答准备。给定听众、时长与目标，先规划
  证据与取舍，再确定性构建并亲眼看成品。
---

# 按听众与时长组织学术汇报（audience-timed-talk）

## 目标与底线

- 输入：`/input/case.json`（组织方固定约束）+ `/input` 材料（论文 PDF/MD 等）。
- 输出：可编辑 `talk.pptx`（原生文本、真实模板继承、逐页备注）、`notes.md`、`qa.md`、`evidence.json`、`timing.json/csv`、`tradeoffs.md`、渲染预览 PNG/PDF、`result.json`（镜像 output_contract）。
- 底线：上屏数字与引用必须逐字来自材料；时间预算是语速估算（**非实测试讲**，所有产物注明）；不确定就诚实标注；不编造、不静默删证据、不掩盖研究限制。

## 工作流（产物优先，亲眼看成品）

1. **读题**：读 `case.json` 与 `task.md`。case 的固定约束（听众/总时长/是否含问答/页数上限/模板/起始稿/output_contract）不可更改；字段别名鲁棒（`duration_min`/`slide_limit`/`starting_deck` 等）。读不到的约束写进 assumptions，绝不编造。
2. **证据账本先行**：通读材料，为每个要上屏的数字/论断记录 `{locator, quote(逐字), strength, kind, key_numbers}`。`key_numbers[].display` 必须与材料逐字一致——它是上屏数字的唯一来源。
3. **决策取舍**：按听众画像（`audience_analysis.unknown_concepts` 逐项带 gloss）与 goal 选叙事；砍掉的内容记入 `omissions`（含理由与处置）。每页：动作式标题（禁「方法/结果/结论」式泛标题）、一条 claim、≤4 bullets、优先级 1.0/0.7/0.4/0.0。**必含 limitation 页**（`layout_hint:"limitation"`）；结果页 `layout_hint:"kpi"`（关键数字卡片）。
4. **构建**：写 `plan.json` 后运行
   `python3 /skills/weekly-skill/run.py --input /input --task /input/task.md --plan <work>/plan.json --work <work> --out /app/output`
5. **读 `result.json.checks.issues`**：error 必须修（quote 非逐字、claim 数字不在 quote、key number 未上屏、超时仍超预算）；warning 逐条判断；info 是建议。
6. **亲眼看成品**（关键步骤）：用 read_image 逐页打开 `/app/output/talk_p-*.png`，检查文字溢出/截断、对比度、重复标题、KPI 数字与材料一致、每页有备注。发现问题改 plan.json 重建，**最多 3 轮**；仍不满意的页降级并在 result 注明，绝不无限循环。
7. **时间纪律**：首次构建应在约 300s 内完成；时间紧就诚实交付 partial，不要把预算耗在打磨上。

## plan.json 结构要点

- `constraints`：total_minutes / qa_included / qa_minutes / max_slides —— case 覆盖 plan。
- `source`：title/authors/material_files/problem/motivation/methods/results/contributions/limitations，每项 `{text, locator, quote}`；results 带 id。
- `audience_analysis`：profile / known_concepts / unknown_concepts[{term, gloss, source_locator}] / focus_questions。
- `slides[]`：id / section(title|intro|background|problem|method|results|conclusion|qa_ready) / title(动作式) / claim / bullets / figure_refs / layout_hint(可选：title|agenda|kpi|comparison|limitation|conclusion) / evidence[] / priority / tradeoff_reason / note{core, reminder, transition, compressible, glossary, reading_seconds}。
  - evidence[]：`{locator, quote(逐字), strength(strong|moderate|weak), kind, key_numbers:[{display(逐字), value(有限数值), unit}]}`。
  - claim 里的每个数字必须出现在本页某条 evidence.quote 内；key_numbers.display 必须逐字出现在本页可见文本（title+claim+bullets）——两者都有机械闸门。
  - note.core 是「讲出来的话」，不得复读页面文字（有机械检查）。
- `qa[]`：id/question/answer/evidence[]/slides[]/confidence/answerability/kind。
  - **必含两条敌意问题**：`kind=adversarial_confounding`（混杂/基线公平）与 `kind=adversarial_generalization`（泛化）。
  - answer 里的数字必须在其 evidence.quote 内；`answerability=not_answerable` 必须写明缺什么证据。
- `edit_map`（可选，起始稿原地改写）：`[{source: 原页号, plan_slide}]`。有起始稿时在**副本**上编辑并写 change_log，绝不覆盖原文件。
- `omissions[]`：{item, why, disposition: dropped|moved_to_backup|merged}。

## 时间预算模型

- `est_seconds(页) = 8s 页开销 + 朗读(title+claim+bullets+note.core+reminder+transition+glossary) + reading_seconds + 4s×图表数`。
- 语速：中文 220 字/分、英文 130 词/分；**下限估算，非实测试讲**。
- 超预算：保留 1.0 页，低优先级+长页移入备用附录（不删证据）；仍超时如实报 `still_over_budget` 并写 result.uncertainty。

## 输出契约

- `result.json` 镜像 case 的 output_contract：已知键映射产物文件名，未知键填 null 并列 `unfilled_output_contract`；status = success(0 error) / partial(有 warning) / failed(有 error)。
- 确定性代码负责：quote 逐字回验（大小写/空白/全角容差；PDF 提取差异降 warning）、claim 数字在 quote 内、key number 上屏（含成品级回读校验）、备注不复读（4-gram 包含率）、问答-页面-证据一致、证据矩阵闭合（提取的 source 条目必须被引用或记入 omissions）、deck 双跑确定性 + 成品校验（页数/占位符残留/备注/key number）、时间数值有限性、阶段截止线（超时诚实降级）。

## 失败处置

| 情况 | 动作 |
|---|---|
| case.json/task.md 读不到 | 写 assumptions，继续；assumptions 进 result.uncertainty |
| 模板/起始稿缺失 | error `template_missing`；起始稿不可编辑则重建并记录 |
| 数字/quote 与材料不符 | 回材料逐字修（error）；PDF 提取差异降 warning |
| python-pptx / LibreOffice 缺失 | 交付计划与全部文本产物，result 注明，诚实 partial |
| 超预算 / 页数超限 | 按优先级压缩、移入备用；不删证据 |
| 时间已到截止线 | 交付 partial，写明未完成项 |
