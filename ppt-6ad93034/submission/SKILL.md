---
name: weekly-skill
description: 学术PPT生成与定点编辑：从论文材料按模板生成整稿（可编辑pptx+页级证据映射+备注+PDF/PNG渲染），或对已有deck做source-preserving定点编辑（改文字/压缩/换受众/换语言/换图/改备注），主张即标题、数字逐字溯源、版本留痕、逐页diff、导出校验、result.json逐页内嵌。Use when generating an academic deck from a paper OR editing specific slides across rounds (学术汇报、组会/答辩/开题、改某页、换受众、图表替换、版本回退、导出不塌版). Do NOT use for 论文综述、绘图算法、文字润色、PPT开发.
---

# 学术 PPT 生成与编辑 Skill

三件套：①可编辑 `deck.pptx`；②`evidence_map.json` 页级证据映射；③渲染与版本记录
（`render/deck.pdf`+PNG+`deck.v1.json`+`result.json` 逐页内嵌）。`deliver` 另产出
`verification.json`/`page_audit.json`/`requirements.json`/`font_record.json`/`export_record.json`；
`gain` 产出同运行基线对照 `gain_report.json`。

## 0. 强制执行协议（最先做，顺序不可换）

1. **抄契约**：`cat /input/case.json`，原样抄下 `output_contract` 全部字段名+`case_id`，result.json 必须全含。
2. **先落盘**：`prepare` 立即写 result.json 骨架（`status="in_progress"`）；失败也要有 result.json。
3. **广度优先**：先打通「准备→大纲→成稿→渲染→result.json」，再加深内容。
4. **自熔断**：预算 64 请求/900 秒；自设 **48 请求/700 秒**，超线立即收尾。
5. **写盘自检**：`python3 -c "import json;json.load(open('/app/output/result.json'))"`。
6. **状态四级诚实**：`in_progress`/`partial`（写明缺什么）/`failed`（写明原因）/`complete`；
   只有「阻断级检查全过+渲染成功」才 `complete`，**warn 不降级**。

## 1. 五步主流程（核心 ≤12 次请求）

**Step 1 读契约（1 请求）**：`ls -la /input/ && cat /input/case.json && cat /input/task.md`
→ 记 case_id、契约、页数、时长、受众、模板/材料路径、有无起点 pptx。

**Step 2 prepare（1 条命令）**
```bash
python3 /skills/weekly-skill/scripts/deck.py prepare --case /input/case.json \
  --task /input/task.md --template <模板.pptx> --materials <材料目录> \
  --work /app/work --outputs /app/output
```
产出：`work/source.txt`、`evidence-candidates.json`（句子级 quote+locator）、`template-map.json`、
`auto-outline.json`（按 task 页数排好角色序）、`source_inventory.json`、result 骨架。

**Step 3 读材料（2–4 次，内容质量来源）**：通读 `work/source.txt`（分段读全文，别只 grep），
提炼**问题/方法/结果/贡献/限制**；记关键数字的原文措辞（位数、单位、图表号）。

**Step 4 写 outline（1 次，核心智力产出）**：读 `auto-outline.json`，就地填
`claim/bullets/notes/evidence` 写回 `work/outline.json`（写法见 §2，完整 schema 见
`references/outline-schema.md`）。

**Step 5 deliver（1 条命令）**
```bash
python3 /skills/weekly-skill/scripts/deck.py deliver --case /input/case.json \
  --task /input/task.md --template <模板.pptx> --materials <材料目录> \
  --outline /app/work/outline.json --work /app/work --outputs /app/output
```
读 `deliver_report.json` 按类处置（**修复只一轮**）：`structural_fail`（溢出/过密/缺标题/母版被改）
→ 只改对应页重跑一次；`fabricated_number` → `grep source.txt` 核对，确无出处才改；
`warnings` → 不阻断，顺手补 quote。

**Step 6 增益对照（1 条命令，预算允许时）**
```bash
python3 /skills/weekly-skill/scripts/deck.py gain --case /input/case.json --task /input/task.md \
  --template <模板.pptx> --materials <材料目录> --work /app/work --outputs /app/output
```
同模板同渲染器把「按段落整段搬运」的朴素基线做成 deck 并渲染，与你的 deck 逐项对比
（页数/主张式标题/证据页/备注/溢出页），写 `gain_report.json`+并排预览。

## 2. outline 写法（每页照此写）

字段：`role`（title/background/gap/method/results/ablation/discussion/limitation/conclusion）、`layout`、
`claim`、`bullets[]`、`notes`、`evidence[]`，可选 `chart`/`figure`/`image`/`table`/`subtitle`。

- **claim（标题）**：可证伪的结论句，≤40 字，最好含数字与对照；禁「结果/方法/讨论」标签。
- **页序**：按贡献排（问题→方法→结果→限制/结论）；超页数先砍方法细节，不砍结果与限制。
- **bullets**：≤5 条、每条 ≤40 字，是**证据不是摘要**，末尾挂 `[Table 1]/[Fig. 2]/[§3.2]`。
- **notes（讲稿）**：40–600 字三段式——承上/强调（主张+证据强度+数字逐字）/预判追问；不复述页面文字。
- **evidence**：每页 ≥1 条（标题页可空）；`quote` **逐字**来自原文（改写/取整/换算都不行），
  `source` 用 `{file, locator}`，locator 写 `Fig.N/Table N/§X.Y`。
- **图表三态**：①有数据表→`chart` 重绘（values 逐字一致，`source_note` 写 Table N）；
  ②论文已渲染图→`figure:{mode:"cite-original",ref:"Fig. 2",locator:"Fig. 2 p.3"}`（材料有原图会自动嵌入）；
  ③读不了/无图→不配图，notes 写「原文未给出」。**禁假曲线与占位图**。
- **版式红线**：每页 ≤420 字符；正文 ≥14pt（放不下删次要 bullets，不缩字号）；图表在标题下、页脚上。

## 3. 编辑模式（起点 deck 定点编辑，source-preserving）

```bash
D="python3 /skills/weekly-skill/scripts/deck.py"
$D inspect <起点.pptx> --json /app/work/inspect.json          # 先定位 shape_id
$D edit <起点.pptx> /app/work/plan.json /app/work/deck.pptx --work /app/work
$D deliver --case /input/case.json --template <起点.pptx> --outline /app/work/plan.json \
     --work /app/work --outputs /app/output --edited
```
- **只改任务点名的页**：plan 顶层 `edited_slides` 声明；其余页与母版/版式/主题字节不变。
- **改数字前先核对** evidence 的 quote；改数字加 `"allow_fact_change": true` 并在 plan 顶层 `evidence` 给新出处。
- plan：`{"edited_slides":[3],"edits":[{"op":"set_text","target":{"page":2,"shape_id":"3"},"text":"…"}],"evidence":[…]}`；
  op：`set_text/set_notes/replace_image/add_image/add_table/add_chart/add_slide/delete_slide/reorder/replace_text_global`。
- `deliver --edited` 自动产出 `versions.jsonl`+`diff.json`+`edit_log`（preserved/edited_slides）。
  增/删页是唯一例外→改 outline 走生成路径。

## 4. 校验门（fail 才阻断，warn 只提示）

| 检查 | 级别 | 动作 |
|---|---|---|
| `fabricated_number` | **fail** | 页上数字在全语料（论文+task+case）找不到 → grep 核对，真无出处才改 |
| `estimated_overflow`/`page_too_dense` | **fail** | 溢出/文字墙 → 删要点或拆页 |
| `title_missing`/`protected_changed`/`rendered_overflow` | **fail** | 缺标题/母版被改/渲染越界 → 只改对应页 |
| `chart_data_mismatch` | **fail** | 图表 cache 与内嵌数据表不一致 → 重建该图表 |
| `number_not_bound`/`rounded_number`/`number_unverifiable`/`notes_missing`/`page_evidence_missing`/`font_missing` | warn | 咨询提示：补 quote/备注/证据或记 uncertainty，不删数字、不降级 |

`verification.json` 分列阻断级/咨询级并给 `overall`；`page_audit.json` 逐页核查六要素（主线/页结构/
图表引用/讲解逻辑/模板约束/导出渲染）；`requirements.json` 对照 task.md 的页数/时长/语言/受众/
模板/导出硬约束。**complete 只看阻断级与渲染，不看 warn 数量。**

## 5. 异常处置

| 情形 | 处置 |
|---|---|
| corpus_ok=false / 材料缺图缺数据 | 凭能读到的内容写 outline，缺失列 uncertainty，不编造 |
| deliver exit 1 | 读 `structural_fail` 只修对应页，重跑一次 |
| 渲染失败 / 缺字体 | 不重试第三次；`render.status="no_renderer"`+uncertainty，estimate 预检照常 |
| 起点 pptx 损坏 / 槽位不足 | 如实记录；文本兜底+warning，不改母版，或改走生成路径 |
| 编辑目标不存在 / 页数冲突 | 先 `inspect` 查实际文本；页数以 task.md 为准 |

## 6. 交付自查

- [ ] result.json 含 case_id+契约全字段，`slides[]` 内嵌每页标题/要点/备注/证据
- [ ] 每页一主张；页数 ≤ 上限；bullets ≤5 条/页；正文 ≥14pt、≤420 字符；无 `fabricated_number`
- [ ] `verification.blocking.count=0`、`page_audit` 六要素齐全、`requirements` 无 fail
- [ ] 无占位图/假曲线；图注与 `source_note` 有原文出处；PDF/PNG 与 pptx 一致，`render.status` 如实
- [ ] 编辑轮有 versions.jsonl/diff.json；status 四级如实，失败也交合法 result.json

## 7. 预算与速查

核心 ≤12 次请求：读契约 1+prepare 1+读材料 2–4+outline 1+deliver 1+修一轮 1+收尾 1。
```bash
D="python3 /skills/weekly-skill/scripts/deck.py"
$D prepare --case C --task T --template TPL --materials M --work W --outputs O
$D deliver --case C --task T --template TPL --outline O.json --work W --outputs O [--edited]
$D gain --case C --task T --template TPL --work W --outputs O        # 同运行基线对照
$D inspect D.pptx --json R.json | $D verify D.pptx --source W/source.txt --outline O.json --baseline TPL
$D estimate D.pptx | $D render D.pptx DIR
```

`references/`（按需读，运行时不读）：`outline-schema.md`、`claim-evidence-guide.md`、`page-grammar.md`、
`audience-blueprints.md`、`verification-and-gain.md`、`failure-modes.md`、`rubric-mapping.md`、`prior-art.md`。
