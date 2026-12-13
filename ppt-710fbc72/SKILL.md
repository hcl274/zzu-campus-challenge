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

## 执行预算协议（先读，机器人控预算）

每题预算 **64 个模型请求 / 900 s**。本 Skill 只需 **1 次工具调用**即可完成全部机械步骤；模型请求只用来读取与判断结果，绝不用来干排版。守则：

1. **第 0 响应（自检先行，10 秒内）**：先跑 `python3 slidefit/selfcheck.py` 确认提交包完整、python-pptx/lxml/Renderer 在位；不完整就立刻如实报 blocked 并写进 result.json（绝不静默换一条"假继承"实现路径）。
2. **第 1 次响应**：直接发出 `python3 -m slidefit.run ...`（一条命令），并在这条响应里抄录 `/input/case.json` 的 `output_contract` 全键（之后骨架必须逐键回填）。
3. **第 2 次响应**：run 结束后立刻在 `/app/output/result.json` 确认骨架已落盘（脚本**先写骨架再干重活**，依赖缺失/超时/崩溃也留下 `status:blocked/partial` 的可核验记录）；后续任何补充只改字段值，不再重建骨架。
4. **熔断线 48 请求 / 700 s**：超过立即停止所有可选步骤（改讲稿、逐页人工复核），直接交付现状并把未做项写进 `uncertainty`。交付永远优先于完美。
5. **剩余不足 180 s**：用 `--deadline-seconds $剩余秒数` 重跑（或第一次就传），管线会自动跳过 PNG/基线构建等非必需步骤，保证 `result.json` 与 `presentation.pptx` 落盘。
6. 预算评估口径：`result.json` 的 `budget` 字段有实际耗时；`gain` 字段给出模板贴合增益，可以直接引用进最终说明，不必再让模型自己算。

## 运行时契约（平台）

- 输入：`/input/case.json`、`/input/task.md`，以及随案例提供的材料（目标模板 `.pptx/.potx`、论文 `.pdf/.md/.txt`、可选起始演示稿 `.pptx`、图表文件）。
- 工作区：`/app/work`（中间文件）；**不要改 `/input`**。
- 输出：`/app/output`（正式交付物）。
- Skill 文件（`SKILL.md`、`slidefit/`、`checklist.md`）一起安装；在包含 `slidefit/` 的目录下运行命令。
- 事实只来自 `/input` 下真实文件；不编造数据、分数或软件状态。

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

## 管线做了什么（13 步）

1. **解析目标模板** `slidefit/template.py`：读 `slideMaster`、`slideLayout`、`theme1.xml`（主题字体 latin/ea/cs × major/minor、配色、指纹）、页面尺寸、每个版式的占位符 `type/idx/几何`，产出 `template_catalog.json`。
2. **解析内容** `slidefit/content.py`：论文（标题/摘要/章节/图号/表号/数值/参考文献）+ 起始稿（每页标题/正文/图片/表格/备注），产出 `content_inventory.json`。
3. **角色识别与版式匹配** `slidefit/apply.py::plan_pages`：识别封面/目录/章节/背景/问题/方法/结果/对比/讨论/结论/致谢，映射到模板真实版式，记录每页「源→目标版式」与匹配原因。
4. **内容迁移** `slidefit/apply.py::build_deck`：用 `slides.add_slide(layout)` 在**真实版式**上新建每页，填真实占位符（标题/正文），图片等比缩放进图表区，表格用原生表格，迁移备注；恢复页脚/日期/native 页码（`a:fld slidenum`）；正文+图表并存时正文收窄到左 58%、图表放右侧。
5. **字体/溢出适配**：主题 latin/ea/cs 三族 + 回退链；估算行数后**有界缩字号**（正文≥12pt、标题≥20pt），地板仍溢出就**把尾部要点移入备注**并记录，不无限缩小。
6. **OOXML 级校验** `slidefit/verify.py`：逐页核查 `slide→slideLayout→slideMaster→theme` 关系链、占位符 type/idx 声明、媒体关系、native 页码域、theme 指纹。
7. **内容一致性 + 数字门禁** `slidefit/consistency.py`：图号/数值+单位迁移核对；**逐字数字门禁**（输出数字必须逐一在来源出现），四态 `pass / warn_not_found / skipped_no_evidence`。
8. **逐页格式对账** `slidefit/evidence.py`：每页 `format_fit` 表（主题字体/占位符几何/图片宽高比：模板值 → 实际值 → 是否一致）、继承链、`effective_level` 四层、几何审计、页内复杂对象计数，产出 `audit_evidence.json` 与 `fit_match_rate`。
9. **无模板基线对照** `slidefit/baseline.py`：同内容用"没加载 Skill"的默认模板重建一份 `baseline.pptx`，五维对比算量化增益（贴合率基线→成品、改版页数、需人工修正页数、数字溯源率、渲染完整性），产出 `gain.json`。
10. **object 级迁移** `slidefit/migrate.py`（B1，保守路由）：起始稿页含原生图表/组合/连接线/OLE/≥3 图时，以 XML 子树 + 完整 part 关系树确定性克隆进真实版式页（media/chart/style/colors/themeOverride/xlsx/OLE 部件逐一克隆并重映射 r:id，cNvPr 两遍重编号 + 连接线端点重写/剔除，SmartArt 跳过并如实披露）；**图片不进克隆**——改由第 4 步的受控等比网格重排，克隆只接管不可重建的原生对象，避免把源坐标系凌乱布局整体搬进模板；4:3→16:9 对克隆体整页**等比**缩放 + 居中 letterbox（不非等比拉伸）；成品逐页 object 审计（悬空 r: 引用、cNvPr 重复、chart 内部引用）写入 `object_audit.json`。
11. **stencil 分流** `slidefit/stencil.py`（B2，保守路由）：版式有占位符走真实占位符路线；设计全在模板示例页的"手工排版型"模板，**仅封面/章节/封底/致谢/目录等非内容角色**走"克隆示例页形状树 + 按字号排序置换标题/正文 + 保留全部装饰"（页面仍真实绑定该版式）；**内容页一律占位符/文本框兜底，内容完整优先于版式克隆**。模板自带示例页只剥离"纯设计页"（其版式无内容占位符）；绑定内容版式的模板自带页保留。所有分流决策记入 `degrade_chain`。
12. **渲染复核** `slidefit/render.py`：LibreOffice 导出 PDF + 逐页 PNG；**可见文本审计**（pdftotext 核对标题/正文真的渲染出来）+ **pdffonts 字体替换审计**（声明 vs 实际内嵌，如实记录）。
13. **result.json（先骨架后成品）**：run() 启动即落 `status:"in_progress"` 骨架（抄录 `case_id` + `output_contract` 全键类型占位）；成品阶段回填 `outputs/case_id/status/sources/uncertainty/change_log` + audit_evidence/fit_match_rate/gain/render_audit/budget + `object_migration` + `degrade_chain`（每条分流/回退决策）+ `selfcheck`（引擎在位自证）。

## 输出（都在 `/app/output`）

- `presentation.pptx`（真实继承母版/版式的可编辑文件）、`presentation.pdf`、`slide-*.png`
- `template_catalog.json`（含 hand_layouts/stencil_for 分析）、`content_inventory.json`（含每页 complex_objects）、`page_plan.json`
- `verification.json`（继承关系核查）、`consistency.json`（内容一致性 + 数字门禁）
- `audit_evidence.json`（逐页对账）、`object_audit.json`（object 审计）、`gain.json`（五维量化增益）、`baseline.pptx` + `baseline_evidence.json`（无模板基线对照）
- `deviations.json` / `deviations.md`（逐页偏差 + object_migration/stencil 报告）、`page_evidence_mapping.json`（页级证据映射）
- `result.json`（`case_id` + 全部 `output_contract` 字段 + `status`/`sources`/`uncertainty`/`change_log` + `gain`/`render_audit`/`object_migration`/`budget`）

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
| 依赖/模块缺失 | `selfcheck.py` 早报 blocked；run() 也先落骨架，缺失时 result.json 以 blocked 收尾（不静默换实现路径） |
| 模板缺失 | 直接失败并写明（模板是继承前提），不生成伪模板 |
| 版式缺正文占位符 | 手工排版型模板、且页面属封面/章节/封底/致谢/目录等非内容角色时才走 stencil 分流；内容页与其余情况降级文本框并写 `degradations` |
| 图片文件缺失 | 跳过并写入 `degradations`，不静默丢弃 |
| 长标题/多行正文 | 有界缩字号；仍溢出则记录待人工复核 |
| 字体缺失 | EA 字体按回退链替换，写入 `font_changes` |
| object 级迁移失败/部分跳过 | 单对象失败不影响整页；图片本就不进克隆（受控网格重排）；其余在 `object_migration` 报告中如实记录 |
| 渲染失败 | `result.json` 标 `partial/failed`，保留已完成的 pptx 与原因 |
| 图号/数值缺失 | 记入 `consistency.json` 与 `uncertainty` |

## 已知限制

- 不重算统计与显著性；不重绘原始图表（原样迁移，数据逐值保真）；不生成"伪母版"。
- SmartArt（dgm 部件）当前不迁移，记录"如实披露"并保留文字等价页；OLE 嵌入部件随 object 级迁移克隆。
- 4:3→16:9 的 object 级迁移为整页等比缩放 + 居中留边（不做非等比拉伸）。
- 文本溢出是启发式估计，最终以渲染 PDF 目检为准（见 `checklist.md`）。
