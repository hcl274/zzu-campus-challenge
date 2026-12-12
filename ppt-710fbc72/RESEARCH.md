# ppt-710fbc72 开源调研记录

> 调研日期 2026-12-12。仅记录公开仓库的存在、许可证、优缺点与可借鉴思路（idea-level），本作品为独立重实现，未照抄任何参赛作品代码。

# 赛题 ppt-710fbc72「学术 PPT 模板与格式适配」开源调研

> 调研日期：2026-12-12（UTC）。检索方式：GitHub REST 搜索接口（`search/repositories`，query=`ppt-710fbc72` 等）+ web_search（global / cn，英文与中文关键词）。
> 说明：本报告只做存在性核实与能力评估，不复制任何参赛仓库的代码或文本正文；所有链接均来自 GitHub 搜索/API 返回结果或官方文档页面，可点击核实。

## 一句话结论

**该赛题在 GitHub 上已有 16 个公开的参赛仓库**（多为「Agent Skill」形态，含 `SKILL.md`/`SUBMISSION.md`/`scripts/`/`tests/`），说明「真实继承母版+版式+占位符映射+OOXML 校验+PDF/PNG 渲染」这条链路已有完整开源实现可参考。通用生态方面：**没有任何一个通用库原生支持"把已有 deck 重套到新模板"（retemplating）**——`python-pptx` 官方明确不支持（issue #1095），需要自行组合「python-pptx（读母版/版式/占位符 + opc/lxml 直改 XML）＋ 幻灯片/母版深拷贝库 ＋ OOXML 校验库 ＋ LibreOffice 渲染」来搭建。

---

## 一、现成答案 / 参赛作品

### 1.1 精确检索结果

GitHub 仓库搜索 `ppt-710fbc72` 返回 **16 个公开仓库**（`total_count=16`），全部都是本赛题的参赛作品/答案仓库。按作者去重后主要是这些（链接均为 GitHub API 返回的 `html_url`）：

| 仓库 | 公开描述（摘要） |
|---|---|
| [WuYuxuan200610/paper2ppt-format-skill](https://github.com/WuYuxuan200610/paper2ppt-format-skill) | paper2ppt-format Skill（ppt-710fbc72） |
| [lishenginzzu/bohrium-q9-slide-template-adapter](https://github.com/lishenginzzu/bohrium-q9-slide-template-adapter) | Q9 学术 PPT 模板适配 Skill |
| [lishenginzzu/academic-ppt-template-adapter](https://github.com/lishenginzzu/academic-ppt-template-adapter) | 真实 OOXML 母版/版式/主题继承、CJK+Latin 排版 |
| [lishenginzzu/slide-template-adapter](https://github.com/lishenginzzu/slide-template-adapter) | 郑州大学分站赛第二期第 9 题参赛作品（详细见下） |
| [Spaceburial/sourcebound-ppt-template-ppt-710fbc72](https://github.com/Spaceburial/sourcebound-ppt-template-ppt-710fbc72) | 可复用 source-bound 学术 PPTX 模板适配 Skill |
| [asdggjskd/bohrium-ppt-710fbc72-skill](https://github.com/asdggjskd/bohrium-ppt-710fbc72-skill) | Text-only 母版/版式适配 Skill（v1） |
| [asdggjskd/bohrium-ppt-710fbc72-skill-v4](https://github.com/asdggjskd/bohrium-ppt-710fbc72-skill-v4) | 同上 v4 |
| [zgongzhang674-dotcom/academic-template-adapter-ppt-710fbc72](https://github.com/zgongzhang674-dotcom/academic-template-adapter-ppt-710fbc72) | 便携式学术 PPTX 模板适配 Skill（含 evidence mapping、渲染复核） |
| [CFZWzsc/bohr-p4-ppt-710fbc72](https://github.com/CFZWzsc/bohr-p4-ppt-710fbc72) | Runtime contract（Bohrium Playground P4） |
| [wxbde/academic-ppt-skill](https://github.com/wxbde/academic-ppt-skill) | 学术 PPT 模板与版式适配 Skill |
| [sprw-li/academic-ppt-template-adaptation](https://github.com/sprw-li/academic-ppt-template-adaptation) | 学术 PPTX 模板与格式适配 Skill（Bohrium 赛题） |
| [hua0317/academic-ppt-template-fit](https://github.com/hua0317/academic-ppt-template-fit) | 真实母版/版式继承 Skill |
| [hua0317/slidefit-academic-ppt](https://github.com/hua0317/slidefit-academic-ppt) | 同上（同作者另一仓库） |
| [yycf1/bohrium-ppt-template-adapt](https://github.com/yycf1/bohrium-ppt-template-adapt) | 模板真实套用+数字逐字+等比图表+导出核验 |
| [wpz-0/academic-ppt-template-adapt](https://github.com/wpz-0/academic-ppt-template-adapt) | 把论文/材料适配到真实母版+版式模板，输出可编辑 pptx + PDF/PNG |
| [hdciabichb/q9-academic-ppt-template-adapter](https://github.com/hdciabichb/q9-academic-ppt-template-adapter) | Q9 真实母版/版式/占位符继承核验、CJK+Latin 防压缩、contain-fit 图表、逐页渲染复核 |

**重要提示**：以上均为他人参赛作品。本报告仅记录其存在、公开描述与公开文件结构，**不照抄任何代码/文本**；如需参考实现，应只看其"公开的技术思路"，具体代码自行实现。

### 1.2 这些仓库公开了哪些文件（抽查代表仓库）

- **[lishenginzzu/slide-template-adapter](https://github.com/lishenginzzu/slide-template-adapter)**：公开了 `README.md`、`SKILL.md`、`SUBMISSION.md`、`scripts/`（`apply_template.py`、`audit_deck.py`、`render_deck.py`、`theme_tokens.py`）、`references/`、`tests/`（23 项自测）、`examples/`。其 README 声明的思路：`theme_tokens.py` 从 `presentation.xml → slideMaster → slideLayout → theme` 读取画幅/主题字体/主题色/版式占位符几何；`apply_template.py` 走真实版式对象套用（占位符语义绑定、shape id 重分配、连接线端点重映射、图表 contain-fit、页码原生 `a:fld type="slidenum"`）；`audit_deck.py` 做包级体检+交付契约审计；`render_deck.py` 做 PDF+逐页 PNG（LibreOffice→PowerPoint→受限渲染器三级降级）。依赖 `python-pptx`、`PyMuPDF`、`Pillow`。
- **[hdciabichb/q9-academic-ppt-template-adapter](https://github.com/hdciabichb/q9-academic-ppt-template-adapter)**：同样公开 `GITHUB_URL.txt`、`README.md`、`SKILL.md`、`SUBMISSION.md`、`examples/`、`references/`、`scripts/`、`tests/`。
- **[WuYuxuan200610/paper2ppt-format-skill](https://github.com/WuYuxuan200610/paper2ppt-format-skill)**：公开 `LICENSE`、`README.md`、`submission/`。
- **[Spaceburial/sourcebound-ppt-template-ppt-710fbc72](https://github.com/Spaceburial/sourcebound-ppt-template-ppt-710fbc72)**：公开 `sourcebound-template-adapter/` 目录等。

### 1.3 中文题名检索

中文题名「学术 PPT 模板与格式适配」在通用网页上命中的主要是 WPS/AiPPT 等内容营销页面与排版教程，**未发现独立于上述 16 个仓库之外的公开答案仓库**。GitHub 搜索「学术 PPT 模板」返回的多为 LaTeX Beamer 模板（如 [DLUT-Beamer-Slide-V2](https://github.com/iamjarryfeng/DLUT-Beamer-Slide-V2)、[HNU-PPT](https://github.com/zyh-hnu/HNU-PPT)）——这些是"学术 PPT 模板资源"，不是"PPTX 模板迁移/母版继承"工具，与本题核心需求不直接相关。

---

## 二、模板迁移实现（通用开源组件）

> 判定维度：是否能真正读/写 **slideMaster、slideLayout、theme（主题字体/色/效果）、占位符(idx/type)映射、PPTX 内部关系(rels)、页面迁移**，还是只做"文字/表格/图片填空"的表面样式。

### 2.1 python-pptx（官方）——链路地基，但缺 retemplating

- 链接：https://github.com/scanny/python-pptx （MIT，约 3.6k stars，PyPI 1.0.2）
- 优点：
  - 直接暴露对象模型：`Presentation.slide_masters`、`SlideMaster.slide_layouts`、`SlideLayout.placeholders`、`Slide.placeholders`、`placeholder_format.idx/type`、`slides.add_slide(layout)`；文档明确了「slide 继承 layout（按 idx）、layout 继承 master（按 type）」的继承规则（[Working with placeholders](https://python-pptx.readthedocs.io/en/latest/user/placeholders-using.html)、[Placeholders 分析](https://python-pptx.readthedocs.io/en/latest/dev/analysis/placeholders/)）。
  - 底层用 `lxml` + 自研 `opc` 包模型，可通过 `part.package.parts` / `part.rels` / `element` 直接改任意 OOXML（包括 theme1.xml、slideMaster1.xml、rel 关系），是"母版/主题注入"的事实标准底层。
- 缺点 / 关键缺口：
  - **不支持**把现有幻灯片/母版/主题从 A 文件复制到 B 文件（[issue #132 Slide.duplicate()](https://github.com/scanny/python-pptx/issues/132)）；**不支持**"给已有 deck 套用新模板"（[issue #1095](https://github.com/scanny/python-pptx/issues/1095)，官方回复的可靠做法只有"直接从模板文件构建 `Presentation(template)` 再填内容"）。
  - 无 theme 高层 API；无 slide 的 `slide_layout` 赋值 setter；新建版式/母版、改版式名等需绕行 XML。
- 可借鉴模块：`pptx.slide`（SlideLayout/Slide/Placeholder 模型）、`pptx.opc.package`（parts/rels）、`pptx.oxml`（XML 元素基类，`get_or_add_*` 模式）。
- 结论：**适合做"读取模板 token + 在新 deck 上按版式/占位符真实填充"**；"把旧 deck 内容迁到新母版"必须自己实现 rels/part 迁移逻辑。

### 2.2 python-pptx-text-replacer —— 文本替换，不碰母版

- 链接：https://github.com/fschaeck/python-pptx-text-replacer （GPL-3.0）
- 优点：递归替换文本框（含组合形状内）、图表分类、表格单元格文本，**保留原 run 格式**；有 CLI 与 Python 类。
- 缺点：GPL-3.0（商用/闭源需注意）；纯文本级替换，**完全不管 slideMaster/slideLayout/theme/占位符映射**。
- 适用范围：已有模板内的"占位文本 → 真实文本"填空，属于表面样式层。

### 2.3 m3dev/pptx-template —— 模板填空引擎（文本/表格/图表）

- 链接：https://github.com/m3dev/pptx-template （Apache-2.0，约 119 stars）
- 优点：成熟模板引擎，模板内用 `{id}` DSL 标位，从 JSON/CSV 注入文本、表格、图表（图表走 python-pptx chart）；适合"固定模板 + 数据"的报告流水线。
- 缺点：**只填充既有 pptx 模板，不迁移/克隆母版与版式**，不解析占位符继承关系；对"母版继承验证"无帮助。
- 适用范围：内容填空，不是重套模板。

### 2.4 kwlo/python-pptx-templater —— 按版式+占位符渲染文本

- 链接：https://github.com/kwlo/python-pptx-templater （MIT，约 45 stars）
- 优点：用户指定 `layoutSlideNum` 与占位符名，用 jinja 语法把文本渲染进**真实版式的真实占位符**（`pptx_templater.core.convert`）——比纯"加文本框"更贴合版式继承。
- 缺点：2016–2021 年未再更新；只做文本，图表/表格/主题迁移不支持；无母版克隆。
- 适用范围：小规模"指定版式+占位符名 → 填文本"，可借鉴其占位符寻址思路。

### 2.5 Samir-Sell/templatepptx —— 魔词填空 + 表格/图片 + 幻灯片合并

- 链接：https://github.com/Samir-Sell/templatepptx （自定义宽松许可：LICENCE 内容为 "Feel free to use anywhere. Some credit would be cool."，无 SPDX）
- 优点：`$keyword$` 魔词替换、图片按 alt-text 替换、表格按 `relationship_` 前缀列表填充、`BatchTool.combine_slides()` 合并多份 pptx。
- 缺点：**纯内容替换**，不涉及母版/版式/主题继承；许可表述非标准（商用需自行评估）。
- 适用范围：表面样式层填空/合并。

### 2.6 SpringMT/pptx-slide-copier —— 幻灯片深拷贝（最接近"页面迁移"的通用库）

- 链接：https://github.com/SpringMT/pptx-slide-copier （MIT，1 star，较新）
- 优点：README 明确支持——**跨演示文稿深拷贝幻灯片**、保留格式/字体/颜色/样式、**图片 rel 关系正确复制**、**通过 slide master 匹配 slide layout（支持自定义版式）**、**处理 theme 与版式保留**；`SlideCopier.copy_slide(source, idx, target)` API，兼容 python-pptx 1.0.2+。
- 缺点：年轻项目、测试/生产验证少；面向"整页幻灯片迁移"，不是"把任意旧内容重排到新母版占位符"的语义重排；母版/主题级别的全量克隆边界未完全覆盖。
- 适用范围：**页面级迁移**（把源页连同版式搬到目标 deck），可作为"迁移"环节的参考实现/基座。

### 2.7 singerla/pptx-automizer（Node.js）—— 编辑/合并既有 pptx 模板

- 链接：https://github.com/singerla/pptx-automizer （MIT，约 256 stars）
- 优点：面向"把自有 .pptx 模板库编辑/合并/数据化"；用 xmldom 回调改 XML（文本/表格/图表/图片），保持模板原样设计；缺的元素用 PptxGenJS 从零补。
- 缺点：Node.js 栈（非 Python）；仍是"模板内填空 + 合并"，不跨 deck 克隆母版/主题；需要理解其 selector/concept 模型。
- 适用范围：模板库管理与数据驱动填空（保留原版式设计），非"真实母版继承核验"。

### 2.8 tristan-mcinnis/pptx-from-layouts-skill —— 版式剖析 → 内容映射 → 真占位符渲染

- 链接：https://github.com/tristan-mcinnis/pptx-from-layouts-skill （MIT，约 44 stars）
- 优点：**最贴合本题"真实继承目标版式"的通用技能**。三步管线 `pptx-profile`（剖析模板 slide master 的版式，产出 `layout-catalog.md` + `config.json`）→ `pptx-author`（按真实版式名打 `[HINT: layout]`）→ `pptx-from-layouts`（`generate.py` 用 python-pptx 把内容填进**真实版式的真实占位符**，而非背景上叠文本框）。明确批评"把模板当背景叠文本框"的做法。
- 缺点：是 Claude Code 的 Skill/agent 工作流而非独立库；依赖 AI 代理编排；对新模板要先 profile。
- 适用范围：**"语义内容 → 指定版式占位符"的映射与填充**，是本题"占位符映射"环节的现成参考。

### 2.9 hugohe3/ppt-master 与 byungjunjang/slide-master —— 生成式「真实母版/版式/主题」参考

- [hugohe3/ppt-master](https://github.com/hugohe3/ppt-master)（MIT，约 84k stars，大型 AI 工程）：AI 代理 Skill，中间产物是 SVG，最终**编译成原生 Master/Layout/Placeholder 拓扑**；文档明确「Brand→主题色/字体/效果，Layout→母版/版式/占位符几何，Theme 是 identity 的实现投影」（见 [templates-architecture.md](https://github.com/hugohe3/ppt-master/blob/main/docs/templates-architecture.md)）。**注意：它是"从文档生成新 deck"的作者型管线，不是"把旧 deck 重套到给定模板"的迁移器**；但其「SVG→PresentationML 母版/版式/主题编译」是极佳的 OOXML 结构参考。
- [byungjunjang/slide-master](https://github.com/byungjunjang/slide-master)（MIT，约 323 stars）：hugohe3/ppt-master 的韩文定制工作区，同样走「资料 → SVG → 自研转换器 → 原生 DrawingML PPTX」，强调"PowerPoint 里每个元素都可点选编辑"。
- 适用范围：母版/版式/主题"从零编译"的实现参考；不是库，接入成本高。

### 2.10 lofcz/python-pptx2（简述）

- 链接：https://github.com/lofcz/python-pptx2 （MIT，python-pptx 的 fork，约 2 stars）：在 python-pptx 基础上加原生 LaTeX 公式渲染。与 python-pptx 同源，母版/版式能力等同于上游；对"公式内容迁移"场景有用（学术 PPT 常含公式），可关注但生态很小。

### 2.11 openxml-audit —— OOXML 校验（PPTX/DOCX/XLSX）

- 链接：https://github.com/BramAlkema/openxml-audit （MIT，PyPI 0.8.0）
- 优点：**纯 Python 移植微软 Open XML SDK v3.5.1 校验逻辑**（无 .NET 依赖）；覆盖包结构/schema/语义/属性/格式特定检查，含 `assert_valid_pptx` pytest 插件；README 明确指出 python-pptx、pptx-template 等生成器会产出损坏文件，主张"生成后校验再交付"——正是本题"OOXML 校验"环节。
- 缺点：很新（stars 少）；校验是"合法性底线"，不能替代 PowerPoint/LibreOffice 打开与渲染验证。
- 适用范围：CI/交付前的 `assert_valid_pptx` 自动校验，与渲染验证互补。
- 备选（.NET 栈）：[mikeebowen/OOXML-Validator](https://github.com/mikeebowen/OOXML-Validator)（.NET CLI，返回 JSON/XML）；[xarsh/ooxml-validator](https://github.com/xarsh/ooxml-validator)（零依赖独立可执行文件）。

---

## 三、渲染工具（PPTX → PDF/PNG 验证）

### 3.1 LibreOffice `soffice --headless --convert-to pdf`（事实标准）

- 命令：`soffice --headless --convert-to pdf --outdir out in.pptx`（也可转 PNG）。开源免费，是本题"渲染验证"最常用后端；保真度对"母版/版式/主题继承是否真实生效"的目检最直接。

### 3.2 unoserver / unoconv

- [unoconv/unoserver](https://github.com/unoconv/unoserver)（MIT，约 947 stars）：把 LibreOffice 常驻为监听服务（`unoserver` + `unoconverter`），批量转换省 50–75% CPU；适合评测管线里连续渲染多份 PPTX→PDF。
- [unoconv/unoconv](https://github.com/unoconv/unoconv)（GPL-2.0，约 2.7k stars，**已归档 archived**，2023-04 后不再维护）：遗留命令行方案，新项目建议 unoserver 或直接 soffice。

### 3.3 Markdown→PPT 系（marp / pandoc / quarto / reveal.js）——不满足"自定义 .pptx 母版继承"

- **Marp**（https://marp.app/）：主题是 CSS（Marp theme），PPTX 导出是它**自己生成的一套 master slide**，不是套用/继承你给的 .pptx 母版（见 [marp-team/marp-cli issue #166](https://github.com/marp-team/marp-cli/issues/166)）。
- **Pandoc**（PPTX writer）：用 `--reference-doc` 指定参考 .pptx，但只从中取**预定义的几个版式**（Title、Content、Two Content、Blank 等）并按其固定顺序工作；自定义母版容易产生损坏文件（见 [jgm/pandoc issue #8068](https://github.com/jgm/pandoc/issues/8068)）。
- **Quarto**：PPTX 定制底层就是 Pandoc 的 `reference-doc`（见 [Quarto PowerPoint 文档](https://quarto.org/docs/presentations/powerpoint.html) 与 [quarto-dev/quarto-cli issue #8312](https://github.com/quarto-dev/quarto-cli/issues/8312)），同样受 Pandoc 版式限制。
- **reveal.js**：输出是 HTML 幻灯片，不是 .pptx，与本题无关。
- 结论：**这一系适合"Markdown 生成演示稿"，不适合"真实继承指定学术模板的 slideMaster/slideLayout/theme"**；只能算表面样式路线。

---

## 四、结论与选型建议

### 4.1 适合「真实母版继承 + 占位符映射 + OOXML 校验 + PDF 渲染」链路的组件

| 环节 | 推荐组件 | 说明 |
|---|---|---|
| 读模板 token（画幅/主题色/主题字体/版式占位符几何） | `python-pptx`（`slide_masters`/`slide_layouts`/`placeholders`/`placeholder_format`）＋ opc/lxml 直读 `theme1.xml`、`slideMaster1.xml` | 继承规则：slide→layout 按 `idx`，layout→master 按 `type` |
| 真实母版/版式继承填充 | `python-pptx` `slides.add_slide(layout)` + `slide.placeholders[idx]`，参考 [tristan-mcinnis/pptx-from-layouts-skill](https://github.com/tristan-mcinnis/pptx-from-layouts-skill) 的"profile→map→fill 真占位符"管线 | 避免"背景叠文本框" |
| 页面/元素迁移（旧 deck → 新模板） | [SpringMT/pptx-slide-copier](https://github.com/SpringMT/pptx-slide-copier)（深拷贝+rels/图片/版式匹配）；或自研 rels/part 迁移（参考 python-pptx `opc`） | python-pptx 官方无此能力（issue #132/#1095） |
| OOXML 校验 | [BramAlkema/openxml-audit](https://github.com/BramAlkema/openxml-audit)（`assert_valid_pptx`） | 交付前自动校验，防"PowerPoint found a problem" |
| PDF/PNG 渲染验证 | LibreOffice `soffice --headless`，批量用 [unoconv/unoserver](https://github.com/unoconv/unoserver)；逐页 PNG 可配合 PyMuPDF/Pillow | 目检母版/版式/字体是否真实生效 |
| 公式（如需要） | [lofcz/python-pptx2](https://github.com/lofcz/python-pptx2)（python-pptx fork + LaTeX） | 学术公式场景可选 |

### 4.2 哪些只做"表面样式"（不能/不做真实母版继承）

- **文本/填空类**：`python-pptx-text-replacer`、`m3dev/pptx-template`、`Samir-Sell/templatepptx`、`kwlo/python-pptx-templater`——都在"既有模板内替换文字/表格/图片"，不迁移、不核验母版/版式/主题继承。
- **Markdown→PPT 系**：Marp、Pandoc、Quarto、reveal.js——用自己的固定版式/主题生成，不能把内容真实挂到你指定的 .pptx 母版与版式上。
- **生成式作者型管线**：`hugohe3/ppt-master`、`byungjunjang/slide-master`——能产出"真实 Master/Layout/Placeholder/Theme"的 PPTX，但是"从文档/主题重新生成"，不是"把已有 deck 重套到指定模板"；可借鉴其 OOXML 编译结构，不宜当作本题的迁移器直接套用。

### 4.3 最终选型建议

以 **python-pptx + lxml（opc 包模型）为核心**自建"模板 token 解析 → 版式/占位符映射 → 内容迁移/重建 → 校验 → 渲染"管线；用 **openxml-audit** 做合法性闸门、用 **LibreOffice/unoserver** 做 PDF/PNG 渲染复核；页面级搬运可参考 **pptx-slide-copier**，语义占位符映射可参考 **pptx-from-layouts-skill** 的三步法。文本填空类与 Markdown→PPT 系工具**不能**满足"真实继承目标母版与版式"这一核心判分点，只能作为辅助或反例。

---

## 五、本轮深读结论（多 agent 精读 9 个参赛仓库）

> 本轮按「可借鉴同赛题答案」的要求，用子代理对 9 个仓库逐一读取 SKILL/SUBMISSION/scripts/tests 后归纳（概念层面，代码独立重写）。已落地到本作品的技术点见 `ITERATIONS.md` v2，这里记录来源与理由。

| 技术点 | 出处（思路） | 为什么重要 | 我方落地 |
|---|---|---|---|
| 真实继承链 + 几何物化 | lishenginzzu×2、hdciabichb、hua0317、Spaceburial | 伪模板（截图/默认空文档）是本题最大失分 | `add_slide(layout)` + OOXML 关系链校验 |
| native 页码 `a:fld type="slidenum"` | lishenginzzu、yycf1 | 手写数字不随页序更新、无法证明动态性 | 克隆 sldNum 占位符保留原生域 |
| 数字逐字门禁 / 数值溯源 | yycf1、Spaceburial、wpz0 | 「顺手四舍五入」是最常见事实改写 | `ungrounded_numbers` + uncertainty |
| 主题字体 latin/ea/cs 三族 + 主题层回退 | CFZWzsc、wpz0 | 换机字体替换是必发事件，须显式声明 | major/minor × latin/ea/cs 每 run 写三族 |
| theme/母版/版式 SHA-256 指纹 | Spaceburial、lishenginzzu、hdciabichb | 把「真的继承」变成可验证事实 | theme 指纹进 catalog + verification |
| 溢出不静默压缩、触地板移备注 | hua0317、Spaceburial、yycf1、CFZWzsc | 乐观模型会把「放得下」误判成渲染放得下 | 悲观折行 + 12pt 地板 + 移入原生备注 |
| 图表 contain-fit（等比居中，不拉伸） | lishenginzzu、yycf1、wpz0、wxbde | 单轴拉伸=坐标轴/趋势斜率造假 | 读取原图像素 `scale=min` 居中 |
| shape id 重分配 + 连接线端点重映射 | lishenginzzu、hdciabichb | 拷贝形状后连线指向旧 id 是最隐蔽的坑 | 本轮未启用（从零建页无跨页拷贝），记录为已知限制 |
| 崩溃保护 / 骨架先行抗超时 | hua0317、CFZWzsc | 900s/64 请求下最大失分是「没跑完」 | 失败也落 result.json + 诚实 status |
| 确定性输出（可复跑） | lishenginzzu、CFZWzsc | 同一输入两次构建字节一致可审计 | zip 规范化（固定时间戳 + 排序） |
| output_contract 运行时自适应 + 未映射诚实占位 | CFZWzsc、wpz0、wxbde | 契约字段未知，不能留 null 或伪造 | 类型保持占位 + `output_contract_unmapped` |

**共同软肋（我方也如实声明为限制）**：合并页/迁移页上的原生图表、SmartArt、OLE、动画、组合形状——多个仓库明确「保留 XML + 披露不保证保真」或直接不保留。这属于 OOXML 部件级迁移的公认难点，不作为「假装支持」项。

**未采用的路线（及理由）**：
- 纯 stdlib 兜底写入器（hua0317、CFZWzsc）：增强鲁棒性但实现成本高、且 python-pptx 在本环境可用，收益有限。
- stencil 套版（手工排版型模板，克隆示例页形状树）（wxbde、wpz0）：覆盖「设计在示例页而非母版」的模板，与本作品「骨架型模板继承」互补；本轮未启用，记录为后续扩展方向。
- 独立复跑像素 diff 审计（Spaceburial）：更强证据链，本轮以「逐页 PNG + PDF 文本 + theme 指纹」替代，避免额外模型请求预算。
