# Skill 详细说明（source-bound-slide-template）

对应赛题：**P2-09 学术 PPT 模板与格式适配**（`ppt-710fbc72`）。

## 1. 一句话说明

把论文或已有演示稿迁移到指定 PPT 模板，**真实继承目标母版（slideMaster）、版式（slideLayout）与主题（theme）**，保留科学内容与可编辑性，并以 OOXML 关系校验、数值/图号一致性核对、PDF/PNG 渲染复核和逐页偏差记录作为证据闭环。

## 2. 运行时契约

- 输入：`/input/case.json`（含 `case_id`、`task_instruction`、`output_contract`）、`/input/task.md`，以及随案例提供的材料（目标模板 `.pptx/.potx`、论文 `.pdf/.md/.txt`、可选起始演示稿 `.pptx`、图表文件）。
- 工作区：`/app/work`（中间产物）；`/input` 只读。
- 输出：`/app/output/` 下必须包含 `presentation.pptx`、`presentation.pdf`、`slide-N.png`、`deviations.json/.md`、`page_evidence_mapping.json`、`verification.json`、`consistency.json`、`template_catalog.json`、`result.json`。
- `result.json` 必须携带 `case_id`、`status`、`sources`、`uncertainty`、`change_log`，并**镜像 `output_contract` 的每一个字段**（无法映射的字段用类型保持的占位值补齐，并列入 `output_contract_unmapped` 与 `uncertainty`，绝不伪造完成）。

## 3. 架构（`slidefit/` 包，`python3 -m slidefit.run` 单入口）

| 模块 | 职责 |
|---|---|
| `run.py` | 编排：发现材料 → 解析模板 → 抽取内容 → 规划页级角色/版式 → 建页 → 校验 → 渲染 → 写 result.json；含 output_contract 镜像与诚实 status（success/partial/failed） |
| `template.py` | 纯只读解析：slide size、slideMaster/slideLayout/theme 关系链、每版式占位符（type/idx/几何）、主题字体（major/minor × latin/ea/cs）与主题色（clrScheme）、theme SHA-256 指纹 |
| `content.py` | 论文（标题/摘要/章节/图注）与起始演示稿（逐页标题/正文/图片/表格/备注）抽取；正文按段落拆分为独立要点（供溢出移备注使用） |
| `apply.py` | 角色识别（cover/toc/section/…/acknowledgement）、版式关键词匹配、`slides.add_slide(layout)` 真实继承建页、占位符语义填充、页脚/日期/页码恢复、图片等比缩放、原生表格、字号阶梯与溢出移备注 |
| `verify.py` | OOXML 关系链（slide→layout→master→theme）逐页校验、占位符 type/idx 与版式比对、媒体关系完整性、native 页码域检测、theme 指纹 |
| `consistency.py` | 图号/表号、数值单位逐字溯源；**四态数字门禁**（pass/warn_not_found/skipped_no_evidence，排除页脚/日期/页码 chrome） |
| `evidence.py` | 逐页对账：format_fit 表（主题字体/占位符几何/图片宽高比）、继承链、effective_level 四层、几何审计、页内复杂对象计数；`fit_match_rate` |
| `baseline.py` | 无模板基线双份重建（模拟未加载 Skill 的基础 Agent）+ 五维量化增益（贴合率/改版页数/人工修正页数/数字溯源/渲染完整性） |
| `migrate.py` | B1 object 级迁移：XML 子树 + 完整 part 关系树克隆（media/chart/style/colors/themeOverride/xlsx/OLE）、r:id 重映射与 partname 去重、cNvPr 两遍重编号、连接线 stCxn/endCxn 重写/剔除、等比缩放组、成品 object 审计 |
| `stencil.py` | B2 手工排版模板分流：hand 版式与示例页探测、示例页形状树克隆 + 字号排序换文、stencil 路由启发式 |
| `render.py` | LibreOffice 导出 PDF、pdftoppm 逐页 PNG、pdftotext 可见文本审计、pdffonts 字体替换审计 |
| `utils.py` | EMU/英寸换算、CJK 感知折行估算、字体回退栈、等比缩放、确定性 zip 规范化、材料发现 |

## 4. 核心机制

### 4.1 真实母版/版式/主题继承（核心得分点）

每页用 `presentation.slides.add_slide(layout)` 从模板版式对象新建，再把内容写进版式自带的占位符（title/subtitle/body/pic）。**不**贴截图背景、不新建默认空文档。校验器逐页解析 `slideN.xml → slideLayout → slideMaster → theme` 关系链并核对占位符 type/idx 归属；同时输出 theme SHA-256 指纹与模板比对，证明主题未被改写。

### 4.2 页脚/日期/页码的原生域恢复

python-pptx 的 `add_slide(layout)` 会**丢弃 layout 上的 dt/ftr/sldNum 占位符**，导致模板页脚与页码丢失。实现从 layout 重新克隆这三个占位符（保留位置与 idx），其中日期/页脚文本取自 master（避免 layout 中残留的缓存日期覆盖真实页脚），页码保留 master 的 `a:fld type="slidenum"` 原生域并带缓存文本 `‹#›`。这样页码随页序自动更新、受限渲染器也能读回数字。

### 4.3 占位符语义映射与角色识别

按占位符语义（title/subtitle/body/pic/footer/date/sldNum）而非几何位置填内容；封面/章节页把副标题写入 subtitle 占位符。多正文区按面积选主区、图文同页时正文收窄 58% 右侧留给图/表。版式匹配按「显示名或精确 part 名」关键词，同名版式不猜测、回退到第一个版式并记录降级。

### 4.4 图片等比缩放（contain-fit）

读取嵌入图原始像素，按 `scale = min(盒/源)` 等比缩放并居中，绝不单轴拉伸（防坐标轴/趋势斜率失真）；多图并列网格、缺图/坏图记入降级。

### 4.5 中英文字体与溢出处理

每 run 显式写 latin + `a:ea` + `a:cs` 三族字体（主题 major/minor 的 latin/ea/cs，缺失时按 Microsoft YaHei → Noto Sans CJK SC → Source Han Sans SC → WenQuanYi 回退）；字号阶梯按折行估算下调，正文地板 12pt，标题地板 20pt；地板仍溢出时把尾部要点移入原生备注并记录，绝不无限缩小。

### 4.6 科学内容一致性（数字逐字门禁）

图号/表号与「数值+单位」逐字比对来源与输出；输出中每个数字（排除个位数项目符号/页码）必须逐字出现在来源文本，否则列入 `ungrounded_numbers` 与 uncertainty，防「顺手四舍五入/改一位」。

### 4.7 确定性输出与可复跑

输出 PPTX 做 zip 规范化（成员排序固定、时间戳固定为 1980-01-01），同一输入两次构建字节一致，便于复跑与审计。

### 4.8 渲染复核

导出最终 PPTX → PDF + 逐页 PNG，页数必须等于 slide 数，缺页即失败；PDF/PNG 导出状态如实写入 result.json 的 render 与 uncertainty。**可见文本审计**（pdftotext 逐页核对标题/正文确实渲染可见，而非只存在于 XML 文本层）与 **字体替换审计**（pdffonts 对照声明字体与实际内嵌字体，替换如实记录 `verdict=substituted`）并入 `render_audit`。

### 4.9 逐页对账与量化增益（评分器可读证据）

- `audit_evidence.json`：每页 `format_fit` 表（title/body 的 theme latin/ea 字体、占位符几何、图片宽高比：模板值 → 实际值 → match）、`inheritance_chain`、`effective_level` 四层（master_theme_inherited → layout_placeholder → textbox_fallback → standalone）、几何审计（0.02in 容差；图文同页的正文收窄列为 intentional，不计容差）。
- `baseline.pptx`：同内容用"未加载 Skill"的默认模板重建（确定性），作为对照基线。
- `gain.json`：五维量化增益——模板贴合率（基线 % → 成品 %，+pp）、改版页数、需人工修正页数、数字溯源率、渲染完整性 + 人话总结 `overall_gain_note`。真实夹具实测贴合率 36%→96%（+60pp）、0 页人工修正、数字 4/4 溯源。

### 4.10 执行预算协议

SKILL.md 置顶预算守则：64 请求/900s 预算、48 请求/700s 熔断、第 1 次响应抄录 output_contract 键 + 发起唯一一次管线调用、第 2 次响应确认 result 骨架、剩余不足时交付现状；`--deadline-seconds` 内置守卫（预留 180s，紧时跳过 PNG/基线构建仍保证 result.json 落盘），`budget` 字段留痕实际耗时。

### 4.11 object 级迁移（B1）

触发：起始稿页含原生图表/组合/连接线/OLE 或 ≥3 张图（content_inventory 的 `complex_objects`）。做法：在真实版式页上填充标题/正文占位符后，把这页的**非占位符内容对象**以 XML 子树确定性克隆过来——每个 `r:embed/r:link/r:id` 都解析到源 slide 关系：外部链（超链接）重建外部关系；内部部件**递归克隆整个 part 树**（图片/媒体、chart→style/colors/themeOverride/xlsx 工作簿、OLE 二进制），partname 按族模板确定性分配、按 partname 去重防环，XML 类部件的 blob 内 r: 引用按 old→new 映射回写；SmartArt（dgm/diagram*）与占位符整体跳过并披露。挂载前两遍处理：所有新 cNvPr 按顺序重编号（含缩放组自身），再重写 stCxn/endCxn 到新 id、指向未克隆形状的连接线整体剔除。4:3→16:9 时包一个等比缩放组（min 比率 + 居中 letterbox）。单对象失败只跳该对象、不崩整页；失败整页回退常规搬图。成品经 `audit_cloned_objects` 逐页审计（悬空 r: 引用、cNvPr 重复、chart 内部引用），结论入 `object_audit.json` 与 result.json 的 `object_migration`。

### 4.12 stencil 分流（B2）

部分真实学术模板的设计不在版式占位符里、而在模板内"示例幻灯片"的自由形状上。`analyze_stencil_layouts` 按"版式自身无 title/body 占位符声明 + 示例页 ≥2 个带文本非占位符形状"识别手工排版版式（绝不误伤常规模板：常规模板返回空集）。命中时：`slides.add_slide(layout)` 真实绑定该版式 → 删除 add_slide 实例化的 title/body 类占位符（保留 dt/ftr/sldNum 页 chrome）→ XML 克隆示例页形状树（图片等部件经 part 树克隆确定性复制进包、关系全部落页）→ 按字号排序置换文本（最大框收标题、次大框收要点，新 run 继承框的首个 rPr 保持设计字体/颜色，装饰文字原样保留）→ 备注写入。文本骨架不足只记录警告由管线追加文本框，绝不造字、绝不抛异常；失败回退常规路线并在 `degradations` 留痕。成品**不保留模板自带示例页**（克隆源按需引用模板文件本身），避免交付混入模板占位文案。

## 5. 评分对齐

- **实际效果（40）**：真实继承链 + 页脚/页码原生域 + 内容完整迁移 + 无变形图片 + CJK 正确渲染，以 PDF/PNG 逐页可见证据 + 可见文本审计支撑。
- **使用增益（25）**：一条命令端到端、离线运行、可复跑（确定性输出）、诚实降级（失败也落 result.json）；**与"无模板基线"的量化增益（gain.json）直接回答"有无对比、效果如何"**。
- **创新增益（15）**：页脚/页码原生域恢复、逐字数字门禁（四态）、theme 指纹、确定性 zip、溢出移备注、**逐页对账表 + 基线双份构建 + 字体替换/可见文本审计、object 级部件迁移（含 chart 工作簿保真）与手工模板 stencil 分流**。
- **可靠体验（10）**：76 项本地测试（12 基础 + 64 扩展）+ 真实模板渲染目检 + checklist + 预算守卫 + 交付保险（skeleton 先行/selfcheck 自检/degrade_chain 逐条可复核）。
- **生态贡献（10）**：MIT LICENSE、模块化 `slidefit` 包（12 模块）、六份 Markdown 文档、最小调用示例。
- **GitHub 公开链接（+5）**：`GITHUB_URL.txt` 两行（URL + `SKILL.md`），仓库公开可匿名访问。

## 6. 测试

- `tests/run_tests.py`：12 项基础（继承链、画幅、封面版式、图号、备注迁移、缺图、复跑一致性等）。
- `tests/run_tests_extended.py`：64 项（11 边界…同上；5 组证据轮…同上；2 组能力轮…同上；4 组保守路由+交付保险轮：图片受控重排、内容角色 stencil 禁入、模板内容页保留、SKEL 骨架 blocked、selfcheck 在位）。

## 7. 已知限制（如实声明）

- 原生图表/SmartArt/OLE/动画/组合形状的内部格式仅「保留并披露」，不保证保真；合并页上的原生图表不迁移。
- 折行/溢出为静态估算，不替代 Office 像素级渲染；受限渲染器的行宽与 Office 有差异。
- 主题字体名不证明已安装；字体替换风险在渲染后如实记录，不谎报通过。
- 科学结论正误不在本 Skill 判定范围内，数字溯源只保证「不改写」而非「结论正确」。
