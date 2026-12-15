# 异常处理、依赖回退与已知局限

## 1. 异常矩阵

| 情况 | 识别方式 | 处置 | 对状态的影响 |
|---|---|---|---|
| PDF 加密 | `paper.json.error == "encrypted"` | 记录原因，不伪造正文 | 无 deck → `blocked` |
| PDF 损坏/截断 | `error == "unparseable"`（0 页或 xref 坏） | 同上 | `blocked` |
| 扫描件/无文本层 | `needs_ocr=true` + `scanned_or_no_text_layer` | 有 OCR 工具则 OCR 后重解析；无则只交付可读部分 | 无正文 → `blocked`；部分可读 → `partial` |
| 图表裁切失败 | `paper.json.warnings` 或 assets 缺文件 | 脚本整页渲染 `Fig_N_page.png` 兜底，页面用文字 + 整页引用 | 不影响（记 warning） |
| 公式为图片 | `equations[].file` 存在但无文本 | 引用编号与页码，不手抄公式 | 不影响 |
| 模板占位符不足 | `deck.build.json.warnings` | 文本框回退，保留母版/配色，记录 | `review` 级 |
| 模板是手工排版型（装饰在具体页上） | `inspect_deck.py` 看到无占位符 | 用 `mode=edit` 克隆原页套版；无法套版则降级 | `partial` |
| 字体缺失 | `qa_report.font_substitutions` | 用模板兼容字体（Noto Sans CJK 等），记替换 | warning，不降级 |
| 长标题/宽表格 | `overflow` / `text_to_review` | 标题自动缩号；表格拆分或精简 | 修到 `fail_count==0` |
| 页数超限 | `slide_limit`（verify）/`slide_count`（qa） | 合并支撑页，只留主线必需页 | 修到通过 |
| 无 soffice/WPS | `qa_report.rendered == false` | 交付文本级成果，`export_render=unverified` | 不高于 `partial` |
| 无 PyMuPDF | `paper.json.warnings` 含 fallback；`qa_report` 有 `unchecked` | `pdftotext`/`pdftoppm` 兜底；越界/丢字记「未检查」 | `unchecked` 是 warning，但**不能当通过** |
| 无 python-pptx | `deck.build.json` 记 `stdlib-fallback` | `pptx_minimal.py` 生成合法 OOXML | 不影响（记录） |
| 预算将尽 | 剩余请求/时间 | 跳过 gain_check 与反复视觉迭代，保留 verify + render + 组装 | 保持诚实状态 |

## 2. 依赖与回退链

| 能力 | 首选 | 回退 | 都没有时 |
|---|---|---|---|
| PDF 文本/图注/块锚点 | PyMuPDF | `pdftotext -layout` + `pdftoppm` | 只能用随附文本/侧车文件，否则 `blocked` |
| PPTX 生成 | python-pptx | 标准库 OOXML（`pptx_minimal.py`） | 无法生成 → `failed` |
| PPTX → PDF | WPS `kwpsconvert` | LibreOffice `soffice --headless` | `rendered=false`，状态 ≤ `partial` |
| PDF → PNG | PyMuPDF | `pdftoppm -png -r 150` | 无预览，状态 ≤ `partial` |
| 中文字体 | 模板主题字体 | `fc-match` 找到的 Noto CJK | 记录替换（warning） |

**不新增运行时硬依赖**：所有第三方库都有标准库或 CLI 回退，缺库只降级不崩溃。

## 3. 预算熔断（64 请求 / 900 秒 / 单次 16384 tokens）

1. 请求 1–3：读题、写 `result.json` 骨架、解析论文。
2. 请求 4–10：写主线与 `deck_spec.json`（可分 2–3 段写）。
3. 请求 11–20：生成 + 渲染 + 读 `contact_sheet.png` 巡检。
4. 请求 21–40：按 `fail` 级问题定向修改，重跑 4–6 步。
5. 请求 41–55：证据核验、增益自证（可选）、组装。
6. **超过 600 秒**：停止内容修改，只做 `assemble_result.py`，保证 `result.json` 反映真实状态。

## 4. 已知局限（必须写进 `uncertainty`）

- 图表裁切是启发式（图注所在页/上一页最大位图）：多图同页、跨页大图、矢量图可能漏配；裁切失败会整页渲染兜底，但整页图不是精确图块。
- 表格不做单元格级结构化：数值明确的表需要 agent 填 `table.rows`（原生表格），否则只能引用整页。
- 块锚点依赖 PyMuPDF 的文本块划分；`pdftotext` 兜底时没有块锚点，只能页级定位。
- 版面复核是「越界 + 丢字 + 字体替换 + 空白页 + 模板 fit_audit + 讲稿隔离 + 逐页 PNG」，像素级重叠/遮挡检测有限，需 agent 看 `contact_sheet.png`。
- 编辑模式的形状定位按占位符 idx/type 或形状名；大量自由文本框需 `text_edits` 显式指定。
- 增益自证是本地同输入对照，**不是**平台基准分；平台白板与基础 Agent 结果对 Skill 不可见。

## 5. 复现与回归（开发用，不随 Skill 提交）

```bash
python3 tests/make_synthetic_case.py --out /tmp/syn-case     # 生成合成论文/模板/case
python3 tests/run_e2e.py --skill . --case /tmp/syn-case       # 端到端跑完整链路
python3 scripts/gain_check.py --out /tmp/gain.json             # 合成缺陷种植自检
```

`tests/` 只用于开发回归，提交包（`submission/`）不含测试与夹具。
