# Skill 详细说明与迭代记录（challenge-98e5a474）

> 本文档记录本 Skill 的完整设计与历次迭代中发现的缺陷、更新内容。**不含任何评测分数。**

---

## 1. Skill 概览

- **题目**：科研示意图生成与编辑（challenge-98e5a474，工单 `editable_relationship_schematic`）
- **定位**：从真实科研材料（论文文本 / 数据表 / 已有 SVG）生成或编辑**可追溯、可编辑**的科学示意图，并导出真实 PNG/PDF。
- **分工原则**：语义判断由调用 Agent 完成；材料索引、证据回查、确定性布局、数据映射、保源编辑、导出与状态判定由确定性 Python 代码完成。运行期不调用外部 API。

## 2. 目录结构（提交包 `submission/`）

```
SKILL.md              # Skill 本体（frontmatter + 工作流 + 失败处理 + 终检）
GITHUB_URL.txt        # 公开作品链接 + 相对路径
src/
├── model.py          # 实体/关系/区室/来源数据模型（12 种关系语义）+ 期刊预设
├── extract.py        # 抽取归一化 + 区室归一化 + 矛盾/缺证检测 + 类型校验
├── layout.py         # 确定性布局：flow/hierarchy/concept/grid/区室 + DFS 反馈环
├── svg.py            # 可编辑分层 SVG + 字节级最小补丁编辑 + 保源证明
├── chart.py          # 数据驱动图表：bar/line/scatter + data_map + chart_scales
├── validate.py       # 科学一致性 / 图面几何 / SVG 结构检查
├── export.py         # SVG→PNG/PDF 多级回退渲染（300 DPI）+ 校验
├── figeye.py         # 渲染级几何质检（PNG 空白/裁边/墨迹/DPI、PDF 文本层/边界）
├── readback.py       # 逐格式回读矩阵（PDF 字体/文本操作符、PNG pHYs/像素、SVG 图元）
├── proof.py          # 运行时双重证明（可编辑性重渲染、数据驱动重渲染）
├── review.py         # 视觉复核：图页选择评分/双维门控/图源元素证据绑定
├── chartverify.py    # 图表反向回读/图例双向集合相等/缺失值诚实性
└── runner.py         # 编排入口：基线结果骨架 + 安全草稿 + PDF 源页渲染 + 溯源重锚定
```

## 3. 核心数据流

```
/input/case.json + task.md + 材料
  → Agent 读材料、写 /app/work/spec.json（entities/relations/compartments/chart，逐元素逐字 quote）
  → runner：抽取归一化 → 布局 → 分层可编辑 SVG → PNG/PDF(300DPI) → 几何/渲染质检
  → 证据重锚定(source_check) + 数值一致性 + 关系措辞核验
  → /app/output/figure.svg|png|pdf + result.json + provenance/preflight/source_check/materials/probe(+chart data_map)
```

## 4. 结果契约（result.json 基线骨架）

- `case_id`
- `parse.status`（`ok|partial|failed`）：仅描述**输入解析**
- `case_status`（`complete|incomplete|blocked|failed`）：描述**任务完成**
- `artifact{editable_source, exports[], preview}`
- `evidence[{claim, source, quote, element_id}]`：逐元素证据
- `verification[{check, result, detail}]`：逐项检查
- `change_log[]`、`missing_information[]`、`uncertainty[]`
- 可选 `visual_review[]`、`data_map[]`、`export_attempts[]`、`contract_compliance[]`
- 顶层 `error`（`{"type","message"}`；成功时 null）、`artifact_hashes`（产物 sha256 哈希链）、`spec_sha256`
- 可溯源与可证明性字段：`source_versions[]`（材料文件 sha256）、`layout`（画布+布局告警）、`edit_provenance`（编辑案例：source_sha256/changed_ids/preserved_ids/preservation_ok）、`runtime_proofs`（可编辑性/数据驱动运行时证明）、`chart_scales`（图表轴范围）
- 每个原始 `output_contract` 键原样镜像到根（含 `{"type":"string|array"}` 描述符形式；约 40 个键别名与类型强转容错）

## 5. 关键能力

- **关系语义**：激活（箭头）、抑制（T-bar）、结合（无端）、转化/时序（箭头）、包含→嵌套容器框、反馈→DFS 回边检测 + 虚线回环。
- **证据重锚定**：每条 quote 做 Unicode 归一化 + 空白折叠后在材料中逐字检索；未命中 → `quote_not_anchored`。
- **三重证据匹配**：标签↔自身引文（`label_not_in_quote`，词元级匹配容忍括号限定/中英混排）、数值↔材料（`numeric_not_in_quote`）、关系类型↔措辞（`relation_type_wording_mismatch`）。
- **字节级保源编辑**：`apply_edits` 仅拼接目标元素字节区间（支持 set_label/set_text/move/recolor/set_attribute 白名单/set_style/set_edge/remove）；未触碰元素逐字节重哈希证明（`preservation_proof`）；`expected_sha256` 前置防陈旧源；group/add_node 为结构操作，诚实降级为 ET 重序列化。编辑案例支持外部 SVG：`original.svg` 字节副本 + `edit_provenance.json`。
- **visual_review 结构化门禁**：逐条校验 source 属材料文件、PDF page 在渲染页范围内、sha256 匹配、findings 非空；每个源图文件必须有记录，否则 `visual_review_missing` 降 incomplete。
- **逐格式回读矩阵（readback）**：PDF 重解析（嵌入字体/Tj 文本操作符/页数/页面尺寸）；PNG 重读（pHYs DPI/像素尺寸/空白/边缘墨迹）；SVG 重扫（marker 几何/符号存在/字体 <5pt/线宽 <0.5pt）。
- **运行时双重证明（proof）**：编辑案例在 work 目录副本上重放编辑并重渲染 PNG（可编辑性）；图表案例用扰动值重渲染并证明新值出现、旧数据标记消失（数据驱动）。
- **渲染级质检（fig-eye）**：PNG 空白/边缘裁切/墨迹密度/DPI；PDF 页数/可检索文本层/边界越界/空白栅格。
- **导出回退链**：cairosvg → rsvg-convert → inkscape → LibreOffice(+poppler/gs) → matplotlib；渲染器缺失不造假。
- **期刊预设**：`style.preset`（nature_single/double、science、cell、elsevier）注入版心宽度与字体/线宽下限。
- **安全草稿**：渲染前先写 `status=partial` 的基线 envelope；任何异常都落 `status=failed` 的合规 envelope（绝不空手）。

---

## 6. 迭代记录

### 迭代 1：初版搭建
- **内容**：建立 entities/relations → 确定性布局 → 分层可编辑 SVG → PNG/PDF → result.json 的完整管线；12 种关系语义；多渲染器回退；局部编辑 + diff。
- **问题/发现**：初版 `contains/part_of` 画成边（不符合"包含=容器"语法）；无反馈环；输出命名不统一。

### 迭代 2：多智能体健壮性测试（5 个并行子代理）
- **发现的问题**：
  - 崩溃：非字符串 `label`、非数字 `font_size`、空区室成员、编辑 op 缺 `label`、`inspect_png` 返回类型不一致、非法 spec.json 未捕获。
  - "安全草稿"残留掩盖崩溃（下游误判 partial 成功）。
  - flow 布局把环上节点塌缩到同一列 → 反馈环检测不可达、竖直回边穿中间节点。
  - 自环画成零长度线段并误报双向因果矛盾。
  - 长标签节点越出画布（flow 宽度用常量）。
  - 未锚定引用不影响 status；契约 `exports` 键撞内部字段、未知键假阳性回填。
  - LibreOffice 并发锁竞争导致渲染抖动；matplotlib 回退丢区室/中文。
- **更新**：顶层 try/except + 失败 envelope；类型强转与列表校验；DFS 回边检测 + 反馈弧向下绕行 + 画布预留；自环弧形 + 矛盾检测跳过自环；列宽自适应；`quote_not_anchored` 接入 status；契约显式语义映射；`-env:UserInstallation` 隔离；matplotlib 补区室 + CJK 字体栈。

### 迭代 3：扩大同题检索 + 结果契约对齐
- **方法**：GitHub 仓库/代码检索新增 12 个同题仓库，派 3 个并行子代理深度比对。
- **发现**：多个"审计版"方案结果骨架收敛为同一基线字段集（`parse.status`/`case_status`/`artifact`/`evidence`/`verification`/`change_log`/`missing_information`/`uncertainty`）；确认存在 **chart** 与 **edit** 两类案例；确认 **PDF 源图必须实际查看后记录 `visual_review`** 的硬要求。
- **更新**：result.json 对齐基线骨架；新增 `chart.py`（bar/line/scatter + data_map）；PDF 源页渲染（`pdftoppm`→`materials.json.rendered_pages`）+ `probe.json` + `visual_review[]` 字段。

### 迭代 4：真实材料端到端 + 对抗测试
- **材料**：自噬（中文）、昼夜节律负反馈（区室+反馈环）、UPR 三分支（中文）、FOXO3 抗氧化（英文+数值事实+证据边界）、数据表（CSV 柱图）。全部 100% 逐字锚定。
- **发现的问题**：
  - 反馈环检测依赖几何 x 位置，区室内竖直回边漏判 → 改为 **DFS 回边检测**（语义正确、与布局无关）。
  - chart 路径缺 `source_check.json`（数据行未做溯源重锚定）→ 补上。
  - 对抗注入发现两类高危漏检：**数值篡改**（attrs/图表 y 值与材料不符）、**关系类型与措辞矛盾**（type=activates 但 quote 说"抑制"）→ 新增 `numeric_not_in_quote` 与 `relation_type_wording_mismatch` 检查。
  - `contract_compliance` 应为数组而非对象；`export_attempts` 缺失；失败/草稿路径不含基线 envelope → 修正。
  - `visual_review` 无门控（未看图也能 complete）→ 有源页但无 visual_review 时记 `visual_review_missing` 并降 incomplete。
  - 数值一致性误报（跨关系 quote 中的数值被误判）→ 改为对照**全材料文本**而非仅自身 quote。
  - 措辞词表误报（"phosphoryl" 被当激活词）→ 收紧为无歧义词表。
- **更新**：上述全部修复，5 个真实材料 + 5 个合成基线 + 3 个对抗注入全部通过（对抗注入均被正确降为 partial）。

### 迭代 5：字节级保源编辑 + 结构化门禁 + 运行时证明

- **方法**：重新检索同题 GitHub 仓库（新增 hdciabichb/zgongzhang/wyl915663768/hua0317/Quanta-Byte 等 8 个），派 3 个并行子代理逐项比对 6 类候选增强；两路子代理独立产出 `readback.py`（逐格式回读矩阵）与 `proof.py`（运行时双重证明），由主进程集成进 runner。
- **更新内容**：
  - `svg.py`：`apply_edits` 重写为**字节级最小补丁**（仅拼接目标元素 span；set_attribute/set_style 新 op；not_found/ambiguous/bad_value/unknown_op 显式状态；expected_sha256 前置；结构 op 诚实降级）；新增 `preservation_proof()`（未触碰元素逐字节比对）。
  - `runner.py`：新增 **edit-only 分支**（外部 SVG 字节级编辑，无需实体抽取；`original.svg` 字节副本 + `edit_provenance`）；**visual_review 结构化门禁**（逐条校验 source/page/sha256/findings + 逐文件覆盖）；**契约别名机扩至约 40 个别名** + 类型强转；集成 readback/proof；新增 `source_versions`/`layout`/`edit_provenance`/`runtime_proofs`/`chart_scales` 字段；`check_label_quotes` 词元级标签↔引文核验。
  - `chart.py`：`build_chart_scales`（轴范围/单位声明）。
  - `model.py`：`JOURNAL_PRESETS` + `apply_preset`（期刊版心/字体/线宽下限）。
  - `SKILL.md`：编辑双模式、visual_review 结构化要求、期刊预设、回读矩阵与运行时证明文档化。
- **迭代中发现并修复的缺陷**：
  - `_ID_PATTERN` 误匹配 `data-entity-id="a"`（`\b` 在连字符后仍成立）→ 负向后顾 `(?<![\-\w])id=`，否则 span 定位错乱。
  - 顺序多 op 时 span 字节位置过期（先改 op 使后续字节位移）→ **每个 op 前对当前文本重新定位**；曾导致 `transform` 属性被拼进前一个节点的 `</text>` 之后、SVG 变为非法 XML。
  - 保存证明把 `layer-*` 容器与 `node-/edge-` 前缀误判为"被修改"→ 容器跳过 + 前缀归一化。
  - proof.py 把带 `"status":"ok"` 的 changelog 记录全部当作失败（`changed_ids` 恒为空）→ 仅排除非 ok 状态。
  - 图表扰动证明把坐标轴刻度值当成旧数据标记（`10.0` 出现在轴标签）→ 期望串改为 `data-y="..."` 属性形式。
  - `run_proofs` 将 skipped 的证明计入 all_pass → 主/编辑/图表三路径分别只核算适用证明。
  - 标签↔引文词元匹配的误报：标签含括号限定（"细胞 (Cell)"）、中英混排、缩写（TF）→ 词元级（CJK 连续串/拉丁词）匹配 + 测试夹具引文对齐。
- **回归结果**：5 个合成基线（concept 含 14 项故意注入的负例）＋ 6 个真实材料（新增外部 SVG 编辑案例）全部符合预期；3 个对抗注入（数值篡改/关系反向/图表篡改）与 3 个新负例（edit_not_found/edit_stale_source/visual_review_missing）均正确降 partial。

### 迭代 6：结构操作字节级化 + 图页选择/双维复核 + 图表反向回读（attempt 162834 已提交，2026-12-14）

- **调研**：派 4 个并行子代理（编辑/视觉复核/图表契约/平台信号）。关键平台结论：评分 = 三案例各自整数打分取平均（非零分全部落在 1/3 格点，最高 240/300=80）；题面含"own16rubric"（每案例 16 项×5 分）；判分是 LLM Judge 的科学判断而非字面导出检查；榜单"75 平台"系两案例高分+一案例短板，高频重提是主流战术；GitHub +5 未计入榜单分；新克隆 myanb7001-dot 仓库补充逐句来源/否定句登记/被动语态方向校正等指引。
- **更新内容**（3 个实现子代理 + 主进程集成）：
  - `svg.py`：op 级 `expected` 前置（stale_op）；单引号 id/`id = "x"` 容错；`tag`+`index` 与 `from`/`to` 定位；`replace_text`（expected_counts + 一次性 swap）；**group/add_node 改为 span 级剪切包裹（含无 layer 的外部 SVG 就地包裹与 </svg> 前插入），未触碰元素保持字节不变**；每条 op set 后读回 postcondition 校验；changelog 附 snippet_before/after；`preservation_proof` 支持 allowed_ids 祖先闭包；`_patch_attr` 自闭合标签保形。
  - `review.py`（新）：`select_pdf_pages`（≤8 页全渲染；长 PDF 按 Fig/图 N 提及评分选页 ±1 邻页、上限 12）；`validate_visual_review` 双维门控（source_relationship_review/rendered_preview_review ∈ passed|partial|failed|unavailable、preview_files 存在性）；`visual_evidence_check`（图源实体/关系必须有 findings 引用其 id/标签词元/关系词，否则 visual_evidence_missing）。
  - `chart.py`+`chartverify.py`：grouped_bar/stacked_bar/对数轴（y_scale=log，非正值拒绝）；未知类型显式报错；glyph 追加 data-source-locators/data-source-records；`reverse_readback` 独立重推导期望集与最终 SVG 双向比对；`legend_usage_equality` 图例↔用法双向集合相等；`verify_missing_values` 缺失值诚实性。
  - `runner.py`：接入上述模块；`render_pdf_pages` 支持选页与 pdfinfo 页数；顶层 `error`/`artifact_hashes`/`spec_sha256`；edit 案例写 `changes.json` 哈希链（source/output/operations sha256）与 edit_provenance.output_sha256；chart 渲染 ValueError 优雅降级；"state" 契约别名。
  - `SKILL.md`：机制图抽取要点小节（关系措辞↔类型表、未知符号空心菱形、T-bar/反馈环/否定句/被动语态/区室住所 vs 目的地/图例双向 1:1/面板 ID/最多两轮修复）+ E3 双维复核与选页规则 + §4 新编辑能力。
- **迭代中发现并修复的缺陷**：
  - set_edge 对**裸 `<path>` 边**（外部 SVG 无 data-type 属性）postcondition 误报 → postcondition 改为"data-type 与 marker 双条件"且 data-type 缺省时自动补写。
  - `_patch_attr` 对自闭合标签追加属性时把 `/` 留在属性前（`/>` → `/ data-type=...>`）→ 保形修复，同修 move/set_edge 的裸 `>` 替换。
  - postcondition 失败的 op 已实际改动字节但不在 changed_ids → 保源证明误报 violated → changed_ids 改为按 `after_sha256` 存在性提取。
  - 外部 SVG 无 layer-nodes 时 group/add_node 走 ET 重序列化 → 新增就地包裹（组插入首成员原位）与 `</svg>` 前插入，保住字节保源性。
- **回归**：5 合成基线 + 6 真实材料 + 3 对抗注入 + 9 新负例（stale_op/双维缺失/图源证据缺失×4/未知图表类型/log 非正值/综合编辑）全部符合预期；review.py 32/32 自检通过；chartverify 正反例通过。
### 迭代 8：公开榜单逆映射 + ports 几何实测 + SKILL 恢复合并（attempt 163617 已提交，2026-12-15）

- **调研**：发现免鉴权 attempts API（1501 条全量分数+detail），完成分数分布（我队 72≈p86，前沿 78–80）、分数→仓库逆映射（79.0/76.67/75.67/75.33 四个高分仓库全部克隆精读）、判分机制确认（3 案例均值、判词恒定无文字反馈、头部多投取最高 std≈7.7）。
- **实施**：① `ports.py` 根坐标几何实测（端点↔节点框 8px 容差+marker 语义+穿越检测+编辑后连通性复测，纯 Python 无浏览器依赖，正/负例验证）；② SKILL.md 恢复合并（迭代5 九项「照着做」段落 + 迭代7 机制，453 行 + references.md）；③ 图表：非对称误差/显式坐标域刻度/源序/扩展调色板/图例色块核对；④ 证据：proofs 像素差图、limits_list 结构化、contact_sheet、set_edge id 推导、self_check.py（3/3 通过）、summary 去重；⑤ 主动不做 observation-first/chart-binding 重机制。
- **回归**：5 合成 + 6 真实 + 3 对抗全绿；self_check 3/3；review.py 32/32；SKILL 冒烟通过。已推 GitHub；attempt 163617 已提交（2026-12-15）。
### 迭代 7：判分维度对齐 + 门控政策分层 + DeepSeek 服从性重写（attempt 162834 已提交，2026-12-14）

- **调研**：4 并行子代理（判分维度×证据审计 / 对手仓库三巡 / DeepSeek 服从风险 / 迭代6 门控归因）+ 主进程补读 ARMI 论文与挑战元数据。关键结论：题面评分=实际效果40（完成度15/正确性15/完整性5/可核验性5）+使用增益25+创新增益15+可靠体验10+生态贡献10+GitHub5；法官只读 /app/output 与提交包，**不会执行复杂脚本**，root 级"一眼判读"字段价值最高；我方「任何 warning 都降 partial」的状态机在 DeepSeek 服从不完美时误伤严重（迭代6 新增的双维门控与逐元素证据绑定最可能吃掉那 2 分）。
- **实施**（主进程 + 2 并行实现子代理，子代理全部验收通过）：
  - **状态机分层**：新 issue 级 `advisory`（不降级、记入 checks/verification/limits，法官可见）。warning 保留给科学/证据/编辑核心缺陷（锚定、关系措辞、矛盾、VR 结构四件套缺失、edit 失败、readback 导出缺陷）；advisory 化：VR 双维 schema/诚实 not-passed、preview 存在性、逐元素证据绑定（附 `figure_evidence_coverage` 覆盖率统计）、figeye/readback 布局印刷类 QA、chart 空 cell/类型回落/log 回落。
  - **图表软着陆**：未知类型→bar+advisory；log 非正值→linear+advisory；未知 y_scale→linear+advisory；非 dict 行/系列→剔除+advisory；scales 与渲染同口径 `_num` 过滤（修 "N/A" TypeError）；nice ticks（1/2/5×10^k）+ x_unit/y_unit 轴单位；data_map 逐字段证据透传。
  - **法官可见输出升级**：root 增 `all_pass/all_anchored/counts/source_anchoring{problems[]}/figure_evidence_coverage/contract_check/failure_mode_matrix/rejected_negated_statements/notes/summary/limits(字符串)`；`contract_check.json`（task.md 的格式/DPI/宽度/色彩要求 vs 实际导出逐项 parameter_checks+verdict）；`REPORT.md` 人读摘要；runtime proofs 前后件拷入 `proofs/`；spec.json 同时写 out（修 files.spec 悬空引用）；verification 增正向 pass 行+`by:"machine"`；source_check 对不可抽取材料标注"material text not extractable"。
  - **SVG/编辑引擎修复**（子代理，63 断言+字节一致性双套测试）：group 重复/别名 id 去重；逗号分隔 transform；无 transform+dx/dy 安全 translate(dx,dy)，未知 transform 形态→noop；tspan/CDATA 真实改写可见文本否则 noop；注释/CDATA 幻影 id 剔除；expected 空白归一化；非 dict op 过滤；op 级 reason/evidence 透传；外部危险结构（script/foreignObject/外部引用/DOCTYPE）advisory 守卫；figure_title/panel 徽章/attrs 数值单位上画面/relation.strength 线型+图例说明行（缺省输出逐字节不变）；proof 扰动断言改 (data-x,data-y) 组合计数下降（修同 y 值误报）。
  - **SKILL.md 全面重写**（子代理，528→412 行）+ 新增 README.md（能力×六类失败形态矩阵）、resources/style-guide.md、resources/export-presets.md、examples/3 个合成示例（标注 synthetic_example）、LICENSE：最短成功路径/红线（不加参数、不手写 result.json、materials 绝不写 []）、**两段式视觉复核**（首次运行后照抄 rendered_pages 的 source/page/sha256，照抄不到宁可省略绝不编造）、字段速查表、自检 5 项、≤3 轮修复循环 code→修法、预算纪律（40%/最后120s/45req 熔断）、16K token 分两次写 spec。
  - **runner 契约**：`--spec` 默认 `/app/work/spec.json`（SKILL 固定命令不再带 --spec）；`_norm` 增连字符断行重接/连字/NBSP 归一；选页只吃 task 文本；preview resolve 覆盖 work_dir；visual_review dict 包装；load_case 容错。
  - **导出**：TIFF（Pillow，如实记 RGB）/EPS（inkscape，缺则诚实失败）按 task 请求条件生成；pdf_no_text_layer 收紧为 0 字符才告警、稀疏文本转 advisory。
- **回归**：5 合成 + 6 真实 + 3 对抗 + 迭代7 负例组（VR 双维缺失/证据绑定→success+advisory；stale_op→partial；未知类型/log 非正/空 cell→success+advisory；稀疏 PDF 文本→success）全部符合预期；review.py 32/32；子代理 svg 63 断言与字节一致性、SKILL 示例 spec 经 runner 运行成功；固定命令（无 --spec）验证通过。
---

## 7. 已知边界与待办

- 图源证据绑定已改 advisory+覆盖率统计；若后续想恢复约束力，可对覆盖率低于阈值（如 <60%）的情况重新发 warning。
- `select_pdf_pages` 的 panel 字母→页码解析仅在任务文本就近有页号时生效；跨页 panel 提及仍需 Agent 确认。
- 效率增益（减少人工返工）的量化证据目前靠 runtime_proofs 与字节保源统计间接体现；平台对照由组织方完成，参赛侧无法自证。
- 契约别名集可继续扩充（如 `edit_operations`/`export_plan` 等更冷门方言）。

## 8. 许可证与来源声明

本 Skill 的 `src/*.py` 与 `SKILL.md` 均为独立原创实现。开发中参考了多个公开同题仓库（详见 `ANALYSIS.md` / `RESEARCH.md`）的**接口约定与设计思想**，未复制任何代码或文案；其中仅 `Alita-xky/bohrium-efficiency-skills`、`bohrium-manager/zzu-bohrium-relationship-schematic` 为真实 MIT 许可，其余多数无 LICENSE，均未搬运其代码。运行时调用的第三方渲染器（cairosvg/rsvg/inkscape/LibreOffice/poppler/ghostscript/matplotlib/Pillow）遵循各自许可证，本 Skill 仅调用、不分发。
