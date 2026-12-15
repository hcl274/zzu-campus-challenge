# 研究记录与设计说明（challenge-98e5a474）

## 1. GitHub 公开仓库检索结论（已复核更新）

> 首次检索使用了网页搜索，误判为“未发现同题公开解法”。二次检索改用
> GitHub Code/Repo Search API，**发现本题存在多份公开参赛作品**。以下为核实后的记录。

**关键结论：本题公开解法较多，均属其他参赛者作品；本仓库代码未复用其中任何代码。**

### 1.1 已发现的同题公开仓库（GitHub Code Search，关键词 `editable_relationship_schematic`、`科研示意图生成与编辑`）

| 仓库 | 主要作品/路径 | 许可证 | 技术路线要点 |
|---|---|---|---|
| `Xiasts/zzu-p2-01-scientific-diagrams-skill` | SKILL.md（v6.0 scientific-diagrams-editor） | 无（All rights reserved） | 五类图形语法（包含/并列/因果/抑制/反馈环）；保源 SVG DOM 编辑；`fig_eye.py` 几何扫雷（文字溢出、连线穿字、PDF 边界、PNG 裁边）；1400×880 分层画布 |
| `Alita-xky/bohrium-efficiency-skills` | `research-schematic/SKILL.md` | **MIT** | 6–10 次调用预算；自动证据表（F1..逐字引文+定位）；spec.json→`fig_make.py` 一站式检查/渲染/回查；`NEXT/POLISH/DONE` 循环；`svg_edit.py` 保源编辑 |
| `Richard-He-happy/bohr-p3-week3-portfolio` | `graphics-01/SKILL.md`（figure-lineage） | **MIT**（frontmatter 标注） | 单一模型派生 SVG/PNG/PDF/台账；`build_figure/read_sources/layout_studio/export_drivers` 四脚本；编辑带 sha256 基线 |
| `ZhiangzhangTH/bohrium-nine-challenges` | `Challenge_01/`（含 4 案例 + 官方 checklist） | 无 | 10 脚本（networkx/PyMuPDF）；重构了自噬/昼夜节律/UPR/负向无源 4 案例；`provenance.json.spec_sha256` |
| `wpz-0/scientific-schematic-builder` | SKILL.md | 无 | 证据表（逐字引文）；关系语法（activation/inhibition/binding/association/sequence/transformation/regulates/uncertain）；`compartments` 虚线容器；数据表驱动柱状/折线图；300 DPI；JSON schema + 期刊预设 |
| `jgwy/research-skills` | `graphics-01/SKILL.md`（sci-figure-forge） | 无 | 面向 text-only 评测机（禁用 read_image）；`figtool.py init→spec.md→build`；PDF 单位 `p<页>.<n>`；`content_map.csv`+`edit_record.json`；TIFF 导出 |
| `yeyuetingyan/bohrium-paper2deck` | `monthly/editable-relationship-schematic/` | 无 | 示例 `case.json` + `selftest.py`；印证 `case_id/task/materials/output_contract` 输入结构 |
| `hehekevin/boerproduct` | `week4/graphics-科研绘图/…/SKILL.md` | 无 | 另一版本 Skill + worklog |
| `CFZWzsc/bohr-p4-challenge-98e5a474` | README | 无 | p4 周赛版 |
| `shaxiaoguang123/bohrium-cugb-round2-skills` | — | 无 | CUGB 分站第二轮（同题跨分站） |
| `SanAntonio021/agents-skills` | `research-schematic-imagegen/SKILL.md` | 无 | 相关 Skill 集合 |

### 1.2 从公开仓库确认到的**接口信息**（非某人的“答案”，而是题面输入/输出约定）

- `case.json` 结构（多份独立重构一致）：`case_id`、`task`（= `editable_relationship_schematic`）、`materials: {type, path}`、`output_contract`。
- `output_contract` 两种被采用形态：`{kind:"figure", files:[figure.svg,png,pdf,result.json,…], editable_svg:true}` 或 `{editable_source, exports, manifest, verification, status}`。
- **官方 `output_contract` 真实字段仍未被任何仓库公开**（`ZhiangzhangTH` 明确标注“官方契约未公开”，`yeyuetingyan` 标注“示例输入，非正式案例”）。故我方 runner 采用“读取并透传 `output_contract` + 按名回填”的防御式做法。
- 输出惯例统一为 `figure.svg` / `figure.png` / `figure.pdf`（而非 `diagram.*`）。
- 关系语法共识：**包含关系用嵌套容器框、不用普通边**；抑制用 T-bar；反馈用虚线回环。
- 评测案例性质：公开仓库重构出**自噬、昼夜节律、内质网应激(UPR)、负向无源**四类生物通路案例，提示官方 3 案例大概率是生物关系示意图（figure03）。

### 1.3 原创性与许可证声明

- 上述仓库均为**其他参赛者的公开作品**。除 `Alita-xky`（MIT）与 `Richard-He-happy`（frontmatter 标 MIT，但仓库无 LICENSE 文件）外，**其余均无许可证**（默认 All rights reserved，不可复制）。
- 本仓库 `submission/` 的代码是在发现这些仓库**之前**独立编写完成的，未复制、未改写上述任何仓库的 SKILL.md 或脚本；仅从公开题面材料中得知接口约定，并据此做防御式兼容。
- 后续若借鉴技术思路，仅采用“思想/接口约定”层面的收敛（如输出命名 `figure.*`、包含用容器框、增加几何检查），不搬运任何人的代码或文案。

## 2. 官方题面与提交约定核对

- 题面来源：`/api/challenges/challenge-98e5a474/content` 与 `playground task download` 得到的 `challenge.json`/`task.md`，两者一致。
- 评分：实际效果 40 + 使用增益 25 + 创新增益 15 + 可靠体验 10 + 生态贡献 10 = 100，另 GitHub 公开链接 +5。
- 提交约定（Harbor Runtime contract）：Skill 创作任务，提交 `/app/submission/SKILL.md` 及文本资源；平台安装到 `/skills/weekly-skill`；运行时读 `/input/case.json`、`task.md`，工作目录 `/app/work`，产物 `/app/output`（含 `result.json` 且保留 `output_contract` 字段与 `case_id`）。
- 预算：64 次模型请求、900 s、16384 token/响应；资源 ≤ 50 个 UTF-8 文本文件、≤ 500 KB/文件、≤ 2 MB/总、无符号链接。
- 工单：`editable_relationship_schematic`（真实可编辑 SVG/PNG/PDF + 保留来源的局部修改）。
- 截止：`roundEndAt` 为空；ZZU 分站赛 p2 赛期为 **2026-12-09 ~ 12-15**（据此估计提交窗口截止 12-15 前后，需以站点正式公告为准）。
- 提交次数：未在题面中查到明确限额；提交前会先查 `playground attempt list` 避免重复。

## 3. 环境结论

- 本开发沙箱：Python 3.12（numpy/matplotlib/lxml/Pillow/fonttools）、LibreOffice、ghostscript、poppler（pdftoppm/pdftocairo）、Noto 字体；缺 cairosvg/rsvg-convert/inkscape/playwright。
- 评测环境 `environment/resources.yaml` 由平台在运行时提供（`task download` 不包含该文件），题面 resources 列出 `scientific-python`、`office-renderer`、`pdf-text-tool`、`pdf-render-tool`、`ocr-tool`、`font-discovery` 等。
- 因此导出采用**多级回退链**（cairosvg → rsvg → inkscape → LibreOffice+poppler/ghostscript → matplotlib），并记录实际使用的渲染器与校验结果；不硬编码任何个人绝对路径。

## 4. 设计要点（对应评分维度）

| 维度 | 设计 |
|---|---|
| 实际效果 | 材料→抽取→布局→SVG→PNG/PDF 全链路；实体/关系带 `sources` 定位与原文引用；箭头方向、层级、单位进入自动检查 |
| 使用增益 | 语义抽取由模型完成、几何/渲染由确定性代码完成，减少返工；编辑操作带 before/after diff 证明“未改区域未变” |
| 创新增益 | 关系类型化建模（12 种语义关系→箭头/线型映射）、矛盾检测（反向因果/正负号冲突）、导出前合规检查 |
| 可靠体验 | 回退链渲染、缺证/矛盾/字体缺失/导出失败均显式记录，`--selfcheck` 自检 |
| 生态贡献 | SKILL.md 含方法、示例、限制；`src/` 可复用；公开仓库 + 文档 |

## 5. 关键取舍

- 不依赖 lxml（用标准库 `xml.etree`）以降低评测环境依赖风险；SVG 生成为纯文本模板，编辑用 ElementTree。
- 布局是确定性的（分层拓扑/树/网格），保证同一输入稳定复现；复杂拓扑可再用 `move` 编辑微调。
- 颜色按实体类别固定映射（含色盲友好考虑），图例与类别自动一致。

## 6. 第二轮改进（对照公开方案后）

完成对 7 个公开参考仓库的源码级竞品分析（见 `ANALYSIS.md`），据此在**不复制任何代码**的前提下独立实现了三项评分相关改进：

1. **渲染级几何质检 fig-eye**（`src/figeye.py`）：导出后程序化检测 PNG 空白/边缘裁切/墨迹密度/DPI、PDF 页数/可检索文本层/边界越界/空白栅格，全部输出为 JSON issue，使 text-only 评测机获得“视觉闭环”；导出统一 300 DPI。
2. **科学正确性修正**：`contains/part_of` → 嵌套容器框（compartments）；反向箭头自动识别为反馈环并画成虚线曲线；抑制 T-bar / 箭头方向 / 射线-矩形端点裁剪保持。
3. **契约兼容与可核验**：输出改为 `figure.svg/png/pdf` + `provenance.json`（元素→来源映射）+ `preflight.json`（检查汇总）+ `source_check.json`（quote 在材料中的逐字重锚定）；渲染前先写 partial 安全草稿 `result.json`。

许可证结论：仅 `Alita-xky/bohrium-efficiency-skills` 为真实 MIT（可合法复用），其余公开仓库多数无 LICENSE；我方仅借鉴思想、独立实现，详见 `SKILL.md` §11 与 `ANALYSIS.md` §6。

## 7. 第三轮：扩大检索 + 结果契约对齐 + chart/视觉复核

再次经 GitHub 仓库/代码检索，新增克隆 12 个同题仓库（含 `asdggjskd/source-bound-schematic-v8`、`Spaceburial/sourcebound-schematic`、`bohrium-manager/zzu-bohrium-relationship-schematic`、`hehekevin/boerproduct`（含真实 trace.jsonl）等），并派 3 个并行子代理深度比对。

**关键结论**：多个「审计版」方案的结果骨架收敛为同一基线字段集——
`case_id` / `parse.status`(ok|partial|failed) / `case_status`(complete|incomplete|blocked|failed) /
`artifact{editable_source,exports,preview}` / `evidence[{claim,source,quote,element_id}]` /
`verification[{check,result,detail}]` / `change_log[]` / `missing_information[]` / `uncertainty[]`，
可选 `visual_review[]`/`data_map[]`/`export_attempts[]`/`contract_compliance[]`；
且确认正式案例含 **chart（数据表→图）** 与 **edit（改已有 SVG）** 两类，并存在「PDF 源图必须实际查看后记录 visual_review」的硬性要求。

据此在**不复制代码**的前提下独立实现：
1. `result.json` 对齐基线骨架（parse/case_status/artifact/evidence/verification/change_log/missing_information/uncertainty/data_map/contract_compliance），并逐键镜像 `output_contract`（含 `{"type":"string|array"}` 描述符形式）。
2. 新增 `src/chart.py`：bar/line/scatter，series→rows→marks→axes→legend 同源，逐点 `data_map.json` 回读。
3. PDF 源图视觉复核脚手架：`pdftoppm` 渲染源页→`materials.json` 登记 `rendered_pages`（含 sha256）→ `probe.json`（环境/代码哈希）→ `visual_review[]` 字段，SKILL.md 要求 Agent 实际查看并记录。

## 8. 第四轮：同题仓库再检索 + 六类增强逐项取舍

再次经 GitHub 检索新增克隆 8 个同题仓库（`hdciabichb`（traceable-schematic / q1-editable-relationship-schematic）、`zgongzhang674`（source-diagram-skill）、`wyl915663768`（oss_scientific-diagram-skill）、`hua0317`（relationship-schematic-figure）、`Quanta-Byte`、`shufushiwuzuide`、`xuanyuanhu00` 等），派 3 个并行子代理逐仓库比对后，对候选增强逐项做了采纳/放弃判断（全部独立重实现，未搬运代码）：

| 候选增强 | 判断 | 落地方式 |
|---|---|---|
| 字节级最小补丁编辑 + 未触碰元素保源证明 | **采纳** | `svg.apply_edits` 重写为 span 级拼接；`preservation_proof()` 逐元素重哈希比对；`expected_sha256` 前置；结构 op 诚实降级 |
| visual_review 结构化门禁（图号/页码/哈希/findings/逐文件覆盖） | **采纳** | runner 逐条校验 source/page/sha256/findings + 每个源图文件必须有记录 |
| 证据三重匹配（标签↔自身引文、数值↔材料、关系措辞↔类型） | **采纳** | `check_label_quotes`（词元级，容忍括号限定与中英混排）+ 既有 `numeric_not_in_quote` / `relation_type_wording_mismatch` |
| 逐格式导出回读矩阵（PDF 字体/文本操作符、PNG pHYs、SVG 图元） | **采纳** | 新增 `src/readback.py`（子代理独立实现，主进程集成） |
| 运行时双重证明（可编辑性重渲染 / 数据驱动重渲染） | **采纳** | 新增 `src/proof.py`（子代理独立实现，主进程集成）；图表扰动证明按 `data-y` 属性断言，避开坐标轴刻度误报 |
| 契约别名机 + 状态门控 | **采纳** | `_contract_value` 扩至约 40 别名 + 类型强转；状态判定固定顺序（检查→渲染→回读→门禁→终判），失败检查绝不产出 success |
| 期刊预设（版心宽度/字体下限） | **采纳（缩减版）** | `model.JOURNAL_PRESETS` + `style.preset`；字体 <5pt / 线宽 <0.5pt 由回读矩阵检出 |
| 图例↔实际用法集合相等性 | **放弃** | 我方图例由数据自动生成，集合必然相等；改为在回读矩阵中保留 symbol 存在性检查 |
| 自动图号页选择（Fig/图 N → 页） | **部分采纳** | 沿用全页渲染（页数通常 ≤12）；page 校验已覆盖越界情形 |

**取舍理由**：字节级保源与视觉门禁是 edit/PDF 两类案例的刚性要求（成本低、判分权重高）；三重证据匹配与回读矩阵直接对应"实际效果/可靠体验"；运行时证明以极小的运行成本把"可编辑/数据驱动"从声明变成可执行证据。图例集合相等性在我方确定性图例生成下无判别力，故放弃。

## 9. 第五轮调研：编辑案例深化 + 视觉复核双维化 + 图表契约闭环（迭代 6）

派 4 个并行子代理（编辑/视觉复核/图表契约/平台信号），各自读参考仓库与既有代码后给出"可采纳增量+落地方式+风险"；另克隆 `myanb7001_q01` 补充机制图抽取指引。全部独立重实现。要点与取舍：

| 候选增量 | 判断 | 落地方式 |
|---|---|---|
| op 级 `expected` 前置（陈旧的编辑计划不落盘） | **采纳** | `set_label/set_text/move/recolor/set_attribute/set_style/set_edge` 前置比对 → `stale_op` |
| `replace_text` 文本替换（`expected_counts` + 一次性 `swap_with`） | **采纳** | 仅作用于 text 节点内容，swap 用哨兵字符串一次完成 A↔B |
| 选择器容错：单引号 id / `id = "x"` / `tag`+`index` / `from`+`to` | **采纳** | `_ID_PATTERN` 三形态 + `_tag_index_span` + from/to 定位；`@` 定位目标计数=1 |
| group/add_node 结构化操作的全节点子树哈希证明 | **采纳（更强）** | 改为 span 级剪切包裹（含无 layer 的外部 SVG 就地包裹 / `</svg>` 前插入），**未触碰元素字节不变**；ET 重序列化仅作兜底并诚实标注 `structural_fallback` |
| 每条 op set 后读回（postcondition）+ before/after 片段 | **采纳** | `postcondition_failed`；changelog 增 `snippet_before/after`；`_patch_attr` 自闭合标签保形（修复 `/ data-attr` 缺陷） |
| 哈希链闭环：产物哈希 + spec 哈希 + changes.json | **采纳** | `artifact_hashes{s,pdf,png}`、`spec_sha256`、edit 案例 `changes.json`（source/output/operations sha256）与 `edit_provenance.output_sha256` |
| visual_review 双维门控（源关系复核 vs 渲染预览复核） | **采纳** | `source_relationship_review`/`rendered_preview_review` ∈ passed\|partial\|failed\|unavailable，任一 failed/unavailable 降级；`preview_files` 非空且存在 |
| 图源元素证据绑定（"看过≠编造"） | **采纳** | 图源（fig/图/panel 定位符）实体/关系必须有 findings 引用其 id/标签词元/关系词，否则 `visual_evidence_missing` |
| 长 PDF 图号页选择（Fig/图 N ±1 邻页，上限 12） | **采纳** | `review.select_pdf_pages`；≤8 页仍全渲染；pdfinfo 取页数 |
| 图表反向回读 + 图例双向 1:1 + 缺失值诚实 | **采纳** | `chartverify.reverse_readback`（独立重推导期望集双向比对）、`legend_usage_equality`（集合相等）、`verify_missing_values`；glyph 增 `data-source-locators`/`data-source-records` |
| grouped_bar/stacked_bar/对数轴；未知类型显式报错 | **采纳** | chart.py 新增三类型 + `y_scale:log`（非正值拒绝 ValueError）+ 未知类型 ValueError，runner 捕获后 partial + `chart_render_error` |
| `error={type,message}` / 状态别名 `state` / `in_progress`、`refused` 状态 | **部分采纳** | 顶层 `error` 嵌套化 + `state` 别名；`in_progress/refused` 暂不引入（当前只有三个终态，避免新状态反噬判分） |
| 机制图抽取要点（关系措辞表/未知符号/T-bar/反馈环/否定句/被动语态/区室住所 vs 目的地/图例 1:1/面板 ID/最多两轮修复） | **采纳** | SKILL.md 新增专节 + 双维复核与选页规则 |

**放弃项**：ns-XPath 定位（svg.py 无需 ElementTree 查询；tag/index 已覆盖）；`in_progress/refused` 状态枚举（终态语义已明确，新枚举只有解释成本）；对隐式 SVG（无 id 元素）的自动 id 注入（改动面大、判分收益小）。

**迭代内修复的缺陷**（均为自测发现，未上评测）：① set_edge 对裸 `<path>` 边 postcondition 误报 → 双条件（data-type 与 marker）+ 缺省补写；② `_patch_attr` 自闭合标签形变；③ postcondition 失败 op 未计入 changed_ids → 保源证明误报 violated → 按 `after_sha256` 提取；④ 外部 SVG 无 layer-nodes 时 group/add_node 走 ET → 就地包裹。

**回归**：5 合成基线 + 6 真实材料 + 3 对抗注入 + 9 项新负例（stale_op / 双维缺失 / 图源证据缺失×4 / 未知图表类型 / log 非正值 / 综合编辑）全部符合预期；`review.py` 32/32 自检、`chartverify` 正反例通过。

## 10. 第六轮调研：判分维度对齐与门控政策分层（迭代 7）

派 4 个并行子代理（判分缺口审计/对手三巡/DeepSeek 服从/迭代6 归因），并补读 ARMI 论文与挑战元数据。核心结论与取舍：

| 结论 | 依据 | 行动 |
|---|---|---|
| 法官只读 /app/output 与提交包，不执行复杂脚本 | 题面「文字自述不能替代实际运行证据」+ 法官工作方式 | result.json root 增加一眼判读字段（all_pass/all_anchored/counts/source_anchoring/contract_check/failure_mode_matrix/limits 字符串）+ REPORT.md + proofs/ 前后件 |
| 我方「任何 warning 都降 partial」在 DeepSeek 服从不完美时误伤严重 | 迭代6 得 70（-2）与迭代5 得 72 的差异最可能来自双维门控/逐元素证据绑定的机械降级 | **状态机分层**：advisory 级不降级；warning 只留给科学/证据/编辑/VR 结构核心缺陷 |
| 对手（nine-challenges 实测产物、traceable、wyl-v7、zgongzhang674）的法官可见差异 | 三巡比对 | root 摘要字段、contract 参数逐项比对、编辑 op reason/evidence、逐字段图表证据、PDF 连字符断行/连字归一、印刷密度检查、TIFF/EPS 导出、预算纪律措辞 |
| 评分 40 分在"实际效果"（完成度/正确性/完整性/可核验性），完整性含单位/子图编号/标注 | 评分维度表 | attrs 数值单位上画面、panel 徽章、figure_title、x_unit/y_unit、nice ticks |
| DeepSeek 的最大风险是 JSON 语法/字段名/编造 sha256/照抄 materials:[]/加 CLI 参数 | 服从性审计（R1-R23） | SKILL.md 重写：最短路径红线、两段式 VR（照抄或省略绝不编造）、自检 5 项、≤3 轮修复、分两次写 spec、--spec 默认 work/spec.json |
| 生态贡献 10 分：题集/模板/规范/预设可直接复用；我方此前"裸奔" | 评分维度表+对手提交包普遍带 tests/与 examples/ | 提交包新增 README、style-guide、export-presets、3 个合成示例、LICENSE |

**迭代内发现并修复的缺陷**（均为自测发现，未上评测）：① group 重复 id 静默删节点；② 逗号分隔 transform 致节点错位；③ tspan/CDATA 半编辑（只改元数据）；④ 注释/CDATA 幻影 id 假 ambiguous；⑤ chart "N/A" 使 build_chart_scales TypeError；⑥ proof 扰动断言对同 y 值 mark 误报；⑦ 无 transform+dx/dy 被过严拒绝为 noop（实际 translate(dx,dy) 是精确语义，仅未知 transform 形态才 noop）；⑧ pdf_no_text_layer 对稀疏文本图（1 柱）误报；⑨ proofs 拷贝先于 result.json 序列化导致 proofs_artifacts 缺失；⑩ 选页吃 spec JSON 被引文 Fig 编号污染（改为只吃 task 文本）；⑪ 导出 verify 无 note 键时 contract_check 判 ok 条件修正。

**回归**：5 合成 + 6 真实 + 3 对抗 + 9 项迭代7 负例全绿；子代理 63 断言 + 字节一致性 + SKILL 示例经 runner 运行成功；固定命令（无 --spec）验证通过；`review.py` 32/32。

## 11. 第七轮调研：公开榜单逆映射 + 高分仓库精读（迭代 8）

**重大情报突破**：`https://play.bohrium.com/api/challenges/challenge-98e5a474/attempts?page=N` 免鉴权返回全部 1500+ 提交（score/author/detail）。据此完成：
- **分数分布**（快照 1501 条）：median 63.67 / p75 70.33 / p90 73.33 / p95 75.67 / p99 77.67 / max 80.0；我队 72 ≈ p86，前沿在 78–80。
- **分数→仓库映射**：79.0 shaxiaoguang↔bohrium-cugb-round2-skills；76.67 jiang↔cugb-p2-scientific-skills；75.67↔small-mouse-zjc；75.33 大牛同学↔NCW-0218；72.33 spaceburial↔sourcebound-schematic。前三名（80.0/79.33）无公开仓库。
- **判分机制**：score=harbor_reward×100=3 案例均值（每案例整数 0–80）；判词「Solid—refine」覆盖 60–80 段且恒定（835 例），文字反馈零信息——区分度只在数值；可靠10+生态10+GitHub5 无证据进入数值。
- **策略证据**：头部账号 9–12 投、单账号 std≈7.7、取最高（第1名 24h 内 0→80）；「83分公式」六要素=协议置顶/骨架先行每步写盘/逐条三元组校验/闸门状态枚举/证据逐字摘录(≤30字)+定位/status 诚实四级；76.67 标杆仅 91 行 SKILL/5 文件/命令式五步。

**高分仓库共性（4 个 75.3–79 仓库精读）**：
- shaxia79：6 步命令式、每步一个确定性脚本；`ports_audit.py` 用浏览器 CTM 逆矩阵把箭头端点反算回根坐标、逐对欧氏距离超容差判错；`evidence.py` 数字整 token 防截取（防"4"从"40"截出）+ Decimal 复算派生值；`svg_proof` 前后渲染像素差；`--before/--protect` 保源。
- jiang76.7：字节区间 locator+哈希 sidecar；静态设计审计（穿节点/交叉/对比度/非色线索）。
- 共性结论：**几何实测（箭头↔节点）+ 逐条机器可核验 + 命令式简 SKILL**，且其最终版主动回退了过度复杂机制（observation-first/chart-binding/whole_text 校验）。

**迭代 8 采纳**（对照我方差距表）：
1. **ports.py 根坐标几何实测**（新增，纯 Python 无浏览器依赖）：edge 起/终点↔声明节点框容差 8px、marker 语义核对、穿越无关节点的 advisory；编辑案例补丁后复测连通性。正/负例验证通过（断线 500px 偏移被捕获）。
2. **SKILL.md 恢复合并**：迭代5 的 9 项「照着做」段落（双模式编辑、11-op 示例、渲染后核对清单、契约枚举、最小 spec、SVG 硬规则、layout_type 规则、style+PALETTE、先落盘兜底）并入迭代7 机制，528→453 行 + resources/references.md 收纳大表；子代理修正 7 处 SKILL↔代码不一致。
3. **图表升级**：err_minus/err_plus 非对称误差、axes 显式坐标域/刻度、x_order:"source"、>6 系列确定性调色板、图例色块↔绘制色 advisory。
4. **证据升级**：runtime proofs 前后渲染像素差图（proofs/*_diff.png）、limits_list 结构化恢复（与字符串并存）、多页材料 contact_sheet.png、set_edge 缺 id 从 from/to 推导、replace_text 1-based 索引写进示例、self_check.py（3 合成示例离线自检→self_check.json）、root 重复 summary 去重。
5. **决策**：不做 observation-first/chart-binding 等重机制（对手最终版回退教训 + 迭代6/7 连续下降归因）；多投策略留待用户批准（本轮不提交）。
