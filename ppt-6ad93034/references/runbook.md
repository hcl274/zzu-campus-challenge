# 调试手册（runbook）：分阶段排查

## 0. 总原则（命令均在仓库根 `ppt-6ad93034/` 下执行）

- 每个命令结束看 `[exit code: N]`；`verify`/`selftest` 非 0 必须处置；报告用 `--json` 落盘后 `read` 文件核对，不要只看 stdout 尾部。
- 幂等：改 outline/plan 后从**原始输入**重跑，不要对上次输出再编辑（避免累积插页）。

## 1. 环境检查

```bash
which soffice libreoffice pdftoppm pdftotext pdfinfo fc-list
python3 -c "import zipfile,xml.etree.ElementTree,hashlib,subprocess; print('stdlib-ok')"
fc-list :lang=zh
```

- `soffice`/`libreoffice` 缺失 → `render` 返回 `{"error":"no_office_renderer"}`。处置：安装 LibreOffice；
  或按 `SKILL.md` §7 诚实降级（render.json `renderer: missing`，result `status: partial`，写明未做真实渲染）。
- `pdftoppm`/`pdftotext`/`pdfinfo` 缺失 → `render.json` 的 `pages` 为 null、`pngs` 为空、无 `text_bbox`。处置：安装 poppler-utils。
- `fc-list :lang=zh` 无中文字体 → 字体替换是渲染器行为。处置：安装 CJK 字体，并在 notes/uncertainty 记录（见 `references/failure-modes.md`）。
- 本沙箱实测上述 6 个工具均存在，故 `selftest.py` 的 render 阶段为绿。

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
| `build_report.json.warnings` 非空 | 各页占位符/图片/表格/图表/备注写入失败 | 逐条读 warnings，核销后重跑 |

`build_report.json` 字段：`status/mode/warnings/changes/evidence/estimate_overflow/page_capacity/claim_titles`
+ `save()` 的 `saved/slide_count/protected_unchanged/slide_order_ok`；收尾前逐字段过一遍。

## 3. edit 常见失败与处置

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

## 4. verify 各检查项含义与清零

```bash
python3 scripts/deck.py verify out.pptx --source paper.txt --outline outline.json \
    --evidence evidence.json --baseline START.pptx --json verify.json
```

`--source/--outline/--evidence/--baseline` 均可选，不传则跳过对应检查；`estimated_overflow` 与
`page_too_dense` 恒运行。

| 检查 id | 含义 | 清零方法 |
|---|---|---|
| `ungrounded_number` | 页上某数字 token 不在 source 去空白语料中（`decklib.verify_numbers`） | 数字改为原文逐字；无出处改写 `not reported` 或删除；source 用 `pdftotext -layout` 产物 |
| `title_missing` / `generic_title` / `title_too_short` | 某页无标题 / 标题是标签（见 `decklib.GENERIC_TITLES`）/ 标题<8 字符 | 每页 `claim` 写一句可证伪结论 |
| `evidence_is_list` / `claim_missing` / `sources_missing` / `source_incomplete` | `--evidence` 文件不是 list / 缺 claim / 缺 sources / source 缺 file 或 locator | evidence.json 每条补 `claim` + `source.file` + `source.locator` |
| `estimated_overflow` | `estimate_overflow_report` 非空（kind `estimated_text_overflow`，带 `suggest_pt`） | 缩短文案/加框高/调字号，但**不低过 14pt**（`MIN_READABLE_BODY_PT`） |
| `page_too_dense` | 单页可见文字 > 420 字符（`MAX_PAGE_CHARS`，排除 evidence-footer/figure-placeholder） | 拆页或删次要要点 |
| `protected_changed` | 仅 `--baseline` 下：母版/版式/主题/notesMaster/handoutMaster 部件指纹与基线不一致 | 正常流程不应出现；确认 baseline 是同一模板且未手工改 XML |

任一检查 fail → `{"status":"fail","checks":[...]}` 且 exit 1。清零后重跑至 exit 0；无法清零则如实降
`status: partial` 并写 uncertainty（见 `references/failure-modes.md`）。

## 5. render 失败降级

```bash
python3 scripts/deck.py render out.pptx render/ --dpi 110 --json render.json
python3 scripts/deck.py estimate out.pptx --json est.json   # 无渲染预检(CJK≈1.0/西文0.52，报suggest_pt)
```

| 现象 | 键 | 处置 |
|---|---|---|
| 无 soffice | `error:"no_office_renderer"` | 安装 LibreOffice；或降级 `renderer: missing` + partial |
| soffice 转换失败 | `error:"soffice_failed"`（带 stderr 前 2000 字符） | 读 stderr；常见为 deck 损坏/字体/编码，先 `inspect` 复核 deck |
| PDF 未生成 | `error:"pdf_missing"` | 检查 outdir 与 deck 是否可打开 |
| 渲染成功但越界 | `render.json.overflow` 非空（`overflow_right`/`overflow_bottom`，容差 6pt） | 缩文案/调几何；与 `estimate`（`estimate_overflow_report`）预检交叉验证 |

## 6. finalize 契约问题排查

```bash
python3 scripts/deck.py finalize case.json outputs.json result.json
```

- `result.json` 保留 `case_id` + `output_contract` 全部字段（`decklib.build_result` 识别 dict / list /
  JSON-Schema 三形态，见 `find_contract`/`contract_fields`）。
- `exceptions[].kind=="missing_contract_field"`：某契约字段未产出被补 null 并披露 → 检查 outputs.json 是否漏了对应 artifacts 路径。
- `case_id == "unknown_case"`：case.json 无 `case_id/id/caseId`（`find_case_id`）→ 确认输入 case.json。
- `evidence_validation.checks` 非空：result 的 `evidence` 缺 claim/file/locator → 回 outputs.json 补。
- 兜底契约字段：`DEFAULT_CONTRACT = [case_id, status, editable_source, export_artifact, content_map, compliance_checks, exceptions]`。
## 7. selftest / gain_check 复跑

```bash
cd ppt-6ad93034
python3 scripts/selftest.py    # good 链 build→verify→render + deck.py selftest 注入 3 缺陷
python3 scripts/gain_check.py  # skill vs 段落搬运代理的结构指标

# 底层缺陷注入门（单独跑）
python3 scripts/deck.py selftest --template fixtures/template.pptx \
    --source fixtures/caseA/materials/paper.txt --json selftest.json

# 重新生成 fixtures（需基础 talk.pptx）
python3 scripts/make_fixtures.py --base-talk ../challenge-20870c35/examples/output/talk.pptx --out-dir fixtures
```

- 2026-12-13 本地：`selftest.py` exit 0（4 阶段全绿，defect_injection "detected 3/3"）；`gain_check.py` exit 0（skill `slides=8` vs proxy `17`，`slides_over_constraint` 0 vs 17）。详见 `references/measured-gain.md`。复跑前确认脚本用 `tempfile.mkdtemp`（不污染仓库）；干净重跑时删 `work/`、`out.pptx` 临时产物即可。
