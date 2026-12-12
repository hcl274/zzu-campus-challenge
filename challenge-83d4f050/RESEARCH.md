# 研究记录与设计说明（challenge-83d4f050 · 生物机制与通路图绘制 Skill）

## 1. GitHub 公开仓库检索结论

检索方式：GitHub Code Search / Repo Search API（已登录），关键词
`challenge-83d4f050`、`biological_mechanism_pathway`、`生物机制与通路图`、
`Bohrium biological pathway`、`pathway visualization SVG`、`SBGN visualization`、
`pathway diagram SKILL.md`、`scientific diagram entity relation extraction`。

**结论：本题存在多份同题公开参赛作品；本仓库代码未复制其中任何代码，仅参考“通用接口约定 + SBGN 领域惯例 + 我自己的既有姊妹题架构（challenge-98e5a474，本人作品）。**

### 1.1 同题公开仓库

| 仓库 | 许可证 | 成熟度/技术路线要点 | 可借鉴的“思想/接口约定”（非代码） | 不足 |
|---|---|---|---|---|
| `Alita-xky/bohrium-efficiency-skills`（`bio-mechanism-pathway/`） | **MIT** | 成熟度最高：`extract_materials.py`（PDF 双栏/OCR 顺序读取+定位）、`fig_check.py`（逐字引文锚定、数值回源、图例/配色一致性、`--mode mechanism` 方向与符号门禁）、`fig_render.py`（区室面板、膜/核、图标库、箭头自动布线、几何 ISSUE）、`svg_edit.py`（保源 DOM 编辑+sha256 基线）、`fig_make.py` 一条命令闭环 + `gain_check.py` 实测 A/B 增益 | 区室按生物顺序排列；实体 `etype` 严格区分 gene(斜体)/protein/complex(双框)/family(叠框)/small_molecule/cell/process/phenotype；箭头语义 activates(→)/inhibits(⊣)/binds(点线)/modifies(点划)/catalyzes(点线)/transports(块箭头)；“证据表 F1.. 逐字引文+定位”；测量增益而非文字自述 | 脚本多、依赖 PyMuPDF/pdfplumber 等，评测环境未必齐备；隐藏案例未跑 |
| `Xiasts/zzu-p2-03-bio-pathway-diagrams-skill` | 无（All rights reserved） | v4.0，`bio_geometry_eye.py` 渲染后几何“扫雷”闭环（悬空 marker 引用、文字溢出框、连线穿字、PDF 字块碰撞/出界、PNG 边缘裁切、可编辑 text 计数）；1400×900 分层画布；SBGN 端型 + 16 项自检 | 6 类几何致命缺陷的机器检测清单；基因斜体/蛋白胶囊/复合体虚框/修饰徽章(P/Ub/Ac)/结合圆点/易位绿虚线；“实线=已证实，灰虚线+?=推测” | 依赖 PyMuPDF/playwright/rsvg 等，无许可证不可复制；复杂度高 |
| `ZhiangzhangTH/bohrium-nine-challenges`（`Challenge_03/`） | 无 | 10 脚本（networkx/PyMuPDF）；6 实体类 + 6 关系类；`provenance.json`+`spec_sha256`；`official_checklist.md` 逐项核对官方题面；本地 17/17 回归 | “官方 checklist 逐项核对、只引原文+证据路径”的交付评审方法；改标签重导的自测 | 无 LICENSE；数值编码未做；区室仅扁平图+转运边 |
| `hehekevin/boerproduct`（`week4/…/challenge-83d4f050_…/SKILL.md`） | 无 | 另一版 Skill + worklog | 仅作存在性佐证 | 无 LICENSE |
| `tjyyy3/bohrium-contest-skills`（`period-4/challenge-83d4f050/`） | 无 | 按期归档的参赛作品集 | 仅作存在性佐证 | 无 LICENSE |

### 1.2 从公开材料确认到的接口信息（非“答案”，是题面输入/输出约定）

- 工单：`biological_mechanism_pathway`；组织方修订强调 “Primary biological sources for figure03”、真实可编辑 SVG/PNG/PDF、保源修改、科学判断由 native/LLM Judge 而非字面引述或导出通过。
- `case.json` 结构（多份独立重构一致）：`case_id`、`task`、`materials:[{type,path}]`、`output_contract`。
- `output_contract` 真实字段**未公开**；防御式做法 = 读取并透传 + 按字段名回填（本实现同）。
- 输出惯例：`figure.svg`/`figure.png`/`figure.pdf`（本实现沿用姊妹题的 `diagram.*` 命名，并在 `result.json.files` 中显式列出；`runner` 按名回填 `output_contract`，命名不依赖平台）。
- 关系语法共识：激活=实线箭头、抑制=T-bar、结合=无向线、修饰=圆点/点划、转运=开箭头、未知/推测=灰虚线+`?`；图例必须列出每种实际用到的箭头端型、线型、实体类别与连续色条。

### 1.3 原创性与许可证声明

- 上述仓库均为其他参赛者作品。除 `Alita-xky`（MIT）外均无 LICENSE（默认 All rights reserved）。即使 MIT，也未复制其 SKILL.md 或脚本——按题目“原创性与开源许可要求、不冒用他人参赛成果”执行。
- 本实现 `submission/` 的代码是在我自己的既有姊妹题 `challenge-98e5a474`（本人作品，同一仓库）架构上**独立扩展**而成，未搬运上述任何仓库的代码或文案。
- 借鉴仅限“通用领域惯例与接口约定”层面：SBGN 式端型语义、区室面板、实体类别区分、逐字引文锚定、图例↔图面一致性、渲染回退链、几何检查清单。

## 2. 官方题面与提交约定核对

- 题面来源：`/api/challenges/challenge-83d4f050/content` 与本地 `problem.md` 一致（本地多 4 行标题头）。
- 评分：实际效果 40 + 使用增益 25 + 创新增益 15 + 可靠体验 10 + 生态贡献 10 = 100；GitHub 公开链接 +5（本仓库公开，`GITHUB_URL.txt` 已填）。
- Harbor Runtime contract：`/app/submission/SKILL.md` + 文本资源；安装到 `/skills/weekly-skill`；运行时读 `/input/case.json`、`task.md`，工作目录 `/app/work`，产物 `/app/output`（`result.json` 含 `case_id` + 全部 `output_contract` 字段）。
- 预算：64 模型请求 / 900 s / 16384 token/响应；资源 ≤ 50 个 UTF-8 文本文件、≤ 500 KB/文件、≤ 2 MB/总、无符号链接。
- 截止：`roundEndAt` 为空；ZZU 分站赛 p2 窗口约 2026-12-09 ~ 12-15（据姊妹题记录，需以站点公告为准）。
- 本题题面**无** `SUBMISSION.md` 必需项（与写作题不同）；“使用与方法说明”并入 `SKILL.md`。

## 3. 环境结论（开发沙箱实测）

- Python 3.12.4；numpy/matplotlib/Pillow/lxml/fontTools 可用；`cairosvg`/`svgwrite`/`networkx` 缺失。
- 渲染：LibreOffice（soffice）、poppler（pdftoppm/pdftocairo）、ghostscript、ImageMagick（convert）可用；`rsvg-convert`/`inkscape` 缺失。
- 字体：Noto 系列（含 CJK）。
- 评测环境 `environment/resources.yaml` 仅在运行时提供；导出采用多级回退链（cairosvg → rsvg → inkscape → LibreOffice+poppler/gs → matplotlib），并记录实际渲染器与校验结果，不硬编码个人绝对路径。

## 4. 设计要点（对应评分维度）

| 维度 | 设计 |
|---|---|
| 实际效果（40） | 材料→实体清单→关系清单→来源核验→区室布局→可编辑 SVG→语义审计→PNG/PDF 全链路；实体/关系/区室带 `sources`(locator+verbatim)；箭头方向与符号、区室归属、图例一致性进入自动检查 |
| 使用增益（25） | 语义抽取由模型完成、几何/渲染/校验由确定性代码完成；编辑操作带 before/after 语义 diff 证明未改对象未被改动；同输入稳定复现 |
| 创新增益（15） | 机制文字→图元/边的结构化映射；SBGN 式端型语义（激活/抑制/结合/修饰/转运/转化/未知方向）；区室感知布局；图例↔图面一致性校验；同名异类（gene vs protein）实体消歧；反馈环检测 |
| 可靠体验（10） | 渲染回退链；缺证/矛盾/方向未明/字体缺失/导出失败均显式记录；`--selfcheck`；异常不崩溃、`status=partial` 诚实交付 |
| 生态贡献（10） | SKILL.md 含方法、最小示例（抽象 A/B/C）、限制；`src/` 可复用；`tests/` 6 组合成夹具 + `run_tests.py`；公开仓库 |

## 5. 关键取舍

- 不依赖 lxml（用标准库 `xml.etree`）；SVG 生成为纯文本模板，编辑用 ElementTree（已修复其元素真值判断陷阱）。
- 区室按输入顺序（或显式 `order`）垂直排列，区室内按有向边分层左→右；布局确定性，复杂拓扑可用 `move` 编辑微调。
- 颜色/形状按实体类别固定映射，关系端型按类型固定映射；图例由实际用到的类别与关系类型自动生成，从机制上保证图例↔图面一致。
- 数值编码（表达量/log2FC 等）通过 `attrs` + `style` 覆盖表达，校验器对“图例未解释的自定义颜色”报 warning，防止图例与实际配色脱节。

## 6. 基于竞品调研的迭代改进（已落地并实测）

在既有实现上追加，按性价比吸收三家公开仓库的可复用技术点（不复制代码）：

1. **来源锚定门禁 + 逐字引用校验**（借鉴 ZhiangzhangTH 的“只引原文给证据”、Alita 的 `quote_not_found`）：缺失/空/`UNSPECIFIED` 来源 = error；`quote` 经 `squash()` 归一化后必须作为材料子串出现，否则 `quote_not_found`。
2. **数字溯源审计**（Alita `norm_text`+`num_keys`+负向 lookbehind）：`attrs` 数值经 `canonical_number` 归一化（e 记法、`×10^n`、上标、千分位、`IL-10` 名字排除）后必须出现在材料，否则 `number_not_in_materials`（`derived` 降级为 warning）。
3. **障碍感知连线布线**（Alita 反馈弧 / Xiasts 连线穿字）：直线穿过非端点节点时改为垂直外凸的二次贝塞尔弧，反馈边不再穿节点。
4. **几何质检**（Xiasts `bio_geometry_eye`）：`edge_through_entity`（按真实布线路径采样）、`edges_cross`，与既有 `node_overlap`/`text_overflow`/`dangling_marker` 合并为几何检查族。
5. **膜/核区室视觉原语**（Alita `shape=membrane/nucleus`）：区室 `style.shape` 支持 `membrane`（双层带）与 `nucleus`（双包膜内虚线）。
6. **契约稳健性**（Alita `contract_fields` 多形态 + ZhiangzhangTH 防御式透传）：解析 dict/list/`required`/`properties` 六种契约形态，逐字段按名回填，未填字段列入 `unfilled_output_contract`，`status` 只由证据决定。
7. **可复现性指纹**（Alita `hashsalt`/去时间戳 + ZhiangzhangTH `spec_sha256`）：`verification.spec_sha256`/`svg_sha256`，同 spec 两次渲染字节一致。
8. **A/B 增益实测**（Alita `gain_check.py`）：`gain_check.py` + `GAIN_REPORT.md` 用同一合成 spec 对比 matplotlib 默认直绘（0 可编辑文本、0 可寻址 id、0 检查、不可复现）与本 Skill（17 可编辑文本、11 可寻址 id、5 来源、字节一致、缺陷注入被拦截）。

未采用：PyMuPDF/pdfplumber/networkx/playwright 等重依赖（受限评测环境风险高）；图标库与受体跨膜吸附留作后续（当前语义已由 `translocates`/`compartment` 表达）。

## 7. 第二轮检索与真实材料迭代（GitHub 广度 + 真实通路测试）

### 7.1 新增同题仓库（GitHub 搜索 API 翻页，共命中 30+）

主要新增（均已核对目录与 SKILL.md，均无 LICENSE 除标注外）：`sprw-li/biological-mechanism-pathway-skill`（ARMI 版，7 项机制语义门禁）、`lishenginzzu/bio-mechanism-pathway-skill`（IR 校验 + WCAG AA≥4.5:1 + draw.io 双源）、`laker528/bio-mechanism-pathway-figure`（27 项检查 + 内置 PDF writer 零依赖回退）、`hua0317/pathway-mechanism-figure`（prove_editability 往返证明）、`shufushiwuzuide/biological-pathway-craft-skill`（存在证据/数值证据分离 + membrane_spanning）、`zyx2796/sci-pathway-compiler`（draw.io mxGraph + traced 反查）、`jiachaodong1/biopath-fig-skill`（字符 offset + direction_audit 被动语态翻转）、`wpz-0/bio-pathway-diagram-skill`（MIT）、`zahdyre/bio-mechanism-figure-skill`（MIT）、`yourhoneypomelo-cell/bio-pathway-figure-skill`（MIT，画布 API + 受体 archetype + 膜/细胞器原语）、`zgongzhang674-dotcom/source-bound-biological-pathways-skill`（MIT，双引擎）、`wxbde/bio-pathway-skill`（规则候选→LLM 复核工作表 + risk_flags + curation_log）、`hdciabichb/q3-bio-mechanism-pathway`（同对多边分离）、`Spaceburial/pathway-skill-challenge-83d4f050`（ID-less 元素保留证明 + 目检门禁）等；多题合集（`Bu123ai`、`Copilot-X`、`Very12345/pku-efficiency-3` 等）。

### 7.2 本轮落地改进（详见 `SKILL_DETAIL.md` §六迭代 2）

- 省略号感知的逐字引用匹配（`...`/`…`/`[…]` 分段按序锚定）。
- 同对多边垂直偏移扇形分离（`edge_sep`）。
- PTM 徽标（P/Ub/M）+ 图例项。
- 图例动态预留画布高度（不再压住末区室）。
- 真实通路回归：`tests/real/{jakstat,tgfb}`（材料 + spec + 断言）。

### 7.3 已提炼但未落地（记录备查）

- 图标库 10 个生物图标与受体跨膜锚定的精确坐标（receptor/channel/dna/nucleus/mitochondrion/antibody/virus/molecule/peptide/cell，`s=th/0.24`、`anchor_in=uy(0.80)`、`anchor_out=uy(0.17)`）——见竞品报告，当前以膜双层线条原语 + `translocates` 语义替代。
- `dephosphorylation`（T 杠 + 划叉 P）、`transcriptional_regulation`（by-sign，目标须为 gene）、`domain_bar`/`catalysis_to_edge`/`cofactor_arc` 等边/域原语。
- 方向审计规则表（passive_voice / downstream_of / loss_of_function 翻转）。
- WCAG AA 对比度、同对多边「未运行检查须报未运行」等检查项。
