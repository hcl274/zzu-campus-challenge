# 挑战 challenge-83d4f050「生物机制与通路图绘制 Skill」公开仓库调研报告

> 方法：仅用 `api.github.com`（搜索 + `/git/trees?recursive=1` + `/contents` 读文件），未 clone、未访问 raw。共枚举 ~413 个相关命中，筛出 ~48 个同题/近题仓库，对其中 43 个读了 SKILL.md/README/目录树。所有"成熟度/得分"均为**基于仓库特征的推断**，无任何仓库公开了官方分数。
> 注意：提供的 token 返回 `401 Bad credentials`，本调研全程以未认证方式完成（search 10 次/分钟、core 60 次/小时，出口 IP 轮换导致间歇 403，已带重试）。

## 0. 关键结论（先读）

1. **该题公开仓库全部是 0 星**（唯一有星的是官方 CLI `dptech-corp/bohrium-skills` 13★，不是参赛作品）；许可也几乎全无。因此"星数/许可"无法区分强弱，只能看工程密度。
2. 比你（sprw-li/biological-mechanism-pathway-skill，含 gain_check.py、rubric-mapping.md、measured-gain.md，判断为你的基线）**多出来的能力集中在四类**：①渲染后几何 QA（"几何眼"）、②固定案例评测语料（side-by-side benchmark）、③自然语言箭头方向再审计（语态/LOF 句式）、④第二可编辑格式 draw.io 与数据图表分支。
3. 最像 83 分档的（按特征推断，见 §3）：`jiachaodong1/biopath-fig-skill`、`hdciabichb/q3-bio-mechanism-pathway`（或 `Xiasts/zzu-p2-03-bio-pathway-diagrams-skill`）、`Alita-xky/bohrium-efficiency-skills`（bio-mechanism-pathway 子技能）。

---

## 1. 总表（按成熟度降序）

图例：许可证列 = 仓库 LICENSE 文件检测值（frontmatter 声明 MIT 但仓库无 LICENSE 的标注为 `MIT*声明`）。"新能力" = 是否含有你基线清单之外的能力（Y=有，部分=有但与你部分重叠，–=基本重叠）。

| 仓库 | 许可证 | 星 | 关键能力 | 成熟度 | 新能力 |
|---|---|---|---|---|---|
| jiachaodong1/biopath-fig-skill | 无 | 0 | plan.json 单一事实源→spec→SVG→PNG(300dpi)/PDF；**语态/LOF句式箭头方向再审计**；arrow_sources.json 证据账本；**数据图表分支**；tests/run_selftest.py；CHANGELOG+SUBMISSION；63 文件 | ★★★★★ | Y |
| asdggjskd/bohrium-pathway-evidence-final | 无 | 0 | case/graph/result 三 JSON-Schema；run.py --prepare/--graph；graph.aliases 与运行时文件别名分离；四区室+真跨膜几何；legend_encoding.json；**字节级 identical 副本回填契约**；lib/export+verify；110 文件 | ★★★★★ | Y |
| Alita-xky/bohrium-efficiency-skills（bio-mechanism-pathway/） | MIT | 0 | **benchmarks/side_by_side 固定案例评测语料**(mechanism_dc 等)；extract_materials.py 证据表 CLI(--drop)；SAFETY DRAFT 先落盘；check_report.json 几何检查(overlap/overflow)；gain_check.py；spec 模板；"6-10 调用"预算优化 | ★★★★★ | Y |
| ZhiangzhangTH/bohrium-nine-challenges（Challenge_03/） | 无 | 0 | 完整流水线 science_ir→run_schematic_v4(来源覆盖/关系语法审计/节点框修复/渲染/preflight/契约组装)；verify_sources/validate_outputs/edge_geometry/layout_audit；build_pptx.py；**works/ 多案例 + provenance.json + source_check.json**；official_checklist+final_report+quality_assessment | ★★★★★ | Y |
| Xiasts/zzu-p2-03-bio-pathway-diagrams-skill | 无 | 0 | **Post-Render 几何眼 bio_geometry_eye.py**：悬空 marker/gradient 引用、文字溢出节点框、边穿文字碰撞、PyMuPDF PDF bbox 重叠、PNG 边缘裁切；rsvg/inkscape/cairosvg/playwright 四后端渲染级联；SBGN+评分细则 PATHWAY_AND_RUBRIC_SPEC.md；仅 7 文件但极聚焦 | ★★★★½ | Y |
| hdciabichb/q3-bio-mechanism-pathway | 无(声明 MIT) | 0 | 23KB SKILL；build_pathway.py 工程入口；**validate_svg.py+validate_graph.py 渲染几何检查**(overflow/overlap/clipping/collision/PyMuPDF)；semantics/guide/design-and-validation 三参考；v1.3.0 版本化 | ★★★★½ | Y |
| yourhoneypomelo-cell/bio-pathway-figure-skill | MIT | 0 | **3 轴关系语法(极性×直接性×PTM/LOF)+4 通道编码**；**催化/辅因子/环状酶反应语义**(add_catalysis_to_edge/add_cofactor_arc/place_ring_enzymes)；SVG+drawio+pptx；audit_export.py CHECKPOINT/POLISH/SEAL；edit_record.json；1645KB 素材 | ★★★★½ | Y |
| bbdinosaur/bio-pathway-figure-skill | 无 | 0 | **14 边字形+三重编码**；**9 类图表**；bio_lint.py+viz_geom/viz_layout；Inkscape SVG+300dpi PNG+TrueType PDF；字节保真编辑；零 PNG 读取纪律；141 文件 | ★★★★½ | Y |
| Spaceburial/sourcebound-pathway-challenge-83d4f050 | 无 | 0 | case/graph/result 三 Schema；run.py；svg_inventory+legend_encoding.svg_ids；reading_packet/source_index；check_pack.py；确定性 review diff | ★★★★½ | 部分 |
| werq123456/Biological-Mechanisms-and-Pathway-Mapping | 无 | 0 | **100% 纯矢量原生 SVG；曲线膜/细胞器/受体**；零 `<filter>`、禁"…"截断；PTM 菱形+精确位点；chart.py 数据面板；self_test.py | ★★★★ | Y |
| wxbde/bio-pathway-skill | 无 | 0 | SCORE_ALIGNMENT.md；glyph_library.md+layout_templates.md；stability_test.py；validate_diagram.py；**数据图表支持** | ★★★★ | Y |
| wxbde/biological-pathway-diagram | 无 | 0 | RUBRIC_MAPPING.md+**rubric16.json 可执行评分模板**；checklists/verification.md；**bar/line/剂量-反应/散点误差棒显著性图表** | ★★★★ | Y |
| shufushiwuzuide/biological-pathway-craft-skill | 无 | 0 | **SVG 渲染回读核验**(箭头几何/符号/区室/标签/数据尺度)；一次性 matplotlib 渲染 PNG/PDF(无外部转换器)；symbols/；model_check+smoke_test+verify_svg | ★★★★ | Y |
| shufushiwuzuide/pathway-figure-skill | 无 | 0 | 同上(更聚焦"一次性渲染+回读")；assets/ | ★★★★ | Y |
| zyx2796/sci-pathway-compiler | 无 | 0 | **figure.drawio(mxGraph)第二可编辑源**；NODES/EDGES.csv+EVIDENCE.md+REPORT.md；**TrueType 子集嵌入 PDF(文字可选中)**；pathwaylib/{drawio,geom,layout,validate}；TEST_RESULTS.md | ★★★★ | Y |
| laker528/bio-mechanism-pathway-figure | 无 | 0 | mechlib 单原语列表渲染(图与图例不矛盾)；biofig.py；figure_manifest.json 注明后端；导出阶梯缺光栅器记为 limit | ★★★★ | – |
| lishenginzzu/bio-mechanism-pathway-skill | 无 | 0 | **SVG+draw.io**；SBGN 对齐；schemas/pathway_ir.schema.json；env_check.py 探针；**tests/test_skill_pipeline.py** | ★★★★ | Y |
| hua0317/pathway-mechanism-figure | 无 | 0 | 绘图/核对分离；mechanism_spec.json；确定性渲染+独立硬门禁(check_figure/selfcheck/export_figure) | ★★★★ | – |
| molbird/bio-mechanism-figures | 无 | 0 | **evals/evals.json 评测**+validate_job.py+test_scripts.py；agents/openai.yaml；references/mechanism-checks.md；assets 实例+provenance.json；BioRender 风格 | ★★★★ | Y |
| hdciabichb/zzu-q3-bio-mechanism-pathway | 无 | 0 | 同 q3 的 zzu 赛段版；build_pathway.py | ★★★½ | – |
| yycf1/bohrium-bio-pathway-craft | 无 | 0 | 受控词表+布局引擎 bp_layout.py；证据虚线；P/Ub/Ac 徽标；受体跨膜/核内布局 | ★★★½ | – |
| zgongzhang674-dotcom/source-bound-biological-pathways-skill | MIT | 0 | semantics.md 语义规则；check_contract.py；export_svg.py；SHA-256 溯源 | ★★★½ | – |
| wpz-0/bio-pathway-diagram-skill | MIT | 0 | v1.1.0；10 类关系动词→箭头；spec 真源；draw.py 纯标准库 SVG+matplotlib PNG/PDF；weekly-skill-v2/test_skill.py | ★★★½ | – |
| small-mouse-zjc/bohrium-science-skills（skills/bio-mechanism-pathway-figure/） | MIT | 0 | 9 技能合集；plan/provenance/qc_report/audit.json；共享 validation/ | ★★★½ | – |
| yiyanli123/biorender-mechanism-figures-skill | 无 | 0 | **BioRender 风格原生 SVG 图标库**(42+ 图标：anatomy/cells/equipment/organelles/tumor-immune)+assemble_svg.py 内联组装；icon-first 工作流 | ★★★½ | Y |
| onionbunny/bio-pathway-skill | 无 | 0 | 结构化 IR+确定性渲染+独立校验；export_artifacts/validate.py；vocab/ | ★★★ | – |
| shufushiwuzuide/biological-pathway-diagram-skill | 无 | 0 | check_result/verify_pathway；SUBMISSION.md | ★★★ | – |
| zahdyre/bio-mechanism-figure-skill | MIT | 0 | 证据绑定场景模型；verify_artifacts/export_previews | ★★★ | – |
| xuanyuanhu00-crypto/bohrium-biological-mechanism-and-pathway-diagrams | 无 | 0 | figure_io.py diff/export 审计；安全范围说明 | ★★★ | – |
| zzrdctddn/bohrium-p2-03-pathway | 无 | 0 | 冻结工作单 v20/v28；source_anchor；verify_result.py | ★★★ | – |
| Bu123ai/bohrium-weekly-scientific-skills（challenge-83d4f050/evidence-pathway/） | 无 | 0 | claims.json+**source_gate.py 证据门**；runtime.py init/finish；figure_qc/figure_render | ★★★ | – |
| hehekevin/boerproduct（challenge-83d4f050 两变体） | 无 | 0 | render_svg.py+relation-checklist 模板；grok 变体 **assemble.py+auto_graphics.py 全自动** | ★★★ | – |
| chalkA22y/zzu-bohrium-skills（challenge-83d4f050/） | 无 | 0 | erk-pathway 示例；基础证据链 | ★★★ | – |
| ZenithHCJ/bohrium-skill-arena（phase2/pathway-evidence-map/） | 无 | 0 | evidence-map 方法；map-plan/panels/precision/revision 参考 | ★★★ | – |
| Copilot-X/bohrium_skills（skills/challenge-83d4f050/） | 无 | 0 | 单入口 audit.py；output-contract.md+pathway-rules.md | ★★½ | – |
| CFZWzsc/bohr-p4-challenge-83d4f050 | 无 | 0 | 运行时契约(Runtime contract) | ★★½ | – |
| zahdyre/playground-biological-mechanism-pathway | 无 | 0 | check_case.py；早期版 | ★★½ | – |
| lijun666la-arch/playground-biological-pathway-diagrams(-v4…v8) | 无 | 0 | 仅 export_svg.py；6 个迭代版本 | ★★ | – |
| tjyyy3/bohrium-contest-skills（period-4/challenge-83d4f050/） | 无 | 0 | v0.1.0 早期版；graph.md 规格 | ★★ | – |
| xiaoyeqiannian/product-period-3-bio03-challenge-83d4f050 | 无 | 0 | 仅 SKILL.md | ★½ | – |
| roopkatha2005/bio-pathway-engine | 无 | 0 | 仅 app.py(Web，非 Skill) | ★ | – |

**非参赛/旁证仓库（不计入排序）**：
- `dptech-corp/bohrium-skills`（13★，官方）：Go 写的 Skill 打包/分发 CLI（bin/bohrium-skills-cli、marketplace.json、openapi.json）——是生态基础设施，不是本题作品，可作"生态贡献"参照。
- `Osgood001/agentic-science-playground-skills`（3★）：收集 Playground **高分**作品的 SKILL（文件夹名带 score-100/92.5），但无 pathway 题，仅用于观察"高分 Skill 长什么样"。
- `Very12345/pku-efficiency-3`、`CultureBotAI/PathwayMech`：前者为多技能合集（7624 文件，未深读其 pathway 子项）；后者为 Claude Code 通路策展项目，非 Bohrium 参赛。

---

## 2. 你没有的新能力清单（每个一句话 + 来源 + 文件 + 提分维度）

1. **渲染后几何 QA（"几何眼"）**：不只是校验 SVG 源码，而是把真实渲染出的 SVG/PDF/PNG 缺陷翻译成节点/像素坐标——悬空 marker/gradient 引用、文字溢出节点框、边穿过文字、PDF 边界框重叠（PyMuPDF）、PNG 边缘文字被 viewBox 裁切。来源：`Xiasts/zzu-p2-03-bio-pathway-diagrams-skill` `scripts/bio_geometry_eye.py`；同类：`hdciabichb/q3-bio-mechanism-pathway` `scripts/validate_svg.py`、`Alita-xky/...` `check.py→check_report.json`。→ 直接打**实际效果 40** 与**可靠体验 10**；你现有"几何检查"是源码级，这是渲染级。

2. **固定案例评测语料 / side-by-side 基准**：仓库内置可复跑的 case.json+task.md（如 mechanism_dc、figure_edit_dc）用于 A/B 对照，而非只有一个 gain_check 脚本。来源：`Alita-xky/bohrium-efficiency-skills` `benchmarks/side_by_side/`；同类：`molbird/bio-mechanism-figures` `evals/evals.json`、`ZhiangzhangTH/bohrium-nine-challenges` `Challenge_03/works/`。→ 打**使用增益 25**（可量化证据）+**生态贡献 10**。

3. **自然语言箭头方向再审计（语态/LOF 句式）**：按主动/被动语态、loss-of-function 措辞、"downstream-of" 重审每条激活/抑制边的方向，防止"抑制画成激活"。来源：`jiachaodong1/biopath-fig-skill` `SKILL.md` + `scripts/validate_figure.py`。→ **实际效果 40**（方向正确性正是本题硬扣分点）。

4. **有机曲线膜/细胞器原生 SVG 美学**：曲线膜、细胞器、受体形态的"出版级"原生矢量（零 `<filter>`、禁止 `...` 截断），显著高于盒式布局的视觉分。来源：`werq123456/Biological-Mechanisms-and-Pathway-Mapping` `SKILL.md`。→ **实际效果 40**。

5. **反应化学语义（催化/辅因子/环状酶）**：conversion=底物→产物 + 酶经 `add_catalysis_to_edge`、辅因子 `add_cofactor_arc`、环状酶 `place_ring_enzymes` 表达，超出普通激活/抑制/修饰。来源：`yourhoneypomelo-cell/bio-pathway-figure-skill` `SKILL.md` + `scripts/audit_export.py`。→ **创新增益 15**。

6. **第二可编辑格式 draw.io（mxGraph）**：SVG 之外再给 `figure.drawio`（每个实体是可拖顶点、每条关系是真连接线），降低非技术用户编辑门槛。来源：`zyx2796/sci-pathway-compiler` `resources/pathwaylib/drawio.py`；同类：`lishenginzzu/bio-mechanism-pathway-skill`、`yourhoneypomelo-cell/...`(.drawio/.pptx)。→ **实际效果 + 生态贡献**。

7. **数据图表面板分支**（bar/line/剂量-反应/散点+误差棒+显著性）：同一 Skill 内处理"机制图 + 数据图"两种 workorder。来源：`wxbde/biological-pathway-diagram`（RUBRIC_MAPPING.md）、`bbdinosaur/bio-pathway-figure-skill` `scripts/chart.py`（9 类图表）、`jiachaodong1/biopath-fig-skill` `examples/chart_case/`。→ **实际效果**（覆盖更多 case 形态）。

8. **14 边字形 + 三重编码 + bio_lint**：更细的关系字形库（含 evidence 虚线、"weak" 点线、自环、undirected ○—○）与独立 lint。来源：`bbdinosaur/bio-pathway-figure-skill` `scripts/bio_lint.py` + `references/spec_schema.md`。→ **实际效果 + 可靠体验**。

9. **SVG 渲染回读核验**：渲染完成后从 SVG 回读箭头几何、符号、区室、标签、数据尺度与模型比对（而非只查源码字符串）。来源：`shufushiwuzuide/biological-pathway-craft-skill` `scripts/verify_svg.py`+`model_check.py`。→ **可靠体验 10**。

10. **TrueType 子集嵌入 PDF（文字可选中）**：PDF 保证字体子集嵌入、文字可选中/可检索，满足"出版级导出"。来源：`zyx2796/sci-pathway-compiler`、`bbdinosaur/bio-pathway-figure-skill`。→ **可靠体验 10**。

11. **契约字节级回填（byte-identical copies / 运行时别名分离）**：结构化文件名要求被"校验过的字节一致副本"满足，`graph.aliases`（生物同义名）与运行时文件别名分账，冲突显式报错而非静默改写。来源：`asdggjskd/bohrium-pathway-evidence-final` `lib/verify.py` + `schema/result.schema.json`。→ **可靠体验 10**（契约处理比"回填"更严）。

12. **BioRender 风格原生 SVG 图标库**：自带 42+ 个可编辑 SVG 图标（anatomy/cells/equipment/organelles/tumor-immune）+ `assemble_svg.py` 内联组装。来源：`yiyanli123/biorender-mechanism-figures-skill` `biorender-mechanism-figures/assets/icons/` + `scripts/assemble_svg.py`。→ **创新增益 15 + 生态贡献 10**（可直接复用的素材资产）。

13. **可执行评分细则模板 + 稳定性测试**：`rubric16.json` 把 6 维评分转成机器可核对的字段；`stability_test.py` 反复运行验证确定性。来源：`wxbde/biological-pathway-diagram` `templates/rubric16.json`、`wxbde/bio-pathway-skill` `scripts/stability_test.py`。→ **生态贡献 + 可靠体验**（你虽有 rubric-mapping.md，但非"可执行 JSON"）。

---

## 3. 最可能是 83 分档的 2-3 个仓库（**推断**，无公开分数可查）

1. **jiachaodong1/biopath-fig-skill** —— 唯一同时具备：plan.json 单一事实源（改一个标签重跑全导出）、语态/LOF 方向再审计、证据账本 arrow_sources.json、图表分支、tests/run_selftest.py、CHANGELOG/SUBMISSION。工程完整度与"可核验性"最高，且直接针对本题最容易丢分的"箭头方向"与"来源锚定"。
2. **hdciabichb/q3-bio-mechanism-pathway**（或 **Xiasts/zzu-p2-03-bio-pathway-diagrams-skill**）—— 两者都是"渲染几何 QA"路线：q3 更完整（23KB SKILL + 三份 design/semantics/guide 文档 + build_pathway.py 工程入口 + validate_svg/validate_graph），Xiasts 更锋利（四后端渲染级联 + PyMuPDF bbox + 评分细则专文）。若评分器重度看"实际效果/图面几何瑕疵"，这条路线最能拉分。
3. **Alita-xky/bohrium-efficiency-skills**（bio-mechanism-pathway 子技能）—— MIT 许可 + 多技能成熟工程 + benchmarks/side_by_side 评测语料 + gain_check.py + 证据表 CLI + "6-10 调用"预算纪律，是唯一把"使用增益"做成可复用基准的作品。

（紧随其后的候选：`asdggjskd/bohrium-pathway-evidence-final`、`Spaceburial/sourcebound-pathway-challenge-83d4f050`、`ZhiangzhangTH/bohrium-nine-challenges/Challenge_03`、`yourhoneypomelo-cell/bio-pathway-figure-skill`、`bbdinosaur/bio-pathway-figure-skill`。）

---

## 4. 检索覆盖面说明

**用过的 query（18 个，部分多页）**：`challenge-83d4f050`、`biological_mechanism_pathway`、`bio-pathway`、`pathway skill`、`bohrium pathway`、`bohrium skill`、`bio pathway diagram`、`pathway diagram skill`、`mechanism pathway`、`biological pathway`、`SBGN`、`bio-mechanism`、`通路图`、`生物机制`、`生物通路`、`bohrium`、`harbor skill`、`pathway figure`；另补 `challenge-83d4f050 in:readme`、`biological_mechanism_pathway in:readme`（返回 0，未认证下 readme 限定不可靠）。

**翻页与命中**：每页 30，广域 query 翻 2-3 页（`bohrium` 翻到 p3、`bohrium skill` p2、`mechanism pathway` p2、`bio-pathway` p2、`SBGN` p2、`biological pathway` p3、`pathway skill` p3、`通路图` p1）。合计命中唯一仓库 **~413 个**；按关键词筛出同题/近题 **~48 个**；读目录树 48 个、读 SKILL.md 43 个。

**覆盖到的完整参赛簇**：你已知的 22 个同题仓库 + 新发现的：`asdggjskd/bohrium-pathway-evidence(-final)`、`werq123456/Biological-Mechanisms-and-Pathway-Mapping`、`zzrdctddn/bohrium-p2-03-pathway`、`yycf1/bohrium-bio-pathway-craft`、`onionbunny/bio-pathway-skill`、`bbdinosaur/bio-pathway-figure-skill`、`xuanyuanhu00-crypto/...`、`CFZWzsc/bohr-p4-...`、`lijun666la-arch/playground-...(-v4…v8)`、`xiaoyeqiannian/product-period-3-bio03-...`、`shufushiwuzuide/pathway-figure-skill`+`biological-pathway-diagram-skill`、`wxbde/biological-pathway-diagram`、`hdciabichb/zzu-q3-...`、`Spaceburial/sourcebound-...`、`zahdyre/playground-...`、`molbird/bio-mechanism-figures`、`yiyanli123/biorender-mechanism-figures-skill`、`chalkA22y/zzu-bohrium-skills`、`ZenithHCJ/bohrium-skill-arena`，以及多技能合集内的 pathway 子项（`Bu123ai/...`、`Copilot-X/bohrium_skills`、`small-mouse-zjc/...`、`hehekevin/boerproduct`、`tjyyy3/...`、`Alita-xky/...`、`ZhiangzhangTH/...`）。

**遗漏风险（诚实声明）**：
- 未认证 + 出口 IP 轮换导致多个 query 的深页间歇 403，`bio-pathway`/`bohrium skill`/`SBGN`/`mechanism pathway`/`通路图` 等广域 query 未穷尽全部页（每 query 上限 1000，我只到 90）；因此**无法保证穷举**所有把本题藏在多技能合集深层目录里的仓库。
- `in:readme` 搜索在未认证下返回 0，无法按 README 全文找回题号——若某仓库名字/描述不含关键词、只在 README 里提 `challenge-83d4f050`，可能漏掉。
- 已删除/转私有的仓库不可见；forks 未单独去重统计。
- 星数/许可来自搜索元数据与 `/repos` 接口；frontmatter 里的 `license: MIT` 与仓库是否真有 LICENSE 文件不一致（表内已区分）。
