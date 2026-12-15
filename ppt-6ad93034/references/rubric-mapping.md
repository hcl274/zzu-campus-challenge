# 评分维度 → 仓库真实产物/检查项映射（rubric-mapping）

> 右栏只写本仓库中通过读文件可确认存在的东西；路径均相对 `ppt-6ad93034/`。
> 不确定处显式标注「需确认」，不假装存在。
>
> 用途：写 `SUBMISSION.md`「好作品/好效果」或评审自述时，逐条引用本表右栏，确保每句自述都能
> 落到真实文件/字段，避免「文字自述不能替代运行证据」的失分点。

## 实际效果（40 分）

| 评分点 | 仓库真实产物 / 检查项 | 如何支撑 |
|---|---|---|
| 任务完成度 15（页数/页序/每页叙事角色/演讲备注/导出件齐备） | `scripts/deck.py deliver` 一条龙产物 `deliver_report.json`（`outputs.deck/render/result`）+ `result.json`（`slides[]` 每页 `page/role/title/bullets/notes/evidence/numbers`）；`build_report.json` 的 `changes[]`（`op=="add_slide"` 带 `role`/`evidence`）；`inspect --json` 的 `slide_count` | 页数/页序/角色/备注/导出件可机器复核 |
| 任务完成度 15（页数约束来源与页序自动规划） | `fixtures/caseA/task.md`（"页数：6-10 页"）、`decklib.build_auto_outline`（解析 task.md 页数提示，`role_sequence` 排角色序，草稿先落盘 `work/auto-outline.json`）；`outline.json` 每页 `role` 落进 `build` 的 `changes[].role` | 规则与落盘字段一致，页数/页序从 task 自动解析 |
| 任务完成度 15（演讲备注） | `decklib.Deck.set_notes`/`notes_text`；`outline.json` 每页 `notes` → notesSlide 部件；deliver 写 `outputs/notes.txt` | 备注真实写入并可回读 |
| 任务完成度 15（导出件齐备） | deliver 渲染产出 PDF+PNG（`render/`）+ `deck.pptx` + `evidence.json` + `notes.txt`；`result.json.artifacts`；`fixtures/caseA/case.json` 的 `output_contract.artifacts`（pptx/render_pdf/render_png/evidence/diff/version） | 导出件字段与契约对齐 |
| 结果正确性 15（数字一致、无编造/按印象取整，分层防误杀） | deliver 内 `run_checks` → `decklib.verify_numbers_layered`：`fabricated_number`（小数/百分数/带单位整数在全语料 paper+task.md+case.json 找不到）→ **fail**；`rounded_number`（1% 取整等价，报 `nearest_exact`）/`number_not_bound`（未绑定本页 quote）/`number_unverifiable`（语料抽取不完整）→ **warn**；裸整数/年份/图号不查；`.85↔0.85↔85%` 等价、去空白变体、千分位 | 数字级证据绑定，fail 才阻断（exit 1），warn 不要求修复、不删数字 |
| 结果正确性 15（编辑中数字/图号/表号被无依据改动） | `scripts/deck.py edit` 的 warning `protected_token_changed`（`decklib.guard_protected_tokens`/`PROTECTED_TOKEN_RE`）；`allow_fact_change` + evidence 核销 | 拦截「顺手改数字/编号」 |
| 结果正确性 15（图注/引用编号与原文一致） | `_evidence_footer`（deck.py）写每页证据页脚 `slide N/M · Fig.N/§X.Y/p.N`；页脚缺失/无 locator 报 `evidence_footer_missing`/`evidence_footer_no_locator`（warn）；顶层 evidence 缺 file+locator 报 `source_incomplete`（warn） | 每页可见来源定位 |
| 结果正确性 15（标题是主张而非话题标签） | deliver 内 `decklib.check_claim_titles`：`title_missing` → fail；`generic_title`/`title_too_short` → warn | 防「实验结果」类标签标题 |
| 结果正确性 15（图表三态/不画假曲线） | `decklib.Deck.add_chart`（校验 categories/series 维度一致 + 数值必须有限数）、`Deck.add_figure_placeholder`（cite-original 占位）、`build_chart_xlsx`（内嵌数据）、`audit_chart_cache`（chart cache vs 内嵌 xlsx 一致性） | 重绘来自真实数据，占位不冒充数据 |
| 结果正确性 15（图表数据绑定已接线） | `deck.py run_checks` 调 `decklib.chart_binding_report` → `audit_chart_cache`，cache 与内嵌 workbook 不一致报 `chart_data_mismatch`（**fail**） | 图表数值被改写即阻断，不再只是库函数 |
| 结果完整性 5（六类要素） | `references/claim-evidence-guide.md`（数字分层+图表三态）、`references/page-grammar.md`（页序/容量）、`references/audience-blueprints.md`（讲解逻辑/讲稿）、`references/failure-modes.md`（模板约束/导出渲染）；`build_report.json` 的 `estimate_overflow`/`page_capacity` | 六要素各有纪律文档或机器检查 |
| 结果可核验性 5（源文件/页级金标准/导出件/逐页 diff/日志/版本） | `verification.json`（阻断/咨询分列 + `status_rule`）、`page_audit.json`（逐页六要素 pass/detail）、`requirements.json`（task.md 硬约束逐条对照）、`source_inventory.json`（输入 SHA-256）、`export_record.json`（渲染器版本/页数/DPI/工具链）、`font_record.json`（字体与安装状态）；`scripts/deck.py diff`（`part_diff`/`per_slide`/`protected_unchanged`）；`edit` 写 `work/diff.json`+`work/edit_report.json`；`fixtures/caseA/reference-outline.json`（页级金标准，开发期）；`render` 逐页 PNG；`deliver_report.json` 运行日志 | 复核/复跑所需物证齐全，且每项都能机器重算 |

## 使用增益（25 分）

| 评分点 | 仓库真实产物 / 检查项 | 诚实口径 |
|---|---|---|
| 质量增益 15 | **同运行内** `python3 scripts/deck.py gain`：同模板/同渲染器把材料按段落整段搬运做成基线 deck 并渲染，逐项对比写 `gain_report.json` + `gain/compare-NN.png`（fixture 实测：主张式标题页 8 vs 1、证据页 8 vs 0、备注页 8 vs 0、估算溢出页 0 vs 19、页数 8 vs 20）；开发期另有 `scripts/gain_check.py` | 指标真实计算；baseline 是确定性代理非平台 base-agent → 不主张「页面质量提升」，只主张结构差异 |
| 效率增益 5 | `prepare` 一条命令自动完成语料/证据候选/模板图/auto-outline/result 骨架（`write_result_skeleton` 先落盘 partial，失败也有有效交付）；deliver 一条龙（build+分层校验+渲染+契约语义映射），模型侧核心 ≤10 次请求；预算熔断（≥40 请求或 ≥700s 立即 deliver）；`write_zip` 确定性写入 + `save(verify=True)` 重开校验 | 机制上降低返工与重排、守住预算，但**未度量真实返工轮次** |
| 增益可验证性 5 | `deck.py gain`（同一运行内、同输入、同模板、同渲染器的对照，输出 `gain_report.json` + 并排预览，`official_score: null`）、`scripts/selftest.py`（7 阶段含 gain_report 断言）+ `deck.py selftest`（注入 4 缺陷证明门是真门） | 「公平对照」可在一次运行内复跑；与真实 base-agent 的对照由平台做，本仓库不自造 |

## 创新增益（15 分）

| 评分点 | 仓库真实产物 / 检查项 |
|---|---|
| 新增能力 5（一条龙编排/页序规划/槽位填充/图表数据绑定/局部编辑） | 一条龙：`prepare`→写 outline→`deliver`（SKILL.md 工作流，核心 ≤10 请求）；页序：`role_sequence`/`build_auto_outline` + `Deck.add_slide(position=…)` + `edit` 的 `reorder`；槽位填充：`Deck.add_slide` 解析版式占位符 + `Deck.fill_placeholder`；图表数据绑定：`Deck.add_chart`/`build_chart_xlsx`；局部编辑：`edit` 的 `set_text/set_notes/replace_image/add_image/add_table/add_chart/add_slide/delete_slide/reorder/replace_text_global`（`find_shape` 要求唯一命中） |
| 方法改进 5（分层数字门/契约语义映射/骨架先落盘/写白名单/无渲染预检/导出校验） | 分层数字门 `verify_numbers_layered`（fail 只留给 fabricated）；`assemble_result` 契约语义映射（`_fold`/`_semantic_value`/`_coerce`，未命中补 null 披露）；`write_result_skeleton` 先落盘；写白名单 `Deck.assert_no_protected_write`/`PROTECTED_MARKERS`/`protected_digest`；无渲染 `measure_text`（CJK≈1.0/西文 0.52）；PDF bbox `check_overflow` → `rendered_overflow` |
| 创新证据 5（相对现有方案/插件的边界与价值） | `references/prior-art.md`（划界）+ `SUBMISSION.md`「好效果」本地实测清单 + 可复跑 `scripts/` |

## 可靠体验（10 分）

| 评分点 | 仓库真实产物 / 检查项 |
|---|---|
| 调用与易用性 3 | `scripts/deck.py` 子命令 `inspect/prepare/deliver/build/edit/diff/render/finalize/estimate/verify/selftest`；`SKILL.md` 生成模式工作流（6–9 次请求）与命令速查；`examples/`（outline/plan/outputs） |
| 运行稳定性 4（不同论文/模板/重复运行不塌版） | `write_zip` 确定性输出 + `save` 重开校验（幂等）；prepare 骨架先落盘（任何一步失败都有有效交付）；`selftest.py` good 链 build→verify→render 全绿；不同论文/模板的覆盖**需在平台 3 案例上确认** |
| 异常处理 3（缺图/位图/槽位不足/字体/页数超限/导出失败/预算耗尽） | `references/failure-modes.md` 处置表（deliver exit 1 修一轮、fabricated grep 核对不删数字、渲染失败 uncertainty 降级、corpus_ok=false 自动 warn）；`font_missing`（warn）+ `font_record.json` 缺字体清单；`chart_binding_check_failed`/`font_check_failed` 检查失败也只降级为 warn；预算熔断硬规则；`render_deck` 错误键 `no_office_renderer`/`soffice_failed`/`pdf_missing`；`estimate_overflow`/`page_capacity` 防超限 |

## 生态贡献（10 分）与 GitHub 链接（5 分，附加）

| 评分点 | 仓库真实产物 |
|---|---|
| 文档完整性 3 | `SKILL.md`、`references/`（claim-evidence-guide、page-grammar、audience-blueprints、failure-modes、本文件等）、`SUBMISSION.md`、`README.md`、`problem.md`（题面存档） |
| 资源可复用性 4 | `fixtures/template.pptx`、`fixtures/caseA/`（case.json/task.md/materials/paper.txt、figures/*.png、reference-outline.json 金标准）；`scripts/deck.py`+`decklib.py`+`make_fixtures.py`+`gain_check.py`+`selftest.py`；`examples/` |
| 分享推广价值 3 | `README.md` 题目页链接、`SUBMISSION.md`、`GITHUB_URL.txt` |
| GitHub 公开链接 5 | `GITHUB_URL.txt` 第一行 `https://github.com/hcl274/zzu-campus-challenge/tree/main/ppt-6ad93034`；**链接公开可访问性无法在本沙箱核实**（评审需未登录打开确认） |

## 映射可信度备注

- 右栏所有 `scripts/deck.py` 子命令、`scripts/decklib.py` 函数、`build_report.json`/`edit_report.json`/
  `deliver_report.json` 字段、`fixtures/`、`examples/`、`references/` 均为读文件确认存在；
  verify 的检查 id 与 severity 见 `scripts/deck.py` 的 `run_checks`。
- 唯一标「需确认」项：`decklib.audit_chart_cache` 已定义但当前 `scripts/deck.py` 无调用点，
  故「图表 cache 审计」不作为自动运行检查主张。
- 本文件不含任何官方分数、benchmark 分数或与真实 base-agent 的对照结果；涉及平台对照处一律标注
  「由平台/白板裁定」。


## v5 新增产物索引（2026-12-15）

| 新增 | 位置 | 说明 |
|---|---|---|
| 逐页六要素审计 | `outputs/page_audit.json` + `result.json.page_audit` | 论文主线/页结构/图表引用/讲解逻辑/模板约束/导出渲染，逐页 pass + detail |
| 任务约束对照 | `outputs/requirements.json` + `result.json.requirements` | task.md 的页数/时长/语言/受众/模板/导出硬约束逐条 pass/fail/partial |
| 校验汇总 | `outputs/verification.json` + `result.json.verification` | 阻断级与咨询级分列、`status_rule` 显式写明 warn 不降级 |
| 输入清单 | `outputs/source_inventory.json` | case/task/模板/材料逐文件 bytes + SHA-256 |
| 字体记录 | `outputs/font_record.json` | 页面实际字体、是否安装、主题字体缺失清单 |
| 导出记录 | `outputs/export_record.json` | 渲染器版本、PDF/PNG 页数、DPI、工具链 |
| 同运行基线对照 | `outputs/gain_report.json` + `outputs/gain/compare-NN.png` | 与「按段落整段搬运」基线的结构指标对照与并排预览 |
| 图表数据绑定门 | `run_checks` → `chart_data_mismatch`（fail） | chart cache 与内嵌 workbook 不一致即阻断 |
| 原图自动嵌入 | `_do_build` → `find_figure_image` | 材料目录有 `figureN-*.png` 时嵌入真实原图，否则退化为引用面板 |
| 图文分区排版 | `_do_build` → `_fit_body_above_visual` | 图表页正文占内容区上半部、图占下半部，避免文字压图 |
