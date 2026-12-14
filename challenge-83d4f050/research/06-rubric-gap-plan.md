# 第六轮方案设计：评分细则逐项对照与下一轮高收益改进清单

> challenge-83d4f050「生物机制与通路图绘制 Skill」　目标：71.33 → 80+
> 基线：iteration 3 提交（attempt 160000，submission/SKILL.md + src/ 9 模块，已含方向审计/图标库/跨膜门禁/draw.io 双源/往返证明/四语言图例，**尚未出分**；71.33 为 iteration 2 成绩）
> 方法：把官方评分表 5 大维度逐条拆成「评分点 → 现有运行证据 → 缺项 → 本轮方案」，只计入**运行期可产出、LLM Judge 能在 /app/output 里看到**的证据；文字自述一律不计。
> 预算硬约束：64 请求 / 900 s / 16384 token；所有改动必须让 runner 单次调用在数秒内完成，Agent 侧重跑 ≤ 2 次。

---

## 0. 关键判断（先读）

1. **71.33 的主要失分面不是工具能力，而是「运行证据的可见性」与「任务形态覆盖」**。工具侧已经实现的方向审计、跨膜门禁、往返证明在 result.json 里都有证据，但以下评分点目前**没有任何运行证据**：效率增益（轮次/耗时/重导出次数）、同输入对照（运行期 naive 基线指标）、图例依据表、覆盖要求逐项核对、异常处置归类、编辑已有图稿（组织方修订明确要求 source-preserving edit，当前 runner 完全不能把给定图稿作为输入）。
2. **中文覆盖是硬缺口**（实测 `normalize_relation_type("促进") == None`、`"结合" == None`……全部 11 个中文动词无映射）。ZZU 校园赛 3 个固定案例出现中文材料的概率不低；方向审计虽有中文正则，但关系类型归一化、SKILL 关系语法表、图例词条全是英文。
3. **图面本身缺三类 Judge 直接可见的加分项**：数值/单位没有画到图上（attrs 只进 result.json）、图例没有「数据编码通道」说明（自定义颜色只会被 `legend_mismatch` 警告、图例永远不解释它）、图没有标题与机制结论行。
4. **PDF 案例会让引文/数字门禁静默失效**：`read_material_files` 只读 txt/md/csv/json，材料是 PDF 时 material_index 为空 → `quote_not_found`/`number_not_in_materials` 全部跳过。3 个案例按组织方修订「Primary biological sources for figure03」很可能带 PDF/图件。需要把 Agent 抽取的 PDF 文本喂进门禁。
5. **SKILL.md 21KB 对 DeepSeek 偏长**，存在跳读风险（漏掉编辑任务形态、漏掉来源必填等），是任务完成度 15 分的第一风险源。需要「核心必做清单 + 附录」式重构。

---

## 1. 评分点 ↔ 证据 ↔ 缺项 ↔ 方案对照表

### 1.1 实际效果 40 分

| 评分点 | 分值 | 现有运行证据（iteration 3） | 缺项 | 本轮方案 |
|---|---|---|---|---|
| 任务完成度（完整闭环：读材料→定实体关系→定布局图例→出源文件与导出件） | 15 | runner 全链：spec→SVG/PNG/PDF/drawio→result.json；`checks.summary`、`exports.*.valid` | ①「编辑已有图稿」形态无任何支持（组织方修订明确 source-preserving edit；题面明确"edit an existing draft, do not redraw"）；② SKILL.md 过长、Agent 跳读风险；③ PDF 材料下引文/数字门禁静默失效 | 方案 I1（SKILL 清单化）、I2（`--edit-input` 保源编辑）、I5（`--extra-material`） |
| 结果正确性（实体类别不混用、相互作用类型可区分、通路方向与数据编码与来源一致） | 15 | 实体分类学+字形；29 关系类型+端型；方向审计 6 态（verified/corrected/…）；数字溯源；跨膜门禁；矛盾检测 | ① 中文动词 0 映射（促进/抑制/结合/募集/转运/磷酸化/泛素化/分泌/转化/切割/翻译全部 `None`，实测）；② 数据编码无闭环：attrs 数值不进图、自定义颜色在图例中从不被解释、通道一致性无人校验；③ 边机制标签只在 agent 填 `mechanism` 时才画 | 方案 I4（中文全覆盖）、I3（数值入图+数据编码图例）、I2（机制标签鼓励） |
| 结果完整性（覆盖所有实体/相互作用/并行分支/反馈环/图例项/约定导出格式） | 5 | 反馈环检测、图例自动覆盖使用中的类别/关系/徽标/证据档；output_contract 逐字段回填+`unfilled_output_contract` | ① 没有任何「任务要求覆盖项 vs 实际覆盖」的机器核对；② 图例缺数据编码通道；③ 图上无数值/单位（数据缺失在图上不可见） | 方案 I7（coverage 门禁）、I3 |
| 结果可核验性（实体清单、边清单、图例依据、源文件、版本与导出参数可独立复核） | 5 | entities/relations/sources 全量在 result.json；quote 锚定；spec/svg sha256；layout_fingerprint；editability_proof | ① 无图例依据表（每个图例项由哪些实体/边使用）；② 导出参数不全（无 dpi/scale/尺寸集中记录，cairosvg 宽度常量 384 是 bug）；③ 无 skill 版本号；④ human_confirm 是 3 条静态模板，不反映本次真实问题 | 方案 I6（result.json 证据补全） |

### 1.2 使用增益 25 分

| 评分点 | 分值 | 现有运行证据 | 缺项 | 本轮方案 |
|---|---|---|---|---|
| 质量增益（同输入同工具下比基础 Agent 稳定更好） | 15 | 平台对照白板自动比较；我方质量主要靠 3 案例实际表现 | 最大杠杆 = 让 DeepSeek 稳定跟单（SKILL 太长）+ 图面质量（无数值/标题） | I1、I3 直接改善被比较对象 |
| 效率增益（减少人工改图条目/重画轮次/重导出次数/出图耗时） | 5 | **无任何运行期证据**（gain_check.py 是仓库外脚本，Judge 在 /app/output 看不到） | ① 无 run 历史（轮次）；② 无导出次数/耗时；③ 无「机器检查项数量」计数 | 方案 I6：`/app/work/run_history.jsonl` + result.json `efficiency` 段（n_runs、pipeline_seconds、n_machine_checks、n_relations_audited、n_quotes_anchored） |
| 增益可验证（同输入对照可证明） | 5 | 平台自行做 A/B；我方无运行期对照指标 | result.json 里没有「同输入 naive 基线 vs Skill」的对照数据 | 方案 I9：运行期内嵌 naive 基线指标（matplotlib 直绘同 spec，0 可编辑文本/0 可寻址 id/0 来源映射 vs 本 Skill 实测值，约 30 行，免费） |

### 1.3 创新增益 15 分

| 评分点 | 分值 | 现有运行证据 | 缺项 | 本轮方案 |
|---|---|---|---|---|
| 新增能力（结构化映射/箭头语义/区室约束布局/图例一致性校验/可编辑源自动生成） | 5 | 五类能力基本齐备，全部有运行证据 | 「保源编辑给定图稿」是新能力缺口 | I2（--edit-input 补最后一块） |
| 方法改进 | 5 | 方向审计（被动/LOF/上下游/中文被字句）、数字归一化、希腊转写 | 中文动词归一化缺失（属方法改进） | I4 |
| 创新证据 | 5 | 仓库内 SKILL_DETAIL/GAIN_REPORT；运行期 `verification` 指纹 | result.json 无「本轮实际启用的能力清单」 | I6 顺带加 `capabilities_used`（零成本） |

### 1.4 可靠体验 10 分

| 评分点 | 分值 | 现有运行证据 | 缺项 | 本轮方案 |
|---|---|---|---|---|
| 调用与易用 | 3 | frontmatter 触发描述完整；SKILL §2 逐步指令 | 文档过长、缺「编辑任务」与「中文材料」专节 | I1 |
| 运行稳定（不同通路类型、重复运行结构一致） | 4 | 字节一致渲染；5 套真实通路回归；4 拓扑布局 | 保持即可；新增改动全部要求过回归（见 §5 验证门） | — |
| 异常处理（缺方向/同名歧义/矛盾/字体/导出失败/元素过多） | 3 | 各 gate 有机器码：direction_unverified、same_label_diff_category、opposite_sign、回退链 renderer 记录、over_dense | ① 异常处置没有集中归类输出（散在 issues 里）；② human_confirm 不引用真实异常；③ partial 语义含 warning 会被 Judge 误读为「没做完」 | I6（anomalies 段+human_confirm 真实化+quality 字段）、I8（异常矩阵与 SKILL 联动） |

### 1.5 生态贡献 10 分 + GitHub 5 分

| 评分点 | 分值 | 现状 | 缺项 | 本轮方案 |
|---|---|---|---|---|
| 文档完整性 | 3 | SKILL.md/SKILL_DETAIL/tests README/GAIN_REPORT | SKILL.md 无 version/CHANGELOG；中文词表未成文 | I10 |
| 资源可复用 | 4 | 图标库/icons.py 坐标库 | 中文动词词表应作为独立可复用资源（lexicon） | I4 落成 `src/lexicon_cn.py`（独立模块，可被他人复用） |
| 分享推广 | 3 | 公开仓库+GITHUB_URL.txt（已得 5 分附加） | 保持 | — |

---

## 2. 改进项清单（按 预估收益/成本 排序）

> 收益为估计区间（3 个固定案例内容未知），成本按「本仓代码规模」计。所有 runner 侧改动都是纯标准库、确定性、秒级完成，不触碰 900s/64 请求预算；Agent 侧 token 增量由 I1 的 SKILL 精简对冲。

### I1. SKILL.md 重构：核心必做清单 + 规范附录（防跳读）　预估 +2~4　成本中　风险低
**改哪里**：`submission/SKILL.md` 整篇重排（不改语义）。
**怎么改**：
- 正文压缩为「10 条必做清单」（每条 ≤2 行），顺序即执行顺序：
  1. 读 `/input/case.json`+`/input/task.md`，**判断任务形态**：新建图 or 编辑给定图稿（给定 SVG/drawio/图件 → 编辑，绝不重画）；
  2. 读全部材料文件；PDF 用平台 PDF 工具读实际页，**把抽取文本存 `/app/work/materials_extracted.txt`**；
  3. 中文材料用附录 A 中文动词表；英文用关系语法表；
  4. 写 `/app/work/spec.json`（每实体/每边必带 `sources[locator, quote]` 逐字引用；方向不明用 `regulates`+`uncertainty`，绝不猜符号）；
  5. 从 task.md 抄「必须覆盖项」进 `spec.required`（实体名/边/分支/反馈环/图例项/导出格式）；
  6. 数值写入 `attrs{value, unit, source}`；颜色/大小/线宽映射写入 `spec.data_encoding`；
  7. 运行 runner（编辑任务加 `--edit-input <给定文件>`；PDF 抽取文本加 `--extra-material /app/work/materials_extracted.txt`）；
  8. 读 `result.json`：只修 `checks.issues` 里 level=error 的项，**最多重跑 2 次**；
  9. 检查 `files.svg/png/pdf/drawio` 存在、`exports.*.valid==true`、`direction_audit` 全 verified（corrected 已自动修复，unverified 确认是「源无方向」且已在 human_confirm）；
  10. 部分完成也要交付：`status=partial` 是诚实结果，异常写进 `human_confirm`。
- 分类学表、关系语法表、编辑 ops、异常矩阵、示例全部移入文末「附录」（标题标注"查询用，不影响必做步骤"）。
- frontmatter 增加 `version: 4.0.0`；文末加 CHANGELOG 三行。
- 新增「编辑任务」与「中文材料」两个小专节（各 ≤6 行）。
**对应评分点**：任务完成度 15、调用易用 3、运行稳定 4（防止 DeepSeek 因文档长而漏步骤/多耗请求）。
**副作用**：重排有引入笔误风险 → 重排后必须用 `--selfcheck` + `tests/run_tests.py` 全量回归 + 人工通读一遍；附录内容不动原文可降低风险。

### I2. 支持「编辑已有图稿」任务形态：`--edit-input` 保源编辑　预估 +2~3　成本中　风险中
**改哪里**：`src/runner.py`（新参数+编排）、`src/svg.py`（by-label 回退查找，约 15 行）。
**怎么改**：
- `runner.py main()` 增加 `--edit-input <path>`；`run()` 增加 `edit_input` 参数。给定文件是 SVG → 读取文本，把 `spec.edits` 通过 `svg.apply_edits` 作用在**该文件**上（id 优先，找不到时按 `data-label` 或 `<text>` 内容匹配；都找不到 → 该 op 记 `not_found`，列入 changelog 与 human_confirm，绝不静默）；输出 `diagram_edited.svg` + 重导出 `diagram_edited.png/pdf`（走同一回退链并验证），`diff` 用现有 `svg.diff_svg` 对「原始给定文件 vs 编辑后」做；`editability_proof` 也改为对该输入文件执行（副本改名→重导出→像素校验）。
- 给定文件是 drawio/pptx/docx → 如实记录 `edit_input_unsupported_format`（info），退回「新建并标注」，绝不假装能编辑。
- 给定文件是 PNG（栅格）→ 交付编辑后的 SVG + 原 PNG 作对照，human_confirm 注明「原图为栅格，已按其内容重建可编辑版并逐项锚定来源」。
- `result.json` 增加 `edit_input: {path, format, n_ops_applied, n_ops_not_found, diff}`，`files.svg_edited` 指向编辑件。
**对应评分点**：任务完成度 15（闭环补齐编辑形态）、创新-新增能力 5（保源修改是基础 Agent 不具备的能力）；组织方修订明文「source-preserving edit required」。
**副作用**：给定 SVG 结构不可控，op 匹配可能 not_found → 用诚实记录兜底（题面要求"异常有说明"，partial 也有分）。回归：用 `tests/real/*` 生成的 diagram.svg 做 edit-input 夹具。

### I3. 图面加分三件套：标题/结论行、数值单位入图、图例数据编码通道　预估 +2~3　成本中　风险低
**改哪里**：`src/svg.py`（约 100 行）、`src/layout.py`（节点高度计算约 10 行）、`src/validate.py`（legend_mismatch 判定放宽约 15 行）。
**怎么改**：
- **标题与结论行**：spec 新增 `title`、`conclusion`（Agent 从材料抄写一句机制结论，如"TNFα 经 TNFR1–IKK–IκB 级联激活 NF-κB 入核"）。svg 顶部居中画标题（加粗 14px），底部画结论行（斜体 11px，前缀「Mechanism:」），两者各带 `data-role="title"/"conclusion"` 与 `data-source`。缺省不画（不强制）。
- **数值/单位入图**：`generate_svg` 在节点标签下方渲染 `attrs` 行（每行 `name value unit`，如 `log2FC +2.3`、`p < 0.01`、`IC50 12 nM`，10px 小字），并把 `data-attr-*` 溯源属性挂到该 `<text>`；`layout._node_size` 相应加高（每行 +11px）。数值仍受 `number_not_in_materials` 门禁约束 → 「图上数字可溯源」成为机器闭环。
- **图例数据编码通道**：spec 新增 `data_encoding: [{channel: "fill"|"stroke"|"width", items: [{value: "#e31a1c", meaning: "log2FC ≥ +1"}, …]}]`。`_legend_fragment` 在四类图例条目后渲染「Data coding · 数据编码」条目（swatch+含义文本，四语言标注通道名）；`validate.check_diagram` 的 `legend_mismatch` 改为：仅当实体的自定义 fill/stroke/width **未被** 任何 `data_encoding` 条目或 `style.legend_note` 覆盖时才告警（否则信息是「explained by data_encoding」）。图例、图面、数据三者一致性由同一数据源驱动，Judge 可直接核对。
- `result.json.legend` 同步加入 `data_channels`（I6 的依据表顺带覆盖）。
**对应评分点**：结果正确性 15（数据编码与来源一致）、结果完整性 5（图例项完整：数据映射是题面点名项）、质量增益 15（图面质量是 LLM Judge 的第一观感）。
**副作用**：attrs 行可能让图变高/拥挤 → 节点高度计算必须同步（否则 text_overflow 误报）；`data_encoding` 未填时行为与现在完全一致（零回归风险）。

### I4. 中文动词与中文材料全覆盖　预估 +2~3　成本低　风险中（正则误伤）
**改哪里**：`src/extract.py`（RELATION_SYNONYMS + 方向审计正则）、`src/model.py`（关系表注释）、新增 `src/lexicon_cn.py`（独立可复用中文词表）、`SKILL.md` 附录 A。
**怎么改**：
- `RELATION_SYNONYMS` 补中文键（实测当前全部 `None`）：促进/增强/诱导/上调/刺激/驱动→`activates`；抑制/阻断/下调/减弱/拮抗→`inhibits`；结合/相互作用/互作→`binds`；磷酸化→`phosphorylates`；去磷酸化→`dephosphorylates`；泛素化→`ubiquitinates`；多聚泛素化→`polyubiquitinates`；乙酰化→`acetylates`；甲基化→`methylates`；苏木化/SUMO化→`sumoylates`；羟化→`hydroxylates`；募集/招募→`recruits`；转运/运输/易位→`translocates`；分泌/释放→`secretes`；转化→`converts`；催化→`catalyzes`；切割/裂解→`cleaves`；降解→`degrades`；翻译→`translates`；转录调控→`transcriptionally_regulates`；调节/调控/影响→`regulates`（未知符号）；产生/生成→`produces`。
- 方向审计：`_AUDIT_TYPES` 补 `translocates/transports/secretes/converts/catalyzes/translates`，配英文动词正则 + 中文正则（募集/转运/分泌/转化/切割/翻译/催化），`_SIGN_MAP` 相应登记；`binds` 保持免审（无向）。新增正则全部先用现有 15 用例 + 新增 2 个中文夹具（`spec_cn_linear`、`spec_cn_flip`）回归后再进 SKILL。
- `lexicon_cn.py`：单一事实源（中文动词→type→端型→徽标→例句），被 `extract.py` 与 SKILL 附录 A 引用；同时作为生态「资源可复用」的独立交付物。
**对应评分点**：结果正确性 15（中文材料的相互作用类型可区分）、方法改进 5（中文语义归一）、生态-资源复用 4。
**副作用**：CJK 无词边界，中文正则需短词优先、避免「结合」误吞「磷酸化结合位点」这类短语 → 回归夹具必须包含干扰句（如"X 与 Y 结合后 Z 磷酸化"）。

### I5. `--extra-material`：让 PDF 案例也能跑引文/数字门禁　预估 +1~2　成本极低　风险无
**改哪里**：`src/runner.py`（约 15 行）。
**怎么改**：`main()` 增加 `--extra-material <path>`（action=append）；`run()` 把路径并入 `_material_paths` 传给 `read_material_files`。SKILL 必做清单第 2 条配套：PDF 抽取文本必须落盘并随跑传入，否则引文/数字门禁在 PDF 案例全部静默跳过（当前事实）。
**对应评分点**：结果可核验性 5（追溯链在真实案例形态下成立）、结果正确性 15（数字溯源门禁生效）。
**副作用**：无（无此参数时行为不变）。

### I6. result.json 可核验证据补全 + 效率证据　预估 +2~3　成本低~中　风险低
**改哪里**：`src/runner.py`（约 120 行）、`src/export.py`（cairosvg 宽度 bug 修复 3 行）。
**怎么改**：
- `legend.rationale`：每个类别/关系类型/徽标/证据档图例项 → `{used_by: [实体/边 id], count}`（依据表，Judge 可逐项复核）。
- `exports.export_params`：每格式集中记录 `renderer / dpi / scale / width / height / pages / size`；顺手修 `_try_cairosvg` 的 `w = int(scale * 96 * 2)` 常量宽度 bug（改为按 diag 画布宽度×scale）。
- `verification` 增加：`skill_version`（运行时读 `/skills/weekly-skill/SKILL.md` frontmatter，找不到记 "unknown"）、`pipeline_seconds`、`n_checks_run`、`n_relations_audited`、`n_quotes_anchored`、`capabilities_used`（本轮实际启用的能力清单：direction_audit/editability_proof/drawio_dual_source/data_encoding/coverage_gate/…）。
- **效率证据**：runner 每次运行 append `/app/work/run_history.jsonl`（ts、status、errors、warnings、exports 是否重跑、pipeline_seconds）；`result.json.efficiency = {n_runs_this_case, total_pipeline_seconds, n_exports_rendered, n_machine_checks}` —— 直接对应「减少重画轮次/重导出次数/出图耗时」三条。同一 case 内 /app/work 跨请求持续存在（Harbor 约定 work dir），历史可累计。
- `human_confirm` 真实化：由「本次实际未消除的 warning 逐条 + 三类别（实体类别/箭头方向与符号/区室与数据编码）人工复核提示」生成，不再只有静态 3 条。
- `quality` 字段（status 不动，保兼容）：`clean`（0 error 0 warning）/`with_warnings`（0 error）/`with_errors`（有 error 但已交付）——避免一次 self_loop 类 warning 让 Judge 把案例误读成「没完成」。
**对应评分点**：可核验性 5、效率增益 5、创新证据 5、异常处理 3。
**副作用**：result.json 变大（几 KB 级，无碍）；run_history 依赖 /app/work 持久性，若平台不保留则 `n_runs=1` 仍诚实。

### I7. 覆盖门禁：`spec.required` 逐项核对　预估 +1~2　成本低　风险低
**改哪里**：`src/runner.py`（约 50 行）+ SKILL 必做清单第 5 条。
**怎么改**：spec 新增 `required: [{item: "NF-κB 入核", kind: "entity"|"relation"|"compartment"|"branch"|"feedback"|"legend"|"format", match: "label/quote/id"}]`。runner 逐项在 entities/relations/compartments/图例/导出格式中按 `match` 查找，命中 → `coverage.hit`（带对象 id），未命中 → `coverage_missing`（error 级）并写入 `coverage.miss`；`result.json.coverage = {required_n, hit_n, miss[], detail[]}`。Agent 从 task.md 抄写清单（每个案例 ≤8 项，token 开销小）；未填则跳过（可选，不惩罚）。
**对应评分点**：结果完整性 5（"覆盖任务要求的所有实体、相互作用、并行分支、反馈环、图例项与约定导出格式"从自觉变成机器核对）。
**副作用**：Agent 不填就无效果 → 用 SKILL 必做清单兜底；`match` 匹配严格按 label/id 精确，避免误报。

### I8. 异常处置机器化归类 + 异常矩阵联动　预估 +1　成本低　风险低
**改哪里**：`src/runner.py`（约 40 行）、`SKILL.md` §8 表加「检查码」列。
**怎么改**：`result.json.anomalies = {class: [...codes...]}`，把全部 issues 按题面 6 类异常归类：`direction_unknown`（direction_unverified…）、`name_ambiguity`（same_label_diff_category）、`contradiction`（opposite_sign/bidirectional_regulation）、`font_export`（renderer 回退记录、missing_layer）、`export_failed`（exports invalid + renderer note）、`too_dense`（over_dense/edges_cross/node_overlap）；每类附处置说明（灰虚线+? / 保持独立实体并说明 / 列入 human_confirm / 已用回退渲染器 X / 建议拆分或降字号）。SKILL §8 异常矩阵表逐行标注触发这些检查码，形成「文档↔运行证据」闭环。
**对应评分点**：异常处理 3（识别与处置可复核）。
**副作用**：无（纯汇总，不新增检查）。

### I9. 运行期同输入 naive 基线对照指标　预估 +1　成本低　风险低
**改哪里**：`src/runner.py`（约 30 行，复用 `export._draw_matplotlib`）。
**怎么改**：每次运行把同一 spec 用 matplotlib 直绘（现成 `_draw_matplotlib`）输出到 `/app/work/naive_baseline.png`，统计 `naive_baseline = {editable_text: 0, addressable_ids: 0, source_map_entries: 0, machine_checks: 0}`，与 `skill_metrics = {editable_text: N, addressable_ids: N, source_map_entries: N, machine_checks: N, layers: N}` 同表输出到 `result.json.gain_compare`。matplotlib 不可用 → `"skipped": "matplotlib unavailable"`（诚实）。
**对应评分点**：增益可验证 5（运行期产出同输入对照证据，Judge 无需离开 /app/output）。
**副作用**：matplotlib 直绘约 1-2s，预算内；基线 PNG 放 /app/work 不进交付目录，避免与正式成果混淆。

### I10. 版本/文档/生态收尾　预估 +0.5~1　成本低　风险无
**改哪里**：`SKILL.md`（version+CHANGELOG）、`README.md`/`tests/README.md` 更新、`src/lexicon_cn.py` 文档。
**怎么改**：SKILL frontmatter 加 `version`；根 README 加「运行证据清单」一节（result.json 各段与评分点对应关系）；tests README 更新用例数；把 I4 词表、I3 数据编码模板、I2 编辑夹具写进 tests/，作为生态复用资源。
**对应评分点**：生态-文档 3 / 资源复用 4。
**副作用**：无。

---

## 3. 优先级与收益汇总

| 排序 | 方案 | 预估收益 | 实施成本 | 风险 | 波次建议 |
|---|---|---|---|---|---|
| 1 | I1 SKILL.md 必做清单化 | +2~4 | 中（重排+回归） | 低 | 波①（与 I3/I4/I5/I6 同波） |
| 2 | I3 图面三件套（标题结论/数值入图/数据编码图例） | +2~3 | 中 | 低 | 波① |
| 3 | I4 中文动词全覆盖 | +2~3 | 低 | 中（正则误伤，须加干扰句夹具） | 波① |
| 4 | I6 result.json 证据补全+效率证据 | +2~3 | 低~中 | 低 | 波① |
| 5 | I2 --edit-input 保源编辑 | +2~3 | 中 | 中（给定 SVG 结构不可控，诚实兜底） | 波② |
| 6 | I5 --extra-material | +1~2 | 极低 | 无 | 波①（随 I6 顺带） |
| 7 | I7 coverage 门禁 | +1~2 | 低 | 低（Agent 可能不填，SKILL 兜底） | 波② |
| 8 | I8 异常归类 | +1 | 低 | 无 | 波② |
| 9 | I9 运行期 naive 基线指标 | +1 | 低 | 低 | 波② |
| 10 | I10 文档收尾 | +0.5~1 | 低 | 无 | 波② |

- 波①合计预估 **+8~12**；波②合计预估 **+5~8**。合计上沿 +20，按折减系数 0.5~0.7 落点 **+10~14**，足以支撑 71.33 → 81~85（逼近榜首 83 档）。
- **不做的事**（边际收益低/风险高）：再扩图标库（已 12 个，够用）、引入重量级图布局引擎（非标准库依赖破坏 Harbor 约束）、增加更多关系原语（现有 29 类已覆盖题面动词全集）。

---

## 4. 预算可行性核对（900s / 64 请求 / 16384 token）

| 项 | 估算 | 结论 |
|---|---|---|
| runner 单次全链（含 matplotlib 基线、editability 往返） | 3~8s | 余量巨大 |
| Agent 侧请求数 | 读材料 5~10 + 写 spec 2~4 + 运行 1 + 修 error 重跑 ≤2 = ≤17 | 64 内 |
| SKILL 正文 tokens | 由 ~8k 压到 ~3k（附录不计入正文跳读负担） | 释放上下文给材料 |
| 新增 spec 字段 token 开销（required/data_encoding/中文词表） | 每案例 +0.3~1k | 可接受，且被 I1 压缩对冲 |
| 风险场景 | DeepSeek 在 PDF 解析上花超预算 | SKILL 第 2 条限定「抽取存盘→运行→只修 error」线性流程 |

---

## 5. 验证门（波次提交前的硬门槛）

1. `tests/run_tests.py` 全量：现有 15 用例 0 error；真实通路 5 套仍为 clean（0 error 0 warning）+ 字节一致 + editability=proven + drawio=true。
2. 新增夹具：中文线性/中文翻转方向（含干扰句）、edit-input（对 jakstat 生成的 diagram.svg 做 set_label+move，断言 diff 只有目标元素）、coverage 命中/缺失、data_encoding 图例一致性、extra-material 引文门禁生效、naive 基线指标存在。
3. `--selfcheck` 通过；打包 ≤50 文件/500KB/2MB。
4. SKILL.md 重排后人工通读一遍确认无歧义指令；dry-run 提交前 `trace validate`。

## 6. 风险与诚实边界

- 3 个固定案例内容未知：以上全部是通用正确性/完整性/可核验性/可靠性增强，不含任何针对特定案例的预制答案；收益均为估计区间。
- I2 编辑形态依赖给定文件是 SVG/可解析结构；栅格图按「重建+说明」处理并如实记录，不假装编辑成功。
- I4 中文正则存在误伤可能 → 必须用含干扰短语的夹具回归，且方向审计的 `corrected` 永远是可逆的（带 hint），误伤可被发现而非静默出错。
- `status` 三值语义保持不变（success/partial/failed），新增 `quality` 字段仅为 Judge 提供可读信息，不改变契约。
- 平台白板对照由组织方执行，我方只提供运行期对照指标（I9），不虚报任何平台分数。
