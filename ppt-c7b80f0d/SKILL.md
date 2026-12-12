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
- `evidence[]`：每条给 `id`、`claim`、`strength`、`confidence`、`source{page,section,figure,table,equation,quote}`。**图/表编号必须能在 `paper.json` 中验证**；验证不了就调低 `confidence`、写进 `uncertainty`，或替换为可验证的来源。
- `notes`：`spoken`（口头解释，不重复页面文字）、`transition`、`qna`、`backup_evidence`。
- `duration_sec`：按听众与总时长分配，总时长 ≈ `duration_min`，页数 ≤ `max_slides`。
- `uncertainty`：本页不能可靠建立映射或证据不足时，明确写出。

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
- 脚本会给 `deck.build.json`（逐页 warning）。有 warning 时要处理或说明。

### 阶段 5 — 渲染与版面复核（循环迭代）

```bash
python3 scripts/render_qa.py --pptx /app/output/deck.pptx --out-dir /app/output --spec /app/work/deck_spec.json
```

产出 `deck.pdf`、`preview_p*.png`、`qa_report.json`。按 `qa_report.json` 的 `issues` 与逐页 PNG 检查：
标题溢出、文本框截断、字体替换、图表变形、图片裁切、内容遮挡、项目符号异常、模板偏离、图表编号错位、页数不符。
发现任何一项 → 修改 `deck_spec.json` → 重跑阶段 4–5，直到 `issues` 为空或剩余问题已被记录为已知限制。
渲染器缺失（无 soffice）时：如实记录 `rendered=false`，绝不在 `result.json` 中谎报「已渲染」。
`render_qa.py` 还会做**讲稿隔离检查**：`spoken` 备注必须只存在于 notesSlide，不得泄漏到 slide 正文（`notes_leaked`）。

### 阶段 5.5 — 证据核验（引文逐字 + 数字有据）

```bash
python3 scripts/verify_evidence.py --paper /app/work/paper.json \
  --spec /app/work/deck_spec.json --out /app/work/verify_report.json
```

两道硬门，逐页检查：
- **引文逐字**：每条 `source.quote` 必须（去连字符、去空白后）出现在其所引 page 正文（含相邻页，因分页会切断句子）。不匹配 → `unverified_quote`，要么改引文、要么降低 `confidence` 并写入 `uncertainty`。
- **数字有据**：页面标题/`claim`/`bullets` 里出现的数字，必须在同页某条 `quote` 中可找到；找不到 → `numeric_unbacked`。年份、图/表/页码引用自动忽略。单位换算（如「600 万」vs「6 million」）会触发人工复核提示，确认等价即可记录说明。

发现 `unverified_quote` / `numeric_unbacked` → 修正 `deck_spec.json`（补证据、改措辞或降强度），重跑本步骤直到可接受，或把残余项如实写入 `uncertainty`。

### 阶段 6 — 组装最终交付

```bash
python3 scripts/assemble_result.py --case /input/case.json \
  --spec /app/work/deck_spec.json --paper /app/work/paper.json \
  --pptx /app/output/deck.pptx --qa /app/output/qa_report.json --out-dir /app/output
```

产出：
- `result.json`：**逐字回填 `output_contract` 的全部原始字段（原名、非 null）**——`editable_source`/`export_artifact`/`slide_outline`/`page_evidence_map`/`content_map`/`render_and_version_log` 等按语义映射到实际产物路径，`compliance_checks`/`exceptions` 给结构化值，未知字段给带说明的结构体（不置 null）；并附 `status`、`sources`、`artifacts`、`uncertainty`、`change_log`。
- `evidence_map.json`：机器可校验的页级证据映射（每页 claim → page/section/figure/table/quote），含 `coverage`（已用/未用图、未映射页）。

## 三、质量红线（逐条自查）

1. **主线一致**：主线与论文自身贡献一致，不按段落顺序搬运。
2. **一页一主张**：每页一个主结论；细节分层。
3. **证据可回溯**：每页数字/图表/结论能回到 `evidence_map.json` 的具体 page/section/figure/table/quote。
4. **图表编号忠于原文**：不改号、不张冠李戴；示意图不当实验数据；他人结果不当本文结果。
5. **备注分离**：notes 提供口头解释、过渡、追问与补充证据，不重复页面文字。
6. **可编辑**：PPTX 用原生对象，可打开/编辑/再导出。
7. **真实渲染**：有 PDF/PNG 预览与 QA 记录；渲染失败要如实声明。
8. **诚实降级**：材料缺失 / 无法判断 / 运行失败分别说明（`blocked` / `partial` / 明确的不确定性）。

## 四、异常处理

| 情况 | 处置 |
|---|---|
| PDF 加密/无法解析 | `pdf_extract` 报错 → result.json `status=blocked`，记录原因，不伪造 |
| 图件裁切失败 | 保留页码+图注，页面用文字/整页渲染引用，标注来源 |
| 公式为图片 | 引用其编号与页码，不手抄公式内容 |
| 模板占位符不足 | 用脚本的文本框回退；记录「回退」并尽量保留母版/配色 |
| 字体缺失 | 用 fallback 主题字体；渲染 QA 检查字体替换并记录 |
| 长标题/宽表格 | 标题自动缩号；表格溢出由渲染 QA 发现后拆分或精简 |
| 页数超限 | 合并支撑页、只保留主线必需页 |
| 依赖缺失（python-pptx/pymupdf/soffice） | pptx 用标准库兜底 `pptx_minimal.py`；pymupdf 退回 pdftotext；无 soffice 则交付文本级成果并如实标注 `rendered=false`，不假装成功 |

## 五、最小调用示例

```bash
# 1) 解析论文
python3 scripts/pdf_extract.py --pdf /input/paper.pdf --out /app/work/paper.json --assets-dir /app/work/assets
# 2) agent 依据 paper.json 写 /app/work/deck_spec.json（见 examples/deck_spec.example.json，示例）
# 3) 生成 PPTX
python3 scripts/build_pptx.py --spec /app/work/deck_spec.json --template /input/template.pptx \
  --assets-dir /app/work/assets --theme templates/fallback_theme.json --out /app/output/deck.pptx
# 4) 渲染 + QA
python3 scripts/render_qa.py --pptx /app/output/deck.pptx --out-dir /app/output --spec /app/work/deck_spec.json
# 5) 证据核验（引文逐字 + 数字有据）
python3 scripts/verify_evidence.py --paper /app/work/paper.json \
  --spec /app/work/deck_spec.json --out /app/work/verify_report.json
# 6) 组装
python3 scripts/assemble_result.py --case /input/case.json --spec /app/work/deck_spec.json \
  --paper /app/work/paper.json --pptx /app/output/deck.pptx --qa /app/output/qa_report.json --out-dir /app/output
```

`examples/deck_spec.example.json` 是**示意示例**（标明为示例），不冒充正式案例结果。

## 六、已知局限

- 图/表裁切依赖「图注所在页/上一页的最大位图」启发式；对多图同页、跨页大图、矢量图（非位图）可能漏配，需 agent 依据 `paper.json` 修正 `deck_spec` 的 `assets`。
- 表格暂从逐页文本提取，不做单元格级结构化；数值明确的表由 agent 填 `table.rows`。
- 标准库兜底 `pptx_minimal.py` 只做文本框/图片/备注，原生表格按文本行呈现、无母版占位符继承；只要沙箱有 python-pptx 就自动走完整路径。
- 版面复核以「文本越界 + 重开 PPTX 结构检查 + 讲稿隔离检查 + 逐页 PNG 人工/视觉复核」为主；像素级重叠检测有限。
- 需要 LibreOffice 才能渲染 PDF/PNG；没有它时交付文本级成果并如实标注。
