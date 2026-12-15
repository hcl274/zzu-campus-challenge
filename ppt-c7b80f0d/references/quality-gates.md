# 质量闸门（`verify_evidence.py` + `render_qa.py`）

每个闸门都有稳定 `type` 与 `severity`。**只有 `severity=fail` 会阻断完成态**；`review` 级写进 `result.json.warnings` / `uncertainty`，供人工复核。

## A. 证据闸门（`verify_evidence.py`）

| type | severity | 检查什么 | 怎么修 |
|---|---|---|---|
| `unverified_quote` | fail | `source.quote` 必须在引用页（±1 页）逐字出现（去连字符、空白归一） | 重新抄原句，或改页码/换可核验来源 |
| `numeric_unbacked` | fail | 页面数字+单位必须出现在同页引文里（整 token 匹配，`9%` 不会匹配 `19%`） | 补一条含该数字的 evidence quote，或删掉这个数字 |
| `numeric_unverified_span` | review | 数字在**引用页正文**里出现，但不在引文跨度内 | 建议扩大 quote，或接受（数字真实存在） |
| `dangling_ref` | fail | `figure/table/equation` 编号在论文中不存在（且页文本也没有） | 改成论文真实编号，或删掉引用 |
| `ref_unverified` | review | 论文索引没有图/表清单（pdftotext 兜底），无法确认 | 人工核对原文图号；不阻断 |
| `no_evidence` | fail | 有内容但无 evidence 也无 assets | 补 evidence 或 assets |
| `density` | fail | bullets > 7 或可见字符 > 720 | 拆页或删要点（转进备注） |
| `empty_slide` | fail | 无标题/claim/bullets/图/表 | 补内容或删页 |
| `empty_claim` | review | 内容页既无 `claim` 又是通用标题（`Results`/`方法`） | 写结论式标题或补 `claim` |
| `schematic_as_data` | fail | 只有示意图的页面却陈述定量结果 | 换成真实数据图，或删掉定量表述 |
| `missing_role` | fail | 论文必需的叙事角色没有对应页（问题/方法/结果/局限/结论） | 补页；若论文确实没有该部分，写 `meta.narrative.omitted_sections` |
| `narrative_order` | review | 角色顺序颠倒（如结论在结果前） | 调整页序，或确认是有意设计 |
| `figure_coverage` | review | 论文有图但没有任何页面引用 | 建议加一张图页 |
| `notes_copy_body` | review | 讲稿前 60 字与页面正文重复 | 重写 `spoken`：讲页面没说的 |
| `prior_work_unattributed` | review | 带 baseline/已有研究字样的数字句未标 `prior_work` | 加 `attribution=prior_work` |
| `strength_inflated` | review | `correlational` 证据的标题用了因果动词 | 改成「相关/伴随」措辞 |
| `slide_limit` | fail | 页数超过 `meta.max_slides` | 合并支撑页，只留主线必需页 |
| `required_content` | fail | 时长偏差 >25%，或页数超过 task 上限 | 调整 `duration_sec` / 页数 |
| `requirement_unverified` | review | task.md 的自由文本要求关键词未命中 | 人工确认是否覆盖 |
| `key_token_lost` | fail | 编辑模式：起始稿的图号/数字+单位丢失 | 补回原稿关键 token |

`verify_report.json` 还带：

- `gates[]`：按闸门家族聚合的 `pass|review|fail`，一眼看出哪类检查失败。
- `narrative_coverage`：`required_roles` / `present_roles` / `missing_roles` / 每页 `role_basis`（角色是怎么判定的）/ `section_coverage`（论文每章节被哪些页覆盖）/ `declared_omissions`。
- `refs_text_verified`：靠页文本核验通过的图表引用（索引缺失时的弱证据）。
- `task_requirements`：从 task.md + case.json 抽出的要求清单。

## B. 版面闸门（`render_qa.py`）

| type | severity | 含义 |
|---|---|---|
| `render_failed` | fail | 渲染器失败，无 PDF/PNG |
| `overflow` | fail | 文本块超出页面边界 |
| `blank_page` | fail | 渲染页无文字无图片 |
| `slide_count` | fail | PPTX 页数 ≠ spec 页数 |
| `no_title` | fail | spec 标题在成品页上找不到 |
| `bullet_missing` | fail | 计划的首条要点没落到页面上（gate K：交付复检） |
| `notes_leaked` | fail | 讲稿正文出现在页面上（讲稿必须在 notesSlide） |
| `empty_notes` / `no_notes_slide` | fail | spec 有备注但成品没有 notesSlide |
| `template_size_mismatch` | fail | 成品页尺寸与模板不一致 |
| `text_to_review` | review | 计划文字没出现在 PDF 文本层（可能被替换字形/裁切） |
| `font_substitutions` | review | 模板主题字体在 `fc-list` 里找不到（有兼容替代则不报） |
| `unchecked` | review | 缺 PyMuPDF，越界/丢字检查未执行（**不是通过**） |
| `no_body_layout` / `layout_fraction_low` / `theme_font_mismatch` | review | 模板贴合度提示 |

## C. 结果组装时的检查清单（`compliance_checks.checklist`）

`assemble_result.py` 会输出逐项 `pass|fail|unverified` 的清单，每项对应一个评分要素：

| id | 评分要素 | 数据来源 |
|---|---|---|
| `paper_readable` | 主线来源可信 | `paper.json` 无 error |
| `editable_deck` | 可编辑交付物 | `deck.pptx` 存在且非空 |
| `export_render` | 导出渲染 | `qa.rendered` + PDF/PNG |
| `contract_fields` | 可核验性 | 契约字段全回填 |
| `evidence_verification` | 图表引用/证据 | `verify_report` fail 级 |
| `layout_qa` | 模板约束/版面 | `qa_report` fail 级 |
| `narrative_roles` | 论文主线必需页 | `narrative_coverage.missing_roles` |
| `page_structure` | 页结构/密度 | density/empty/slide_limit |
| `figure_table_refs` | 图表引用 | dangling_ref |
| `speaker_notes` | 讲解逻辑 | notes 相关 fail |

## D. 增益自证（`gain_check.py`）

两种模式，都是**自测对照**，不是平台分数：

1. **合成缺陷种植**（默认）：8 类缺陷（编造数字、悬空引用、密度、无证据、讲稿复制、页数超限、契约缺字段、示意图当数据）→ 基线拦截 0 vs Skill 8/8；干净夹具必须 0 个 fail 级误报。
2. **同输入 in-run A/B**（`--paper/--spec`）：用 case 自己的 `paper.json` 生成「段落贴页式」naive deck，与 agent 的 `deck_spec` 用**同一组检测器**打分，输出 8 项指标对照（证据覆盖、主张覆盖、备注覆盖、locator_rate、角色覆盖、已核验引文、fail 数、review 数）与 `metrics_improved`。`--render-ab` 另外渲染两边的首页并拼成 `ab_side_by_side.png`。

报告里必须保留 `honesty` 字段：这是本地自测，不是平台白板或基准分。
