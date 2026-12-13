# 评分维度 → 仓库真实产物/检查项映射（rubric-mapping）

> 右栏只写本仓库中通过读文件可确认存在的东西；路径均相对 `ppt-6ad93034/`。
> 不确定处显式标注「需确认」，不假装存在。
>
> 用途：写 `SUBMISSION.md`「好作品/好效果」或评审自述时，逐条引用本表右栏，确保每句自述都能
> 落到真实文件/字段，避免「文字自述不能替代运行证据」的失分点。

## 实际效果（40 分）

| 评分点 | 仓库真实产物 / 检查项 | 如何支撑 |
|---|---|---|
| 任务完成度 15（页数/页序/每页叙事角色/演讲备注/导出件齐备） | `scripts/deck.py build --work` 产物 `build_report.json` 的 `slide_count`、`changes[]`（`op=="add_slide"` 带 `role`/`evidence`）；`scripts/deck.py inspect --json` 的 `slide_count`、`slides[].notes/layout` | 页数/页序/角色/备注可机器复核 |
| 任务完成度 15（页数约束来源） | `fixtures/caseA/task.md`（“页数：6-10 页”）、`fixtures/caseA/case.json` | 约束文本，供核对 |
| 任务完成度 15（每页叙事角色规则） | `references/page-grammar.md` 页序表（title→background→gap→method→setup→result→discussion→conclusion）；`outline.json` 每页 `role` 落进 `build` 的 `changes[].role` | 规则与落盘字段一致 |
| 任务完成度 15（演讲备注） | `scripts/decklib.py` `Deck.set_notes`/`notes_text`；`outline.json` 每页 `notes` → notesSlide 部件 | 备注真实写入并可回读 |
| 任务完成度 15（导出件齐备） | `scripts/deck.py render` 产出 PDF+PNG；`render.json` 字段 `renderer/pdf/pages/pngs`；`fixtures/caseA/case.json` 的 `output_contract.artifacts`（pptx/render_pdf/render_png/evidence/diff/version） | 导出件字段与契约对齐 |
| 结果正确性 15（数字一致、无编造/按印象取整） | `scripts/deck.py verify --source` 的 `ungrounded_number` 检查（`decklib.verify_numbers` + `NUMBER_RE`/`extract_numbers`：deck 每个数字必须逐字出现在 source 去空白语料） | 数字级证据绑定，未命中 exit 1 |
| 结果正确性 15（编辑中数字/图号/表号被无依据改动） | `scripts/deck.py edit` 的 warning `protected_token_changed`（`decklib.guard_protected_tokens`/`PROTECTED_TOKEN_RE`）；`allow_fact_change` + evidence 核销 | 拦截「顺手改数字/编号」 |
| 结果正确性 15（图注/引用编号与原文一致） | `scripts/decklib.py` `_evidence_footer`（deck.py）写每页证据页脚 `Fig.N/§X.Y/p.N`；`verify --evidence` 的 `source_incomplete` 要求 file+locator | 每页可见来源定位 |
| 结果正确性 15（标题是主张而非话题标签） | `scripts/deck.py build` 的 `build_report.json.claim_titles`（`decklib.check_claim_titles` 的 `generic_title`/`title_too_short`/`title_missing`） | 防「实验结果」类标签标题 |
| 结果正确性 15（图表三态/不画假曲线） | `scripts/decklib.py` `Deck.add_chart`（校验 categories/series 维度一致 + 数值必须有限数）、`Deck.add_figure_placeholder`（cite-original 占位）、`build_chart_xlsx`（内嵌数据）、`audit_chart_cache`（chart cache vs 内嵌 xlsx 一致性） | 重绘来自真实数据，占位不冒充数据 |
| 结果正确性 15（待确认） | `scripts/decklib.py` 定义了 `audit_chart_cache`，但 grep 未发现 `scripts/deck.py` 任何子命令调用它 | **需在 `scripts/deck.py` 中确认是否接线**；未接线时仅是库函数存在 |
| 结果完整性 5（六类要素） | `references/claim-evidence-guide.md`（数字+图表三态）、`references/page-grammar.md`（页序/容量）、`references/audience-blueprints.md`（讲解逻辑/讲稿）、`references/failure-modes.md`（模板约束/导出渲染）；`build_report.json` 的 `estimate_overflow`/`page_capacity` | 六要素各有纪律文档或机器检查 |
| 结果可核验性 5（源文件/页级金标准/导出件/逐页 diff/日志/版本） | `scripts/deck.py diff`（`decklib.diff_decks` → `part_diff`/`per_slide`/`protected_unchanged`）；`edit` 自动写 `work/diff.json`+`work/edit_report.json`；`inspect --json` 的 `protected_digest`；`fixtures/caseA/reference-outline.json`（页级金标准）；`render` 逐页 PNG；`--version-file` | 复核/复跑所需物证齐全 |

## 使用增益（25 分）

| 评分点 | 仓库真实产物 / 检查项 | 诚实口径 |
|---|---|---|
| 质量增益 15 | `scripts/gain_check.py` 的 `skill` 指标：`verify_status=pass`、`numbers_failing_traceability=0`、`template_violations=0`、`overflow_warnings=0`、`page_too_dense=0`（见 `references/measured-gain.md`） | 仅结构可测指标；baseline 是确定性代理非真实模型对照 → 不主张「页面质量提升」 |
| 效率增益 5 | `scripts/decklib.py` 确定性写入 `write_zip`（固定时间戳+压缩级别）、`save(verify=True)` 重开校验 `protected_unchanged`/`slide_order_ok`；无渲染溢出预检 `scripts/deck.py estimate`（`estimate_overflow_report`/`measure_text`/`suggest_font_pt`） | 幂等/可复跑/预检，机制上降低返工与重排，但**未度量真实返工轮次** |
| 增益可验证性 5 | `scripts/gain_check.py`（可复跑、输出 `discriminating_metrics`）、`scripts/selftest.py`（注入缺陷证明门是真门） | 「公平对照」的可复跑工具存在；与真实 base-agent 对照由平台做，本仓库不自造 |

## 创新增益（15 分）

| 评分点 | 仓库真实产物 / 检查项 |
|---|---|
| 新增能力 5（页序规划/槽位填充/图表数据绑定/局部编辑） | 页序：`outline.json` `role` + `Deck.add_slide(position=…)` + `edit` 的 `reorder`；槽位填充：`Deck.add_slide` 解析版式占位符 + `Deck.fill_placeholder`；图表数据绑定：`Deck.add_chart`/`build_chart_xlsx`；局部编辑：`edit` 的 `set_text/set_notes/replace_image/add_image/add_table/add_chart/add_slide/delete_slide/reorder/replace_text_global`（`find_shape` 要求唯一命中） |
| 方法改进 5（取舍/页序/槽位约束/图表重绘/编辑定位/导出校验） | 写白名单 `Deck.assert_no_protected_write`/`PROTECTED_MARKERS`/`protected_digest`；数字级 `verify_numbers`；无渲染 `measure_text`（CJK≈1.0/西文 0.52）；PDF bbox `check_overflow` |
| 创新证据 5（相对现有方案/插件的边界与价值） | `references/prior-art.md`（划界）+ `SUBMISSION.md`「好效果」本地实测清单 + 可复跑 `scripts/` |

## 可靠体验（10 分）

| 评分点 | 仓库真实产物 / 检查项 |
|---|---|
| 调用与易用性 3 | `scripts/deck.py` 子命令 `inspect/build/edit/diff/render/finalize/estimate/verify/selftest`；`SKILL.md` §8 最小调用示例；`examples/`（outline/plan/outputs） |
| 运行稳定性 4（不同论文/模板/重复运行不塌版） | `write_zip` 确定性输出 + `save` 重开校验（幂等）；`selftest.py` good 链 build→verify→render 全绿；不同论文/模板的覆盖**需在平台 3 案例上确认** |
| 异常处理 3（缺图/位图/槽位不足/字体/页数超限/导出失败） | `references/failure-modes.md` 处置表；`render_deck` 错误键 `no_office_renderer`/`soffice_failed`/`pdf_missing`；`SKILL.md` §1 `fc-list` 字体检查；`cite-original`+`uncertainty`；`estimate_overflow`/`page_capacity` 防超限 |

## 生态贡献（10 分）与 GitHub 链接（5 分，附加）

| 评分点 | 仓库真实产物 |
|---|---|
| 文档完整性 3 | `SKILL.md`、`references/`（claim-evidence-guide、page-grammar、audience-blueprints、failure-modes、本文件等）、`SUBMISSION.md`、`README.md`、`problem.md`（题面存档） |
| 资源可复用性 4 | `fixtures/template.pptx`、`fixtures/caseA/`（case.json/task.md/materials/paper.txt、figures/*.png、reference-outline.json 金标准）；`scripts/deck.py`+`decklib.py`+`make_fixtures.py`+`gain_check.py`+`selftest.py`；`examples/` |
| 分享推广价值 3 | `README.md` 题目页链接、`SUBMISSION.md`、`GITHUB_URL.txt` |
| GitHub 公开链接 5 | `GITHUB_URL.txt` 第一行 `https://github.com/hcl274/zzu-campus-challenge/tree/main/ppt-6ad93034`；**链接公开可访问性无法在本沙箱核实**（评审需未登录打开确认） |

## 映射可信度备注

- 右栏所有 `scripts/deck.py` 子命令、`scripts/decklib.py` 函数、`build_report.json`/`edit_report.json`
  字段、`fixtures/`、`examples/`、`references/` 均为读文件确认存在；`verify` 的检查 id 见
  `scripts/deck.py` 的 `cmd_verify`。
- 唯一标「需确认」项：`decklib.audit_chart_cache` 已定义但当前 `scripts/deck.py` 无调用点，
  故「图表 cache 审计」不作为自动运行检查主张。
- 本文件不含任何官方分数、benchmark 分数或与真实 base-agent 的对照结果；涉及平台对照处一律标注
  「由平台/白板裁定」。
