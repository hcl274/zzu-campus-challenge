# 生物机制/通路图 Skill 竞品深读报告（challenge-83d4f050）

> 来源：10 个公开 GitHub 仓库（仅 api.github.com 抓取，2026-12-13）。每项均标注「仓库·文件」与可直接照做的参数/规则/短代码。均为外部公开代码，用于差距分析与落地参考。

---

## A. 图标/图元库（含精确坐标、受体跨膜锚定、膜/细胞器原语）

### A1. 最完整的 0..1 单位方图标库（可直接照抄坐标）
**Alita-xky/bohrium-efficiency-skills · `bio-mechanism-pathway/scripts/fig_render.py`（L391–858）**

- `ICON_GROUPS`：biology 14 个（cell, nucleus, mitochondrion, receptor, channel, protein, peptide, molecule, dna, rna, virus, bacterium, antibody, plant）+ lab 12 个 + generic 3 个。
- `ICON_ALIASES`：`membrane_receptor→receptor, ion_channel/transporter→channel, blob→protein, small_molecule→molecule, gene→dna, seedling→plant, …`
- `ICON_COLOR`（Okabe-Ito）：cell `#56B4E9`，nucleus/dna/antibody `#0072B2`，mitochondrion `#E69F00`，receptor/channel/bacterium/plant `#009E73`，protein/rna `#CC79A7`，peptide/molecule/virus `#D55E00`。
- 每图标画在 **单位方 (0..1, y 向上)**，由 `IconPen` 等比映射到边长 `s_in` 英寸的方块；线宽 `lw = max(0.6, min(1.3, 1.1*s_in/0.8))`；配色 `C=基色, F=tint(c,.80), M=tint(c,.42), S=shade(c,.42)`。

关键图元精确坐标（截取核心，全部可见于源码 L544–845）：
- **膜双层原语** `_membrane(p, y0=.36, y1=.60, skip=(), n=11)`：淡色带 `rect(0,0.36,1,0.24)` 填 `#FCEFD2`；上下两排 n=11 个头部圆，`r=(y1-y0)*0.15`，圆心 y=`y0+r` 与 `y1-r`，头 `#EBB858` 边 `#B5832A`；`skip` 区间跳过头部（给跨膜螺旋让位）。
- **受体** `_ic_receptor`：跨膜螺旋 `rect(.385,.30,.085,.36)` + `rect(.530,.30,.085,.36)`（穿过膜带 y .36–.60）；胞外配体结合域两个椭圆 `ellipse(.375,.79,.19,.32,angle=22)` 与 `ellipse(.625,.79,…angle=-22)`；胞内域 `rect(.33,.07,.34,.20)`；膜 `skip=[(.36,.64)]`。
- **离子通道** `_ic_channel`：两条柱 `rect(.27,.24,.19,.52)` + `rect(.54,.24,.19,.52)`，孔道三圆 `circle(.5, y=.88/.48/.10, r=.042)`；膜 `skip=[(.25,.75)]`。
- **细胞核** `_ic_nucleus`：外圆 `circle(.5,.5,r=.44)`，内虚线圆 r=.385 `ls=(0,(2.4,1.8))`，3 条正弦染色质线，核仁 `circle(.65,.64,r=.095)`。
- **线粒体** `_ic_mitochondrion`：外椭圆 `ellipse(.5,.5,.94,.54,angle=18)` + 内椭圆 `.80×.40`，嵴用 97 点正弦曲线（`y=b*.80*sqrt(1-(x/a)^2)*sin(2π*3.5*t)`）。
- **DNA** `_ic_dna`：双正弦主链 `_sine(.06,.94,.5,±.30,1.5)`，12 对碱基短线（配对色 `[("#E69F00","#009E73"),("#56B4E9","#CC79A7")]`，间距过小 `abs(ya-yb)<.12` 跳过）。
- **抗体** `_ic_antibody`：Y 型，杆 `rect(.435,.06,.13,.43)` + 双臂 `angle=±38` 绕 `(0.5,0.46)`。
- **病毒** `_ic_virus`：12 个棘突放射线 + 六边形核 + 正弦 RNA。
- **蛋白/肽/分子**：`_ic_protein` 用 Catmull-Rom 平滑 blob（`blob()` 8 个半径点）；`_ic_peptide` 折线 6 点 + 圆珠；`_ic_molecule` 六元环 + 键。

### A2. 受体跨膜锚定参数（题面所提 `anchor_in/out`、`s=th/0.24` 的出处）
**Alita-xky · `fig_render.py`（L1582–1650）**
```python
if snapped:  # 图标吸附进 shape:"membrane" 面板的双层
    s = (band[1]-band[0]) * H / 0.24          # 图标边长 = 膜带厚 / 0.24
    cx = ...; cy = 1-(band[0]+band[1])/2 + 0.02*s/H
...
if name in MEMBRANE_ICONS:   # receptor / channel
    anc = dict(anchor=(cx,cy), anchor_in=(cx, uy(0.80)), anchor_out=(cx, uy(0.17)))
```
- `anchor_out=uy(0.17)`：箭头从胞外侧（图标顶部/结合域）出发；
- `anchor_in=uy(0.80)`：箭头到达胞内侧（胞质域）；
- 箭头裁剪到「图元+标签」的 **convex_hull**（`convex_hull()` 单调链）再止步，避免 matplotlib 沿箭头方向二分时穿入标签。
- 面板原语：`shape:"membrane"` = 水平脂双层带；`shape:"nucleus"` = 双膜椭圆；`shape:"cell"` = 圆角细胞+膜轮廓（见 `references/design_rules.md` §6）。

### A3. 另一套 SVG 原语引擎（膜/细胞器/受体 archetype）
**yourhoneypomelo-cell/bio-pathway-figure-skill · `scripts/bio_canvas.py`**
- 14 个语义图层：`bg panels compartments membrane organelles edges nodes badges annotations matplotlib legend chrome`（L20）。
- **膜双层 pattern** `_bilayer(pid,th)`：头圆 `r=max(1.8,min(3.4,t*0.145))`，节距 `pt=max(6.8,round(r*3.1))`，头 `#F59E0B` 边 `#B45309` 底 `#FDF6E3`，疏水尾线 `#D97706` opacity 0.52（L264–267）。
- **受体 archetype** `add_receptor(archetype=…)`：`single_pass / dimer(默认) / channel / gpcr(7 根跨膜螺旋, sp=tw/7) / peripheral / antibody_y`；跨膜区总长 `sy = rm + ov`，`ov=12.5`（peripheral 为 0），螺旋矩形从 `cy-sy+5` 到 `cy+sy-5`（L529–558）。
- **细胞器** `add_organelle`：mitochondrion（`_mito()` 双膜+嵴，嵴间距 `dv=max(11,min(h*0.21,30))`）；nucleus（双层虚线边框 `sd="14,6"`/`sd="9,5"` + 5 个核孔）；ER（堆叠 lamellae Q 路径）；Golgi（3 条递减弧）；lysosome（双圆角框）。
- `add_cell(membrane_thickness=11.0)`：`mt=max(4,min(mt,min(w,h)*0.14))`，圆角 `ro=min(28,min(w,h)*0.18)`。
- `add_dna_tss()`（基因+ TSS 箭头）与 `add_domain_bar()`（蛋白结构域条 + 位点标签）。
- 调色板 `references/palettes_and_motifs.json`：`rdbu_r` 9 停点（`#2166AC→#F7F7F7→#B2182B`）、`na_style`（`bg#E2E8F0 stripe#64748B dasharray"4,2"`）、PTM 徽标 7 色（P/Ub/Ac/Me/SUMO/OH/Gly）、`domain_colors` 8 色。

---

## B. 方向审计与语义规则

### B1. 最完整的「逐句方向审计」规则表（可整体移植）
**jiachaodong1/biopath-fig-skill · `scripts/relation_audit.py` + `reference/DIRECTION_AND_SOURCES.md` + `assets/relation_vocab.json`**

状态词表：`verified / corrected / corrected_applied / unverified / not_in_quote / no_quote`；后三者一律 **灰虚线 + `?`**（图面永不把未证当成事实）。

正则规则（`FAMILY_RX`）：
- positive：`activat*|promot*|induc*|increas*|enhanc*|stimulat*|driv*|drove|trigger*|initiat*|upregulat*|facilitat*|stabiliz*|sustain*|maintain*|support*|caus*|lead\s+to|result\s+in|allow*|permit*|required?\s+for|necess*`
- negative：`inhibit*|repress*|suppress*|block*|reduc*|decreas*|attenuat*|prevent*|impair*|antagoniz*|downregulat*|destabiliz*|limit*|restrain*|abolish*|diminish*|lower*|loss\s+of|absence\s+of|lack\s+of`
- 另有 phospho/ubiquit/acetyl/methyl/cleav/transport/secretion/transcription/translation/binding/conversion 家族；`KIND_FAMILY` 把关系类型映射到家族并做符号兼容（phospho 类接受 positive/negative 动词；positive 接受 phospho/transcription/secretion 等）。

方向判定顺序（`audit_relation()` L322–407）：
1. **binding/association 对称** → 立即 verified，词序无关。
2. `downstream of`：`"B downstream of A"→A→B`（verified）。
3. `upstream of`：`"A upstream of B"→A→B`；若 from/to 写反则 `corrected` + `suggested_from/to`。
4. **主动语态** `A …verb… B`（`VERB_ANY` 且两实体间距 ≤90 字符）→ `compatible(kind)` 判断 verified/unverified。
5. **被动语态** `"A is activated by B"`：`PASSIVE_AUX` + `BY_AGENT(by|through|via|mediated by)` → A 是受事，箭头 **B→A**（`corrected`）。
6. **loss-of-function 双重否定**（`_apply_loss_of_function`）：`LOSS_PREFIX = loss|knockdown|knock-out|knockout|deletion|depletion|silencing|inhibition|absence|reduction|downregulation` + ` of `；`"Loss of A reduces B"` → `effective_kind=activation`, `polarity_flip=true`（野生型 A 促进 B）。
7. 否则 `unverified`（端点都在但无方向连接）。

- `relation_vocab.json` 的 `edge_cases`：`passive_voice` 反转；`loss_of_function`（"loss of A increases B"→A inhibits B）；`containment` 用区室带/复合体组**不画箭头**；`unknown_direction` = "保留实体对，标 inferred/unknown，**不画箭头**"。
- 溯源绑定：每节点/边 `<g>` 带 `data-source-doc/page/block/status/quote/quote-start/quote-end`；`arrow_sources.json`（机读）+ `arrow_sources.md`（人读）每次运行重生成。

### B2. 动词→语义→端点，且「几何而非颜色承载语义」
**laker528/bio-mechanism-pathway-figure · `scripts/mechlib/lexicon.py`**
- 7 语义 + `ARROW_STYLE`：activation 实心箭头实线；inhibition T-bar；binding 无线无头+端刻；modification 虚线 `(5,3)`+基团徽标；transport 虚线 `(6,4)`+开箭头；conversion 实心箭头；unknown 点线 `(1.5,3)`+开箭头+`?`。
- `_VERBS` ≈50 条动词→(语义,规范动词,徽标)：`phosphorylates→(modification, P)`、`hydroxylates→OH`、`nitrosylates→NO`、`ribosylates→ADP-r`、`polyubiquitinates→Ub(n)`、`palmitoylates→Palm`、`sumoylates→SUMO`、`glycosylates→Gly`、`dephosphorylates/deubiquitinates/deacetylates` 各自徽标；`recruits→activation`；`degrades→inhibition`。
- `_AMBIGUOUS = (regulates, modulates, affects, controls, influences, is associated with, correlates with, links)` → **一律 unknown**，绝不猜成 activation。
- `COMPARTMENT_RULES`：membrane 只放 protein/complex/family；nucleus 放 gene/protein/complex/family。

### B3. 中英双语关系词表 + 上下游方向词
**wxbde/bio-pathway-skill · `config/interaction_map.json`**
- 9 关系 × `phrases`（精确）/`keywords`（子串）双语判定；`markers`：arrow=triangle、tbar、diamond、none。
- `direction_hints`：`upstream_words=["上游","受体","配体","膜上","胞外","刺激","起始","upstream","receptor","ligand"]`；`downstream_words=["下游","核内","细胞核","终末","效应","downstream","nucleus","nuclear","effector"]`；两者皆无 → `direction=unknown`。
- `feedback_keywords=["反馈","负反馈","正反馈","feedback","loop","回环","自身抑制"]`。

### B4. 来源声称 → 画法的原则表（科研正确性红线）
**zgongzhang674-dotcom/source-bound-biological-pathways-skill · `references/semantics.md`**
- 关联→无向线标 association；结合→binding 线**不等于激活**；磷酸化→标记修饰，**不得**等同于激活/泛素化等同于降解；催化→催化剂到过程（不是催化剂被转化）；转位=同一生物学身份跨区室，**基因表达升高≠转位**；间接/未解决→虚线+显式标签。
- 区分生物学身份（entity）与绘制实例（id）：胞质 E 与核内 E 共享身份、不同 id，转运边连接同一身份不同区室。

### B5. 关系/证据单源词表（含区室顺序与证据虚线）
**zyx2796/sci-pathway-compiler · `resources/pathwaylib/bio.py`**
- `RELATION_TYPES`（glyph/label/color/badge）；`UPWARD_OK=(feedback,translocation,secretion,indirect,containment)`（允许指向上游）；`UNDIRECTED=(binding,association,containment)`（拓扑检查跳过）。
- `EVIDENCE_TIERS` 虚线：strong `None`、moderate `"6 3"`、weak `"3 3"`、putative `"1.5 2.5"`、unknown `"1.5 2.5"`；`unsettled_not_solid` 检查项强制推测/未定画虚线。
- `COMPARTMENT_PRESETS` 规范叠放序（extracellular 1 → membrane 2(bilayer=True) → cytoplasm/er/golgi/lysosome 3 → nucleus 4）；`COMPARTMENT_ALIASES` 含中文别名（细胞膜/质膜/细胞核/线粒体/内质网/高尔基体/溶酶体）。

---

## C. draw.io / mxGraph 双源（SVG 与可编辑 draw.io 同源产出）

### C1. 最小而完整的 mxGraph 发射器
**zyx2796/sci-pathway-compiler · `resources/pathwaylib/drawio.py`（全文 168 行，可直接移植）**
- `PT_TO_PX = 96/72`（draw.io 用 96dpi CSS 像素）；同一 layout 对象驱动 SVG/drawio/PDF，三者坐标/标签/关系类型不可能不一致。
- 箭头样式串 `_ARROW_STYLE`：
  - arrow `endArrow=block;endFill=1;endSize=6;`
  - dashed_arrow 追加 `dashed=1;dashPattern=4 2;`
  - loop 追加 `edgeStyle=orthogonalEdgeStyle;`
  - tbar `endArrow=block;endFill=0;endSize=7;`
  - bar（结合）`endArrow=oval;endFill=1;endSize=4;`
  - containment `endArrow=none;`
  - 未证实边 `endArrow=open`
- 边样式基串：`edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;fontSize=10;strokeColor=<hex>`。
- 节点：`<mxCell id="node-X" … vertex="1" parent="1">`，`fillColor=_fill(base,0.86)`（向白混 86%），ellipse→`ellipse`，hexagon→`shape=hexagon;perimeter=hexagonPerimeter2;size=0.12`。
- **边是真连接线**：`edge="1" source="node-A" target="node-B"` + `<mxGeometry relative="1" as="geometry"/>`（拖节点自动重路由）。
- 区室=背景容器 mxCell；bilayer 区室 `strokeWidth=3` 实线；图例=`text` 单元格；根结构 `mxCell id=0 / id=1 parent=0`；`<mxGraphModel grid=0 gridSize=10 guides=1 tooltips=1 connect=1 arrows=1 fold=1 page=1 pageScale=1 pageWidth/Height=…>`。

### C2. 更细的 endArrow 语义映射（第二参考实现）
**lishenginzzu/bio-mechanism-pathway-skill · `scripts/render_pathway.py`（`render_drawio`, L1288–1407）**
- 端点映射：`marker==tbar→endArrow=dash`；`circle_dot→oval`；`open_circle→oval;endFill=0`；`diamond_open→diamond;endFill=0`；其余 `classic`。
- 边样式：`edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;jettySize=auto;html=1;strokeWidth=2;dashed=<0|1>`；节点 `fontStyle=3(斜体)/1`，形状 `rounded=1 / ellipse / rhombus / shape=hexagon;perimeter=hexagonPerimeter2`；与 SVG 同坐标（同一 layout box）。

### C3. draw.io 侧编辑 + 双源 diff
**yourhoneypomelo-cell/bio-pathway-figure-skill · `scripts/_svg_edit.py`（`edit_drawio`）+ `scripts/audit_export.py`**
- `edit_drawio()` 支持 **压缩/未压缩** .drawio，按 `diagram/root/mxCell` 遍历，`--edited-drawio` 传入审计，与 SVG 同次校验；`compute_svg_diff()` 做元素级 ID/text/attr diff + SHA-256；`_px_diff(…, th=8)` 做导出像素级对比。

---

## D. 可编辑性往返证明 / ID-less 元素保留

### D1. 运行时「改标签→重导出→像素核验」闭环
**hua0317/pathway-mechanism-figure · `scripts/prove_editability.py`（全文 113 行）**
1. 复制 figure.svg（不动交付物）；对 spec 第 1 个实体写 `{"op":"rename-label","match":old,"value":old+"_EDITED"}`；
2. 经 `edit_svg.py` 应用 → 断言新标签字符串确实出现在 SVG 文本；
3. 经**正常导出链** `export_figure.py --formats png` 重导出；
4. 读 `export_report.json` 的 `pixel_inspection`，断言 `success && blank==False`（记录 `nonwhite_fraction`）；
5. 全部通过 → `editability_proof.json: status="proven"`；**永不致命**（失败也 exit 0，写 status/reason）。
- 配套 `docs/drawing_spec.md` §6 编辑词表 5 类 op：`rename-label / set-fill / set-stroke / set-marker / move`；`check_figure.py` 的 `check_edit_records` 断言「改了多少 op 就应用多少 op」且 `element count` 不变。

### D2. ID-less 元素全树保留证明（c14n 规范化哈希）
**Spaceburial/pathway-skill-challenge-83d4f050 · `lib/source_edit.py`（`apply_edits` L133–240）**
- 编辑后把**所有有意改动的 target id 从原树与编辑树同时剪除**（`_prune`），对剩余两棵树做 **Canonical XML (c14n) 哈希**；`preservation_pass = unrelated_original == unrelated_edited`，不等则抛错阻断交付。c14n 覆盖**含与不含 id 的全部元素**（这就是"ID-less 元素保留证明"）。
- `_check_safe_tree`：禁止重复 id、`script/foreignObject/iframe/object/embed`、`on*` 事件属性、外部 href。
- `semantic_edit_checks`：跨膜几何 `entity_bbox.y0 < membrane_bbox.y0 && entity_bbox.y1 > membrane_bbox.y1`（真跨界）且 `data-transmembrane="true"`；`semantic_inventory_checks`：每个 SVG id 必须落在 `mapped ∪ ignored(带理由) ∪ structural(defs/layer-*/background)`，否则 fail。
- SKILL.md L25 明示："proves preservation of unrelated XML, including ID-less elements"。

### D3. 唯一 XPath + 哈希/旧值前置条件的保源编辑
**zgongzhang674-dotcom · `scripts/svg_edit.py`**
- `--inspect` 列出可编辑叶节点（text/tspan）的 `id` 与**稳定 XPath**（`tree.getpath`），供无 id 元素定位。
- 每个 patch op 必须：`source_sha256` 匹配、`reason`+`source_locator`、**恰好一种选择器（id 或 xpath，唯一命中）**、显式 `old` 期望值（含 null）——陈旧前置即拒绝。
- `signatures()` 按元素路径记录 tag/attributes/text/tail；改后 `set(changed)-allowed` 或键集变化 → "Patch altered untargeted structure" 报错。
- 输出 `change-record.json`：`untouched_element_count`、`untargeted_elements_unchanged=true`、`ids_preserved`；before/after 都渲染 PNG 供比对。

### D4. 元素级 diff + 保留率量化
**yourhoneypomelo-cell · `scripts/_svg_edit.py`（`compute_svg_diff`/`save_svg_and_diff` L188–216）**
- 报告 `orig_id_count / edited_id_count / preserved_count / preservation_ratio / modified_count / added / removed` + SHA-256 before/after，写入 edit record。

---

## E. 无障碍 / 视觉规范（WCAG AA、色盲、字号线宽）

### E1. WCAG AA 对比度校验（≥4.5:1）现成实现
**lishenginzzu/bio-mechanism-pathway-skill · `scripts/audit_diagram.py`（L38–57, 236–248）**
```python
def rel_lum(c):
    s=c/255
    return s/12.92 if s<=0.03928 else ((s+0.055)/1.055)**2.4
L = 0.2126*rel_lum(r) + 0.7152*rel_lum(g) + 0.0722*rel_lum(b)
ratio = (max+0.05)/(min+0.05)   # < 4.5 → WCAG_LOW_CONTRAST warning
```
- 同文件还含：SVG 层完整性、`marker-end="url(#…)"` 解析（`UNRESOLVED_MARKERS`）、IR→SVG 完备性、节点两两 bbox 重叠（pad=2）、出画布、**边内点采样**（`_sample_edge_path` 对 M/C/Q 采样 13 点）判 edge 穿第三方节点、PNG/PDF 魔数头校验（`\x89PNG\r\n\x1a\n` / `%PDF-`）。

### E2. 三套 CVD/色盲安全 + 打印灰阶调色板
**lishenginzzu · `config/visual_presets.json`（305 行，4 预设）**
- `nature_clean` / `cell_vibrant` / **`high_contrast_cvd`（严格 Okabe-Ito 蓝 #0072B2、橙 #E69F00、绿 #009E73、朱 #D55E00、紫 #CC79A7、天蓝 #56B4E9）** / `monochrome_print`（纯灰阶靠形状/线型/亮度区分）。
- 每个预设含 14 区室（含 bilayer_head/tail）、20 实体、20 边色；数据色带 `rdbu_diverging`（`#2166AC→#F7F7F7→#B2182B`，色盲安全）、`viridis_sequential`、`amber_sequential`。

### E3. 自动黑/白文字色 + 亮度函数
**yourhoneypomelo-cell · `scripts/bio_canvas.py`（L58–62）**
```python
def _lum(c):
    u=lambda x: x/3294.6 if x<=10.31475 else ((x/255+0.055)/1.055)**2.4
    return 0.2126*u(r)+0.7152*u(g)+0.0722*u(b)
def _best_text_color(c): return "#FFFFFF" if (1.05/(L+0.05))>((L+0.05)/(0.0000+0.05)) else "#0F172A"
```
- 深填充节点（log2FC 编码）自动切白字/黑字。

### E4. 字号/线宽/画布规范
**Alita-xky · `references/design_rules.md`**：基准 11pt、**任何文字 ≥6.5pt**（溢出先全局缩 ≤30% 再报 `text_overflow`）；标签 ≤8 词；画布默认 13.33×7.5 in 16:9 @300dpi；CJK 逐字验证字形覆盖。
**hua0317 · `docs/drawing_spec.md`**：线宽按证据强度 strong 3.0 / moderate 2.0 / weak 1.2 / putative 1.2 虚线 `4,3`；数据编码默认 `#2166AC/#F7F7F7/#B2182B`；画布 960×640；PNG ≥300dpi；CJK 回退链 `Arial,'Noto Sans CJK SC',sans-serif`，缺字方框按 error 处理。
**wxbde**：节点尺寸缩放 0.82–1.30；线宽 high/low/base/feedback 四键由 `style_presets.json` 驱动（C14 以 0.01 容差比对 stroke-width）。

---

## F. 可靠性 / 异常处理（检测与回退）

### F1. 18 项机器校验（含异常处置的"可执行化"）
**wxbde/bio-pathway-skill · `scripts/validate_diagram.py`（C1–C18）**
- 结构/溯源/端点/图例/命名/区室/方向/导出/可编辑（C1–C9）；数据编码一致+数值必须有来源（C10，`data-encoded-values` 与 spec 差 >1e-6 即 fail）；同名基因/蛋白歧义（C11）；数值与来源句矛盾（C12：4/2 位小数两档回查；`下调`但倍数>1、`上调`但<1 判 fail）；**可读性**（C13：节点两两 IoU>0.25 即 overlap；`NODE_LIMIT=30`，超限且未在 uncertainties 标注"元素过多"→fail）；线宽-置信度一致（C14）；端点图例（C15）；反馈环弧线≥3 段（C16）；字体栈含通用回退族（C17）；图结构完整（C18，独立于 C2 抓"spec 与 SVG 同时被改错"）。

### F2. 4 拓扑 × 2 次运行确定性
**wxbde · `scripts/stability_test.py`**：linear/branch/feedback/multi 各跑两遍，`spec_fingerprint`（节点/边/泳道/图例规范化 SHA-256）相等 + validation pass + 可编辑（`<text` 且无 `<image`）才 pass。

### F3. 多级导出回退链（诚实记录后端）
- **hua0317 · `scripts/export_figure.py`**：`cairosvg → rsvg-convert → inkscape → chromium(headless, 固定路径表) → matplotlib 回退重绘`；每级结果写 export_report；PNG 后做像素检查（宽高/非白占比/blank），空白图按 error。
- **laker528 · `SKILL.md`**：`cairosvg → inkscape → rsvg-convert → pymupdf → 内置 PDF writer`；**零依赖 PDF writer 仍出矢量 PDF（活字）**，无 rasterizer 时 `png:null` + limits 如实说明；非拉丁文字由内置 writer 转写并声明后端。
- **lishenginzzu · `scripts/export_preview.py`**：rsvg-convert → inkscape → resvg → cairosvg，每级校验 PNG 头/尺寸。
- **yourhoneypomelo · `references/bio_visual_grammar.md` §9**：Playwright → Inkscape → rsvg-convert → CairoSVG → 诚实 `partial`（缺 renderer/CJK 字体诊断）；`>25–60 实体` 判过密 → 模块化降级/拆 Panel A/B 并写入 uncertainty。

### F4. 字体/图元缺失检测
- **Alita-xky · `fig_render.py`**：`pick_fonts()` 从 `fc-list :lang=zh` + 常见字体目录找 CJK 字体，matplotlib≥3.6 逐字形回退；`glyph_missing`（列出会变方块的字符+替换建议）、`cjk_font_missing`；`fig_check.py` 有 `icon_unknown`（列出合法名）、`icon_without_source`、`icon_not_named_in_materials`。
- **hua0317 · `scripts/check_figure.py`** `check_fonts`：解析 font-family 链后逐字符 `_fonts.check_strings(strings, cjk=True)`，无覆盖 → error（建议声明 CJK 字体）；`font_family` 未声明 → warning。

### F5. 诚实 status / 阻塞-部分-失败分级
- **Spaceburial**：`blocked/incomplete/failed/complete`，`complete` 要求零 failed checks；预算紧张时保留合法 partial，不篡改状态。
- **zyx2796**：退出码 0/2/3（阻断/画不出）；无 matplotlib 自动切零依赖 SVG 渲染器（SVG+drawio 照出，PDF/PNG 如实标未落实）；`status=partial` 不假装成功。
- **laker528**：`success/partial/stuck/failed` 与产物严格一致；"partial 并点名缺失项 > 看似完整但含编造内容"。

---

## G. 生态 / 文档 / 可复用资源

### 文档结构亮点
- **zyx2796 `SKILL.md`**（189 行）：YAML 触发器 + 「三条命令」+ 最小 spec 骨架 + 实体/关系/区室/编码四表 + 三条硬规则 + 检查项（阻断/提示分列）+ 环境兜底表 + 交付清单 + 兜底 result.json。**"模型只做一件事：写 spec；其余全脚本"** 的分工最清晰。
- **hua0317 `docs/failure_analysis.md`**：10 类失败模式 → 对策 → 机器核对 的映射表 + 21/21 回归题集清单（12 负例、4 容错正例、3 编辑、1 草稿冒烟）。
- **wxbde `docs/innovation_evidence.md`**：8 个创新点，每点「基础 Agent 现状 → 本 Skill 做法 → 证据 → 边界」，是 H 节样板。
- **laker528**：`references/` 拆 7 个专题（edit_mode/extraction_protocol/naming_rules/output_schema/relation_lexicon/style_spec/troubleshooting）+ `examples/` 带 `figure_manifest.json`。
- **yourhoneypomelo**：`references/bio_visual_grammar.md`（9 节规范）+ `references/layout_recipes.md` + `palettes_and_motifs.json`（单一调色板真值源）。

### 可复用资源清单
| 资源 | 仓库·文件 |
|---|---|
| 31 图标 0..1 坐标库 | Alita-xky `fig_render.py` |
| 4 套预设调色板（含灰阶/CVD） | lishenginzzu `config/visual_presets.json` |
| 关系/PTM/区室/直连性调色板 | yourhoneypomelo `references/palettes_and_motifs.json` |
| 中英关系词表 interaction_map | wxbde `config/interaction_map.json` |
| 关系词表 relation_vocab.json | jiachaodong `assets/relation_vocab.json` |
| 单源词表 bio.py（实体/关系/证据/区室/物种命名） | zyx2796 `resources/pathwaylib/bio.py` |
| 动词→语义→徽标 lexicon.py | laker528 `scripts/mechlib/lexicon.py` |
| 布局模板（4 拓扑骨架） | wxbde `assets/layout_templates.md` |
| 图元库规范 | wxbde `assets/glyph_library.md` |
| 回归题集 | hua0317 `scripts/selfcheck.py`、wxbde `scripts/stability_test.py`、laker528 `scripts/biofig.py` |
| 编辑操作词表/编辑夹具 | hua0317 `templates/edits.json`、Spaceburial `lib/source_edit.py` |
| 人工复核工作表+curation_log | wxbde `scripts/review_curate.py` |

### tests 组织
- **hua0317**：`scripts/selfcheck.py` 用合成 EGF→ERK 夹具 + 12 类负例「逐类断言被对应检查捕获」+ 容错正例（PDF 断行连字符、数值格式容差、别名归一化）+ 编辑模式 3 类；报告 21/21。
- **wxbde**：`stability_test.py`（拓扑+确定性）、`baseline_compare.py`（naive 基线对照）、`examples/case_bank/` 题集。
- **laker528**：`biofig.py` 子命令 `plan/validate/edit/all/outline`，manifest 记录后端+sha1。
- **Alita-xky**：`benchmarks/side_by_side/` 用公开 arXiv 论文自建对照题 + `run_side_by_side.sh` + `gain_check.py` 注入缺陷。

---

## H. 创新证据（相对基线的边界与价值论证）

- **Alita-xky `references/measured_gain.md`（最硬核）**：同一输入下 A=matplotlib 默认 vs B=本 Skill 的**逐指标实测表**（`<text>` 可编辑 0→31、按 id 可寻址 0/15→15/15、命名图层 0→7、PDF Type3 字体 2→0、重跑字节一致 False→True）；**8/8 注入缺陷**（fabricated_number/unknown_arrow_end/source_removed/quote_paraphrased/legend_colour_mismatch/label_too_long/arrow_quote_removed/contract_field）全部被检查捕获，A 全部静默画出或崩溃；**源保真编辑** 2 op 后未动元素 81/81 字节一致；并附**真实 Agent side-by-side**（无 Skill vs 有 Skill v1.4/v1.5，arXiv:1607.07244 Fig.3），诚实声明"非官方基线、非平台分数"。
- **wxbde `docs/innovation_evidence.md`**：8 个创新点逐一给「基础 Agent 现状→本 Skill→证据→边界」；`baseline_compare.py` 同 mechanism 生成 naive 基线（平铺成圈/同色箭头/无区室图例溯源）从**8 个客观维度**算 `compare_report.json`；并诚实声明质量/效率分数由平台判定。
- **hua0317 `docs/failure_analysis.md`**：对照题面 10 个基础 Agent 高频失败逐条给确定性对策+核对项。
- **jiachaodong `SUBMISSION.md`/`reference/`**：把"保守审计"立为卖点——"False verified 比诚实 unverified 更糟"（漏箭头是缺口，错箭头是错误论断）。
- **共同的方法论边界声明**（可作为你的创新证据模板）：所有仓库都明确"科学判断仍由 Agent/LLM 依据材料做出，Skill 只保证图面与声明/来源自洽"，避免越界承诺。

---

## 最值得落地的 Top 10（按创新/可靠/生态标注预期收益）

1. **31 图标 0..1 坐标库 + IconPen**（Alita-xky `fig_render.py`）——创新/生态，**高**。直接补齐你缺失的"图标库精确坐标"；含 membrane 原语与 skip 让位，复用即可。
2. **受体跨膜锚定 `anchor_in=uy(0.80)/anchor_out=uy(0.17)/s=th/0.24` + convex_hull 箭头裁剪**（Alita-xky `fig_render.py` L1582–1650）——创新，**高**。精确解决"跨膜位置约束"与箭头落点，你的基线缺口之一。
3. **逐句方向审计规则表**（jiachaodong `relation_audit.py`：FAMILY_RX/PASSIVE_AUX/BY_AGENT/LOSS_PREFIX/loss-of-function 双重否定/binding 对称）——创新，**高**。直接照搬为你的"方向审计规则表"，补被动语态与 LOF 翻转。
4. **ID-less 元素全树保留证明**（Spaceburial `source_edit.py`：c14n 哈希 + 剪除有意目标后比较）——创新，**高**。补齐你缺的"可编辑性往返证明"，且覆盖无 id 元素。
5. **mxGraph 发射器**（zyx2796 `drawio.py`：PT_TO_PX=96/72、endArrow 样式串、真 source/target 连接线、同一 layout 驱动 SVG+drawio）——创新，**高**。补齐你缺的"draw.io mxGraph 双源"，可直接移植（168 行零依赖）。
6. **WCAG AA 对比度函数 + 四套预设调色板**（lishenginzzu `audit_diagram.py` rel_lum/contrast_ratio + `visual_presets.json` high_contrast_cvd/monochrome_print）——可靠/生态，**中**。一行公式即可纳入 `--selfcheck`。
7. **18 项校验的异常阈值**（wxbde `validate_diagram.py`：C13 IoU>0.25、NODE_LIMIT=30、C12 上/下调×倍数矛盾、C14 线宽容差 0.01、C17 字体栈通用族）——可靠，**高**。图面过密/数据矛盾/字体缺失的量化判据，可直接并入你的检查项。
8. **导出回退链 + 逐级记录**（hua0317 `export_figure.py` cairosvg→rsvg→inkscape→chromium→matplotlib；laker528 内置零依赖 PDF writer）——可靠，**中**。你的回退链可补"chromium 固定路径表"与"零依赖 PDF writer"末级。
9. **4 拓扑 × 2 次 spec_fingerprint 确定性测试**（wxbde `stability_test.py`）——可靠，**高**。规范化 SHA-256 指纹是重复运行一致性的最省力证明，可直接扩展你的 tests/。
10. **创新证据模板：同输入对照 + 注入缺陷 + 真实 Agent side-by-side**（Alita-xky `measured_gain.md` + `gain_check.py`；wxbde `baseline_compare.py`）——创新证据，**高**。给出"相对基础 Agent 边界与价值"的可复核证据链，不虚报分数。
