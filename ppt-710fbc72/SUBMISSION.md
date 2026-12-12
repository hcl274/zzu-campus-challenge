# SUBMISSION — 学术 PPT 模板与格式适配 Skill

## 好任务

学术汇报里「套模板」是高频刚需，但常见 Agent 的做法是"把论文整段粘进默认模板"或"截一张模板背景图垫底"：母版与版式没有真正继承，占位符是假装的；文本框溢出后靠把字号压到不可读来硬塞；图表被拉伸变形、图号与正文错位；只修了封面和前几页，其余仍是旧模板；导出 PDF 字体被替换、图片丢失。结果是"看起来像 PPT"，却无法进入真实科研流程，也不能被复核。

本作品解决的核心问题是：**把"模板真实套用"变成可检验的 OOXML 事实，而不是视觉错觉**——在真实继承目标母版/版式/主题的前提下，把论文主线、页结构、图表引用、讲解逻辑、模板约束、导出渲染六类要素稳定迁移，并留下逐页可复核的证据。

## 好作品

一个离线、确定性的 `source_bound_slide_template` Skill，一条命令完成「读模板 → 读内容 → 版式匹配 → 真实继承重建 → OOXML 校验 → 内容一致性 → PDF/PNG 渲染 → 偏差记录 → result.json」。

- **怎么用**：`python3 -m slidefit.run --input /input --task /input/task.md --work /app/work --out /app/output`。自动发现模板/论文/起始稿，也可显式传 `--template/--paper/--deck`。
- **真实继承**：用 `slides.add_slide(layout)` 在目标模板真实版式上建页，填真实占位符（标题/正文 idx），图片/表格作为原生对象等比放置；正文+图表并存时正文收窄、图表置右，避免重叠。
- **OOXML 级验证**：解包逐页核查 `slide→slideLayout→slideMaster→theme` 关系链、占位符 type/idx 声明、媒体关系完整性，结果写入 `verification.json`——不以截图冒充继承。
- **内容保真**：`consistency.py` 比对迁移前后图号、数值+单位、参考文献，缺失项列入 `uncertainty`。
- **输入输出**：输入目标模板 + 论文/起始稿 + `case.json`（`output_contract`）；输出可编辑 `presentation.pptx` + `presentation.pdf` + `slide-*.png` + `result.json`（镜像全部 `output_contract` 字段）+ 模板分析/页级证据映射/逐页偏差。
- **适用条件**：目标模板含至少一个母版与版式（`.pptx/.potx`）；论文/起始稿内容可读；不重算统计、不重绘原始图表。

## 好效果

- **继承可证明**：`verification.json.ok` 表示 5 张测试页全部通过 slide→layout→master→theme 关系与占位符核查；本地测试中 4:3 起始稿迁移到 16:9 模板后，`presentation.pptx` 页面尺寸、母版、版式、主题均来自目标模板。
- **内容一致**：本地测试的 3 个图号、`1.5 K`/`9 T`/`12.9 kΩ` 等数值单位在迁移前后零缺失；演讲备注逐条保留。
- **渲染一致**：LibreOffice 逐页 PNG 目检确认正文与图表分区无重叠、标题层级正确、导出页数与源页一致。
- **可复跑**：同一输入重复运行产出同构交付物（确定性）；失败时保留已完成 pptx 与原因，`result.json` 如实标 `partial/failed`。
- **对照**：平台以「基础 Agent vs 加载本 Skill 的 Agent」同输入对照评分；本 Skill 把继承校验、内容比对、渲染复核做成确定性代码，使增益可复核。
