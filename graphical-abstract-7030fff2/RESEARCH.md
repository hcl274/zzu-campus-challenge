# 研究记录与设计说明（graphical-abstract-7030fff2）

## 1. GitHub 公开仓库检索结论（已复核）

用 GitHub 代码/仓库搜索 API 与网页检索，覆盖 `graphical-abstract-7030fff2`、
`制作可编辑的科研图形摘要`、`graphical abstract generation`、`graphical abstract SKILL.md`、
`paper to graphical abstract`、`scientific visual abstract`、`editable graphical abstract SVG`
等关键词。

### 1.1 同题参赛作品（均无 LICENSE，仅借鉴思路，不复制代码）

发现十余个针对本题的公开参赛仓库（如 `hehekevin/boerproduct`、`wpz-0/graphical-abstract-skill`、
`ZhiangzhangTH/bohrium-nine-challenges` 的 `Challenge_05`、`CFZWzsc/bohr-p4-graphical-abstract-7030fff2`、
`tjyyy3/bohrium-contest-skills`、`sprw-li/graphical-abstract-skill` 等）。它们共同点：
- 「LLM 定科学内容（写 spec/证据表）、确定性脚本定版式与导出」；
- 来源逐字锚定 + 数字严格回查（`--strict-numbers` 式硬闸）；
- 机械预检读真实文件（SVG `<text>` 计数、PNG DPI/IEND、PDF `%%EOF`）；
- 箭头语义显式区分相关与因果；源保真编辑 diff（`removed` 非空即失败）；
- 四级诚实状态，失败也交付 partial。

**结论**：本题公开解法较多，且均无开源许可证（默认保留版权），本实现独立编写，未复用其代码。

### 1.2 成熟通用项目（可借鉴方法论，非本题答案）

| 仓库 | 许可证 | 要点 |
|---|---|---|
| `ResearAI/AutoFigure-Edit` | MIT | 方法文本→可编辑 SVG + 内置编辑器；视觉质量高，但逐元素证据溯源弱 |
| `Enderfga/Agent2Figure` | MIT | 坐标无关 FigureSpec + 确定性几何编译器 + SVG 审计 + 证据接地，与本题评分点高度同构 |
| `sidiangongyuan/paper-figure-to-figma` | MIT | 论文图→可编辑 Figma/PPTX，目标是复刻已有图而非从证据提炼摘要 |
| `datawhalechina/happy-figure` | CC-BY-NC-SA | 结构化 prompt 驱动图像模型，输出以位图为主，不满足对象级可编辑 |

## 2. 设计决策（对应评分维度）

| 维度 | 本实现的做法 |
|---|---|
| 实际效果（40） | 四要素单页摘要 + 机制图/数据图 + 可编辑 SVG；实体/关系/数字全部带来源；`result.json` 回填 `output_contract` |
| 使用增益（25） | 语义抽取由模型完成、几何/图表/导出由确定性代码完成，同输入稳定复现，减少重绘返工 |
| 创新增益（15） | 关系类型化→箭头语义自动映射（相关不画因果箭头）；数字 token 严格回证；5 种版式模板 |
| 可靠体验（10） | 渲染回退链 + 字体/溢出/出版字号检查 + 失败也交付 partial + `--selfcheck` |
| 生态贡献（10） | SKILL.md 完整工作流 + spec schema + 最小示例 + 限制；`src/` 可复用；公开仓库 |

## 3. 关键取舍

- **纯标准库优先**：SVG 用手写字符串 + ElementTree，不依赖 lxml/cairosvg，降低评测环境依赖风险。
- **箭头用显式多边形而非 marker**：保证 LibreOffice 导入可靠。
- **图表几何与版式全部确定性**：同一 `spec.json` 逐字节复现；文字宽度用 CJK/拉丁启发式估算，极端情况用 `edits` 微调。
- **出版尺寸**：画布 1600×900 px @300 dpi ≈ 13.5×7.6 cm，SVG 根用物理尺寸（mm），字号按 ≥5–6 pt 印刷可读设计。
- **不预生成官方案例答案**：官方 3 个固定案例由平台运行时提供，本仓库只有自建非正式测试材料。

## 4. 已知局限

- 无 cairosvg/rsvg/inkscape 时走 LibreOffice→poppler/gs；仍失败用 matplotlib 回退并如实记录。
- 文本材料才可逐字回证；二进制 PDF 由 Agent 解析，runner 如实登记。
- 布局是确定性近似，复杂拓扑需 `edits` 微调。

## 5. 二次深读吸收的方法（第二轮迭代，只学思路、独立重实现）

对三份同题答案（`hehekevin/boerproduct`、`ZhiangzhangTH/bohrium-nine-challenges` 的 Challenge_05、`wpz-0/graphical-abstract-skill`）逐文件深读后，吸收以下机制并重写为本仓库代码：

| 来源 | 吸收的机制 | 本仓库落点 |
|---|---|---|
| ZhiangzhangTH | spec 归一化后 sha256 锁输入、二次渲染字节级一致 | `runner.py` 的 `spec_sha256` + `non_deterministic_render` 自检，SVG 根 `data-spec-hash` |
| ZhiangzhangTH | 只读磁盘二进制的机械预检：PNG 逐块到 IEND、`pHYs`→DPI；PDF `%PDF`/尾部 `%%EOF`/`/MediaBox`/字体嵌入/文本算子 | `export.py` 的 `verify_png`/`verify_pdf`（纯标准库 zlib/struct，PDF 含解压流扫描） |
| ZhiangzhangTH | 「退出码/status 必须消费同一谓词」+ 关键证据缺省不得通过 | `runner.py` status 由同一 `all_issues` 派生；`output_contract` 无法映射的键进 `unfilled_output_contract` |
| boerproduct | 顶层兜底：任何异常也写出合法 result.json；骨架先行 | `runner.py` 的 `emergency_result` + 渲染前安全草稿 |
| boerproduct | 预算熔断点前置（48/700 收尾、64/900 硬上限） | `SKILL.md` 第 1 节 |
| wpz-0 | 更精细的每字符宽度表 + CJK 逐字/拉丁按词换行 | `layout.py` 的 `char_w`/`wrap`（修复 `NaCl`→`NaC`+`l` 断词） |
| wpz-0 | 追不到的数字要在图面可见，而非只在 JSON | `svg.py` 页脚「⚠ 数字未逐字回证」+ `data-spec-hash` |
| 三份共同 | 内容与布局分离、`<text>` 保可编辑、分层稳定 id、来源逐字锚定 | 本仓库既有设计（首轮已实现，本轮补强确定性锁与二进制校验） |

## 6. 本轮发现的自身缺陷并修正

1. `comparison` 模板生成了 8 个矩形（两臂×四要素）但 spec 只有单套四要素，第二臂矩形从未使用 → 右半页空白。**移除该模板**（spec schema 无法机械拆双臂），对照场景交由 `center`/`staged` 承担。
2. 面板等高分配导致含图表的结果面板溢出 → 改为内容自适应高度，且画布高度不足时自动加高（≤2600 px），不再静默溢出。
3. 关系标签与实体盒重叠 → 标签沿边法向偏移 + 白底 halo。
4. `fonts_embedded` 只认 `/FontFile2|3` 误判 LibreOffice 的 Type1 嵌入 → 改为覆盖 `/FontFile`/`FontFile2`/`FontFile3`。
