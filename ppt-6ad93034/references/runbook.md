# 调试手册（runbook）：分阶段排查（对齐 v5 SKILL.md 五步流程与 §0 协议）

## 0. 工作流与总原则（命令均在仓库根 `ppt-6ad93034/` 下执行）

标准路径是 SKILL.md 的**五步主流程**（每步 1 次响应 + 1 条命令；核心 ≤12 次请求）：

```bash
# Step 1 · 读契约（1 次请求）：记 case_id、output_contract 全部字段名、页数/时长/受众/材料路径
ls -la /input/ && cat /input/case.json && cat /input/task.md

# Step 2 · prepare（1 条命令）：材料语料 + 证据候选 + 模板图 + auto-outline 草稿 + result.json 骨架
#          + v5: 工单识别(artifacts/slide-workorder.json → work/workorder.json, 注入 mode/edited_slides)
#          + v5: PDF 图件提取(PyMuPDF 可用时 → work/extracted/figures/)
python3 scripts/deck.py prepare --case /input/case.json --task /input/task.md \
    --template TEMPLATE.pptx --materials MATERIALS_DIR --work work/ --outputs output/ --json work/prepare.json

# Step 3 · 读材料提炼（2-4 次请求）：通读 work/source.txt 全文，提炼研究问题/方法/结果/贡献/限制，
#          记下关键数字的原文措辞（有效位数、单位、图号/表号）

# Step 4 · 写 outline（1 次请求）：读 work/auto-outline.json，就地逐页填 claim/bullets/notes/evidence，
#          写回 work/outline.json（页数/页序沿用草稿；需要时 grep -n 核对 work/source.txt）

# Step 5 · deliver（1 条命令）：build + 分层校验 + 渲染 + result.json 评分面组装 一条龙
python3 scripts/deck.py deliver --case /input/case.json --task /input/task.md \
    --template TEMPLATE.pptx --outline work/outline.json --work work/ --outputs output/ --json work/deliver.json
```

§0 强制执行协议（每案例最先做，顺序不可换）：

1. 第 1 步抄写 `output_contract` 的**全部字段名原样** + `case_id`，最终 result.json 一个不缺；
2. 第 2 步立即落盘 result.json 骨架（prepare 自动做），`status="in_progress"`，超时/失败也有产出；
3. **广度优先**：先打通「准备→大纲→成稿→渲染→result.json」全链路，交出部分成果，再回头加深质量；
4. **自熔断**：预算 64 请求/900 秒/单响应 16384 token，自设熔断线 **48 请求/700 秒**——超线立即收尾；
5. **写盘自检**：写 result.json 前 `python3 -c "import json;json.load(open('output/result.json'))"`，
   JSON 非法会丢失全部评分；
6. **状态四级诚实**：`in_progress`/`partial`（写明缺什么为什么）/`failed`（写明原因，也要交）/`complete`。

总原则：

- 每个命令结束看 `[exit code: N]`；`verify`/`selftest` 非 0 必须处置；报告用 `--json` 落盘后 `read`
  文件核对，不要只看 stdout 尾部。**注意 v5：`deliver` 永远 exit 0**——exit 0 不代表全绿，
  要先读 `work/deliver.json` 的 `structural_fail` 再判断要不要修。
- 幂等：改 outline/plan 后从**原始输入**重跑，不要对上次输出再编辑（避免累积插页）。
- **预算熔断（硬规则）**：已用 **≥48 次请求** 或 **≥700 秒** → 立即对当前 outline 跑 `deliver` 并结束；
  partial 是有效交付。result.json 骨架在 prepare 已落盘，任何一步失败都保留骨架、在 uncertainty 里
  说明失败点，不要重头再来。
- **v5 非阻断交付**：deliver 有 structural fail 也照交合法 result.json（`status=partial`），
  **不再有「exit 1 → 修对应页重跑」的修复循环**。修一轮是可选动作（预算富余且 fail 明确时
  可修一轮再 deliver），不修也照交。
- 收尾确认 `/app/output/` 有 result.json、deck.pptx、deck.v1.json、evidence_map.json、render/ 后结束。

## 1. 环境检查

```bash
which soffice libreoffice pdftoppm pdftotext pdfinfo fc-list
python3 -c "import zipfile,xml.etree.ElementTree,hashlib,subprocess; print('stdlib-ok')"
fc-list :lang=zh
```

- `soffice`/`libreoffice` 缺失 → `render` 返回 `{"error":"no_office_renderer"}`。处置：安装 LibreOffice；
  或按 `SKILL.md` 失败处理表诚实降级：result.json `render.status="no_renderer"`，
  uncertainty 记 `render_failed`（`fallback: estimate-only`），status 如实写 `partial`（写明未做真实渲染）。
- `pdftoppm`/`pdftotext`/`pdfinfo` 缺失 → `render.json` 的 `pages` 为 null、`pngs` 为空、无 `text_bbox`。
  PDF 可出但 PNG 缺时 result.json `render.status="pdf_only_no_png"`。处置：安装 poppler-utils。
- `fc-list :lang=zh` 无中文字体 → 字体替换是渲染器行为。处置：安装 CJK 字体，并在 notes/uncertainty
  记录（见 `references/failure-modes.md`）。
- 本沙箱实测上述 6 个工具均存在，故 `selftest.py` 的 render/result_contract 阶段为绿。

## 2. build 常见失败与处置

```bash
python3 scripts/deck.py inspect TEMPLATE --json work/tpl.json   # 先看 layouts
python3 scripts/deck.py build TEMPLATE outline.json out.pptx --work work/
```

| 现象 | 根因 | 处置 |
|---|---|---|
| `KeyError: 找不到版式名: X (可用: [...])` | outline `layout` 不是模板真实版式名 | 对齐 `inspect` 的 `layouts` 字段 |
| `ValueError: chart 数据维度不一致` / `chart 数值必须为有限数` | `chart.series[].values` 长度≠categories，或含非数/NaN/inf | 修正 outline chart，只放真实数值 |
| `add_image`/`warnings[].op=="add_image"` 报错 | 图片路径不存在 | 检查 `/input` 图件路径 |
| `warnings[].placeholder=="title/ctrTitle"` 无标题占位符 | 版式无 title/ctrTitle 占位符 | 换版式，或在 notes 说明偏差 |
| `warnings[].kind=="font_ladder_floor"`（v5） | `fit_font_ladder` 已缩到 12/10pt 仍可能溢出 | **建议删减内容**而不是硬塞；不阻断构建 |
| `changes[].op=="embed_figure"` / `"figure_placeholder"`（v5） | figure 页按 locator 页码命中 `work/extracted/figures/` 嵌入提取图；未命中走 cite-original 占位 | 命中即论文真实位图；未命中是诚实降级，非失败 |
| `build_report.json.warnings` 非空 | 各页占位符/图片/表格/图表/备注写入失败 | 逐条读 warnings，核销后重跑 |

`build_report.json` 字段：`status/mode/warnings/changes/evidence/estimate_overflow/page_capacity/claim_titles`
+ `save()` 的 `saved/slide_count/protected_unchanged/slide_order_ok`；收尾前逐字段过一遍。
（deliver 内建 build，`build_report.json` 照常落盘到 `--work`。）

## 3. edit 常见失败与处置（source-preserving 编辑路径）

**v5 工单识别（先于 inspect 排查）**：prepare 自动在输入目录找 `artifacts/slide-workorder.json`
（及 `slide-workorder.json`/`workorder.json`/`artifacts/workorder.json`，5 个独立参赛仓库确认的
题面输入），解析 `mode`（create/edit/adapt）与允许改动页集合（`workorder_scope`：`slides/pages/
target_slides/edited_slides` 及 `changes[].target.page`，0 基页码 +1 转 1 基页号），落
`work/workorder.json`，并把 `mode`/`edited_slides` 注入 `work/auto-outline.json` 种子——
编辑路径的 plan 顶层 `edited_slides` 必须落在该范围内。工单 JSON 解析失败时
`workorder.json` 记 `found=true, mode=null` 并提示直接 `cat` 阅读。

```bash
python3 scripts/deck.py inspect START.pptx --json work/index.json
python3 scripts/deck.py edit START.pptx plan.json out.pptx --work work/
```

| 现象 | 根因 | 处置 |
|---|---|---|
| `KeyError: 第 N 页找不到匹配形状` / `匹配到 M 个形状` | `selector` 不存在/不唯一 | 用 `inspect` 拿 `shape_id`，改用 `{"shape_id":"N"}` 或 `text_exact` |
| warning `protected_token_changed` / `protected_token_changed_global` | set_text/replace_text_global 增删了数字/图号/表号/百分数 | 有依据则加 `allow_fact_change:true` 并在 plan `evidence` 补 source；无依据回退 |
| `ValueError: 未知 op: X` | plan 的 op 名拼错 | 合法 op：`set_text/set_notes/replace_image/add_image/add_table/add_chart/add_slide/delete_slide/reorder/replace_text_global` |
| `RuntimeError: 写白名单违例` | 触碰 slideMaster/slideLayout/theme/notesMaster/handoutMaster | 检查是否手工改 XML；正常库路径不触发 |
| `edit_report.json.diff` 有非目标页变化 | 定位过宽（text 子串命中多处） | 收紧 selector，重跑后看 `diff.per_slide` |
| `replace_text_global` 只作用于幻灯片 `a:t` | 图表/表格/备注数据不被全局替换 | 用 `add_chart`/`add_table`/`set_notes` 针对性改 |
| 未声明 `edited_slides` / edit_log 缺失 | plan 顶层没写 `edited_slides`，或没走 deliver --edited | plan 顶层显式声明改哪些页；`deliver --edited` 自动产 edit_log |

编辑轮产物核对：`work/versions.jsonl`（每 op 一行：ts/op/slide/前后值/sha256）、`work/diff.json`
（逐部件/逐页/逐形状字节级 diff）、`edit_report.json` 的 `edited_slides/preserved_slides` 声明；
`deliver --edited` 把这些并入 result.json 的 `edit_log`（versions/diffs/preserved_slides/edited_slides），
并把 diff.json 复制到 outputs。母版/版式/主题哈希在 diff 中必须不变。

## 4. verify 各检查项含义与清零（分层：fail 级 vs warn；独立 verify fail 才 exit 1，deliver 内 v5 非阻断）

```bash
python3 scripts/deck.py verify out.pptx --source work/source.txt --outline outline.json \
    --baseline TEMPLATE.pptx --json verify.json
```

`--source/--outline/--baseline` 均可选，不传则跳过对应检查；`estimated_overflow` 与 `page_too_dense`
恒运行。`--source` 文本 <200 字符按 `corpus_ok=false` 处理：数字类全部降级为 warn。

| 检查 id | severity | 含义 | 清零方法 |
|---|---|---|---|
| `fabricated_number` | **fail** | 页上小数/百分数/带单位整数在全语料（paper+task.md+case.json）都找不到（`verify_numbers_layered`）；**节号（`§3.2`）与出处标注（`[Table 1]`/`[Fig. 2]`）这类定位符上下文排除，不触发** | grep `work/source.txt` 核对；确无出处→改回原文精确措辞或删除该项，**不动其它正确数字** |
| `rounded_number` | warn | 与语料数字「取整等价」（相对差 ≤1%，报 `nearest_exact`） | 建议换回精确值；不改也能收尾 |
| `number_not_bound` | warn | 数字在语料中但未绑定本页 evidence quote | 有把握就给该页 evidence 补一句 quote；不要求修复 |
| `number_unverifiable` | warn | 语料抽取不完整（`corpus_ok=false`），无法核对 | 不修复；result 的 uncertainty 说明 |
| `title_missing` | **fail** | 某页无 claim/title | 每页 `claim` 写一句可证伪结论（长度是软建议，尽量短） |
| `generic_title` / `title_too_short` | warn | 标题是话题标签（`decklib.GENERIC_TITLES`）/ 标题 <8 字符 | 改为页级主张句 |
| `claim_missing` / `sources_missing` / `source_incomplete` | warn | outline 顶层 evidence 条目缺 claim / 缺 sources / source 缺 file 或 locator | evidence 每条补 `claim` + `source.file` + `source.locator` |
| `estimated_overflow` | **fail** | `estimate_overflow_report` 非空（kind `estimated_text_overflow`，带 `suggest_pt`，建议值下限 `MIN_READABLE_BODY_PT=14`） | build 已按 v5 字号阶梯（28/18→12/10pt）自动收缩过字号；仍溢出→删减内容，不要继续硬缩 |
| `page_too_dense` | **fail** | 单页可见文字 > 420 字符（`MAX_PAGE_CHARS`，排除 evidence-footer/figure-placeholder） | 拆页或删次要要点（v5 起 420 是检查线不是写作硬规，报出来是「文字墙」提示） |
| `protected_changed` | **fail** | 仅 `--baseline` 下：母版/版式/主题/notesMaster/handoutMaster 部件指纹与基线不一致 | 正常流程不应出现；确认 baseline 是同一模板且未手工改 XML |
| `evidence_footer_missing` / `evidence_footer_no_locator` | warn | 证据页脚缺失 / 在场但无 locator | 给该页 evidence 补 locator；不阻断 |
| `rendered_overflow` | **fail** | 仅 deliver 渲染后：PDF bbox 越界（`overflow_right`/`overflow_bottom`，容差 6pt） | 缩文案/调几何后重跑 deliver |

独立 `verify` 子命令：fail 级任一未清零 → `{"status":"fail"}` 且 exit 1（开发期门）。
**deliver 内的同一套检查（v5 非阻断）**：fail 只进 `deliver_report.json` 的 `structural_fail` 与
result.json 的 `checks`，deliver **永远 exit 0**、照交合法 result.json（`status=partial`），
不再触发「修对应页重跑」的修复循环；`structural_fail` 是下一轮迭代提示。warn 级不改也能收尾；
status 四级与 uncertainty 如实写（见 `references/failure-modes.md`）。

## 5. render 失败降级与三态

```bash
python3 scripts/deck.py render out.pptx render/ --dpi 110 --json render.json
python3 scripts/deck.py estimate out.pptx --json est.json   # 无渲染预检(CJK≈1.0/西文0.52，报suggest_pt)
```

| 现象 | 键 | 处置 |
|---|---|---|
| 无 soffice | `error:"no_office_renderer"` | 安装 LibreOffice；或降级 result.json `render.status="no_renderer"` + uncertainty 记 `render_failed` |
| soffice 转换失败 | `error:"soffice_failed"`（带 stderr 前 2000 字符） | 读 stderr；常见为 deck 损坏/字体/编码，先 `inspect` 复核 deck |
| PDF 未生成 | `error:"pdf_missing"` | 检查 outdir 与 deck 是否可打开 |
| PDF 生成但 PNG 缺 | `render.json.pngs` 为空 | 安装 poppler-utils；result.json `render.status="pdf_only_no_png"`，如实记录 |
| 渲染成功但越界 | `render.json.overflow` 非空（`overflow_right`/`overflow_bottom`，容差 6pt） | 缩文案/调几何；与 `estimate`（`estimate_overflow_report`）预检交叉验证 |

deliver 内：渲染错误不重试第三次，`estimate` 版式检查结果照常交付，uncertainty 记
`render_failed`（`fallback: estimate-only`），`render.status` 三态如实呈现——
`ok`（PDF+PNG 齐）/ `pdf_only_no_png` / `no_renderer`；渲染成功则越界检查并入 checks
（`rendered_overflow` → fail）。状态四级与渲染三态分开：渲染失败不必然 failed，
按实际交付物写 complete/partial。

## 6. result.json 评分面与契约问题排查（deliver 已内嵌 assemble_result）

```bash
python3 scripts/deck.py finalize case.json outputs.json result.json   # 单独补跑(无语义映射, build_result)
```

- deliver 用 `decklib.assemble_result` 组装 result.json：契约字段原样保留（dict / list / JSON-Schema
  三形态，`find_contract`/`contract_fields`），字段名 fold 归一后按语义注册表（`_semantic_value`）
  填入计算值（case_id/status/pptx/pdf/png/slides/outline/evidence/checks/uncertainty/exceptions/
  changes/notes/sources/artifacts/protected 等），再按契约默认值类型强转（`_coerce`）；未命中的字段补
  null 并披露。
- **v5 契约字段双写**：`assemble_result` 把契约顶层字段同步镜像到 `output_contract` 子键
  （`output_contract_fields` 列出字段名），防评审读法差异；契约本身含 `output_contract` 字段时
  跳过镜像避免覆盖。排查时两侧都应一致（`selftest.py` 的 `nonblocking_deliver` 阶段断言此一致）。
- v4 评分面扩展（评分器主要读 result.json，逐项核对）：`deck` 块（file/slides/builder/
  page_plan_summary/versions）、`slides[]` 逐页内嵌（no/role/title/claim/bullets/figure/chart/notes/
  evidence/numbers）、`evidence_map`（内嵌 + `outputs/evidence_map.json` 落盘）、`edit_log`
  （versions/diffs/preserved_slides/edited_slides，仅编辑轮）、`render` 块（status 三态）、
  `changelog`、status 四级；`outputs/deck.v1.json` 是 outline 快照。
- `exceptions[].kind=="missing_contract_field"` / `missing_artifact`：某契约字段/子键未产出被补 null
  并披露 → 检查对应产物是否存在（render 失败时 pdf/png 会为 null，属正常披露）。
- `case_id == "unknown_case"`：case.json 无 `case_id/id/caseId`（`find_case_id`）→ 确认输入 case.json。
- 兜底契约字段：`DEFAULT_CONTRACT = [case_id, status, editable_source, export_artifact, content_map, compliance_checks, exceptions]`。

## 7. selftest / gain_check 复跑

```bash
cd ppt-6ad93034
python3 scripts/selftest.py    # 7 阶段: prepare→write_outline→deliver→result_contract→workorder_detect→nonblocking_deliver→缺陷注入 4/4
python3 scripts/gain_check.py  # skill vs 段落搬运代理的结构指标

# 底层缺陷注入门（单独跑）
python3 scripts/deck.py selftest --template fixtures/template.pptx \
    --source fixtures/caseA/materials/paper.txt --json selftest.json

# 重新生成 fixtures（需基础 talk.pptx）
python3 scripts/make_fixtures.py --base-talk ../challenge-20870c35/examples/output/talk.pptx --out-dir fixtures
```

- `selftest.py` exit 0（2026-12-15 本地复跑）：**7 阶段**全绿——`prepare`（corpus_ok + result.json
  骨架落盘）、`write_outline`、`deliver`（build+校验+渲染，structural=0）、`result_contract`
  （case_id + slides[] 内嵌 + deck + evidence_map + render.status 三态 + deck.v1.json 快照齐备）、
  `workorder_detect`（工单 mode=edit + edited_slides 非空）、`nonblocking_deliver`（deliver exit 0 +
  result.json 合法 + 契约双写镜像一致）、`defect_injection`（"detected 4/4"：
  `fabricated_number` / `generic_title` / `source_incomplete` / `page_too_dense`）。
- `gain_check.py` exit 0（2026-12-15 本地复跑）：skill `slides=8` vs proxy `17`，
  `slides_over_constraint` 0 vs 17、`fabricated_numbers=0`、`result_contract_preserved=true`、
  `verify_status="ok"`；`official_score: null`。详见 `references/measured-gain.md`。
- fixture 合格链 `verify`（2026-12-15 本地）：`status=pass`、fail 0、warn 16 条全部为
  `number_not_bound`——分层防误杀：真实数字不误杀，绑定不完备只提示。
- 真实论文双路径实测（非官方案例）：以 [Attention Is All You Need](https://arxiv.org/abs/1706.03762)
  跑生成路径（Step 1–5 全链）与编辑路径（inspect → plan（`edited_slides` 声明）→ edit →
  deliver --edited），核对 result.json 评分面、deck.v1.json/evidence_map.json、
  versions.jsonl/diff.json/edit_log 与母版不变量。
- 复跑前确认脚本用 `tempfile.mkdtemp`（不污染仓库）；干净重跑时删 `work/`、`out.pptx` 临时产物即可。
