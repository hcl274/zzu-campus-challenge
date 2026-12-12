# graphical-abstract-7030fff2 · Skill 详细说明与迭代记录

> 本文件记录该 Skill 的完整设计说明，以及历次迭代中**发现的问题**与**更新的内容**。
> 面向维护者与评审；操作性的使用说明见 `README.md`，Skill 本体见 `submission/SKILL.md`。

---

## 一、Skill 概述

把一个真实科研材料（论文 PDF / 摘要 / 图表 / 案例描述）压缩为一页**「研究问题 → 方法 → 核心结果 → 结论」**的科研图形摘要，交付：

- **可编辑 SVG**（文字是真 `<text>`、分层、稳定 id、`data-*` 溯源属性、无位图嵌入）；
- **真实渲染 PNG / PDF**（导出证据记录实际渲染器与二进制校验结果）；
- **来源/数字可核验的审计链**（provenance.json、source_check.json、result.json）。

核心分工（全仓库一致的原则）：

- **推理 Agent 负责语义**：读材料，抽取四要素、实体、关系、数字、结论与逐字来源，写成 `spec.json`；
- **确定性脚本负责几何与导出**：版式、图表、SVG、PNG/PDF、所有机械校验都由脚本完成，同一 `spec.json` 必然得到逐字节一致的 SVG。

脚本从不臆造科学内容；材料里没有的数字/实体/关系，Agent 不得补造，脚本也会拦。

## 二、模块架构（`submission/src/`）

| 模块 | 职责 |
|---|---|
| `model.py` | 关系类型→箭头语义映射（相关/关联绝不画实线因果箭头）、色盲安全调色板 + 灰度值、hatch/线型双编码、字号/画布默认值、4 种版式名 |
| `extract.py` | spec 归一化 + 结构检查（缺四要素/缺来源/缺单位/缺基准/缺数值/悬空关系/歧义实体/因果夸大） + 数字 token 抽取 |
| `layout.py` | 4 种版式（flow/center/staged/panel）、CJK 按字/拉丁按词换行、每字符宽度表、内容自适应面板高度 + 画布自动加高、机制图实体/边布局 |
| `svg.py` | 分层可编辑 SVG 生成、柱/折线/散点图、hatch 图案双编码、显式多边形箭头、源保真编辑（set_label/recolor/move）+ diff |
| `validate.py` | 文字密度/面板溢出/出版字号/实体溢出/不透明画布/灰度调色板/分层/位图嵌入 检查 |
| `export.py` | SVG→PNG/PDF 渲染回退链（cairosvg→rsvg→inkscape→LibreOffice+poppler/gs→matplotlib）+ 逐块二进制校验 |
| `runner.py` | 编排入口：来源/数字逐字回证、`output_contract` 回填、确定性锁、顶层兜底、`--selfcheck` |

## 三、数据流

```
case.json + task.md + 材料  ──Agent──▶  spec.json（科学内容 + 逐字来源）
                                          │
spec.json ──runner.py─────────────────────┤
   ├─ extract.normalize_spec       归一化 + 结构检查
   ├─ read_materials + 逐字回证    source_check / number_check
   ├─ layout.layout_abstract      场景几何（内容自适应 + 自动加高）
   ├─ validate.check_scene/svg     版面 / SVG 检查
   ├─ svg.generate_svg            可编辑 SVG（data-spec-hash）
   ├─ export.render_png/pdf       真实渲染 + 二进制校验
   ├─ svg.apply_edits             可选源保真编辑 + diff
   └─ 装配 result.json + provenance.json + source_check.json + preflight.json
```

## 四、spec.json schema（要点）

- `title` / `layout`（flow|center|staged|panel）/ `canvas{width,height,dpi}` / 可选 `style`。
- `question` / `method{steps[]}` / `results{findings[], charts[]}` / `conclusion{text,qualification}` 四要素，各带 `sources[{quote, locator}]`。
- `entities[{id,label,role,sources}]` + `relations[{id,source,target,kind,label,sources}]`。
- `findings[]` 每项可带 `value/unit/baseline`；`charts[]` 每项带 `kind(bar|line|points)/categories/series[{values,unit,error}]`。
- `edits[]` 可选：`set_label / recolor / move`。

**关系类型**（`model.RELATION_KINDS`）：`causes/promotes`→实线箭头；`inhibits`→T 形抑制；`transforms`→实线箭头；`regulates`→空心箭头（方向未明）；`sequence`→细箭头；`correlates/associates`→**虚线无箭头（非因果）**；`contains/member/binds`→无向线。页脚图例说明全部语义。

## 五、机械校验清单（脚本强制）

1. **四要素覆盖**：问题/方法/结果/结论缺一 → `missing_*`。
2. **来源逐字锚定**：每个 `sources[].quote` 必须在材料中逐字命中（空白归一 + 连字/连字符/全半角归一）；文本材料下未命中 → `unanchored_source`（warning → partial）。
3. **数字逐字回证**：图面每个数字 token 必须在材料命中；文本材料下未命中 → `unanchored_number`（warning → partial），并在 SVG 页脚列出。
4. **因果 vs 相关**：`correlates/associates` 标签含因果词（导致/促进/驱动/上调…）→ `causal_overstatement`。
5. **单位/基准/数值**：有数值必带单位；有基准无数值 → `missing_value`；`center` 下发现缺比较基准 → `unclear_baseline`。
6. **确定性**：spec sha256 写入 SVG 根 `data-spec-hash`；同一 spec 二次渲染逐字节一致，否则 `non_deterministic_render`。
7. **真实文件**：PNG 逐块到 IEND、`pHYs`→DPI、宽高；PDF `%PDF`/尾部 `%%EOF`/`/MediaBox`/字体嵌入（`/FontFile`/`FontFile2`/`FontFile3`）/文本算子（含 zlib 解压流）。
8. **不透明画布**：必须存在全画布不透明背景矩形（`opaque_canvas`），防审阅端黑底。
9. **灰度双编码**：柱状图叠加 hatch 图案、折线加 dash，不依赖颜色单通道；调色板灰度 ΔL 以单条 info 提示。
10. **契约缺省即失败**：`output_contract` 每个键回填，无法映射记 `unfilled_output_contract`。
11. **诚实状态**：`success`（无 error/warning）/`partial`（有 warning）/`failed`（无实质内容）；任何异常经 `emergency_result` 也写出合法 result.json。

## 六、渲染回退链

PNG：`cairosvg → rsvg-convert → inkscape → LibreOffice+pdftoppm/gs → matplotlib(预览)`；
PDF：`cairosvg → rsvg-convert → LibreOffice → matplotlib(矢量)`。
每级失败记录原因并降级；最终用 `result.json.exports` 记录实际渲染器 + 二进制校验结果。本沙箱实测走 `libreoffice → pdftoppm`（PNG）与 `libreoffice`（PDF），中文正常。

---

## 七、迭代记录（发现的问题 → 更新的内容）

### 迭代 0 · 初始实现

- 读题（Harbor 契约：`/input/case.json`、`/app/work`、`/app/output`、`result.json` 含 case_id + output_contract；预算 64 请求/900s/16k token；资源上限 50 文件/500KB/2MB/无符号链接）。
- 搭好 7 模块管线 + 4 类初始测试（flow/center/edit）。
- 自建非正式测试材料（明确标注，不冒充官方案例）。

### 迭代 1 · 首轮调试（修复的缺陷）

| 发现的问题 | 更新 |
|---|---|
| SVG 非法 XML（`_rect` 的 `stroke-width` 后缺空格），LibreOffice 无法载入 | 修复属性拼接 |
| hatch overlay 产生重复 `fill` 属性 | 移除 hatch（第 3 轮重新正确实现） |
| matplotlib 回退用 DejaVu，缺 CJK 字形（豆腐块） | 设 `font.sans-serif = Noto Sans CJK SC` |
| PNG 尺寸错误（5004×2816）因 SVG 根用无单位 `width=1600` | SVG 根改用物理尺寸（`W/dpi*25.4` mm） |
| Y 轴出现 13.33 之类分数刻度 | 增加 `_nice_ticks`（1/2/5×10ⁿ） |
| 出版字号过小（13px≈3pt 不可读） | 提高字号并修正 `small_font_at_print`（按 72/dpi 折算，5pt 警告/6pt 提示） |
| "18 %" 百分号前多空格 | 单位 `%°/‰℃°C` 不空格 |
| 数字回证把整句当单个数字，误报 | `collect_numbers` 改为抽取数字 token |
| `layer-title` 缺失告警 | 标题包进 `<g id="layer-title">` |
| info 级也判 partial，过严 | status 仅由 error/warning 派生 |

### 迭代 2 · 首轮 GitHub 深读后吸收 + 修正

深读 `hehekevin/boerproduct`、`ZhiangzhangTH/bohrium-nine-challenges`(Challenge_05)、`wpz-0/graphical-abstract-skill`（均无 LICENSE，只学机制、独立重写）。

| 吸收/修正 | 更新 |
|---|---|
| 确定性锁 | spec sha256 写入 SVG/provenance/result；二次渲染字节级自检 `non_deterministic_render` |
| 只读磁盘二进制 | PNG 逐块 IEND/`pHYs`→DPI；PDF `%%EOF`/MediaBox/字体嵌入/文本算子（含 zlib 解压流） |
| 顶层兜底 | `emergency_result` + 渲染前安全草稿，任何异常也写合法 result.json |
| 预算熔断前置 | SKILL.md 写 48 请求/700s 收尾、64/900 硬上限 |
| 按词换行 | 修 `NaCl`→`NaC`+`l` 断词；CJK 按字、拉丁按词；精细字宽表 |
| 未回证数字图面可见 | SVG 页脚「⚠ 数字未逐字回证」 |
| **移除 comparison 模板** | 该模板生成 8 矩形（双臂×四要素）但 spec 只有单套四要素，第二臂矩形从未使用→右半页空白。对照场景交 `center`/`staged` |
| 面板内容自适应 + 画布自动加高 | 按内容分配面板高度；不足时自动加高（≤2600px），不再静默溢出 |
| 关系标签与盒重叠 | 标签沿边法向偏移 + 白底 halo |
| `fonts_embedded` 误判 | 补 `/FontFile`（Type1），此前只认 FontFile2/3 |

测试矩阵扩到 6 例（flow/center_longtext/center_drug/staged/panel/edit）。

### 迭代 3 · 第二轮深读 28 仓库 + 真实材料（本轮）

再检索并深读 28 个此前未覆盖的同题仓库，落地以下更新：

| 吸收/修正 | 更新 |
|---|---|
| 灰度双编码（wpz-0/多个仓库一致强调「颜色不得是唯一通道」） | 重新加回柱状图 hatch 图案 + 折线 dash（正确实现，规避第 1 轮的重复 fill bug）；图例同步加 hatch 色块 |
| opaque_canvas（hdciabichb） | `check_svg` 校验全画布不透明背景矩形 |
| 排印归一化（hua0317/hdciabichb） | `_norm` 增加连字 ﬁ/ﬂ/ﬀ/ﬃ/ﬄ、软连字符、不间断空格、非断连字符归一 |
| 灰度调色板检查（Xiasts WCAG ΔL） | 计算调色板相对亮度 ΔL，收敛为单条 info（避免 14 条噪声） |
| **负例测试暴露的缺陷** | 新增 `spec_negative.json` 后实测：**来源未命中不影响 status**（source_check 与 status 谓词脱节）。修复：文本材料下未回证的来源/数字转为 `warning` → 正确降级 `partial` |
| 真实已发表论文材料 | 新增 `material_real.txt` + `spec_real.json`（Le 2015, NEJM, DOI 10.1056/NEJMoa1500596；PubMed 逐字摘要）：10 数字、16 来源全部逐字回证，`success` |

测试矩阵扩到 8 例（+negative +real）。

## 八、测试矩阵（8 例，全部机械断言）

| 用例 | 状态 | 验证点 |
|---|---|---|
| flow_signal | success | 通路 + 柱状图 + 逐字回证 |
| center_longtext | partial（预期） | 缺关键数值 `missing_value` 正确降级 |
| center_drug | success | 双条件对照（双实体+中心图表） |
| staged | success | 纵向四栏 + 自适应高度 |
| panel | success | 2×2 网格 |
| edit | success | 源保真编辑 diff `removed=[]` |
| negative | partial（预期） | 伪造来源被 `unanchored_source` 拦截 |
| real | success | 真实 NEJM 摘要，10 数字/16 来源全回证 |

## 九、已知局限与后续可做（未实现，如实记录）

- 文字宽度仍用启发式字宽表；可用 matplotlib FreeType `FT2Font` 测真实 advance（他仓 yourhoneypomelo-cell 做法），但会引入布局对 matplotlib 的依赖。
- 证据台账「ref-by-id」（Agent 只写事实 id、脚本展开逐字 quote，Alita/hua0317 做法）可进一步消除引文转写差异，属 spec schema 级改动。
- 未做边-文字碰撞检测（Xiasts fig_eye）、PDF 文本块重叠检测、PNG 边缘裁剪检测；这些是成品级几何自检，可作为下一轮。
- 未提供可编辑 PPTX 原生导出（LightFury333 做法），当前以 SVG 为唯一可编辑源。
- 无 cairosvg/rsvg/inkscape 环境时走 LibreOffice→poppler/gs；仍失败才 matplotlib 回退并如实记录。
