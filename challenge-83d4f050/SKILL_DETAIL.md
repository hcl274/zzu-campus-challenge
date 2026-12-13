# Skill 详细说明与迭代记录（challenge-83d4f050 · 生物机制与通路图绘制）

> 本文件是本赛题 Skill 的完整说明，并如实记录每次迭代发现的问题与更新内容。
> Skill 本体在 `submission/SKILL.md`，代码在 `submission/src/`，本文件是补充说明与迭代日志。

---

## 一、Skill 定位

把真实生物学材料（论文页/图注/机制描述）转成**可编辑、可核验、来源绑定**的机制通路图，而不是装饰性示意图。核心原则：图上的每个实体、每条箭头、每个区室都是一条科学论断——箭头方向画反、蛋白放错区室、数字凭空出现，都是错误的科学陈述。因此 Skill 把「机器可校验」的部分（布局、SVG、导出、审计、契约）全部确定性化，模型只负责语义判断（读材料、定实体与关系），两者交接面是 `spec.json`。

---

## 二、架构

```
材料(PDF/文本) ──模型语义抽取──▶ spec.json ──确定性工具链──▶ diagram.svg/png/pdf + result.json
```

`submission/src/` 9 个纯 Python 模块（仅标准库 + 可选 numpy/matplotlib/PIL，无 lxml/networkx/PyMuPDF 硬依赖）：

| 模块 | 职责 |
|---|---|
| `model.py` | 实体分类学、关系语法、区室模型、默认样式（单一事实源） |
| `extract.py` | spec 归一化（id/类别/端型消歧）、矛盾/反馈环检测、材料索引（数字归一化 + 逐字引用锚定） |
| `layout.py` | 区室感知布局（compartments/flow/hierarchy/concept）、标签换行、重叠分离 |
| `svg.py` | 可编辑 SVG 生成（分层、SBGN 端型、图例、PTM 徽标、膜/核原语、障碍感知布线、同对多边分离）+ 保源编辑 |
| `drawio.py` | 同一 layout 驱动的 draw.io/mxGraph 可编辑发射器（未压缩 XML、真连接边 source/target、区室/图例、确定性输出） |
| `validate.py` | 生物语义/几何/图例/来源/数字审计（约 25 项检查码） |
| `export.py` | SVG→PNG/PDF 多级回退链 + 结构校验（magic/pHYs/%%EOF） |
| `runner.py` | 编排入口（含 `--selfcheck`）、材料索引、契约回填、可复现指纹 |

---

## 三、数据模型

### 3.1 实体分类学（`category` → 字形+颜色）

| category | 字形 |
|---|---|
| `gene` / `rna` | 绿色圆角矩形，**斜体** |
| `protein` | 蓝色圆角矩形，正体 |
| `protein_complex` / `complex` | 蓝色**双边框**矩形 |
| `molecule` / `metabolite` / `small_molecule` | 橙色**椭圆** |
| `cell` / `cell_type` | 紫色圆角矩形 |
| `process` / `biological_process` | 灰色**虚线**矩形 |
| `phenotype` | 灰色**六边形** |
| `compartment` | 虚线标注面板（容器） |
| `other` | 中性灰矩形 |

### 3.2 关系语法（`type` → 端型/线型/方向）

| type | 端型 | 线型 | 方向 |
|---|---|---|---|
| `activates`/`stimulates` | 实心箭头 → | 实线 | 有向 |
| `inhibits`/`represses` | T 杠 ⊣ | 实线 | 有向 |
| `regulates` | 空心箭头 → | 实线 | 有向（符号未说明） |
| `binds`/`interacts` | 无头 | 实线 | 无向 |
| `associates` | 无头 | 点线 | 无向（推测） |
| `modifies`/`phosphorylates`/`dephosphorylates`/`ubiquitinates` | 圆点 ○→ | 实线 | 有向 |
| `translocates`/`transports` | 空心箭头 → | 实线 | 有向 |
| `catalyzes`/`converts` | 实心箭头 → | 虚线 | 有向 |
| `produces` | 实心箭头 → | 实线 | 有向 |
| `precedes` | 实心箭头 → | 虚线 | 有向 |
| `part_of`/`contains` | 箭头 → | 实线 | 有向 |

修饰关系在目标节点右上角叠加 PTM 徽标：`phosphorylates`→P、`ubiquitinates`→Ub、`modifies`→M。

### 3.3 来源锚定

每个实体/关系带 `sources: [{locator, quote}]`（定位符 + 逐字引用 ≤30 词）。`attrs` 的数值也可带独立 `source`。区室可选 `style.shape ∈ {box, membrane(双层带), nucleus(双包膜)}`。

---

## 四、检查目录（`result.json.checks.issues`）

- **来源/溯源**：`unsourced`（缺/空/UNSPECIFIED 来源）、`quote_not_found`（逐字引用不在材料中，支持 `...` 省略号分段按序匹配）、`number_not_in_materials`（数值不在材料中，`derived` 降级 warning）。
- **实体/关系**：`no_entities`、`bad_entity`、`missing_label`、`unknown_category`、`unknown_relation_type`、`dangling_relation`、`undirected_unexpected`、`isolated_entity`、`same_label_diff_category`（同名异类 info）。
- **区室**：`compartment_unknown`、`compartment_empty`、`no_compartment`。
- **几何**：`node_overlap`、`text_overflow`、`out_of_canvas`、`self_loop`、`edge_through_entity`（按真实布线路径采样）、`edges_cross`。
- **图例**：`legend_mismatch`（自定义颜色未解释）、`missing_unit`、`attr_missing_source`。
- **SVG**：`not_svg`、`no_text`、`missing_layer`、`raster_embedded`、`no_provenance_attrs`、`dangling_marker`。
- **矛盾/反馈**：`opposite_sign`、`bidirectional_regulation`（`checks.contradictions`）；`feedback_loops` 单独列出。

---

## 五、契约与可复现

- `output_contract` 支持 dict/list/`required`/`properties` 六种形态解析，逐字段按名回填，未填字段列入 `unfilled_output_contract`。
- `status` 只由证据决定：无实体 → `failed`；有 error/warning 或 PNG+PDF 均失败 → `partial`；否则 `success`。
- `verification.spec_sha256`/`svg_sha256`：同 spec 两次渲染字节一致（去时间戳）。

---

## 六、迭代记录

### 迭代 0 — 初版搭建（基于本人姊妹题 challenge-98e5a474 架构）

**发现/修复**
1. 区室 `order` 用 `setdefault(None)` 失效 → 改显式 `if c.get("order") is None`。
2. 区室内层节点 x 不前进（全排成一列）→ `x = pad + lvl * gx`。
3. 自环被误判为「双向调控矛盾」→ 跳过 source==target。
4. 1 节点自环被误报为反馈环 → 跳过 source==target 的有向边。
5. 长标签换行后仍报 `text_overflow` → 用 `wrap_label` 后逐行比较宽度。
6. **ElementTree 元素真值陷阱**：`node.find(...) or node.find(...)` 把自闭合 `<rect/>`（0 子元素）误判为假 → 全部改为显式 `is None` 判断。

### 迭代 1 — 竞品调研（3 个并行子代理：Alita-xky[MIT]、Xiasts、ZhiangzhangTH）

**更新**：来源锚定门禁 + `quote_not_found`；数字溯源 `number_not_in_materials`（e 记法/`×10ⁿ`/上标/千分位/`IL-10` 名字排除）；障碍感知边布线（反馈弧绕行）；`edge_through_entity`/`edges_cross`；`membrane`/`nucleus` 区室形状；契约六形态解析 + 诚实 status；`spec_sha256`/`svg_sha256`；`gain_check.py` A/B 增益实测。

**发现/修复**
7. 连线穿节点漏检（直线只采样两个端点）→ 改为整段采样 `_seg_pts`。
8. 若干 extract issue 缺 `code` 键 → 统一补 `code`。

### 迭代 2 — GitHub 广度搜索 + 真实材料测试（2 个子代理 + JAK-STAT/TGF-β 真实通路）

GitHub 再检索发现 30+ 同题仓库（详见 `RESEARCH.md`），提炼出图标库、PTM 徽标、同对多边分离、受体跨膜锚定、WCAG 对比度等新可借鉴点；另拿到图标库与膜锚定的精确坐标（暂存于竞品报告，未逐项落地）。

**用真实通路（JAK-STAT、TGF-β/SMAD，含希腊字母/上标/IL-6 风格名字/跨区室易位/负反馈）实测暴露的问题与修复**
9. **省略号引用误报**：带 `...` 的合法逐字引用被 `quote_not_found` 误判（如 "Receptor engagement brings ... JAK1 and JAK2"）→ 改为按 `...`/`…`/`[…]` 切分、各片段按序出现即通过。
10. **同对多边重叠**：IFN-γ→IFNGR 的 `binds` 与 `activates` 完全叠成一条 → 同对多边按垂直方向扇形偏移（`edge_sep`）。
11. **PTM 徽标缺失**：磷酸化关系只有圆点端型、目标节点无 P 徽标 → 加 P/Ub/M 徽标 + 图例项。
12. **图例压住末区室**：条目多时图例换行向上覆盖核区室 → 动态按内容底+图例高扩展画布高度。

**当前真实材料结果**：JAK-STAT（8 实体/8 关系/4 区室，success，仅 2 条 edges_cross info）；TGF-β（8 实体/7 关系/4 区室，success，仅 1 条 edges_cross info）。数字 2.5-fold 溯源通过，`JAK1/JAK2`、`IL-10` 等名字中的数字正确排除。

---

### 迭代 3 — 四波提升计划全部落地（方向审计 + 图标/跨膜 + draw.io 双源 + 证据分级 + 四语言图例 + 8 类缺陷矩阵）

按 `IMPROVEMENT_PLAN.md` 的四波计划实施（竞品只借鉴 MIT 许可仓库的通用约定，不复制任何实现）：

13. **方向审计器（`extract.audit_relations`）**：每条有向关系重读自身逐字引文，重推方向——覆盖被动语态（"A is activated by B"）、upstream/downstream、required/necessary/essential for、loss-of-function 双重否定（"Loss of A reduces B" ⇒ A 促进 B）、中文句式（被/位于下游/所必需/敲除）、最早动词优先（"inhibited by phosphorylation" 判为抑制而非修饰）、autophosphorylates、自环豁免。判定分五档：`verified`/`corrected`（端点翻转或类型更正，warning 记录原声明）/`unverified`（灰虚线 + "?"，`direction_unverified`）/`no_quote`/`not_in_quote`。标签匹配词边界感知（EGF 不误入 EGFR）、希腊字母转写、`MEK1/2` 类斜杠标签分词。发现并修复：squash 丢空格导致 `\b` 失效（改为空格保留归一化）、被动语态片段窗口、downstream 主宾语、中文字符词边界。
14. **受体/通道图标与跨膜门禁**：新类别 `receptor`/`ion_channel`/`transporter`（绿色填充 + 图标字形），`icons.py` 12 图标纯标准库；膜区室布局改为两段式（胞内衔接分子在上、跨膜实体骑跨双层带，双层带在节点处留缺口）；`receptor_off_membrane` 门禁（受体不在膜区室即 error）。
15. **draw.io 双源**：`drawio.py` 以同一 layout 生成 mxGraph XML（真 `edge="1" source/target` 连接、区室/图例同步、确定性输出），`diagram.drawio` 作为第二可编辑格式交付。
16. **可编辑性往返证明**：`editability_proof.json` 在副本上改名→重导出 PNG→像素校验（proven），永不触碰交付文件。
17. **证据分级 + PTM 徽标扩充**：`confidence` high/medium/low/putative/unknown → 实线/短划/点线/灰点线（图例四语言说明）；徽标 P→+P/−P，新增 Ub(n)/Ac/Me/SUMO/OH/Cut/Deg/Tx/Tl。
18. **WCAG 对比度 + 确定性 + 区室规范序**：节点文字色按 4.5:1 自动选黑/白（`wcag_low_contrast` 检查）；`layout_fingerprint` + 二次渲染字节一致断言；区室默认序按细胞生物学规范（extracellular→membrane→cytosol→endosome→er→golgi→mitochondria→nucleus→other）。
19. **真实通路题集扩充**：新增 self-authored MAPK（EGFR 受体图标跨膜）、NF-κB（TNFR1 + Ub 徽标 + LOF）、PI3K/AKT（INSR + 被动语态 + 双位点磷酸化）三套真实材料（测试材料，非官方答案），连同 JAK-STAT/TGF-β 共 5 套回归；新增负例 `spec_direction_flip.json`（声明 y→x 与引文相反 → 机器自动更正 x→y）。
20. **增益矩阵升级**：`gain_check.py` 从 1 类缺陷扩到 8 类（unsourced/number/paraphrase/flip/dangling/receptor_off_membrane/contradiction/unknown_category），实测 8/8 拦截，flip 被自动更正；基线 matplotlib 直绘全部静默。

**回归结果**：15 用例全通过（6 正例 + 4 负例 + 5 真实通路）；真实通路全部 `success`、二次渲染字节一致、editability=proven、drawio 存在；打包预检 11 文件/198KB/无符号链接。

---

## 七、已知边界（诚实声明）

- `edges_cross` 为 info 级提示：跨区室对角边（如胞质→核易位 vs 反馈边）仍可能交叉，未做全局交叉最小化。
- 迭代 3 已落地图标库与受体跨膜锚定；图标为固定 12 个通用字形（cell/nucleus/mitochondrion/receptor/channel/dna/rna/antibody/virus/molecule/protein/peptide），不支持从材料自动生成新字形。
- `validate.py` 的 `edge_through_entity` 用 offset=0 的中心边采样，±7px 的平行偏移边在临界情况下可能有细微出入。
- 未使用 PyMuPDF/pdfplumber/networkx/playwright 等重依赖（受限评测环境风险高），PDF/PNG 级字块质检不依赖 pymupdf。
