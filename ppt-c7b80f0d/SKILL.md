---
name: paper-to-academic-ppt
description: >-
  把一篇真实科研论文转化为逻辑清晰、证据可追溯、符合给定模板、带演讲备注且可编辑可渲染复核的学术 PPT。
  在给定论文 PDF、模板 PPTX、听众/时长/页数约束下，提取研究主线，规划每页一个主主张，绑定论文页码/章节/图/表证据，
  生成可编辑 PPTX 与演讲备注，渲染 PDF/PNG 预览并做版面 QA，最终产出 result.json 与页级证据映射 evidence_map.json。
  适用于 Harbor 挑战 ppt-c7b80f0d 及同类「论文转学术汇报」任务。
---

# 论文转学术 PPT

把一篇论文变成「能讲、能核、能改」的学术 PPT：主线来自论文自身贡献，每一页可回溯到论文的图、表、章节或数据，成品在指定模板中可打开、放映、编辑，并保留真实渲染预览与证据映射。

## 一、运行时约定（先读，必须遵守）

- **输入**：`/input/case.json`（`case_id`、论文路径、模板路径、听众、时长、页数上限、`output_contract`）；`/input/task.md`；论文 PDF 与模板/附件按 case 提供。
- **工作目录** `/app/work`（`paper.json`、`deck_spec.json`、`assets/`、`run_log.md`）；**交付目录** `/app/output`（`deck.pptx`、`deck.pdf`、`preview_p*.png`、`evidence_map.json`、`qa_report.json`、`result.json`）。
- **预算**：≤64 次模型请求、≤900 秒、单次 ≤16384 tokens（含推理）。**先产出「诚实的最小可用交付」，再逐步精修**。
- **事实依据是实际输入文件与原文**；不依据错误领域标签补造；无法可靠提取的内容明确标记，不补造。
- **`status` 合法取值以 `output_contract` 的 enum 为准**，不要写死；`result.json` 逐字回填契约全部字段（原名、非 null）。

## 二、质量硬约束（回放评分最重，每页自查）

1. **主线 = 论文自身贡献**：优先取「提出 / 构建 / 验证 / 旨在 / 通过…方法」的贡献句，**不按段落顺序切页**；带「研究表明 / ［数字］角标 / 局限性 / 注册号 / 伦理」的句子不是贡献句。结论页取论文自己的「结论 / 小结 / 总结与展望」章节，无独立小结才回退讨论末段。
2. **一页一主张**：`title` 用结论式（强度不超过原文证据），支撑细节进 `bullets`（一般 3–5 条），不用「Results (continued)」这类空标题。
3. **证据可回溯**：每页每个数字 / 图表 / 结论都能回到具体 `page`/`section`/`figure`/`table`/`quote`/块锚点。
4. **本文 vs 前人严格区分**：引用 baseline / 已有方法 / 他人数值要标 `attribution=prior_work`，不能当成本文结果；示意图不得承载实验数据。
5. **诚实降级**：材料缺失 / 无法判断 / 运行失败分别写 `blocked` / `partial` / 明确不确定性，**绝不谎报 `complete`**。

## 三、执行流程

### 阶段 0 — 读题与环境自检

1. 读 `/input/case.json` 与 `/input/task.md`，记下：论文路径、模板路径、听众、时长、页数上限、`output_contract` 字段名。
2. 读 `/skills/weekly-skill/environment/resources.yaml`（若存在），确认沙箱实际有哪些库/工具。
3. 定位论文与模板（可用 `find /input -maxdepth 3`）。
4. 自检依赖，缺什么如实记入 `run_log.md`：`python3 -c "import pptx, pymupdf"`、`soffice --version`、`pdftotext -v`。
5. **先落 `result.json` 骨架**（`case_id` + 契约字段名 + 诚实 `status` 初值），随后逐步回填，中途中断也有可交付状态。
6. 用一句话写下本次汇报的**主线**（问题 → 方法 → 证据 → 贡献 → 限制）。

### 阶段 1 — 解析论文

```bash
python3 scripts/pdf_extract.py --pdf <论文.pdf> --out /app/work/paper.json --assets-dir /app/work/assets
```

得到 `paper.json`（`meta`/`sections`/`figures`/`tables`/`equations`/`references`/`pages` 逐页文本）与裁好的 `assets/Fig_*.png`。图/表编号以原文为准，不重编号。加密或损坏 PDF 脚本会报 `encrypted`/`unparseable`，此时诚实记 `blocked`，不伪造。

### 阶段 2 — 提取主线（agent 推理，读原文）

从 `paper.json` 与原文提取八要素：**背景 / 核心问题 / 已有研究不足 / 方法 / 关键结果 / 主要贡献 / 局限性 / 结论**。记录关键数字的**数值、单位、条件、样本量、效应方向**；不确定处标注，不脑补。写成 `run_log.md` 证据清单（每条带 page/section）。

### 阶段 3 — 页级规划 → `work/deck_spec.json`

按 `schema/deck_spec.schema.json` 生成 `deck_spec.json`，按「研究问题 → 方法与证据 → 贡献 → 限制」组织叙事。每页字段：

- `role`（title/section/content/figure/table/closing）、`title`（结论式）、`claim`（本页唯一主主张）。
- `bullets`（短语化，3–5 条）、`assets`（`ref` 用原文编号、`file` 指 `work/assets/`）、`table`（数值明确用原生表格，不截图冒充）。
- `evidence[]`：每条给 `id`、`claim`、`strength`、`confidence`、`source{page,section,figure,table,equation,quote,anchor}`（`anchor` 是块锚点 `p05-b012`）。**图/表编号必须能在 `paper.json` 验证**；验证不了就降 `confidence`、写进 `uncertainty` 或换可验证来源。
- **归属标注**：`evidence`/`bullets`/`assets` 都要带 `attribution`（`this_paper|prior_work|shared_background|limitation`）；引用 baseline/已有方法/他人数值标 `prior_work`。图件标 `visual_kind`（`empirical_data`/`schematic_diagram`/`architecture_workflow`），示意图不得承载实验数据。
- `notes`（`spoken` 口头解释不重复页面、`transition`、`qna`、`backup_evidence`）、`duration_sec`（总时长≈`duration_min`，页数≤`max_slides`）、`uncertainty`（无法可靠映射时明确写出）。

**主张强度校准**（`strength` 取值）：`stated`（原文明示结论）/ `correlational`（只报告相关）/ `causal`（有因果证据）/ `review`（综述/他人结论）/ `hypothetical`（猜测）。标题与 `claim` 措辞必须与 `strength` 一致：原文说「相关」就不能写「导致」。

**起始 deck 原位编辑**（`meta.mode="edit"`，固定案例之一，题目可能给「已有起始 deck 需改写/适配」）：先 `python3 scripts/inspect_deck.py --pptx <起始deck.pptx> --out /app/work/starting_pages.json` 速览；再对每个原始页**恰好归类一次**——保留（`existing + preserved:true`）/ 改写（`existing + target` 或 `text_edits`/`table_edits`）/ 删除（写进 `meta.drop_slides`，1-based 页号）/ 新增（不给 `existing`）。**输出顺序 = 叙事顺序，不是原稿顺序**。脚本会校验全映射并核验未点名页，漏映射/误删会报错。

### 阶段 4 — 生成可编辑 PPTX

```bash
python3 scripts/build_pptx.py --spec /app/work/deck_spec.json \
  --template <模板.pptx> --assets-dir /app/work/assets \
  --theme templates/fallback_theme.json --out /app/output/deck.pptx
```

脚本复用模板的页面尺寸/母版/版式/占位符/配色/页脚，探测并沿用模板主题字体与强调色；每个元素是**原生可编辑对象**（run/图片/原生表格），**禁止整页图片冒充可编辑页**；中文/英文分别设 `a:latin`/`a:ea`。`meta.mode`：`replace`（默认重建）/`append`（保留原页追加）/`edit`（`--template` 指起始 deck 原位改写）。python-pptx 缺失时自动回退标准库 OOXML 兜底；`deck.build.json` 有 warning 要处理或说明。

### 阶段 5 — 渲染与版面复核（循环迭代）

```bash
python3 scripts/render_qa.py --pptx /app/output/deck.pptx --out-dir /app/output \
  --spec /app/work/deck_spec.json --template <模板.pptx>
```

脚本产 `deck.pdf`/`preview_p*.png`/`contact_sheet.png`（全册一图巡检，省模型请求）/`qa_report.json`，并检查：文本越界 / 标题缺失 / 页数不符 / 讲稿隔离 / 空页 / 丢字 / 字体替换 / 模板 fit_audit / gate K 交付复检。发现 fail 项 → 改 `deck_spec.json` → 重跑阶段 4–5，直到可接受或把残余项记为已知限制。无渲染器时如实 `rendered=false`，不谎报。

### 阶段 5.5 — 证据核验

```bash
python3 scripts/verify_evidence.py --paper /app/work/paper.json \
  --spec /app/work/deck_spec.json --out /app/work/verify_report.json \
  --task /input/task.md --case /input/case.json \
  --starting-deck <起始deck.pptx 若 mode=edit>
```

脚本逐页检查：引文逐字 / 数字+单位有据（整 token，防 9% 误配 19%）/ 悬空引用 / 无证据页 / 密度 / 示意图冒充数据 / 讲稿复制 / 前人工作归属 / 强度膨胀 / 页数超限；外加**起始稿关键 token 保全**（mode=edit 时原稿的图/表/公式编号与数字+单位不得丢失）与**题面必讲点审计**（task.md 的「必须/要求/需要」句与 case.json 时长预算是否被满足）。每个 issue 带 `severity`：**只修 `fail` 级**，`review` 级记入 `uncertainty`，不要为措辞判断空转。

**增益自证**（可选，建议跑一次）：`python3 scripts/gain_check.py --out /app/work/gain_report.json`（8 类缺陷拦截 + naive 基线 A/B，不编造平台分数）。

### 阶段 6 — 组装最终交付

```bash
python3 scripts/assemble_result.py --case /input/case.json \
  --spec /app/work/deck_spec.json --paper /app/work/paper.json \
  --pptx /app/output/deck.pptx --qa /app/output/qa_report.json \
  --verify /app/work/verify_report.json --build /app/work/deck.build.json \
  --out-dir /app/output
```

产出自包含的 `result.json`（契约字段逐字回填、主题字段内联内容、`status` 诚实归一化：`rendered==True 且 issue_count==0` 才是 `complete`；`compliance_checks.hashes` 绑定 deck_spec/pptx/pdf/verify 的 sha256，证明「计划=成品」）与 `evidence_map.json`（三态 + 锚点 + `quote_verified` + `locator_rate`）、`content_map.json`、`render_and_version_log.json`。

## 四、预算熔断与降级链（顺序执行，逐级保底）

预算（≤64 请求 / ≤900 秒 / 单次 ≤16384 tokens）是硬约束。**模型只产出紧凑的 `deck_spec.json`，`pptx`/`result`/`evidence_map` 一律由脚本机械生成（严禁手写 result.json）**。越逼近阈值越先保「诚实的最小可用交付」，降级顺序：

1. **全路径**：解析 → 主线 → 规划 → 生成 → 渲染 QA → 证据核验 → 增益自证 → 组装。
2. **时间/请求紧张**：先跳过 `gain_check.py`，再跳过逐页视觉复核的反复迭代，保留确定性的 verify + render QA。
3. **无 soffice/WPS**：跳过渲染，交付文本级成果，`rendered=false`，不谎报（WPS `kwpsconvert` 可用时优先）。
4. **无 pymupdf**：pdf_extract 退回 `pdftotext`/`pdftoppm`；渲染 QA 的越界/丢字/空页检查降级为「未检查」。
5. **无 python-pptx**：build_pptx 用标准库 OOXML 兜底，`deck.build.json` 记 `stdlib-fallback`。
6. **单次超长**：拆成多段叙事，逐段写 `deck_spec.json`；先落 `result.json` 骨架再回填。
7. **材料缺失**：图/表/公式标 `blocked` 或降 `confidence`，写 `uncertainty`，不补造。

## 五、异常处理

| 情况 | 处置 |
|---|---|
| PDF 加密/无法解析 | `pdf_extract` 报 `encrypted`/`unparseable` → `status=blocked`，记录原因，不伪造 |
| 扫描件/无文本层 | 报 `scanned_or_no_text_layer`+`needs_ocr`；无 OCR 工具则 `status=blocked/partial` 并说明，不补造文本 |
| 图件裁切失败 | 脚本自动整页渲染 `Fig_N_page.png` 兜底，页面用文字+整页引用，标注来源 |
| 公式为图片 | 引用编号与页码，不手抄公式 |
| 模板占位符不足 | 文本框回退，记录并尽量保留母版/配色 |
| 手工排版型模板（装饰画在具体页上） | `mode=edit` 保留原页克隆套版；无法套版时诚实降级 `partial` |
| 字体缺失 | fallback 主题字体，渲染 QA 记录替换 |
| 长标题/宽表格 | 标题自动缩号；表格溢出由渲染 QA 发现后拆分/精简 |
| 页数超限 | `slide_limit` 门拦下后合并支撑页、只留主线必需页 |
| 依赖缺失 | pptx 标准库兜底；pymupdf 退 pdftotext；渲染 WPS→soffice，均无则 `rendered=false` 如实标注 |

## 六、最小调用示例

```bash
# 1) 解析论文
python3 scripts/pdf_extract.py --pdf /input/paper.pdf --out /app/work/paper.json --assets-dir /app/work/assets
# 2) agent 写 /app/work/deck_spec.json（见 examples/deck_spec.example.json，示例）
# 2b) 起始 deck 案例：先速览
python3 scripts/inspect_deck.py --pptx /input/starting_deck.pptx --out /app/work/starting_pages.json
# 3) 生成 PPTX
python3 scripts/build_pptx.py --spec /app/work/deck_spec.json --template /input/template.pptx \
  --assets-dir /app/work/assets --theme templates/fallback_theme.json --out /app/output/deck.pptx
# 4) 渲染 + QA
python3 scripts/render_qa.py --pptx /app/output/deck.pptx --out-dir /app/output \
  --spec /app/work/deck_spec.json --template /input/template.pptx
# 5) 证据核验（含题面必讲点 + 起始稿 key-token 保全）
python3 scripts/verify_evidence.py --paper /app/work/paper.json \
  --spec /app/work/deck_spec.json --out /app/work/verify_report.json \
  --task /input/task.md --case /input/case.json \
  --starting-deck /input/starting_deck.pptx
# 5b) 增益自证（可选）
python3 scripts/gain_check.py --out /app/work/gain_report.json
# 6) 组装
python3 scripts/assemble_result.py --case /input/case.json --spec /app/work/deck_spec.json \
  --paper /app/work/paper.json --pptx /app/output/deck.pptx --qa /app/output/qa_report.json \
  --verify /app/work/verify_report.json --build /app/work/deck.build.json --out-dir /app/output
```

`examples/deck_spec.example.json` 是**示意示例**（标明为示例），不冒充正式案例结果。

## 七、已知局限

- 图/表裁切依赖「图注所在页/上一页最大位图」启发式；多图同页、跨页大图、矢量图可能漏配，需 agent 依据 `paper.json` 修正 `assets`（裁切失败已整页渲染兜底）。
- 表格从逐页文本提取、不做单元格级结构化；数值明确的表由 agent 填 `table.rows`。
- `mode=edit` 的 `_find_shape` 按占位符 idx/type 或形状名定位；大量非占位符自由文本框需用 `text_edits` 形状名显式定位。
- 版面复核以「越界+丢字+字体替换+空白页+模板 fit_audit+讲稿隔离+gate K+逐页 PNG 复核」为主，像素级重叠检测有限。
