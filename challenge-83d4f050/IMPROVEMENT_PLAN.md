# 迭代提升规划（challenge-83d4f050 · 目标：最高分）

> 现状：attempt 159404 = **71.33/100**（榜 72/172）；本题榜首 = **83.0**。差距 11.67 分。
> 本轮只做调研与规划，不提交。收益为**估计区间**（平台 3 个固定案例内容未知，无法精算），落地后需用真实通路回归 + 增益实测验证，再决定是否重提。

## 0. 评分维度与提升空间定位

| 维度 | 满分 | 我的判断 | 主要短板（据三轮调研） |
|---|---|---|---|
| 实际效果 | 40 | 主要失分点 | ①关系方向审计（被动语态/LOF/上下游句式）未做；②dephosphorylation/transcriptional_regulation 等边原语缺失；③跨膜受体定位无硬门禁；④图标库缺失 |
| 使用增益 | 25 | 增益证据偏弱 | 增益实测只有合成 spec A/B，缺「8 类缺陷注入 + manual-fix 条目 + 编辑未动元素字节一致」三件套 |
| 创新增益 | 15 | 有基础但缺硬证据 | 无 draw.io 双源、无 c14n 级可编辑性往返证明、创新证据未成文 |
| 可靠体验 | 10 | 中等 | 缺渲染后几何 QA（PDF bbox 重叠/PNG 边缘裁切）、WCAG 对比度、过密检测、确定性指纹测试 |
| 生态贡献 | 10 | 中等 | 缺可复用图元库/词表/调色板、创新证据与失败分析文档 |
| GitHub 公开 | +5 | 已得 | 仓库 public、GITHUB_URL.txt 已填 |

## 实施状态（2026-12-13 迭代 3）

**① 方向审计 + 关系原语 + 往返证明 + 增益三件套 — 已实现并回归**：方向审计器 15 项单元用例全对；增益矩阵 8/8 拦截、flip 自动更正；editability_proof=proven。
**② 引文容错深化 + 图标库/跨膜门禁 + 图例四语言 — 已实现**：希腊转写匹配、`receptor_off_membrane`、四语言图例。
**③ draw.io 双源 + WCAG/过密/确定性 + 创新证据 — 已实现**：`diagram.drawio`、`wcag_low_contrast`、`layout_fingerprint` + 字节一致断言。
**④ 生态文档/资源 — 部分完成**：SKILL.md/SKILL_DETAIL.md/tests/README.md/GAIN_REPORT.md 已更新（本轮不提交平台，仅推送 GitHub）。

验证门结果：15 用例全通过；真实通路 5 套全部 success + stable + editability=proven + drawio=true；打包 11 文件/198KB。

## 1. Tier 1 — 高收益低成本，先做（预估 +4~7 分）

### 1.1 关系方向审计器（正确性 15 分的核心扣分点）
题面明示「通路上下游方向颠倒 = 错误论断」。当前只做 `opposite_sign` 矛盾检测，**未从文本句式审计方向**。落地（规则表自研，参考 jiachaodong1/relation_audit.py 与 Alita-xky/extract_materials.py 的**通用句式规则**，不搬代码）：
- 被动语态翻转：`A is activated by B` → `B→A`（`PASSIVE_AUX` + `by|through|via|mediated by`）。
- 上下游句式：`B downstream of A`→`A→B`；`A upstream of B`→`A→B`；写反则 `corrected`。
- 依赖句式：`A is required/necessary/essential for B`→`A→B`。
- **loss-of-function 极性翻转**：`loss/knockdown/deletion/depletion/silencing of A + 负动词 → B` 实际是 A 正向调控 B（`effective_kind=activation, polarity_flip=true`，保留原文 kind）。
- binding/association 对称：`A binds B`≡`B binds A`，不判方向。
- 结果 6 态：`verified / corrected / corrected_applied / unverified / not_in_quote / no_quote`；非 verified 一律**灰虚线 + `?`**，不带方向断言。
- 输出 `arrow_sources.json`（机读）+ `arrow_sources.md`（人读）证据账本。

### 1.2 关系/修饰原语补全（正确性 + 完整性）
在现有 12 类关系上补（配置级，低成本）：
- `dephosphorylation` = T 杠 + `-P` 徽标（与 `phosphorylation`=`→`+`+P` 反向）。
- `transcriptional_regulation` = 箭头 + 细虚线 + `Tx` 徽标（目标须为 gene）。
- `recruitment` = 空心箭头 + 稀疏虚线 `6,3`；`secretion`/`translocation` = 长虚线 `8,4`。
- `cleavage`=`Cut`、`degradation`=T 杠 + `Deg`、`translation`=`Tl`。
- 修饰徽标扩展：`acetylation=Ac`、`methylation=Me`、`sumoylation=SUMO`、`hydroxylates=OH`、`polyubiquitinates=Ub(n)`。
- 歧义动词白名单 `regulates/modulates/affects/controls/influences/associated with/correlates with` → **一律 unknown**（点线+开菱形+`?`），从不明默认 activation。

### 1.3 可编辑性往返证明（增益可验证 5 + 可核验 5）
题面明确「其他人能否打开源文件改掉一个标签并重新导出」。落地 ~113 行 `prove_editability`（在副本上、不动交付件）：
- 复制 `diagram.svg` → 首个实体 label 改 `<old>_EDITED` → 断言新文本入 SVG → 走正常导出链重出 PNG → 像素检查 `blank=False` + `nonwhite_fraction` → 写 `editability_proof.json`（`status=proven/failed`，永不致命）。
- 配合「未动元素字节一致」检查：`snapshot` 每个带 id 元素 `ET.tostring`，编辑后重读比对，报告 `n_touched / n_untouched_identical`（目标 81/81 量级）。
- 拒绝性操作：原地翻边方向（几何是布局推导，只翻属性=画撒谎箭头，必须改 model 重渲）、删带边节点 → `REFUSED`。

### 1.4 增益三件套升级（增益可验证 5 + 质量增益 15）
把现有 `gain_check.py` 升级为：
- **8 类缺陷注入**（每类一个 `d_*()` 修改函数 + 期望 FAIL 检查码）：`fabricated_number`、`unknown_arrow_end`、`source_removed`、`quote_paraphrased`、`legend_colour_mismatch`、`label_too_long`、`arrow_quote_removed`、`contract_field_without_answer`；对比库默认渲染（全静默画出/崩溃）vs 本 Skill（8/8 拦截）。
- **manual-fix 条目**：同输入 naive 臂 vs skill 臂，统计「让 naive 图满足冻结合同所需逐元素修改条数」（如 65/47/53 → 0），比纯墙钟更有说服力；诚实声明 naive 臂是自造代理、非官方基线。
- 真实通路双臂侧测（linear/branch/feedback/multicompartment × 2 次）。

## 2. Tier 2 — 中高收益（预估 +3~5 分）

### 2.1 逐字引文容错深化（可核验 5）
在现有 `squash()`/`canonical_number` 上补：
- 希腊字母转写变体：`κ→k/kappa`、`α→alpha`、`β→beta`、`γ→gamma`、`δ→delta`、`NF-κB↔NF-kB`。
- 连字归一：`ﬁ→fi`、`ﬂ→fl`。
- 上标压平：`10¹⁸→10^18`（SUPER 表）；科学计数展开：`2.3e19` / `2.3×10^19` / PDF 压平 `2.3·1019` 视为同一数值。
- 长引文首尾锚定：>120 字符取 `q[:60]`+`q[-60:]` 省略号感知。

### 2.2 跨膜受体硬门禁 + tm_receptor 三段画法 + 图标库（正确性 + 完整性）
- 门禁：`receptor/channel/transporter` 实体必须落在 `membrane` 区室（`receptor_off_membrane` 阻断）；gene/protein/complex/family 才可进 nucleus。
- tm_receptor 画法：胞外杯 + 中央跨膜柱 + 胞内域（单位方 0..1 坐标，`cup_w=min(w*0.72,86)`）。
- **图标库**（10 个生物学图标，纯矢量单位方坐标自绘）：cell/nucleus/mitochondrion/receptor/channel/dna/rna/antibody/virus/molecule；门禁 `icon_unknown`(FAIL)/`icon_without_source`(FAIL)/`icon_not_named_in_materials`(WARN)——图标只画材料点名的对象。
- 受体跨膜锚定参数：`anchor_in=uy(0.80)`（胞质域）、`anchor_out=uy(0.17)`（胞外域）、图标边长 `s=band_thickness/0.24`；箭头裁剪到图元+标签 convex hull。

### 2.3 图例四语言覆盖 + 数据编码逐通道判据（完整性 5）
- 图例必须覆盖**实体类型 / 关系 / 证据强度 / 数据编码**四语言，缺一阻断（`legend_covers_languages`）。
- 数据编码逐通道判据：color/line_width/node_size/line_style 各自 `mapping.value 集合 == 真实取值集合` 且 `mapping.visual == 实际画出的色/线宽/大小/线型`（`E_LEGEND_DATA_MISMATCH`）。
- 缺测值不填 0、直接省略 key（「没测」≠「log2FC=0」）。

## 3. Tier 3 — 创新与可靠（预估 +2~4 分）

### 3.1 draw.io mxGraph 双源（新增能力 5）
- 零依赖 mxGraph 发射器（~168 行）：同一 layout 对象驱动 SVG + draw.io + PDF，坐标/标签/关系不可能不一致。
- `PT_TO_PX=96/72`；endArrow 映射：arrow=`block;endFill=1;endSize=6`、tbar=`block;endFill=0;endSize=7`、bar=`oval;endFill=1`、open_circle=`oval;endFill=0`、diamond_open=`diamond;endFill=0`、unknown=`open`。
- 真连接线 `edge="1" source="node-A" target="node-B"`，区室=背景容器，图例=text 单元格。
- 输出 `figure.drawio` + `figure.svg` 双可编辑源。

### 3.2 可靠性增强（异常处理 3 + 稳定性 4）
- **渲染后几何 QA**（补源码级检查之外）：悬空 marker/gradient 引用、文字溢出节点框、PDF bbox 两两重叠、PNG 四边 1px 深色墨占比 >0.03 = 边缘裁切。
- **WCAG AA 4.5:1**：`relative_luminance`（sRGB 0.03928 分段）+ `contrast=(L1+0.05)/(L2+0.05)`，<4.5 报 `WCAG_LOW_CONTRAST`；数据驱动填充自动选黑/白字。
- **过密检测**：`NODE_LIMIT=30` 且未标「元素过多」→ fail；节点两两 IoU>0.25 → overlap。
- **上下调矛盾**：`下调` 但倍数>1、`上调` 但<1 → fail。
- **确定性测试**：linear/branch/feedback/multicompartment × 2 次，`spec_fingerprint`（节点/边/区室/图例规范化 SHA-256）相等。

### 3.3 创新证据成文（创新证据 5）
- `docs/innovation_evidence.md`：每创新点给「基础 Agent 现状 → 本 Skill → 证据 → 边界」四段式；`baseline_compare.py` 同 mechanism 生成 naive 基线，8 客观维度出 `compare_report.json`。

## 4. Tier 4 — 生态（预估 +1~2 分）

- 可复用资源沉淀：图标坐标库、`interaction_map.json`（中英词表）、4 套调色板（含 Okabe-Ito CVD + 打印灰阶）、`glyph_library.md`、`layout_templates.md`（4 拓扑骨架）。
- `docs/failure_analysis.md`：10 类失败 → 对策 → 机器核对映射。
- 回归题集扩充：现 6 正例 + 3 负例 + 2 真实通路 → 加 12 负例/4 容错/3 编辑/1 冒烟。

## 5. 实施路线（每波回归验证，再决定重提）

| 波次 | 内容 | 预估收益 | 验证门 |
|---|---|---|---|
| ① | 方向审计 + 关系原语 + 往返证明 + 增益三件套（Tier 1 全） | +4~7 | 真实通路 JAK-STAT/TGF-β 回归 0 error；8/8 缺陷拦截；editability_proof=proven |
| ② | 引文容错深化 + 图标库/跨膜门禁 + 图例四语言（Tier 2 全） | +3~5 | 负例命中、receptor_off_membrane 拦截、图例四语言通过 |
| ③ | draw.io 双源 + WCAG/过密/确定性 + 创新证据（Tier 3 全） | +2~4 | figure.drawio 可打开；4 拓扑×2 指纹一致 |
| ④ | 生态文档/资源 + 题集扩充（Tier 4） | +1~2 | 资源清单齐全 |

合计预估：**+10~18 分**（区间上沿可将 71.33 推至 83+，下沿约 81）。实际取决于平台评分侧重与 3 案例形态。

## 6. 风险与诚实边界

- **3 个固定案例内容未知**：以上全部是「通用正确性/完整性/可核验性」增强，非针对特定案例的预制答案。
- **收益为估计**：无官方分维度反馈，只能靠维度权重重估，可能偏乐观或偏保守。
- **图标库/图标门禁有双刃性**：若案例材料未点名图标对象，新增门禁不触发；但若触发而实现有缺陷，反而新增扣分项，须谨慎测试。
- **许可红线**：所有调研仓库（除 Alita-xky MIT 外）无 LICENSE；即使 MIT 也不复制代码，只落地「通用句式规则/SBGN 惯例/坐标公式/接口约定」，代码自研。
- **效率维度（5 分）**：方向审计/往返证明会加运行时间，需控制在 900s 预算内；墙钟效率收益本就弱（调研结论），不做无谓耗时。

## 7. 调研来源（存档）

- `research/01-repo-survey.md` — 广度枚举（~413 命中筛 48 同题仓）与成熟度排序。
- `research/02-effect-gain-extraction.md` — 实际效果/使用增益深挖（A-G 七节 + Top10）。
- `research/03-innovation-robustness-extraction.md` — 创新/可靠/生态深挖（A-H 八节 + Top10）。
