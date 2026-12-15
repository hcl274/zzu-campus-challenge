---
name: bio-mechanism-pathway
description: >
  Build or edit a biological mechanism / signalling / metabolic pathway figure
  from the case materials only. Extracts entities (gene, rna, protein, complex,
  molecule, cell, receptor, compartment, process, phenotype) and relations
  (activation, inhibition, binding, modification, translocation, conversion),
  each backed by verbatim quote+locator; machine-audits every
  arrow direction against its own quote (passive voice, LOF,
  upstream/downstream; Chinese and English); lays entities in canonically
  ordered compartments with membrane-role receptors straddling the bilayer;
  delivers a layered editable SVG with real PNG/PDF previews, a draw.io/mxGraph
  second source, a provable edit-and-re-export round-trip, PTM badges,
  evidence-tier dashes, a four-language legend provably consistent with the
  figure, an element-to-source map, semantic checks, and a contract-complete
  result.json. Trigger whenever the task asks to draw, revise, or export a
  biological mechanism, pathway, signalling cascade, or metabolic route from
  real paper, figure, caption, or case description.
version: 4.0.0
---

# Biological Mechanism & Pathway Diagram Skill

Pipeline: material → entity/relation list → source check → layout → editable
SVG → audit → PNG/PDF/draw.io → result.json. The
deterministic toolkit (`src/`) does layout/SVG/validation/export; the agent does
the semantic part and never invents a name, value, unit, direction, or
compartment. Runtime contract: `/input/case.json` + `/input/task.md` +
materials from case.json (PDFs are the real source); work `/app/work`; output
`/app/output`; budget 64 请求/900 s/16384 tokens/响应; scripts
`/skills/weekly-skill/src/`; workorder `biological_mechanism_pathway`.

## §1 必做清单（编号=执行顺序）

1. 读 `/input/case.json` 与 `/input/task.md`，判断任务形态：新建图 or 编辑给定图稿——给定 SVG/drawio/图件 ⇒ **编辑，绝不整张重画**。
2. 读全部材料文件；PDF 用平台 PDF 工具读实际页，抽取文本存 `/app/work/materials_extracted.txt`；每条事实记 locator+quote。
3. 中文动词按**附录 A** 归一为关系类型；英文按 **§2** 语法表。
4. 写 `/app/work/spec.json`：每个实体/每条边必带 `sources:[{locator,quote}]`，quote 为材料**逐字**引用，禁止伪造/拼凑；方向不明用 `regulates`+`uncertainty`，**绝不猜符号**。
5. （可选）把 task.md「必须覆盖项」抄入 `spec.required`：只写**能精确匹配**的项——kind 用 entity/relation/compartment/branch/feedback/legend/format（代码也认 节点/边/关系/图例项/反馈环/分支/格式 等别名），match 写实体 label、关系 id 或英文 type、区室 label、格式名；拿不准就整条省略或写裸字符串，绝不写「TNF-α 信号」这类自由短语。
6. 数值入 `attrs:{name:{value,unit,source}}`——**只写材料文本中逐字出现的数值**（门禁会核对）；由图表/图注推算的数值标 `derived:true`；材料没有数值就不要 attrs。确有颜色/线宽/大小编码时才写 `spec.data_encoding`（各值必须与实体 style 完全一致），否则省略。
7. 运行 `python3 /skills/weekly-skill/src/runner.py --spec /app/work/spec.json`（其余按运行时契约；PDF 文本加 `--extra-material /app/work/materials_extracted.txt`；编辑加 `--edit-input <给定文件>`）。
8. 读 result.json，修到 `checks.summary.errors==0`；warning 逐条修复或在 human_confirm 说明保留理由；改后重跑，**直到 clean**（预算内不限轮次，正常 1-3 轮；≥4 轮说明 spec 有系统性错误，回头重读材料）。
9. 核对交付：`files.svg/png/pdf/drawio` 存在、`exports.*.valid==true`、`direction_audit` 各边 status 为 verified/corrected（corrected=已自动修复记录）、看懂 `quality`。
10. 交付目标永远是 `status=success`（0 error 0 warning）；只有**预算耗尽**或材料确实残缺时才以 partial 交付并写明原因——partial 表示未完成，不要主动选择它。

## §2 核心规范（查询用，表格压缩）

### 2.1 实体分类学（ENTITY_CATEGORIES）

| category | 形状/颜色 |
|---|---|
| `gene` / `rna` | 绿圆角矩形，斜体 |
| `protein` | 蓝圆角矩形，直体 |
| `protein_complex` (=`complex`) | 蓝圆角矩形，双边框 |
| `molecule` (=`metabolite`,`small_molecule`) | 橙椭圆 |
| `receptor` / `ion_channel` / `transporter` | 绿受体/通道节点，骑跨膜带 |
| `cell` (=`cell_type`) | 紫圆角矩形 |
| `process` (=`biological_process`) | 灰虚线圆角矩形 |
| `phenotype` | 灰六边形 |
| `compartment` | 虚线容器面板 |
| `other` (=`concept`,`component`) | 中性灰圆角矩形 |

规则：id 唯一稳定 ASCII；label 用材料原词；同名基因与蛋白分开建实体；家族/复合物一个 `protein_complex`；位置不明 `compartment:null` 不猜；跨膜三类必须在 membrane 区室，否则 `receptor_off_membrane`。
区室规范顺序：extracellular→membrane→cytosol→endosome→er→golgi→mitochondria→nucleus→other。

### 2.2 关系语法（RELATION_TYPES 全 31 类；→实心/→open=符号未述/⊣/○/—）

| type | head/line/badge |
|---|---|
| `activates` / `stimulates` | → solid |
| `inhibits` / `represses` | ⊣ solid |
| `regulates` | →open solid |
| `binds` / `interacts` | — solid |
| `associates` | — dotted |
| `modifies` | ○ solid · M |
| `phosphorylates` | ○ solid · +P |
| `dephosphorylates` | ○ solid · -P |
| `ubiquitinates` | ○ solid · Ub |
| `polyubiquitinates` | ○ solid · Ub(n) |
| `acetylates` | ○ solid · Ac |
| `methylates` | ○ solid · Me |
| `sumoylates` | ○ solid · SUMO |
| `hydroxylates` | ○ solid · OH |
| `translocates` / `transports` | →open solid |
| `catalyzes` / `converts` | → dashed |
| `produces` | → solid |
| `precedes` | → dashed |
| `part_of` / `contains` | → solid |
| `transcriptionally_regulates` | → dashed · Tx |
| `recruits` | →open dashed |
| `cleaves` | → solid · Cut |
| `degrades` | ⊣ dashed · Deg |
| `translates` | → dashed · Tl |
| `secretes` | →open dashed |

binds/interacts/associates 无向；badge 画在目标节点；图例为用到的每个 badge 列一项。

### 2.3 证据档（EVIDENCE_STYLES）

high=实线（默认）；medium=短划6 3；low=点线3 3；putative/unknown=灰点线1.5 2.5（图例注明）。

### 2.4 方向审计（机器重读 quote 重推方向）

| status | 含义 |
|---|---|
| `verified` | 方向/符号与 quote 一致 |
| `corrected` | 与 quote 矛盾，已自动改写并记 `direction_corrected` |
| `unverified` / `not_in_quote` | 方向不可判定/quote 未点名两端 → 保留声明方向，只记 info（`direction_not_established`） |
| `no_quote` | 无逐字 quote → 灰虚线+"?"（唯一灰化的情形），warning 提示补 quote |

自动处理：被动句、required-for、下游、LOF 双重否定（loss of A reduces B⇒A→B activates）、中文被字句/位于下游/缺失。quote 应点名两端点与动词。

### 2.5 PTM 徽标与图例

PTM 徽标见 §2.2 徽标列，画在目标节点。图例由图自动生成，覆盖所用类别/关系/PTM/证据档/未知方向标记，四语言：图例/Legend/Leyenda/Légende。

## §3 运行与预算 SOP

- 预算 64 请求/900 s/16384 tokens/响应。阶段配额：读材料+PDF ≤15；写 spec ≤20；运行+几何检查 ≤8；修复 ≤2 轮；预留 3–5 次目检/重导出。**任一步超预算→按当前产物 partial 交付并写明**。
- 早期落盘：runner 启动即写 partial result.json，构建成功自动覆盖；spec.json 随跑随存 `/app/work`。
- 每次运行在 `/app/work/run_history.jsonl` 记一行（时间、status、error/warning 数、耗时、导出数）。
- 修复不设轮次上限（预算内），修到 0 error 0 warning；预算耗尽才 partial+human_confirm。

## §4 任务形态专节

**A 新建**：空 spec 建图。`layout_type`：`compartments`（空间）/`flow`（调控）/`hierarchy`（嵌套）/`concept`（无向），不写自动。区室 `style.shape`：`"membrane"` 双层带 / `"nucleus"` 双膜 / 默认 box。

**B 编辑给定图稿**：给定文件是 **SVG** 才用 `spec.edits` + `--edit-input <给定文件>`（原位修改，未改对象 provably untouched；ops：`set_label`/`move`/`recolor`/`set_edge`/`remove`；找不到目标→记 `not_found` 不静默）。给定文件是 **PNG/JPG/PDF/drawio** 时**不要传 --edit-input**：按其内容重建可编辑 SVG 并在 human_confirm 注明「原图为栅格/二进制，已重建」。

**C 中文材料**：动词按附录 A 归一；方向审计支持中文句式。

## §5 数据编码与图面内容

- 三通道：数值→fill、显著性→stroke 宽度、时间→size；映射写 `spec.data_encoding` 并进图例，校验器核对一致性。
- 数值与单位入图（`attrs:{value,unit,source}`）；缺单位触发 `missing_unit`。
- `spec.title` 图题；`spec.conclusion` 机制结论一句话（可用材料结论句引用）。

## §6 质量与异常

| 检查码 | 异常 | 处置 |
|---|---|---|
| `no_quote` / `direction_unverified` | 无 quote / quote 定不了方向 | 无 quote→灰虚线+?并补 quote；定不了方向→保留声明方向（info `direction_not_established`）；`direction_corrected` 已自动修复，仅 info |
| `same_label_diff_category` | 同名异类 | info；拆实体或用 aliases/identifiers |
| `opposite_sign` | 同对实体反向边 | 查材料；属实保留并 uncertainty，否则修 |
| `receptor_off_membrane` | 跨膜实体不在膜区室 | error；改 compartment |
| `over_dense` | 节点面积>35% 画布 | warning；加大 canvas 或删次要实体 |
| `text_overflow` | 标签溢出 | warning；缩 label 或 max_node_w |
| renderer/export 失败 | 渲染器链全回退或无 PNG/PDF | partial；记原因，SVG 必须交付 |

- 否定句账本 `spec.negations`：材料中「不/无/未」紧邻触发词的反向陈述逐条记录，不生成边。
- self-loop 合法，画绕行弧；同名歧义用 id/aliases 区分，不静默合并。
- 优先级 error>warning>info；warning/info 可在 human_confirm 说明后保留。

## §7 交付物与 result.json

`/app/output`：`diagram.svg`（分层可编辑、真实 `<text>`、data-* provenance、禁 base64）+ `diagram.png`/`diagram.pdf`（真实渲染）+ `diagram.drawio`（mxGraph 第二源）+ `editability_proof.json`（改标签重导出像素校验）+ `result.json`。

| 字段 | 含义 |
|---|---|
| `status` | success/partial/failed（partial=诚实） |
| `quality` | 总体质量结论 |
| `checks` | issues+summary(errors/warnings/info) |
| `direction_audit` | 每边 status/note/applied |
| `legend.rationale` | 图例依据 |
| `efficiency` | 请求数/耗时记录 |
| `coverage` | spec.required 覆盖情况 |
| `anomalies` | 异常汇总 |
| `human_confirm` | 需人工确认项 |

`GITHUB_URL.txt`：仓库 URL+`SKILL.md` 相对路径（selfcheck 检查）。

## 附录 A 中文动词表（47 项：动词→类型→徽标→例句方向）

促进→activates→—→A促进B
激活→activates→—→A激活B
增强→activates→—→A增强B的活性
诱导→activates→—→A诱导B表达
上调→activates→—→A上调B
刺激→stimulates→—→A刺激B
驱动→activates→—→A驱动B
触发→activates→—→A触发B

抑制→inhibits→—→A抑制B
阻断→inhibits→—→A阻断B
下调→inhibits→—→A下调B
减弱→inhibits→—→A减弱B
削弱→inhibits→—→A削弱B
拮抗→inhibits→—→A拮抗B

结合→binds→—→A与B结合
相互作用→interacts→—→A与B相互作用
互作→interacts→—→A与B互作
关联→associates→—→A与B相关

磷酸化→phosphorylates→+P→A磷酸化B
去磷酸化→dephosphorylates→-P→A使B去磷酸化
泛素化→ubiquitinates→Ub→A泛素化B
多聚泛素化→polyubiquitinates→Ub(n)→A多聚泛素化B
乙酰化→acetylates→Ac→A乙酰化B
甲基化→methylates→Me→A甲基化B
苏木化→sumoylates→SUMO→A苏木化B
SUMO化→sumoylates→SUMO→A使B SUMO化
羟化→hydroxylates→OH→A羟化B
修饰→modifies→M→A修饰B

募集→recruits→—→A募集B
招募→recruits→—→A招募B至细胞膜
转运→translocates→—→A将B转运入核
易位→translocates→—→A易位至核
运输→transports→—→A运输B
分泌→secretes→—→A分泌B
释放→secretes→—→A释放B

转化→converts→—→A将B转化为C
催化→catalyzes→—→A催化B的生成
切割→cleaves→—→A切割B
裂解→cleaves→—→A裂解B
降解→degrades→—→A降解B

转录调控→transcriptionally_regulates→Tx→A转录调控B
翻译→translates→Tl→A翻译生成B
产生→produces→—→A产生B
生成→produces→—→A生成B

调控→regulates→—→A调控B（方向未说明）
调节→regulates→—→A调节B（方向未说明）
影响→regulates→—→A影响B（方向未说明）

## 附录 B（查询用，不影响必做）

- **selfcheck**：`python3 <runner> --selfcheck` 校验包完整性（文件存在/可导入/frontmatter）。
- **验证**：读 diagram.svg 对照材料逐项核对；`checks.summary.errors==0`；direction_audit 无 unverified/no_quote；warning 逐条解释或修复。
- **quote 锚定**：quote 归一化后作子串校验；`...` 片段按序匹配；希腊字母拉丁转写匹配（NF-κB==NF-kB）；不符→`quote_not_found`。
- **数值溯源**：e 记法/×10^n/上标/千分位归一化，跳过 IL-10 类名字；不在材料→`number_not_in_materials`（`derived` 降 warning）。
- **style 示例**：`{"font_family":"Arial, sans-serif","font_size":12,"max_node_w":210,"grid_x":170,"grid_y":110,"edge_width":1.5,"background":"#ffffff"}`；类别色固定于 ENTITY_CATEGORIES，自定义色须图例说明（`legend_mismatch`）。
- **SVG 规则**：标签不栅格化；边绕开非端点节点；反馈环画绕行弧；对比度≥4.5:1（`wcag_low_contrast`）。
- **导出/可复现**：cairosvg→rsvg-convert→inkscape→LibreOffice→matplotlib，校验魔数/尺寸/页数；`spec_sha256`/`svg_sha256`/`layout_fingerprint`，同 spec 字节级重渲染；`output_contract` 回显+`unfilled_output_contract`。
- **最小示例**（示意）：`{"layout_type":"flow","entities":[{"id":"a","label":"Ligand A","category":"molecule","sources":[{"locator":"p1","quote":"Ligand A"}]},{"id":"b","label":"Receptor B","category":"protein","sources":[{"locator":"p1","quote":"Receptor B"}]}],"relations":[{"id":"r1","source":"a","target":"b","type":"binds","sources":[{"locator":"p1","quote":"A binds B"}]}]}`，命令同 §1.7。
- **已知边界**：范围=机制/信号/代谢通路图；不含统计/实验设计/文章写作。材料缺失→uncertainty+partial；无实体→failed 不伪造；字体缺失→sans-serif+human_confirm；复杂拓扑可加 `move`。

## CHANGELOG

- 4.0.0 — 必做清单化重构+中文词表+数据编码/标题结论+编辑任务形态+early-partial
- 3.x — 方向审计/图标库/跨膜门禁/draw.io 双源/往返证明/四语言图例
- 2.x — 首个完整闭环
