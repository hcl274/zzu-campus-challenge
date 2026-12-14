---
name: source-bound-slide-template
description: >-
  Use when an academic presentation must be migrated to a specified PPTX
  template with REAL master/layout/theme inheritance (never by pasting a
  screenshot background), while preserving scientific content and editability.
  Reads the target template's slide masters, layouts, placeholders, theme fonts
  and colors; extracts content from a paper and/or a starting deck; maps page
  roles (cover/toc/section/background/question/methods/results/comparison/
  discussion/conclusion/acknowledgement) to real layouts; rebuilds each slide
  with slides.add_slide(layout) and fills the actual placeholders; restores
  the layout's date/footer/slide-number placeholders (with a native
  a:fld type="slidenum" page-number field) that python-pptx drops; then
  verifies the slide->layout->master->theme OOXML relationships, checks
  number/unit/figure consistency (flagging output numbers not found verbatim
  in the source), renders PDF/PNG via LibreOffice, and writes per-page
  deviations + a type-preserving result.json. Runs offline with python-pptx,
  lxml, Pillow and LibreOffice.
---

# 学术 PPT 模板与格式适配 Skill（source-bound-slide-template）

把论文/已有演示稿迁移到指定 PPT 模板，做到**真实继承目标母版与版式**（而不是截图背景冒充），并保留科学内容、可编辑性与可复核证据。

## 执行协议（4 条，读完再动手）

1. **第 1 次响应**：抄录 `/input/case.json` 的 `output_contract` 全键与 `case_id`，并写 `/app/output/result.json` 骨架（case_id + 全键、空值、`status:"in_progress"`）；run 脚本本身也会先落骨架，之后任何一步失败都有可核验记录。
2. **一条命令**：直接跑 `python3 -m slidefit.run ...`，机械步骤全部由脚本完成；对账/增益/偏差等数据**一律从脚本生成的 JSON 文件复制，禁止手写重编**。
3. **熔断 48 请求 / 700 s**：超过立即停止可选步骤，直接交付现状并把未做项写进 `uncertainty`；剩余不足 180 s 时用 `--deadline-seconds $剩余秒数` 重跑。
4. 事实只来自 `/input` 与脚本产物；不编造数据、分数或软件状态。

## 运行时契约（平台）

- 输入：`/input/case.json`、`/input/task.md`，以及随案例提供的材料（目标模板 `.pptx/.potx`、论文 `.pdf/.md/.txt`、可选起始演示稿 `.pptx`、图表文件）。
- 工作区：`/app/work`（中间文件）；**不要改 `/input`**。
- 输出：`/app/output`（正式交付物）；**输出目录只放一个 pptx：`presentation.pptx`**（对照基线稿放在 `/app/work/baseline.pptx`，不进输出目录）。
- Skill 文件（`SKILL.md`、`slidefit/`、`checklist.md`）一起安装；在包含 `slidefit/` 的目录下运行命令。

## 依赖（先检查，缺了就装）

```bash
python3 -c "import pptx, lxml, PIL" 2>/dev/null || python3 -m pip install python-pptx lxml Pillow
command -v soffice || command -v libreoffice   # 渲染用；平台 office-renderer 工具等价
```

## 一条命令主流程

```bash
python3 -m slidefit.run --input /input --task /input/task.md \
    --work /app/work --out /app/output
```

自动发现 `/input` 下的模板/论文/起始稿；也可显式指定：

```bash
python3 -m slidefit.run --input /input --task /input/task.md \
    --work /app/work --out /app/output \
    --template /input/template.pptx --paper /input/paper.pdf --deck /input/start.pptx \
    --deadline-seconds 800   # 剩余墙钟预算（可选，越早传越好）
```

## 管线做了什么（9 步）

1. **解析目标模板** `slidefit/template.py`：读 `slideMaster`、`slideLayout`、`theme1.xml`（主题字体/配色）、页面尺寸、每个版式的占位符 `type/idx/几何`，产出 `template_catalog.json`。
2. **解析内容** `slidefit/content.py`：论文（标题/摘要/章节/图号/表号/数值/参考文献）+ 起始稿（每页标题/正文/图片/表格/备注），产出 `content_inventory.json`。
3. **角色识别与版式匹配** `slidefit/apply.py::plan_pages`：识别封面/目录/章节/背景/问题/方法/结果/对比/讨论/结论/致谢，映射到模板真实版式（封面→Title Slide，章节→Section Header，内容→Title and Content，对比→Two Content，致谢→Closing/结束），记录每页「源版式→目标版式」与匹配原因。
4. **内容迁移** `slidefit/apply.py::build_deck`：用 `slides.add_slide(layout)` 在**真实版式**上新建每页，填真实占位符（标题/正文），图片等比缩放进图表区，表格用原生表格，迁移备注；正文+图表并存时正文收窄到左 58%、图表放右侧，避免重叠。
5. **字体/溢出适配**：latin 用主题/默认 `Calibri`，EA 用 `Microsoft YaHei`（缺失回退 Noto Sans CJK SC）；估算行数后**有界缩字号**（正文≥12pt、标题≥20pt），不无限缩小，调整写入偏差记录。
6. **OOXML 级校验** `slidefit/verify.py`：解包逐页核查 `slide→slideLayout`、`slideLayout→slideMaster`、`slideMaster→theme` 关系、占位符 type/idx 是否在版式中声明、图片/图表关系目标是否存在。**基于真实文件结构，不是截图**。
7. **内容一致性** `slidefit/consistency.py`：比对迁移前后图号、数值+单位、参考文献是否缺失，输出缺失清单。
8. **渲染复核** `slidefit/render.py`：LibreOffice 导出 PDF + 逐页 PNG，记录页数与渲染消息。
9. **逐页对账 + 无模板基线量化增益** `slidefit/evidence.py` + `slidefit/baseline.py`：成品逐页 `format_fit` 对账表（主题字体/占位符几何/图片宽高比：模板值→实际值→一致）；同内容用默认模板重建**对照基线稿（`/app/work/baseline.pptx`，不进输出目录）**，五维对比算量化增益；预算不足时跳过并如实标注。

## 输出（都在 `/app/output`；唯一 pptx 是 presentation.pptx）

- `presentation.pptx`（真实继承母版/版式的可编辑文件）、`presentation.pdf`、`slide-*.png`
- `template_catalog.json`、`content_inventory.json`、`page_plan.json`
- `verification.json`（继承关系核查）、`consistency.json`（内容一致性）
- `audit_evidence.json`（逐页对账）、`gain.json`（五维量化增益）、`baseline_evidence.json`（基线稿对账）
- `deviations.json` / `deviations.md`（逐页偏差）、`page_evidence_mapping.json`（页级证据映射）
- `result.json`（`case_id` + 全部 `output_contract` 字段 + `status`/`sources`/`uncertainty`/`change_log` + `audit_evidence`/`fit_match_rate`/`gain`/`budget`）

## 真实母版继承的判据（重点）

判定是否「真实套用模板」只看 OOXML 事实，不看外观：

- 每页 `slideN.xml.rels` 有到 `slideLayoutN.xml` 的关系；
- 该 `slideLayoutN.xml.rels` 有到 `slideMaster1.xml` 的关系；
- 该 `slideMaster1.xml.rels` 有到 `theme/theme1.xml` 的关系；
- 页内占位符的 `type/idx` 能在对应版式中找到声明。

`verification.json` 的 `ok=true` 表示上面全部成立。**严禁用截图背景、贴图或"看起来像"来冒充继承。**

## 异常与降级

| 情况 | 处理 |
|---|---|
| 模板缺失 | 直接失败并写明（模板是继承前提），不生成伪模板 |
| 版式缺正文占位符 | 降级为文本框，写入 `degradations` |
| 图片文件缺失 | 跳过并写入 `degradations`，不静默丢弃 |
| 长标题/多行正文 | 有界缩字号；仍溢出则记录待人工复核 |
| 字体缺失 | EA 字体按回退链替换，写入 `font_changes` |
| 渲染失败 | `result.json` 标 `partial/failed`，保留已完成的 pptx 与原因 |
| 图号/数值缺失 | 记入 `consistency.json` 与 `uncertainty` |

## 已知限制

- 不重算统计与显著性；不重绘原始图表（仅等比缩放迁移）；不生成"伪母版"。
- 跨文件复制复杂对象（SmartArt、OLE 嵌入、音频）当前未迁移，遇到时明确记录限制，不静默丢失。
- 文本溢出是启发式估计，最终以渲染 PDF 目检为准（见 `checklist.md`）。
