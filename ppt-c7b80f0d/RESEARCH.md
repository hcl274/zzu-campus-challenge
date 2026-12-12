# 论文转学术 PPT Skill：GitHub / 开源实现调研报告

（数据核验时间：2026-12-12，来源为 GitHub REST API 的 stars / pushed_at / license 字段，以及仓库 README / SKILL.md 原文。）

## 一、方法与范围

使用 GitHub Search API（repositories + code 检索，token 来自 `~/.git-credentials`，未回显）与 web 检索，关键词覆盖 `ppt-c7b80f0d`、`paper2ppt`、`paper-to-slides`、`PPTAgent`、`论文转PPT`、`python-pptx speaker notes`、`evidence grounded slides` 等。

## 二、⚠️ 同题提交与存档（必须回避）

`ppt-c7b80f0d` 字面量已出现在多个公开仓库，务必区分两类：

- **纯题面存档（不是答案）**：`hcl274/zzu-campus-challenge` 中的 `ppt-c7b80f0d/problem.md` 只是题目存档。
- **疑似其他参赛者提交 / 作品集（避免阅读与复制）**：
  - https://github.com/WuYuxuan200610/paper2ppt-skill
  - https://github.com/Larry-Fr/paper-to-academic-ppt-v35
  - https://github.com/trees-web/paper-to-slides
  - https://github.com/xuanyuanhu00-crypto/bohrium-from-research-paper-to-academic-presentation
  - https://github.com/CFZWzsc/bohr-p4-ppt-c7b80f0d
  - https://github.com/tjyyy3/bohrium-contest-skills（参赛作品集归档，`period-4/ppt-c7b80f0d/GITHUB_URL.txt`）
  - https://github.com/hehekevin/boerproduct（含 week3/4/5 的 `worklog.md`、`GITHUB_URL.txt`，疑似逐周参赛记录）

以上仅通过 API 核对元数据（仓库名、创建时间、描述），**未读取其内容**，以免抄袭。这些仓库不应作为参考实现。

## 三、可借鉴的独立参考仓库

| 仓库 URL | Stars | 最近更新 | License | 定位与可借鉴点 |
| --- | --- | --- | --- | --- |
| https://github.com/icip-cas/PPTAgent | 5314 | 2026-11 | MIT | 两阶段编辑式生成（分析参考页→提取功能类型与内容 schema→生成编辑动作），附 PPTEval（内容/设计/连贯性）；现成 Skill：HTML→LibreOffice 渲染→逐页视觉评审→转可编辑 PPTX→contact sheet 复核→严格交付（final-report.json）。EMNLP 2025，DOI 10.18653/v1/2025.emnlp-main.728。 |
| https://github.com/HKUDS/Paper2Slides | 3876 | 2026-05 | MIT | 四阶段流水线（RAG 解析→结构/图/表抽取→规划→生成），checkpoint 断点续跑；但输出是逐页 PNG + PDF，**非可编辑 PPTX**；“source-linked”为宣传口径，未见公开的页码级证据映射实现。 |
| https://github.com/opendatalab/MinerU | 85104 | 2026-12 | Apache-2.0+商业附加条款（GitHub 标 NOASSERTION） | PDF→结构化 Markdown（正文/表格/公式/图），被 PPTAgent 用作 PDF 前置解析；作为解析依赖而非内嵌代码较合适。 |
| https://github.com/pymupdf/PyMuPDF | 11298 | 2026-12 | AGPL-3.0 | 文本/图片抽取、页码渲染、`get_text("dict")` 定位 + `get_pixmap(clip=rect)` 裁图；AGPL 注意仅作运行依赖。 |
| https://github.com/grobidOrg/grobid | 5261 | 长期维护 | Apache-2.0 | 学术文档结构化（标题/引用/公式/图注），较重，可作可选后端。 |
| https://github.com/scanny/python-pptx | 3611 | 2024-08 | MIT | PPTX 原生生成基础库：`slide.notes_slide.notes_text_frame.text`、`slide_layout`/master 继承、原生表格。 |
| https://github.com/xiao24bei/xiaobei-skill | 679 | 2026-12 | Apache-2.0 | 多 Agent 蜂群模式操作 PowerPoint，把科研参考图逐层重建为可编辑幻灯片。 |
| https://github.com/johnson7788/TrainPPTAgent | 531 | 2026-10 | Apache-2.0 | 套用既有模板生成 PPT（模板式，非论文解析）。 |
| https://github.com/deathcats4/scholar-ppt-cn | 70 | 2026-09 | MIT | 学术 PPT Skill：叙事框架、从模板提炼配色/字体/版式、可编辑 PPTX；提供 `preflight.py` / `render_preview.py` / `qa_pptx.py` / `verify_final_qa.py`（LibreOffice+poppler）。 |
| https://github.com/GARCH-QUANT/garch-nature-paper2ppt | 56 | 2026-05 | 无 License | 与本题高度贴近：论文类型分类→论证主线（question-to-evidence / problem-to-solution 等）→“图件即证据”选图→python-pptx/PyMuPDF/Pillow 生成→`asset_manifest.md`+`qa_report.md`。无 License，只能借鉴思路，不可复制。 |
| https://github.com/gejifeng/Paper2PPT | 20 | 2025-12 | MIT | 规划/生成/精炼三阶段 + mineru 抽取；但输出 LaTeX/Beamer PDF，非 PPTX。 |
| https://github.com/wp-a/paper2ppt | 13 | 2026-07 | MIT | 几乎同题：claim-to-source 证据建模（绑定页码/章节/图号/panel）、每页一个主结论、speaker notes、三层 QA（content/structural/visual）；**未含 `ppt-c7b80f0d` 字样，是独立公开项目**，可参考方法。 |
| https://github.com/ablikimeli/paper2ppt-skill | 4 | 2026-05 | README 标 MIT，但仓库无 LICENSE 文件（API 返回 none） | Claude Code Skill：CrossRef/NCBI 双校验、PyMuPDF 取图、pdfplumber 取表、4 套色盲友好模板、SKILL.md(890 行)+references 结构；用 pptxgenjs（JS）而非 python-pptx。 |

## 四、分模块结论

- **(a) 论文解析**：MinerU 最省事（结构化 Markdown，PPTAgent 采用）；PyMuPDF 适合轻量、可裁剪、跨平台；GROBID/pdftotext 作可选后端；pdfplumber 取表格（ablikimeli 实践）。
- **(b) 叙事主线**：GARCH-QUANT 的“论文类型→论证弧线 + 每页一个主结论 + 结论式标题”最完整；wp-a 的“证据先于版式”原则一致。
- **(c) 图/表定位与页码级证据**：GARCH-QUANT“两遍阅读 + 只渲染选中图所在页 + asset_manifest 记录页码/图号/panel”；wp-a 将 claim 绑定 page/section/figure/panel。**公开实现普遍只做到“来源标签”，缺少机器可校验的页码级证据文件——这正是本题可领先之处。**
- **(d) 生成**：python-pptx 是事实标准；notes 用 `slide.notes_slide.notes_text_frame.text`（官方文档确认）。
- **(e) speaker notes**：wp-a/GARCH-QUANT 均把“口头解释下沉到备注”，页面只留结论+证据。
- **(f) 模板继承**：PPTAgent 编辑式“参考页 schema 复用”；python-pptx 的 `slide_layout`/master；scholar-ppt-cn 从模板提炼视觉规范。
- **(g) 渲染 QA**：PPTAgent Skill（soffice/LibreOffice 渲染→视觉模型或人工逐页复核→contact sheet→严格交付）；scholar-ppt-cn 的 `render_preview.py`+`qa_pptx.py`（LibreOffice+poppler）；wp-a 三层 QA。

## 五、可复用积木（3-6 条）

1. **claim-to-source 证据表**：抽取 `claim / 证据 / 页码 / 章节 / 图号 / panel / 目标 slide`，产出 `asset_manifest.md` + `evidence_map`，作为幻灯片唯一事实来源（wp-a、GARCH-QUANT）。
2. **论文类型→论证弧线叙事规划器**：discovery/clinical/methods/resource/review 分别映射到 question-to-evidence、problem-to-solution 等弧线；每页一个主结论、结论式标题、12–16 页（GARCH-QUANT）。
3. **PyMuPDF 选择性取图**：`get_text("dict")` 定位图块，只高分辨率渲染选中图/表所在页，`get_pixmap(clip=rect)` 裁 panel，全程记录页码/图号。
4. **python-pptx 原生对象 + 备注分离**：正文只放结论+证据图，解释进 `notes_slide`；数字明确时用原生表格而非截图。
5. **三层 QA 脚本**：content QA（数字/单位/因果措辞）→ structural QA（重开 OOXML 检查 slide/media/rels/notes）→ visual QA（soffice→PDF→PNG 逐页查重叠/裁切/字体/对比度）；失败状态 `blocked` 或显式披露，不静默降级。
6. **模板继承**：PPTAgent 式“参考页功能类型+内容 schema→编辑动作”，或 python-pptx `master/layout` 复用。

## 六、可改进方向（3-5 条）

1. **页码级证据溯源**：把“source-linked”从口号落成机器可校验的 `page/section/figure/table → slide` 双向映射文件，并纳入 QA 判定。
2. **主张强度校准**：将摘要式强断言按原文实际支持强度降级（相关 vs 因果、样本量/效应量、方法学局限），避免过度解读。
3. **真·模板继承 + 原生可编辑对象**：避免整页截图或图片 PDF（Paper2Slides 的弱点）与 HTML 转 PPTX 的保真损耗，复用 master/layout、原生表格/图表。
4. **备注分离**：区分“口头讲稿”与“限制/来源声明”两类 notes，页面只保留证据与结论。
5. **渲染 QA 自动化与诚实降级**：确定性的 soffice/Poppler 视觉缺陷检测 + 结构化报告；无渲染器时明确披露而非假装已检查。
