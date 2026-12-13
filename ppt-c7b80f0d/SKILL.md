---
name: paper-to-academic-ppt
description: >-
  把一篇真实科研论文转化为逻辑清晰、证据可追溯、符合给定模板、带演讲备注且可编辑可渲染复核的学术 PPT。
  在给定论文 PDF、模板 PPTX、听众/时长/页数约束下，提取研究主线，规划每页一个主主张，绑定论文页码/章节/图/表证据，
  生成可编辑 PPTX 与演讲备注，渲染 PDF/PNG 预览并做版面 QA，最终产出 result.json 与页级证据映射 evidence_map.json。
  适用于 Harbor 挑战 ppt-c7b80f0d 及同类「论文转学术汇报」任务。
---

# 论文转学术 PPT

把一篇论文变成「能讲、能核、能改」的学术 PPT：主线来自论文自身贡献（不是逐节切块），每一页都能回溯到论文的图、表、章节或数据，成品在指定模板与软件版本中可打开、放映、编辑，并保留真实渲染预览与证据映射。

## 一、运行时约定（先读，必须遵守）

- **输入**：`/input/case.json`（含 `case_id`、论文路径、模板路径、听众、时长、页数上限、`output_contract`）；`/input/task.md`（题面）；论文 PDF 与模板/附件按 case 提供。
- **工作目录**：`/app/work`（中间产物：`paper.json`、`deck_spec.json`、`assets/`、`run_log.md`）。
- **交付目录**：`/app/output`（`deck.pptx`、`deck.pdf`、`preview_p*.png`、`evidence_map.json`、`qa_report.json`、`result.json`）。
- **预算**：≤64 次模型请求、≤900 秒、单次回复 ≤16384 tokens（含推理）。先产出「诚实的最小可用交付」，再逐步改进。
- **只提交文本资源**（`SKILL.md`、`scripts/`、`schema/`、`templates/`、`examples/`、`SUBMISSION.md`）。PPTX/PDF/PNG 一律在运行时生成，不预置正式答案或测试输出。
- **事实依据是实际输入文件和原文**；不依据错误的领域标签补造数据；无法可靠提取的内容明确标记，不自行补造。

## 二、执行流程

### 阶段 0 — 读题与环境自检

1. 读 `/input/case.json` 与 `/input/task.md`，记下：论文 PDF 路径、模板 PPTX 路径、听众、时长、页数上限、`output_contract` 字段名（可能是 dict 或 list；**status 的合法取值以契约里的 enum 为准**，不要写死）。
2. 读 `/skills/weekly-skill/environment/resources.yaml`（若存在），确认沙箱实际有哪些解释器/库/工具；这是比臆测更可靠的事实来源。
3. 定位论文与模板（可能以文件名给出，用 `find /input -maxdepth 3` 定位）。
4. 自检依赖（缺什么如实记入 `run_log.md`，不要假装存在）：
   - `python3 -c "import pptx, pymupdf"`（pymupdf 缺失时 pdf_extract 会自动退回 `pdftotext`；**python-pptx 缺失时 build_pptx 自动改用标准库 OOXML 兜底 `pptx_minimal.py`**）
   - `soffice --version`（渲染）；`pdftotext -v` 与 `pdftoppm -v`（PDF 兜底）
5. **先落盘 result.json 骨架**（`case_id` + 契约字段名 + `status` 初值），确保中途中断也有可交付的诚实状态；随后逐步回填。
6. **预算熔断**：把 ≤64 次模型请求、≤900 秒、单次 ≤16384 tokens 写成硬约束；请求计数与耗时记入 `run_log.md`，逼近阈值时优先保「最小可用交付」而不是继续润色。
7. 用一句话写下本次汇报的**主线**（问题→方法→证据→贡献→限制）。

### 阶段 1 — 解析论文

```bash
python3 scripts/pdf_extract.py --pdf <论文.pdf> --out /app/work/paper.json --assets-dir /app/work/assets
```

得到 `paper.json`：`meta`（标题/作者/摘要）、`sections`、`figures`、`tables`、`equations`、`references`、`pages`（逐页文本），以及裁好的图件 `assets/Fig_*.png`。
- 图/表编号以原文为准（`Fig. 3`、`Table 1`），不重编号。
- 加密 PDF：脚本会失败并给出 `encrypted`，此时诚实记录为 `blocked`，不伪造。
- 若某图裁切失败（无 `asset`），仍保留其页码与图注，页面引用时改用文字/页码定位，或渲染整页作为证据图（明确标注「整页渲染」）。

### 阶段 2 — 提取主线（agent 推理，读原文，不只看标签）

从 `paper.json` 与原文提取八要素：**背景 / 核心问题 / 已有研究不足 / 方法 / 关键结果 / 主要贡献 / 局限性 / 结论**。
- 严格区分：**本文结果**、**引用他人的结果**、**示意性说明**。
- 记录关键数字的**数值、单位、条件、样本量、效应方向**；不确定处标注，不脑补。
- 把八要素写成 `run_log.md` 里的证据清单（每条带 page/section）。

### 阶段 3 — 页级规划 → `work/deck_spec.json`

按 `schema/deck_spec.schema.json` 生成 `deck_spec.json`。**不要按论文段落顺序切页**，而是按「研究问题 → 方法与证据 → 贡献 → 限制」组织叙事。

每一页必须满足：
- `role`：`title` / `section` / `content` / `figure` / `table` / `closing`。
- `title`：**结论式标题**（陈述本页主张），强度不超过原文证据；不用「Results (continued)」这类空标题。
- `claim`：本页唯一的**主主张**；一页一个主主张，支撑细节进 `bullets`。
- `bullets`：短语化要点，单页信息密度受控（一般 3–5 条）。
- `assets`：要引用的图/表（`ref` 用原文编号，`file` 指向 `work/assets/` 下裁好的图件）。
- `table`：数值明确时用原生表格（`headers`/`rows`），不要用截图冒充表格。
- `evidence[]`：每条给 `id`、`claim`、`strength`、`confidence`、`attribution`（`this_paper|prior_work|shared_background|limitation`）、`source{page,section,figure,table,equation,quote,anchor}`。`anchor` 是块锚点（`p05-b012`）。**图/表编号必须能在 `paper.json` 中验证**；验证不了就调低 `confidence`、写进 `uncertainty`，或替换为可验证的来源。
- `bullets`/`assets` 也要带 `attribution`：**本文结果 vs 前人工作/基线必须区分**。引用 baseline、已有方法、他人报告的数值要标 `prior_work`，不能当成本文结果；图件标 `visual_kind`（`empirical_data` 实测数据 / `schematic_diagram` 示意图 / `architecture_workflow` 流程图），示意图不得承载实验数据主张。
- `notes`：`spoken`（口头解释，不重复页面文字）、`transition`、`qna`、`backup_evidence`。
- `duration_sec`：按听众与总时长分配，总时长 ≈ `duration_min`，页数 ≤ `max_slides`。
- `uncertainty`：本页不能可靠建立映射或证据不足时，明确写出。

**主线与贡献句**：主线页锚定论文自身贡献（优先取「提出/构建/验证/旨在/通过…方法」的贡献句），不写流程约定；带「研究表明/［数字］角标/局限性/注册号/伦理」的句子不是贡献句。结论页取论文自己的「结论/小结/总结与展望」章节，无独立小结才回退讨论末段。

**起始 deck 原位编辑**（`meta.mode="edit"`，题目可能给「已有起始 deck 需原位改写/适配」的案例）。这是固定案例之一，按下面的判定程序执行，**输出顺序 = 叙事顺序，不是原稿顺序**：
1. 先速览：`python3 scripts/inspect_deck.py --pptx <起始deck.pptx> --out /app/work/starting_pages.json`，逐页看清 layout/形状/文字/备注/图。
2. 对每个原始页打标，**每页恰好归类一次**：
   - **保留**（已在主线上，最多把标题改成结论式）→ `existing + preserved:true`；
   - **改写**（保留页对象，替换 title/body/notes/表格单元格）→ `existing + target` 或 `text_edits`/`table_edits`；
   - **删除**（目录页/装饰页/离题页/重复页）→ 写进 `meta.drop_slides`（1-based 原始页号）；
   - **新增**（主线缺页）→ 不给 `existing`。
3. 硬约束：`drop_slides ∪ 所有 existing == 全部原始页`，无遗漏无重复（脚本会做全映射校验并在 `deck.build.json` 报 `mapping_ok`）。
4. 只改点名形状、保留模板格式；未点名的保留页脚本会做**前后哈希核验**（`untouched_verified`），变了就是这轮编辑错了。

**主张强度校准**（`strength` 取值与含义）：
- `stated`：原文明确陈述的结论（如「提升 12%，p<0.01」）。
- `correlational`：原文只报告相关，不写因果。
- `causal`：原文有因果证据（如干预/对照）。
- `review`：综述/背景/他人结论。
- `hypothetical`：原文的猜测或机制假设。
标题与 `claim` 的措辞必须与 `strength` 一致：原文说「相关」就不能写成「导致」。

### 阶段 4 — 生成可编辑 PPTX

```bash
python3 scripts/build_pptx.py --spec /app/work/deck_spec.json \
  --template <模板.pptx> --assets-dir /app/work/assets \
  --theme templates/fallback_theme.json --out /app/output/deck.pptx
```

- 复用模板的页面尺寸、母版、版式、标题/正文/副标题占位符、配色与页脚；无模板时用 16:9 回退主题（`templates/fallback_theme.json`）。
- **真实继承**：脚本会探测模板主题的 `majorFont/minorFont`（latin+ea）与 `accent1`，优先沿用模板自身字体/强调色，而不是用 Arial/Noto 硬覆盖；仅当主题读不到时才用回退主题。
- 每个元素都是**原生可编辑对象**（文本框 run、图片、原生表格），**禁止整页图片冒充可编辑页面**。
- 中文/英文分别设置 `a:latin` 与 `a:ea` 字体，避免字体替换；正文默认 Noto Sans CJK SC。
- **python-pptx 缺失时**：脚本自动回退到标准库 `pptx_minimal.py`（zipfile+XML 生成最小合法 PPTX），此时表格按文本行呈现、无占位符版式继承；`deck.build.json` 会记录 `stdlib-fallback` 与原因。
- **`meta.mode`**：`replace`（默认，清空重建）/ `append`（保留原页追加）/ `edit`（起始 deck 原位编辑）。`edit` 模式把 `--template` 指向起始 deck，按阶段 3 的 `existing`/`preserved`/`target` 改写，`deck.build.json` 逐页标 `origin`/`preserved`。
- 脚本会给 `deck.build.json`（逐页 warning）。有 warning 时要处理或说明。

### 阶段 5 — 渲染与版面复核（循环迭代）

```bash
python3 scripts/render_qa.py --pptx /app/output/deck.pptx --out-dir /app/output \
  --spec /app/work/deck_spec.json --template <模板.pptx>
```

产出 `deck.pdf`、`preview_p*.png`、`qa_report.json`。除「文本越界 / 标题缺失 / 页数不符 / 讲稿隔离 / 空页」外，脚本还会做：
- **丢字/字体替换检测**：PDF 文本层 vs 源形状文本 squash 比对（`text_to_review`）、fc-list 对照主题字体（`font_substitutions`，跳过 metric-compatible 替代）、空白页（`blank_page`）。
- **模板 fit_audit**（传 `--template`）：页面尺寸身份（`template_size_mismatch`）、主题字体（`theme_font_mismatch`）、版式复用率（`layout_fraction_low`）、内容页是否落在无 body 版式（`no_body_layout`）。**不以版式名判合规**（只按名字比对会假通过）。
- **gate K 交付复检**：`bullet_missing`/`no_title` 确认交付 deck 里真有计划内容，堵「规划全过但 deck 空页」。
发现任何一项 → 修改 `deck_spec.json` → 重跑阶段 4–5，直到 `issues` 为空或剩余问题已被记录为已知限制。
渲染器缺失（无 soffice）时：如实记录 `rendered=false`，绝不在 `result.json` 中谎报「已渲染」。

### 阶段 5.5 — 证据核验（引文逐字 + 数字有据）

```bash
python3 scripts/verify_evidence.py --paper /app/work/paper.json \
  --spec /app/work/deck_spec.json --out /app/work/verify_report.json
```

硬门逐页检查（标签/锚点先归一化：`Fig.2b`→`fig2b`、`图2`→`fig2`、`表1`→`tab1`）：
- **引文逐字**：每条 `source.quote` 必须（去连字符、去空白后）出现在其所引 page 正文（含相邻页，因分页会切断句子）。不匹配 → `unverified_quote`。
- **数字+单位有据**：页面标题/`claim`/`bullets`/表格单元格/图注里的「数字+单位/统计符号」token（`40%`、`p=0.003`、`n=12`、`420 nm`、`12±3`），必须在同页某条 `quote` 中成对出现（单位不得改写）→ 否则 `numeric_unbacked`。
- **悬空引用**：`source.figure/table/equation` 编号必须存在于 `paper.json`，否则 `dangling_ref`。
- **无证据页**：内容页（有 claim/bullets）却没有 evidence/assets/table → `no_evidence`。
- **密度**：单页 bullets 数或正文字符超阈值 → `density`。
- **示意图冒充数据**：带数字的主张只配了 schematic/overview/流程图 类图件 → `schematic_as_data`。
- **讲稿复制正文**：`notes.spoken` 与页面正文大段重复 → `notes_copy_body`。
- **前人工作未署名**：带数字的 bullet 含 baseline/已有/先前/研究表明/et al. 等前人工作标记却标为 `this_paper` → `prior_work_unattributed`。
- **强度膨胀**：`strength=correlational` 的页却在标题/claim 用「导致/引起/cause/improve」等因果动词 → `strength_inflated`。
- **页数超限**：`len(slides) > meta.max_slides` → `slide_limit`（生产硬门，不是只在自测里）。

发现任何 issue → 修正 `deck_spec.json`（补证据、改措辞、降强度或换图件），重跑本步骤直到可接受，或把残余项如实写入 `uncertainty`。

**增益自证**（A/B，可选但建议跑一次）：

```bash
python3 scripts/gain_check.py --out /app/work/gain_report.json
```

脚本做两件事：(a) 种植 8 类缺陷到合成夹具，统计拦截数（baseline=0 vs skill=K/N），跑干净夹具断言 0 误报；(b) **naive 基线对照**——在同一份合成论文上，把「无 Skill 基础 Agent」的段落贴页式写法与正确 spec 各跑一遍同一组检测器，报告 `naive_defects vs skill_defects` 并断言 skill ≤ naive。全程**不编造平台分数/白板**。

### 阶段 6 — 组装最终交付

```bash
python3 scripts/assemble_result.py --case /input/case.json \
  --spec /app/work/deck_spec.json --paper /app/work/paper.json \
  --pptx /app/output/deck.pptx --qa /app/output/qa_report.json \
  --verify /app/work/verify_report.json --build /app/work/deck.build.json \
  --out-dir /app/output
```

产出（全部落在 `/app/output`，`result.json` 自包含、不依赖 `/app/work` 中间路径）：
- `result.json`：**逐字回填 `output_contract` 的全部原始字段（原名、非 null）**——`slide_outline`/`page_evidence_map`/`content_map`/`render_and_version_log` 内联实际内容（不只是路径），`compliance_checks`/`exceptions` 给结构化值；`status` 只有 `rendered==True 且 issue_count==0` 才是 `complete`，否则 `partial`（绝不误报 complete）。
- `evidence_map.json`：页级证据映射，每条带 `anchor`、`quote_verified`、三态 `verbatim/rewritten/unmatched` + `locator_rate`。
- `content_map.json`：每页真实内容映射（title/claim/bullets/attribution/assets/table/notes/layout/duration）。
- `render_and_version_log.json`：渲染后端 + 版本（soffice/WPS/python-pptx/PyMuPDF）+ issues + change_log。
- `deck_spec.json`：内联大纲的落盘副本。

### 三、预算熔断与降级链（顺序执行，逐级保底）

预算（≤64 请求 / ≤900 秒 / 单次 ≤16384 tokens）是硬约束，**越逼近阈值越先保「诚实的最小可用交付」**。量化红线：**第 8 个请求前完成解析+首版 deck_spec，第 12 个请求前完成首次构建+渲染，剩余预算做核验与精修**；模型只产出紧凑的 `deck_spec.json`，`pptx/result/evidence_map` 一律由脚本机械生成（严禁模型手写 result.json）。降级按以下顺序，每一级都保留可核验、可交付、不谎报：

1. **全路径**：解析 → 主线 → 规划 → 生成 → 渲染 QA → 证据核验 → 增益自证 → 组装。
2. **时间/请求紧张**：先跳过 `gain_check.py`（自证不是交付物），再跳过逐页视觉复核的反复迭代，保留确定性的 verify + render QA。
3. **无 soffice/WPS**：跳过渲染，交付文本级成果，`result.json` 明确 `rendered=false`，绝不谎报（WPS CLI `kwpsconvert` 可用时优先，中文保真更好）。
4. **无 pymupdf**：pdf_extract 退回 `pdftotext`/`pdftoppm`；渲染 QA 的越界/丢字/空页检查降级为「未检查」，如实标注。
5. **无 python-pptx**：build_pptx 用标准库 OOXML 兜底（无占位符版式继承、表格文本化），`deck.build.json` 记录 `stdlib-fallback`。
6. **单次超长**：拆成多段叙事，逐段写 `deck_spec.json`；先落 `result.json` 骨架，再回填。
7. **材料缺失**：无法提取的图/表/公式标记为 `blocked` 或降 `confidence`，写进 `uncertainty`，不补造。

## 四、质量红线（逐条自查）

1. **主线一致**：主线与论文自身贡献一致，不按段落顺序搬运。
2. **一页一主张**：每页一个主结论；细节分层。
3. **证据可回溯**：每页数字/图表/结论能回到 `evidence_map.json` 的具体 page/section/figure/table/quote。
4. **图表编号忠于原文**：不改号、不张冠李戴；示意图不当实验数据；他人结果不当本文结果。
5. **备注分离**：notes 提供口头解释、过渡、追问与补充证据，不重复页面文字。
6. **可编辑**：PPTX 用原生对象，可打开/编辑/再导出。
7. **真实渲染**：有 PDF/PNG 预览与 QA 记录；渲染失败要如实声明。
8. **诚实降级**：材料缺失 / 无法判断 / 运行失败分别说明（`blocked` / `partial` / 明确的不确定性）。

## 五、异常处理

| 情况 | 处置 |
|---|---|
| PDF 加密/无法解析 | `pdf_extract` 报错 → result.json `status=blocked`，记录原因，不伪造 |
| 扫描件/无文本层 | `pdf_extract` 报 `scanned_or_no_text_layer` + `needs_ocr:true`；若 `resources.yaml` 无 OCR 工具则 `status=blocked/partial` 并说明「扫描件无文本层」，不补造文本 |
| 图件裁切失败 | 脚本自动把图注所在**整页**渲染成 `Fig_N_page.png` 兜底（标 `asset_fallback=whole_page_render`），页面用文字+整页引用，标注来源 |
| 公式为图片 | 引用其编号与页码，不手抄公式内容 |
| 模板占位符不足 | 用脚本的文本框回退；记录「回退」并尽量保留母版/配色 |
| 手工排版型模板（装饰画在页面上而非母版） | `mode=edit` 保留原页克隆套版；无法套版时诚实降级 `partial` 并说明，不整包删页重建退化成白纸 |
| 字体缺失 | 用 fallback 主题字体；渲染 QA 检查字体替换并记录 |
| 长标题/宽表格 | 标题自动缩号；表格溢出由渲染 QA 发现后拆分或精简 |
| 页数超限 | `verify_evidence` 的 `slide_limit` 硬门拦下后合并支撑页、只保留主线必需页 |
| 依赖缺失（python-pptx/pymupdf/soffice/WPS） | pptx 用标准库兜底 `pptx_minimal.py`；pymupdf 退回 pdftotext；渲染优先 WPS `kwpsconvert` 再 soffice，均无则交付文本级成果并如实标注 `rendered=false`，不假装成功 |

## 六、最小调用示例

```bash
# 1) 解析论文
python3 scripts/pdf_extract.py --pdf /input/paper.pdf --out /app/work/paper.json --assets-dir /app/work/assets
# 2) agent 依据 paper.json 写 /app/work/deck_spec.json（见 examples/deck_spec.example.json，示例）
# 2b) 起始 deck 案例：先速览再规划
python3 scripts/inspect_deck.py --pptx /input/starting_deck.pptx --out /app/work/starting_pages.json
# 3) 生成 PPTX
python3 scripts/build_pptx.py --spec /app/work/deck_spec.json --template /input/template.pptx \
  --assets-dir /app/work/assets --theme templates/fallback_theme.json --out /app/output/deck.pptx
# 4) 渲染 + QA（带 --template 做 fit_audit）
python3 scripts/render_qa.py --pptx /app/output/deck.pptx --out-dir /app/output \
  --spec /app/work/deck_spec.json --template /input/template.pptx
# 5) 证据核验（十道门）
python3 scripts/verify_evidence.py --paper /app/work/paper.json \
  --spec /app/work/deck_spec.json --out /app/work/verify_report.json
# 5b) 增益自证（可选）
python3 scripts/gain_check.py --out /app/work/gain_report.json
# 6) 组装
python3 scripts/assemble_result.py --case /input/case.json --spec /app/work/deck_spec.json \
  --paper /app/work/paper.json --pptx /app/output/deck.pptx --qa /app/output/qa_report.json \
  --verify /app/work/verify_report.json --build /app/work/deck.build.json --out-dir /app/output
```

`examples/deck_spec.example.json` 是**示意示例**（标明为示例），不冒充正式案例结果。

## 七、已知局限

- 图/表裁切依赖「图注所在页/上一页的最大位图」启发式；对多图同页、跨页大图、矢量图（非位图）可能漏配，需 agent 依据 `paper.json` 修正 `deck_spec` 的 `assets`（裁切失败已自动整页渲染兜底）。
- 表格暂从逐页文本提取，不做单元格级结构化；数值明确的表由 agent 填 `table.rows`。
- 标准库兜底 `pptx_minimal.py` 只做文本框/图片/备注，原生表格按文本行呈现、无母版占位符继承；只要沙箱有 python-pptx 就自动走完整路径。
- 版面复核以「文本越界 + 丢字/字体替换 + 空白页 + 模板 fit_audit + 讲稿隔离 + gate K 交付复检 + 逐页 PNG 人工/视觉复核」为主；像素级重叠检测有限。
- `mode=edit` 的 `_find_shape` 只按占位符 idx/type 或形状名定位；起始 deck 若用了大量非占位符自由文本框，需 agent 用 `text_edits` 的形状名显式定位。
- 渲染优先 WPS `kwpsconvert`、其次 LibreOffice；两者都没有时交付文本级成果并如实标注 `rendered=false`。
- 手工排版型模板（装饰画在具体页上）需 `mode=edit` 克隆原页套版；无合适原页时诚实降级 `partial`。
