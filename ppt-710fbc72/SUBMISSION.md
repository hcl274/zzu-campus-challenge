# SUBMISSION — 学术 PPT 模板与格式适配 Skill

## 好任务

学术汇报里「套模板」是高频刚需，但常见 Agent 的做法是"把论文整段粘进默认模板"或"截一张模板背景图垫底"：母版与版式没有真正继承，占位符是假装的；文本框溢出后靠把字号压到不可读来硬塞；图表被拉伸变形、图号与正文错位；只修了封面和前几页，其余仍是旧模板；导出 PDF 字体被替换、图片丢失。结果是"看起来像 PPT"，却无法进入真实科研流程，也不能被复核。

本作品解决的核心问题是：**把"模板真实套用"变成可检验的 OOXML 事实与被量化的增益，而不是视觉错觉**——在真实继承目标母版/版式/主题的前提下，把论文主线、页结构、图表引用、讲解逻辑、模板约束、导出渲染六类要素稳定迁移，并留下逐页可复核的证据与"基础 Agent vs 本 Skill"的数值对比。

## 好作品

一个离线、确定性的 `source-bound-slide-template` Skill，**一条命令**完成「读模板 → 读内容 → 版式匹配 → 真实继承重建 → OOXML 校验 → 内容一致性+数字门禁 → 逐页格式对账 → 无模板基线量化增益 → PDF/PNG 渲染 → result.json（先骨架后成品）」。附执行协议（64 请求/900 s，48 请求/700 s 熔断、骨架先行、`--deadline-seconds` 守护）。

- **怎么用**：`python3 -m slidefit.run --input /input --task /input/task.md --work /app/work --out /app/output --deadline-seconds 800`。自动发现模板/论文/起始稿，也可显式传 `--template/--paper/--deck`；模板/起始稿归类只看文件名并按优先级判定（`*.potx` → `template.*` 精确 → 前缀 → 含子串兜底），路径中的 "template" 子串不会造成误归类。
- **真实继承**：用 `slides.add_slide(layout)` 在目标模板真实版式上建页，填真实占位符（标题/副标题/正文），图片/表格作为原生对象等比放置；恢复页脚/日期与 **native 页码**（`a:fld type="slidenum"`，随页序自动更新）；正文+图表并存时正文收窄、图表置右，避免重叠。
- **OOXML 级验证**：逐页核查 `slide→slideLayout→slideMaster→theme` 关系链、占位符 type/idx 声明、媒体关系、theme 指纹，写入 `verification.json`——不以截图冒充继承。
- **内容保真 + 数字门禁**：图号/数值+单位迁移核对；输出中每个数字必须**逐字**出现在来源文本，门禁（pass / warn_not_found / skipped_no_evidence），防"顺手四舍五入"。
- **逐页对账 + 量化增益**：`audit_evidence.json` 逐页列 format_fit 表（主题字体/占位符几何/图片宽高比：模板值→实际值→是否一致）、继承链、effective_level；同内容用默认模板重建**对照基线稿（放 `/app/work`，不进交付目录）**，`gain.json` 给出五维增益（贴合率基线→成品、改版页数、需人工修正页数、数字溯源率、渲染完整性）。
- **输出卫生（硬断言）**：`/app/output` 只允许**一个** pptx（`presentation.pptx`）；出现多余 pptx 一律移除并写入 `uncertainty`——防止评分方误取字母序在前的对照稿。
- **交付保险**：run 启动即落 `result.json` 骨架（`case_id` + `output_contract` 全键类型占位），管线任何一步失败/崩溃都留下可核验的 `failed/in_progress` 记录而非空目录。
- **输入输出**：输入目标模板 + 论文/起始稿 + `case.json`（`output_contract`）；输出可编辑 `presentation.pptx` + `presentation.pdf` + `slide-*.png` + `result.json`（镜像全部 `output_contract` 字段，类型保持、未映射字段诚实占位并列入 `uncertainty`）。
- **适用条件**：目标模板含至少一个母版与版式（`.pptx/.potx`）；论文/起始稿内容可读；不重算统计、不重绘原始图表（如实声明）。

## 好效果

本地真实夹具测量（中文汇报 + 自定义主题模板"Cambria/微软雅黑"，`tests/run_tests.py` 12 项 + `tests/run_tests_extended.py` 58 项全过；数字为 `gain.json`/`audit_evidence.json` 实读值，合成夹具，非官方案例）：

| 指标 | 基础 Agent（无模板基线重建） | 本 Skill | 增益 |
|---|---|---|---|
| 模板贴合率（format_fit 匹配占比） | 67.74% | 96.77% | **+29.03 pp** |
| 改版页数（相对基线格式变化） | 0/5 | 5/5 | 全部页真实换版 |
| 需人工修正页数 | — | 0 | 全自动 |
| 数字逐字溯源 | — | 2/2（100%） | 门禁通过 |
| 输出 pptx 个数 | — | 1（presentation.pptx） | 基线稿在 /app/work |

- **继承可证明**：`verification.json.ok=true`，slide→layout→master→theme 关系与占位符逐页通过；theme 指纹模板=成品；native 页码/页脚/日期真实恢复（渲染 PDF 逐页可见）。
- **内容一致**：图号、`12.9 kΩ` 等数值单位迁移前后零缺失、逐字可溯源；演讲备注逐条保留。
- **渲染一致**：LibreOffice 逐页 PNG 目检确认 CJK 无方块、图文分区无重叠、页脚/日期/页码位置正确；4:3 起始稿→16:9 模板后页面尺寸来自目标模板。
- **输出卫生**：交付目录只有 `presentation.pptx` 一个 pptx（对照基线稿在 `/app/work/baseline.pptx`，只把五维 diff 写进 `gain.json`）——对标 83 分方案的"输出目录单 pptx"纪律，防止评分方取错文件。
- **交付保险**：`result.json` 先骨架后成品；模板缺失→`failed` 写明原因；管线异常→CLI 兜底把错误写入 result.json（实测 corrupt 模板输入后 result.json 保留 case_id 与 in_progress 骨架，不出现"只有 traceback、没有交付物"）。
- **可复跑**：同一输入重复运行产出字节一致的交付物（确定性 zip）。
- **对照方式**：平台以「基础 Agent vs 加载本 Skill 的 Agent」同输入对照评分；本 Skill 把对照做成产物的一部分（`baseline.pptx` + `gain.json`），增益可被第三方复核。
