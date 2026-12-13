# 生物机制与通路图 Skill——高分候选仓库技术提取报告

深读范围：`Alita-xky/bohrium-efficiency-skills`(bio-mechanism-pathway/) ①、`Xiasts/zzu-p2-03-bio-pathway-diagrams-skill` ②、`lishenginzzu/bio-mechanism-pathway-skill` ③、`laker528/bio-mechanism-pathway-figure` ④、`zyx2796/sci-pathway-compiler` ⑤（以上 5 个逐文件精读），并快速核对 ⑥`jiachaodong1/biopath-fig-skill`、⑦`shufushiwuzuide/biological-pathway-craft-skill`、⑧`yourhoneypomelo-cell/bio-pathway-figure-skill`、⑨`sprw-li/biological-mechanism-pathway-skill`、⑩`hua0317/pathway-mechanism-figure`。所有细节均可追溯到仓库文件。编号引用：①~⑩ = 仓库，其后为文件路径。

---

## A. 实体/关系分类学的扩展（比你当前 taxonomy 更细的部分）

### A1. 实体类型全集（可直接照抄的 shape 映射）

**③`config/bio_semantics.json`**（20 种实体 → 形状/斜体/图例词，是最完整的单文件词表）：
```
gene→dna_box(斜体) | mrna→ribbon_box | protein→rounded_rect | kinase→pill
enzyme→hexagon | receptor→receptor_cup | transmembrane_receptor→tm_receptor
ion_channel→channel | transcription_factor→octagon | complex→complex_box
protein_family→stacked_rect(叠层双框) | small_molecule→circle | ion→small_circle
ligand→diamond | drug_inhibitor→cut_rect(切角) | cell→ellipse
organelle_node→ellipse | phenotype→phenotype_hex | process→dashed_rect
```
关键点：**gene 用 `dna_box`（方框 + 底部一条线 + 上角折线）区别于普通正体框**；`family` 用叠层矩形；`complex` 用双线框并把 subunits 逐个画成小格（`render_pathway.py:663-678`，subunits 按 1 行最多 3 列排布，每个子单元画 22px 高小圆角格）。

**⑤`resources/pathwaylib/bio.py`** `ENTITY_KINDS`（22 种）比 ③ 多出 `stimulus`、`molecule`、`metabolite`、`drug`、`rna`、`mirna`、`cell_type`、`organelle`、`compartment`、`data`(圆柱)、`note`(便签)；每个 kind 带 `membrane` 布尔（receptor/channel/transporter 三种为 True），渲染/校验/图例三处共用同一词表（"single source of truth"）。`GENERIC_KINDS = (entity, note, data, process, phenotype)` 判为普通圆角框。

**④`scripts/mechlib/lexicon.py`** `KIND_STYLE` 强调"形状冗余编码类型以在灰度打印下仍可辨"：gene=直角框+斜体(rx=0)，protein=圆角框(rx=9)，complex=切角框(cut=9)，family=虚线轮廓(dash=6,2)+切角，cell_type=体育场形(rx=17)，metabolite=八边形(octagon)，process=虚线无填充。

### A2. 关系类型全集 → 箭头/线型/端点/徽标映射表（A 的核心，可直接落地）

**③`config/bio_semantics.json` `interaction_semantics`**（19 种，覆盖你缺的 dephosphorylation/transcriptional_regulation/cleavage/recruitment/release 等）：
```
activation         marker=arrow        dash=none  badge=""
inhibition         marker=tbar         dash=none  badge=""
phosphorylation    marker=arrow        dash=none  badge="+P"
dephosphorylation  marker=tbar         dash=none  badge="-P"   ← 关键：去磷酸化=平头+(-P)，与磷酸化(+P)方向相反
ubiquitination     marker=arrow        dash=none  badge="Ub"
acetylation        marker=arrow        dash=none  badge="Ac"
methylation        marker=arrow        dash=none  badge="Me"
sumoylation        marker=arrow        dash=none  badge="SUMO"
binding            marker=circle_dot   dash=none  badge="Bind" (圆点，无方向)
recruitment        marker=arrow_open   dash="6,3" badge=""     ← 空心箭头+稀疏虚线
translocation      marker=arrow        dash="8,4" badge=""     ← 长虚线
transcription      marker=arrow        dash="4,3" badge="Tx"   ← 转录调控=箭头+细虚线+Tx
translation        marker=arrow        dash="3,3" badge="Tl"
cleavage           marker=arrow        dash=none  badge="Cut"
degradation        marker=tbar         dash="4,3" badge="Deg"  ← 降解=平头+虚线
catalysis          marker=open_circle  dash=none  badge=""     ← SBGN 酶促空心圆
conversion         marker=arrow        dash=none  badge=""
secretion          marker=arrow        dash="8,4" badge=""     ← 分泌/释放
unknown            marker=diamond_open dash="3,4" badge="?"    ← 空心菱形+点虚线+?
```
**⑤`bio.py` `RELATION_TYPES`** 的 22 种关系与上面基本同构（多出 `association`/`modification`/`indirect`/`feedback`/`sequence`/`flow`/`containment`/`yes`/`no`），但关键补充 `glyph` 族（arrow/tbar/bar/dashed_arrow/badge/loop/containment），并给出合法"指回上游"的关系白名单 `UPWARD_OK = (feedback, translocation, secretion, indirect, containment)` 与无方向白名单 `UNDIRECTED = (binding, association, containment)`——校验方向时跳过这两类，避免误报。

**④`lexicon.py`** `ARROW_STYLE`（7 语义）与 `_VERBS`（约 60 动词词条）是最细的动词→语义→徽标表，含罕见修饰徽标：`hydroxylates→OH`、`nitrosylates→NO`、`ribosylates→ADP-r`、`polyubiquitinates→Ub(n)`、`palmitoylates→Palm`、`isomerizes→iso`、`dephosphorylates→P`、`deubiquitinates→Ub`、`deacetylates→Ac`。`_AMBIGUOUS = (regulates, modulates, affects, controls, influences, "is associated with", correlates with, links)` 一律落 `unknown`（点线+开菱形+`?`），**从不默认 activation**。

### A3. 图标库（补你缺的「受体/通道/DNA/核/线粒体」）

**①`references/design_rules.md` §6**：29 个纯 matplotlib path 绘制的平面矢量图标，无图片文件无下载。分组：biology=`cell, nucleus, mitochondrion, receptor, channel(ion_channel/transporter), protein(blob), peptide, molecule(small_molecule), dna(gene), rna, virus, bacterium, antibody, plant(seedling)`；apparatus=`flask, beaker, cuvette, laser, lens, detector, microscope, pump, tube, computer, database, chip`；generic=`document, chart, gear`。**门禁**：未知图标名 FAIL `icon_unknown`；biology/lab 图标没有 material source FAIL `icon_without_source`；图标对象材料未提及 WARN `icon_not_named_in_materials`。图标只能画材料点名的对象，绝不装饰。

**⑧`references/layout_recipes.md`**：`add_receptor(..., archetype="dimer"|"channel"|"antibody_y", orientation="v"|"h")`、`add_dna_tss()`、`add_cycle_nodes()`（环形代谢环，5 节点椭圆环参数 cx,cy,rx,ry=620,415,245,170）、`place_ring_enzymes()`、`add_domain_bar()`（蛋白结构域条，如 `[(20,140,"NTD","#BFDBFE"),(180,420,"Kinase","#FDE68A")]` + 位点标注）、`add_catalysis_to_edge()`/`add_cofactor_arc("ATP","ADP","right")`、`add_conflict_callout()`（材料冲突标注条）。这些 API 是可直接借鉴的图标/结构原语。

### A4. 证据强度分级（独立于关系类型的第二通道）

**③`evidence_styles`**：`direct`(不覆盖虚线,opacity1.0) / `indirect`(dash=6,4,0.9) / `putative`(3,4,0.8) / `inferred`(4,4,0.85) / `unknown`(2,4,0.75)。**⑤`EVIDENCE_TIERS`**：`strong`(无虚线)/`moderate`(6 3)/`weak`(3 3)/`putative`(1.5 2.5)/`unknown`(1.5 2.5)。**⑨**用线宽代替线型分档：`high=1.4pt / medium=1.0pt / low=0.6pt`（`EVIDENCE_WIDTH_PT`），且图例必须写明"粗线=强证据"。

---

## B. 方向与符号判定规则（你缺的方向审计，⑥ 是最完整实现）

### B1. ⑥`reference/DIRECTION_AND_SOURCES.md` + `scripts/relation_audit.py`（照抄级）

每条关系返回 6 态审计状态：`verified / corrected / corrected_applied / unverified / not_in_quote / no_quote`。非 verified 的边一律画**灰点线 + `?`**，绝不带方向断言。

**动词家族正则**（`FAMILY_RX`）：
```
positive = activat|promot|induc|increas|enhanc|stimulat|driv|drove|trigger|initiat|upregulat|facilitat|stabiliz|sustain|maintain|support|caus|lead to|result in|allow|permit|required for|necess
negative = inhibit|repress|suppress|block|reduc|decreas|attenuat|prevent|impair|antagoniz|downregulat|destabiliz|limit|restrain|abolish|diminish|lower|loss of|absence of|lack of
phospho/ubiquit/acetyl/methyl/cleav/transport(translocat|transport|shuttl|migrat|enter|exit|relocat|import|export)/secretion(secret|releas|shed)/transcription(transcri|expression|express|promoter|mrna)/translation/binding/conversion 各一族
```
`KIND_FAMILY` 把声明的 kind 映射到族，`compatible()` 校验句内动词族与声明 kind 一致；修饰类 kind 允许被正/负动词覆盖（"phosphorylates" 句里出现 negative 也通过）。

**被动语态翻转**（`audit_relation` 内联规则）：
- 主动 `A verb B`（A 在前）→ from→to 直接验证。
- 句中段匹配 `(is|are|was|were|be|been|has been|have been|gets?|got) + 0-2 词 + 过去分词` 且其后有 `by|through|via|mediated by`（`BY_AGENT`）→ 第一个实体是 patient、第二个是 agent，**交换端点**（status=corrected，suggested_from/to 给出建议）。
- `B downstream of A` → A→B（`DOWNSTREAM`）；`A upstream of B` → A→B，若端点写反则 corrected。
- `A is required for B` / `A necessary/essential for B` → A→B（`REQUIRED_FOR` 已并入 positive 族）。
- **binding/complex 对称**：`A binds B` 与 `B binds A` 等价，不做方向断言。

**loss-of-function 极性翻转**（`_apply_loss_of_function`，你明确缺的）：
```python
LOSS_PREFIX = r"\b(?:loss|knockdown|knock-out|knockout|deletion|depletion|silencing|inhibition|absence|reduction|downregulation)\s+of\s+$"
# 若 "loss of A" 在 A 前 24 字符内，且 A..B 区间命中 negative 族：
#   'loss of A reduces B' ⇒ A 正向调控 B ⇒ effective_kind="activation", polarity_flip=True, 保留 kind_original
```
同一逻辑在 ① 的 `extract_materials.py:edge_candidates()` 也实现（更短版）：`PERTURB` 命中 `block|knock|delet|neutraliz|antagoni|inhibit of|loss of|absence of|silenc|deficien|anti-` 且出现在 A 前 → `neg = not neg`；`mid.startswith("by")` → 被动翻转；`NOT_RE`(not/no/neither/without/fail) 整句跳过；`CLAUSE`(逗号/while/whereas/but/although/which/that) 作实体-动词距离边界；`re.search(r"ions?$", vb)` 排除名词 activation/induction。

### B2. 方向与区室层次一致性校验

**⑤`validate.py`**：对有向关系（glyph 非 bar、且不在 `UPWARD_OK`）要求 `order[from] < order[to]`（上游区室在上）；违反者分两类——`inhibition` 朝上游列入 `inhibition_direction_reviewed`（提示确认是否负反馈，不阻断），其他类型列入 `direction_consistent`（**阻断**）。feedback 边必须 `order[from] >= order[to]` 才算合法环（`feedback_declared`）。

**⑨`mechanism_semantics.md` E_FLOW_DIRECTION**（最严格）：机制图必须显式给 `figure.flow.ranks` 覆盖每个实体；非 feedback 有向边必须 `rank[to] > rank[from]`；同 rank 只允许 binding/association；**非 feedback 边构成的有向环直接拦截**；`extracellular→membrane→cytosol→nucleus` 链 rank 必须严格递增。自环（EGFR 自磷酸化）豁免。

**⑨ E_GENE_PROTEIN_CONFUSION**（实体消歧门禁）：只拦截"形式上可证伪"的混用——`kind=gene` 但 label 带修饰装饰(`-P`/`p-`/`pSer`/`phospho-`/`（Ser293-P）`)、含 `protein` 词、带 `-His/-GFP` tag；`kind=protein` 但 label 是 `mRNA/transcript/转录本`；同名两实体 `normalise_key` 去重后相同（读者分不清）。不靠大小写猜 kind。

### B3. 矛盾/悬空检测清单

① `fig_check.py`：`number_sign_differs`（数值在材料中只出现无符号形式但图上加了符号）、`arrow_endpoint_unknown`、`relation_without_quote`(mode=mechanism 每条机制箭头必须带 direction+sign 的逐字 quote)。⑤ `selftest.py` 对抗用例：人源基因写成小鼠体 `Myc` → 阻断 `gene_symbol_case`；受体放胞质 → 阻断 `receptor_on_membrane`；上游指向的 activation → 阻断 `direction_consistent`。

---

## C. 通路方向/拓扑/区室布局算法（含坐标公式）

### C1. 分层与环检测（⑤`layout.py`，公式级）

- `_back_edges()`：对 forward 边做迭代 DFS 染色（0/1/2），灰色边(返祖边)=back 集；back 边排除出 rank 推导。
- `_global_ranks()`：最长路径松弛 `rank[v] = max(rank[v], rank[u]+1)` 迭代至收敛；`_banded_ranks()` 给每个区室分配**连续 rank 块**（`rank = offset + local_rank`，`offset += max(local)+1`），区室内部各自算局部 rank。
- **纯抑制子与靶点同层**（`_inhibitors_share_rank`）：无入边、只有一条 inhibition/modification/association 出边的节点，rank 直接 = 靶点 rank——A20 抑制 TRAF2 时 A20 不悬浮在最上层，而是与 TRAF2 同层画短 T 杆。
- **交叉最小化**：`_order()` 用两轮 barycentre（`bc = Σpos[pred] / n_preds`，同层按 (group_order, bc, id) 排序）；`_count_crossings()` 对相邻层边对判 `(pos[a.from]-pos[b.from])*(pos[a.to]-pos[b.to]) < 0` 即交叉。
- **反馈/跨层边右廊道**：跨 ≥2 层的边或 back 边预留 `gutter=30.0`；路由坐标：
```
gx = margin + avail_w + 13.0            # 右廊道 x
start = (a.cx + a.w/2, a.cy)            # back 边从右腹出发
lane_y = b.cy + b.h/2 + 13.0            # 底入，或 min(g.y)-6（顶入）
points = [start, (gx,a.cy), (gx,lane_y), (b.cx,lane_y), tip]
```
同 rank 邻接边需要先 `hop = a.cy + a.h/2 + 9.0` 绕到层间缝再进廊道，避免穿过右侧兄弟框。标签 `label_pos = _midpoint(points, 0.22)`（廊道边放近源端），并 clamp 到 `[margin+half, canvas_w-margin-half]` 防出界。
- **端口函数**：`port(node,side,frac)` 底/顶端口横向活动范围 `(frac-0.5)*w*0.62`，右/左端口纵向 `(frac-0.5)*h*0.62`；diamond/ellipse/hexagon 强制 frac=0.5（斜边无平坦滑动面）。
- **层间距自适应边标签**：同层两节点间隙 `need = max(node_gap, text_width(label, 0.8*fs)*1.3 + 12.0)`，否则标签被挤到框上。

### C2. 跨膜受体锚定（③ + ④ + ⑤）

- ③ `compute_layout`：`margin_left=margin_right=72.0` 专为左右反馈廊道留通道；膜区室固定 `band_h=46.0`；膜上节点 `y = cur_y + band_h/2 - nh/2`（**垂直居中跨越膜带**）。`render_node_svg` tm_receptor 画法：胞外杯 `M cx-cup/2,y+2 Q cx,y+22 cx+cup/2,y+2 …`（cup_w=min(w*0.72,86)），中央单跨膜螺旋柱 `x±14 → y+24 .. y+h-24`，底部胞内域，标签放在胞内柱内。
- ④ `layout.py`：`receptor_tm` 且不在 membrane 区室 → **error** `receptor_off_membrane`（阻断）；膜带行高按最忙列分配（`_band_heights`），受体 straddle 膜带。`COMPARTMENT_TINT` 给每种区室固定浅底色（membrane=#f2ece0, nucleus=#f4f1fa…）。
- ⑤ `validate.py receptor_on_membrane`（阻断）：membrane kind 实体必须落在 `bilayer=True` 的 group；`svgout/drawio` 同步画双分子层（磷脂头/尾交替）。

### C3. 区室顺序与别名归一

③ `compartment_default_order = [extracellular, plasma_membrane, cytoplasm, endosome, er, golgi, mitochondria, lysosome, organelle, nuclear_envelope, nucleus]`。⑤ `COMPARTMENT_PRESETS` + `COMPARTMENT_ALIASES`（`pm/plasmamembrane/细胞膜/质膜→membrane`，`nuc/细胞核/核内→nucleus`，`mito/线粒体→mitochondria`…），`compartment(name)` 用 compact 化（去空格/下划线/连字符）逐级匹配，未知词落 order=99。⑨ `COMPARTMENT_ALIASES` 归一 `nuclear→nucleus, intracellular→cytoplasm, mitochondria→mitochondrion, cell_membrane→plasma_membrane, medium→extracellular`，并区分 `compartment`(区域) vs `membrane`(界面)。

### C4. 反馈环/分支画法补充

④ `_route(..., feedback=True)`：lane_x = 源右 `s.x+s.w+42`（或左 42），逐条试 `lane_y ∈ {t.y-20, t.y-34, min(s.y,t.y)-20, ...}` 直到无碰撞，正交折线 `[[s.x,s.cy],[lane_x,s.cy],[lane_x,lane_y],[t.cx,lane_y],[t.cx,t.y]]`。fan-out：同一实体多条出边 `offset = (k-(n-1)/2)*9.0` 错开 9px/条避免重叠。⑧ 双稳定开关：`add_edge(a,b,"inhibition",style="curve",curve=-0.25)` + `add_edge(b,a,...,curve=-0.25)` 画双弧。

---

## D. 来源锚定与可核验性的深化

### D1. 逐字引用的容错匹配（① 最细）

**①`fig_check.py`**：
- `quote_found(q, mat_squash)`：先按 `...|…|[...]` 切分引文，每段长度≥8 的都必须命中；单段 ≤120 字符要**整段**出现在材料 squash 文本里，>120 字符则 `q[:60]` 与 `q[-60:]` 同时命中（省略号感知 + 长引文首尾锚定）。
- `squash()`：小写化、`ﬁ→fi`/`ﬂ→fl` 连字归一、只保留 `[0-9a-zͰ-Ͽ一-鿿]`（字母/数字/希腊/中日韩），丢弃全部标点空白——因此 NF-κB vs NF-kB、IL-6 vs IL6 都归一成同一串。
- `norm_text()`：unicode 减号/短横 `− – → -`、`⋅→·`、窄空格归一；`10¹⁸ → 10^18`（SUPER 上标翻译表）。
- `num_keys(tok)`：一个数值 token 展开成所有等价规范串（`%.6g`）：`2.3e19`、`2.3 × 10^19`、`2.3 · 1019`(PDF 压平上标)、`10^-3`、`1,000`/`3,3`(千分位两种)。`number_not_in_materials` 是 FAIL 级；数值只在材料中出现无符号形式时 `number_sign_differs` WARN。
- **证据表自动生成**：`extract_materials.py` 启动即产 F1..F10（relations/values/steps/setup/results/claims，每行=原句逐字复制 ≤30 词 + `[pN:M]` 定位 + 最多 2 个候选），`--fact "kind::regex[::label[::n]]"` 追加、`--drop F7` 换候选；spec 里写 `"source":"F3"`，`fig_make.py` 渲染前自动回填 file/loc/quote，**模型永远不必重打引文**（重打必错）。两栏 PDF 拆读 + `.layout.txt` 保列（表格行不折行）。

### D2. 实体/数值/引文三态溯源校验（⑤`validate.py`）

- `_norm()` 与 `_norm_tight()`（去 `[\s,，\-:/.()（）]`）两级匹配；`_grounded()` 依次试：norm 子串 → tight 子串(≥3) → **希腊/希腊字母转写变体** `κ→k|kappa, -→空格, α→alpha, β→beta, γ→gamma, δ→delta` → 连字符/空格互换。
- `_entity_grounded()`：直接命中失败时，complex 用 `split_complex("A:B")`、family 用 `family_members("AKT1/2/3"→[AKT1,AKT2,AKT3])` 逐成员校验（**编造的亚基仍会失败**）；描述性节点（"weight pruning"）按 ≥4 字符 token 全命中兜底。
- `numbers_grounded`：对每个节点 label+detail 与 annotation 提取 `numeric_tokens`，逐个回查材料（raw 或 number+unit 两种形式）。
- `source_quotes_found`：node/edge/annotation 的 quote 全部要在材料里逐字命中（`_grounded` 同款容错）。

### D3. provenance 结构与逐字符定位（⑥ + ③）

**⑥**：每个 SVG node/edge 组带 `data-source-doc / data-source-page / data-source-block / data-source-status / data-source-quote / data-quote-start / data-quote-end`（**字符偏移**，直接点回原文字节区间）；`arrow_sources.json` 是机器账本、`arrow_sources.md` 是人审表；quote 定位不到 block 时 status=`auto_anchored`（自动锚定最佳句）。

**③**：`source_ref` 挂到每个 entity/edge/data_encodings；`run_pipeline` 自动产出 `entity_table.tsv`/`edge_table.tsv`/`provenance_manifest.json`（时间戳、版本、changelog、导出参数、uncertainties）；`status` 枚举 `verified|inferred|ambiguous|missing_direction`（entity）与 edge 同款，`meta.version`+`meta.changelog` 每次修订递增。转位蛋白用**两个节点**（`erk_cyto`/`erk_nuc`）+ `translocation` 边 + 相同 `canonical_name` 共享身份（`nomenclature_and_disambiguation.md` 与 `examples/mapk_egfr_feedback.ir.json` 有完整范例）。

---

## E. 增益证据（使用增益 25 分的关键，可直接复用）

### E1. ①`references/measured_gain.md` + `scripts/gain_check.py`（可复用的 A/B 脚本）

**方法**：同一份合成 spec，A 臂 = matplotlib 库默认画同样内容，B 臂 = 本 Skill 管线；逐项实测并写入 `gain_report.json`，一次注入一个缺陷跑 B。指标（可直接照抄为你的 gain_check 输出项）：

| 实测项 | A(库默认) | B(本Skill) |
|---|---|---|
| SVG 可编辑 `<text>` 数 | 0 | 31 |
| spec 元素按 id 可寻址 | 0/15 | 15/15 |
| 命名图层数 | 0 | 7 |
| PDF TrueType 嵌入字体 / Type3 | 0 / 2 | 3 / 0 |
| element→source 映射、result.json | 无/无 | 有/有 |
| 合同字段填写 | 0/6 | 6/6 |
| 重跑字节一致(SVG/PDF/PNG SHA-256) | False | True |
| 注入缺陷交付前拦截 | 0/8(1个崩溃) | 8/8 |
| 编辑：未动元素字节一致 | – | 81/81(2/2 op verified) |
| 6 种合同形态全填 | – | 6/6 |

8 类注入缺陷（即你需要覆盖的拦截面）：fabricated_number、unknown_arrow_end、source_removed、quote_paraphrased、legend_colour_mismatch、label_too_long、arrow_quote_removed、contract_field_without_answer——每类配一个 `d_*()` 修改函数 + 期望 FAIL 检查码。脚本还做了**真实 Agent 双臂侧测**（Claude Haiku headless，同 prompt/同 64req/900s 预算，arXiv 公开论文造例），对比"关系数/是否带逐字 quote/交叉线/图例箭头样式/停在哪一状态"。

### E2. ⑨`references/measured-gain.md` + `gain_results.json`（人工返工口径，比纯时间更合理）

同一管线、同一期刊预设、同一 DPI，唯一差别是 naive 臂把名词串成链、每条边默认激活箭头、无来源 vs skill 臂裁决后的 model.json。指标（3 个案例）：

| case | arm | manual-fix 条目 | typed-direction 占比 | provenance 占比 | gate errors | formats | status |
|---|---|---|---|---|---|---|---|
| linear-pathway | naive / skill | 65 / **0** | 0/10 / **7/7** | 0/11 / **8/8** | 21 / **0** | svg / svg+pdf+png+tiff+eps | partial / ok |
| branch-feedback | naive / skill | 47 / **0** | 0/7 / **6/6** | 0/8 / **6/6** | 15 / **0** | 同上 | 同上 |
| multi-compartment | naive / skill | 53 / **0** | 0/8 / **9/9** | 0/9 / **9/9** | 17 / **0** | 同上 | 同上 |

`manual-fix entries` = 人类要让 naive 图满足冻结合同所需逐元素修改条数（65/47/53 → 0），这是结构差，不是噪声。**诚实边界**：墙钟 Skill 更慢（22s vs 5s），效率收益在返工不在管线耗时；naive 臂是自造代理不是官方基线。

### E3. 增益可验证性的落地形态

① 把增益做成 `--mode mechanism` 一键脚本 + 机器可读 `gain_report.json` + markdown；⑨ 把 `gain_results.json` 保留每条臂 `stages[]` 逐阶段 exit code、`gate_error_codes`、formats、manual_fix 原始输入，评审可重跑。**复用建议**：你的 spec_sha256 + A/B 实测应升级为 ①/⑨ 的"同输入双臂 + 8 类缺陷注入 + manual-fix 条目"三件套。

---

## F. 可编辑性证明（往返证明的具体做法）

### F1. ①`scripts/svg_edit.py`——未改对象字节级一致

- `snapshot(root)`：遍历所有带 id 元素存 `ET.tostring(el)`（**整个子树序列化**）。
- 每条 op 写入后**重读输出文件**再验证：`set_text/add_text` 校验文本==目标（含换行转 ` / `）；`recolor` 校验 `before not in colours(el) and op.to in colours(el)`（真实生效，而非"以为改了"）；`set_style/set_attr` 校验所有后代 prop 值集合==目标值；`delete` 校验目标 id 不存在。
- `unchanged_check`：untouched 集合（排除 touched 及其祖先后代）逐一比较 before/after 序列化串，报告 `n_ids_input / n_touched / n_untouched_identical / unexpected_changes[:20]`。① 实测 81/81 字节一致，并写进 result.json。
- 附加安全网：`add_text` 新文本 bbox 与已有元素 bbox 重叠 → warning 提示换坐标；文本已转曲（无 `<text>`）时 inventory 明确提示"删掉 glyph 组 + 在 bbox 加文本"。

### F2. ④`scripts/mechlib/edit.py`——坐标哈希证明几何未动

```python
COORD_ATTRS = ("x","y","x1","y1","x2","y2","cx","cy","r","rx","ry","width","height","points","d","transform","viewBox")
_geometry_hash(root): 对每个非<text>元素，拼接 el.tag + 每个存在的 COORD_ATTRS，sha1
apply(): before_geo = hash; 只改 text/attributes; after_geo = hash
        → geometry_preserved = (before == after)，写入 SVG <metadata> 与 result.json.change_log
```
逐 op 记 `{target, field, before, after, note}`；未解析 target 返回 exit code 2（不能宣称成功）。③`edit_svg.py` 同样输出 `edit_diff.json`（before/after + 未动元素计数）并即时重导出 PNG/PDF。

### F3. ⑩`scripts/prove_editability.py`——最完整的"打开→改→重导出"证明（你缺的可编辑性往返）

在**副本**上做，不动交付件：复制 figure.svg → 用 `edit_svg.py` 把第一个实体 label 改成 `<old>_EDITED` → 确认新文本出现在 SVG → 走**正常导出链** `export_figure.py --formats png` → 像素检查 `blank=False` + `nonwhite_fraction` → 写 `editability_proof.json`（status=proven/failed + 每步 ok + tool）。永不 fatal（失败也 exit 0 记录原因）。⑦`edit_svg.py` 补充"拒绝性操作"白名单：原地翻转边方向（几何是布局推导，只翻属性会画撒谎箭头，必须改 model 重渲）、删除带边的节点——这些明确 REFUSED，其余 relabel/recolor/改边类型/改标签/改标题/删孤立元素都允许且每 op 必须带 `reason`，未动元素字节对比报告 `preserved`。

---

## G. 图例↔图面一致性 + 数据编码校验

### G1. 图例覆盖校验（⑤ 最全）

- `legend_matches_draw`：`missing_legend = [t for t in drawn_edge_types if t not in 图例项]` 阻断。
- `legend_covers_languages`：图例必须覆盖**四种语言**——实体类型(`node:*`)、关系(`edge:*`)、证据强度(`evidence:*`)、数据编码(`scale:*`)，任何一类缺失都列入 gaps 阻断。
- `legend_matches_data`（图表）：`set(legend_entries) == set(data_series)`；`chart_data_read` 保证每个值都来自数据文件（无空格/无插补）。
- `svg_relations_traceable`：SVG 中 `data-relation=` 或 `id="edge-` 计数 ≥ 边数。
- ① `legend_color_mismatch`（图例色块 ≠ 该类别实体实际 fill/edge 色，WARN）+ `legend_duplicate_color`（两类别同色，WARN）。

### G2. 数据编码数学保真（③ + ⑨）

③ `data_encoding_and_legends.md`：`node_fill` 分 diverging(rdbu, 对称域 centered 0)/sequential(viridis/amber)；`node_size` 线性映射到 `[0.85,1.25]` 倍率防拥挤；`edge_width` 映射到 `[1.4,4.2]px`。`validate_ir.py` 三项：声明 field 必须在 entity.data 里出现（否则 `DATA_ENCODING_UNUSED_FIELD` ERROR）、数值超 `domain` 会 clamp 则 WARN、编码缺 `source_ref` 则 WARN。**缺测值**：不填 `0`，直接省略 key，渲染回落类别填充——"没测"绝不与"log2FC=0"混淆。

⑨ `E_LEGEND_DATA_MISMATCH` 逐通道判据（最严，多一项少一项都拦）：
```
color:      mapping.value集合 == data.series.name集合；每个 visual == series.color；legend色块 == 该value的visual；field命中列时 == 列真实取值集合
line_width: mapping.value == 实际 evidence.strength 集合；mapping.visual == 实际线宽集合(EVIDENCE_WIDTH_PT)
node_size:  mapping.value == 实体 abundance.value 集合
line_style: mapping.value == 图面真实 relation type 集合；每个 visual == 冻结样式表 stroke
```
⑨ 关系线宽还取"证据映射"与 `figure.style.line_widths_pt` 中更严一侧；`abundance.value` 缺 unit → `E_UNIT_MISSING`（机械可判）。

### G3. WCAG 对比度（你缺的，③ 已实现）

③ `render_pathway.py:relative_luminance/contrast_text_color`：对每个数据驱动的 fill 算相对亮度（sRGB 0.03928 分段 + 0.2126/0.7152/0.0722 权重），自动选 `#FFFFFF` 或 `#0F172A` 文本保证 ≥4.5:1。③ `audit_diagram.py` 后验审计：`contrast_ratio = (L1+0.05)/(L2+0.05)`，节点 fill vs 文本色 <4.5 报 `WCAG_LOW_CONTRAST`；同时做 marker 悬空引用（`marker-end="url(#x)"` 的 x 必须在 defs 有定义）、两两节点框重叠、canvas 裁切。

### G4. 渲染后几何眼（②，你缺的"渲染后实测"）

② `scripts/bio_geometry_eye.py` `render-and-see` 六类致命项：`dangling_refs`、`box_text_overflows`（估算文本宽 `fs*0.98`(CJK)/`fs*0.56`(Latin)，比较所属框）、`edge_text_collisions`（line/path 与 text bbox 相交，12 步采样跳端点）、`pdf_text_overlaps`/`pdf_boundary_overflows`（PyMuPDF 真字块）、`png_edge_clips`（四边 1px 边界深色墨占比 >0.03 判裁切，`is_blank` = 全图 stddev<1.5）、`editable_text_count==0` 禁转曲。`env-check` 探测 7 种渲染后端。

### G5. 图例自动生成与单源

③/⑤/⑦ 共识：图例**只从 IR/spec 派生**（`derive_legend(spec)` / `legend_for_kinds+legend_for_relations+legend_for_evidence`），不手写——`derive_legend` 与实际绘制共享同一 `RELATION_TYPES`/`ENTITY_KINDS` 词表，因此"图例说蛋白是橙色、图里蛋白是蓝色"这类矛盾被结构性排除。⑦ 明确 `legend_coverage`：没有无图例的绘制类型，也没有无绘制类型的图例项；⑧ `add_auto_legend()` 自动带斜体规则（`show_italic_rule`）。

---

## 最值得落地的 Top 10 技术点

1. **逐字引文容错匹配（`quote_found`/`num_keys`/`squash`/`_grounded`）**——①`fig_check.py` + ⑤`validate.py`。省略号分段+首尾60字符锚定+希腊转写+上标压平+千分位/科学计数展开，覆盖了 90% 的"编造引文"与"数值幻觉"。评分维度：结果可核验性(5)+正确性(15)。预期收益 **高**（直接可抄，约 60 行）。

2. **关系方向审计器（⑥`relation_audit.py`）**——被动语态翻转、`downstream_of`/`required for`、loss-of-function 极性翻转、binding 对称、6 态 status + 逐字符 offset 回原文。评分维度：结果正确性(15)。预期收益 **高**（你明确标注"明显欠缺"，此文件是现成实现，正则可直接移植）。

3. **dephosphorylation/transcriptional_regulation 边原语（③`bio_semantics.json`）**——`dephosphorylation=tbar+(-P)`、`transcription=arrow+dash(4,3)+Tx`、`recruitment=arrow_open+dash(6,3)`、`cleavage=Cut`、`release/secretion=dash(8,4)`。评分维度：结果正确性。预期收益 **高**（一行配置即可补你缺的三种原语）。

4. **图标库 + 图标来源门禁（①`design_rules.md`§6 + ⑧`layout_recipes.md`）**——29 图标、受体/通道跨膜锚定 archetype、`icon_without_source`/`icon_not_named_in_materials` 双门禁。评分维度：结果完整性(5)+质量增益(15)。预期收益 **高**（补你缺的图标库；门禁防"装饰性图标"扣分）。

5. **区室分层布局 + 抑制子同层 + 反馈右廊道（⑤`layout.py`）**——连续 rank 块、barycentre 交叉最小化、`_inhibitors_share_rank`、`gutter=30` 廊道坐标。评分维度：质量增益(15)。预期收益 **高**（纯函数式布局可移植，约 200 行核心）。

6. **跨膜受体硬门禁 + tm_receptor 画法（③/④/⑤/⑨）**——`receptor_off_membrane`(error)、46px 膜带垂直居中、胞外杯+跨膜柱+胞内域三段路径。评分维度：结果正确性+完整性。预期收益 **高**（你缺"受体跨膜锚定"，四处实现可任选）。

7. **WCAG 4.5:1 自动对比度（③`contrast_text_color` + `audit_diagram.py`）**——相对亮度公式 + 数据驱动填充自动选黑白文本 + 后验审计。评分维度：质量增益。预期收益 **中**（你缺此项，代码 15 行，但权重有限）。

8. **可编辑性往返证明（⑩`prove_editability.py` + ①`unchanged_check` + ④`geometry_sha1`）**——副本上改标签→走导出链→像素验证；未动对象字节一致/坐标哈希不变。评分维度：增益可验证性(5)+质量增益。预期收益 **高**（你明确缺"可编辑性往返证明"，三件套可组合成 `prove_editability` 一步）。

9. **同输入 A/B 增益三件套（①`gain_check.py` + ⑨`measured-gain.md`）**——8 类缺陷注入、可编辑文本数/id 数/字节一致/合同字段、manual-fix 条目 65→0。评分维度：增益可验证性(5)+质量增益。预期收益 **高**（使用增益 25 分的直接证据形态）。

10. **图例四语言覆盖 + 编码逐通道判据（⑤`legend_covers_languages` + ⑨`E_LEGEND_DATA_MISMATCH`）**——实体/关系/证据/编码四类图例必全；color/line_width/node_size/line_style 逐通道 mapping.value==真实取值。评分维度：结果完整性+正确性。预期收益 **中**（图例一致性你已有基础，此处是"从有到严"的升级）。

### 落地顺序建议（按收益/成本）
先做 2+3+1（方向审计 + 边原语 + 引文容错，纯规则、直接提正确性分）→ 再做 5+6（布局/跨膜，提质量分）→ 再做 9+8（增益证据，提增益可验证分）→ 最后 4+7+10（图标/WCAG/图例四语言，锦上添花）。

### 未覆盖/诚实边界
- 各仓库的 A/B 均为**合成例或自造 naive 代理**，非平台官方基线；官方增益分仍需自己在同输入下对照（①/⑨ 已把脚本做到一键可重跑，直接套用其口径即可）。
- ⑨ 自述 `TOP_DOWN_RENDER_ENABLED=False`（请求 top_down 时仍左→右绘制并留 `orientation_fallback` 警告）——说明"方向/朝向"这类功能即便在强仓库也可能未完全落地，照搬前应验证。
- 布局均非通用图布局引擎（① 明言"箭头路由只试几种弧，非完整图布局"），>34~40 实体需拆面板。
