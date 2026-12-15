# 工作流细节（按需阅读）

本文件是 `SKILL.md` 第二节的展开：每一步做什么、写什么字段、脚本接受什么。

## 0. 输入与环境自检

1. 读 `/input/case.json`：`case_id`、论文路径（`paper`/`pdf`/`materials`）、模板路径（`template`）、可能的起始 deck（`starting_deck`/`deck`）、`audience`、`duration_min`、`max_slides`、`language`、`output_contract`。
2. 读 `/input/task.md`：其中的「必须/要求/需要」句子会被 `verify_evidence.py` 抽成**题面要求**（可核对项：时长、页数；自由文本要求只做关键词提示，记 `review`，不判失败）。
3. `find /input -maxdepth 3 -type f` 确认实际文件；**不要用文件名推断内容**（`paper_v2.pdf` 可能是模板）。
4. 依赖自检（缺什么写进 `run_log.md` 与 `result.json.uncertainty`）：
   ```bash
   python3 -c "import pptx; print(pptx.__version__)"   # 缺 → 标准库 OOXML 兜底
   python3 -c "import pymupdf"                          # 缺 → pdftotext/pdftoppm 兜底
   soffice --version; pdftotext -v; pdftoppm -v         # 缺 → rendered=false
   ```
5. **立刻写 `result.json` 骨架**：`case_id` + 每个 `output_contract` 字段（先填结构化占位对象，不要 `""`/`null`）+ `status=partial`。`assemble_result.py` 会在最后覆盖为真实值。

## 1. 解析论文

```bash
python3 /skills/weekly-skill/scripts/pdf_extract.py --pdf /input/paper.pdf \
  --out /app/work/paper.json --assets-dir /app/work/assets
```

`paper.json` 结构：`source{path,filename,pages}`、`meta{title,authors,...}`、`sections[{title,page}]`、`figures[{label,caption,page,file}]`、`tables[]`、`equations[]`、`references[]`、`pages[{page,text,blocks[{id,text}]}]`、`warnings[]`。

- 块锚点格式 `p05-b012` = 第 5 页第 12 个文本块（双栏阅读序），写进 `evidence[].source.anchor` 可精确定位。
- 图/表编号**忠于原文**（`Fig. 2b`、`图3`、`Table 1` 都可），脚本不做重编号。
- 无 PyMuPDF 时退回 `pdftotext -layout`：此时 `sections/figures/tables` 为空并带 `fallback pdftotext` warning。图表引用会改用「页文本中是否存在该编号」核验（记 `refs_text_verified`），不会误判为悬空。
- 加密 PDF：`{"error":"encrypted"}`；损坏：`{"error":"unparseable"}`；扫描件：`needs_ocr=true` + `scanned_or_no_text_layer`。这三种情况**不要伪造正文**。

## 2. 提取主线（模型推理）

从 `paper.json` 与原文抽取八要素，写进 `run_log.md` 的证据清单（每条带 page/section）：

| 要素 | 在论文中的位置 | 用途 |
|---|---|---|
| 背景 / 核心问题 | Introduction 首段、Abstract 末句 | 问题页 |
| 已有研究不足 | Introduction 的「however / 但」句 | 缺口页（标 `prior_work`） |
| 方法 | Methods / Materials | 方法页（配流程图或协议要点） |
| 关键结果 | Results（数字 + 单位 + 条件 + 样本量） | 结果页（配原图或原生表格） |
| 主要贡献 | Abstract / Contributions / Conclusion | 贡献页 |
| 局限性 | Limitations / Discussion 末段 | 局限页（**必需页**） |
| 结论 | Conclusion / Summary | 结论页（**必需页**） |

数字记录四件事：**数值、单位、条件（比较组/时间窗/样本量）、方向**。原文只说「相关」就不能写「导致」。

## 3. 页级规划 `deck_spec.json`

顶层：`meta{paper_title,audience,duration_min,max_slides,mode,template,change_log,narrative{arc,outline,omitted_sections[]}}`、`slides[]`。

每页字段：

| 字段 | 说明 |
|---|---|
| `n` | 页序（与数组顺序一致） |
| `role` | 版式角色：`title`/`section`/`content`/`two_column`/`figure`/`table`/`closing`/`blank` |
| `narrative_role` | **叙事角色**（推荐显式写）：`title`/`question`/`method`/`result`/`discussion`/`limitation`/`conclusion` |
| `title` | 结论式标题，强度不超过证据 |
| `claim` | 本页唯一主主张（一句话） |
| `bullets[]` | 3–5 条短语（≤26 词/条），可带 `level`/`bold`/`attribution` |
| `assets[]` | `{ref,label,file,caption,visual_kind,attribution}`；`ref` 用原文编号，`file` 指 `work/assets/` |
| `table` | `{headers[],rows[[...]],source}` —— 数值明确时用**原生表格**，不要截图冒充 |
| `evidence[]` | `{id,claim,strength,confidence,attribution,source{page,section,figure,table,equation,quote,anchor}}` |
| `notes` | `{spoken,transition,qna[],backup_evidence}`；`spoken` 不重复页面文字 |
| `duration_sec` | 本页秒数；全册合计 ≈ `duration_min*60` |
| `uncertainty` | 无法可靠映射时写明（进 `result.json.uncertainty`） |

`strength` 取值：`stated`（原文明示）/`correlational`（只报告相关）/`causal`（有因果证据）/`review`（综述或他人结论）/`hypothetical`（猜测）。`attribution`：`this_paper`/`prior_work`/`shared_background`/`limitation`。

**必需页判定**：`verify_evidence.py` 会用论文正文里是否出现 introduction/method/result/limitation/conclusion 等信号，推导本篇论文**必须**有的叙事角色（`narrative_coverage.required_roles`）。缺角色 → `missing_role`（fail）。若某章节确实不讲，写进 `meta.narrative.omitted_sections[{section,reason}]`，会被记为「已声明省略」而不是遗漏。

**页序**：`title → question → method → result → (discussion) → limitation → conclusion`。顺序颠倒会记 `narrative_order`（review），由 agent 判断是否合理。

## 4. 起始 deck 编辑模式（`meta.mode="edit"`）

```bash
python3 /skills/weekly-skill/scripts/inspect_deck.py --pptx /input/starting_deck.pptx --out /app/work/starting_pages.json
```

对每个原始页**恰好归类一次**：

- 保留：`{"existing": 3, "preserved": true}`
- 原位改写：`{"existing": 3, "target": "…"}` 或 `text_edits`/`table_edits`（按形状名或占位符 idx 定位）
- 删除：写进 `meta.drop_slides`（1-based 页号）
- 新增：不给 `existing`

`build_pptx.py` 会校验全映射、核验未点名页的形状哈希（`untouched_verified`），输出顺序 = 叙事顺序而非原稿顺序。`verify_evidence.py --starting-deck` 会检查原稿的图/表/公式编号与数字+单位没有丢失（`key_token_lost`）。

## 5. 生成 PPTX

```bash
python3 /skills/weekly-skill/scripts/build_pptx.py --spec /app/work/deck_spec.json \
  --template /input/template.pptx --assets-dir /app/work/assets \
  --theme /skills/weekly-skill/templates/fallback_theme.json --out /app/output/deck.pptx
```

- 复用模板页尺寸/母版/版式/占位符/主题字体/强调色；每个元素都是原生可编辑对象。
- 中文 run 写 `a:ea` 并标 `lang="zh-CN"`（断行禁则），避免换机字体替换导致版面崩坏。
- `meta.mode`：`replace`（默认重建）/`append`（保留原页追加）/`edit`（起始 deck 原位改写）。
- python-pptx 缺失 → `pptx_minimal.py` 标准 OOXML 兜底，`deck.build.json` 记 `stdlib-fallback`。
- `deck.build.json` 的 `warnings` 必须处理或写进 `uncertainty`。

## 6. 渲染与版面复核

```bash
python3 /skills/weekly-skill/scripts/render_qa.py --pptx /app/output/deck.pptx \
  --out-dir /app/output --spec /app/work/deck_spec.json --template /input/template.pptx
```

渲染链：WPS `kwpsconvert`（若有）→ LibreOffice `soffice` → 无则 `rendered=false`。产出 `deck.pdf`、`preview_p*.png`、`contact_sheet.png`（**用一张图巡检全册，省模型请求**）。

QA 项与严重级别（`fail` 必须修，`review` 只记录）：

| 类型 | 级别 | 含义 |
|---|---|---|
| `overflow` / `blank_page` / `slide_count` / `no_title` / `bullet_missing` | fail | 版面或交付缺陷 |
| `notes_leaked` / `empty_notes` / `no_notes_slide` | fail | 讲稿问题 |
| `template_size_mismatch` / `reopen_failed` / `render_failed` | fail | 模板或渲染失败 |
| `text_to_review` / `font_substitutions` / `unchecked` | review | 需人工看一眼，不阻断 |
| `no_body_layout` / `layout_fraction_low` / `theme_font_mismatch` | review | 模板贴合度提示 |

发现 `fail` → 改 `deck_spec.json` → 重跑 5–6 步。无渲染器时**不要谎报** `rendered`。

## 7. 预算熔断与降级顺序

1. 全路径：解析 → 主线 → 规划 → 生成 → 渲染 QA → 证据核验 → 增益自证 → 组装。
2. 时间/请求紧张：先跳过 `gain_check.py`，再跳过逐页视觉反复迭代，保留 verify + render QA + 组装。
3. 无 soffice/WPS：跳过渲染，`rendered=false`，状态不高于 `partial`。
4. 无 PyMuPDF：`pdftotext` 抽取，越界/丢字检查记 `unchecked`。
5. 无 python-pptx：标准库 OOXML 兜底。
6. 单次响应过长：拆成多段写 `deck_spec.json`，先落骨架再回填。

## 8. 已知局限（写进 `uncertainty`，不要掩盖）

- 图/表裁切依赖「图注所在页/上一页最大位图」启发式：多图同页、跨页大图、矢量图可能漏配（裁切失败会整页渲染兜底）。
- 表格只从逐页文本提取，不做单元格级结构化；数值明确的表由 agent 填 `table.rows`。
- `mode=edit` 的形状定位按占位符 idx/type 或形状名；大量非占位符自由文本框需要 `text_edits` 显式定位。
- 版面复核以越界/丢字/字体替换/空白页/模板 fit_audit/讲稿隔离为主，像素级重叠检测有限。
