# 学术 PPT 生成与编辑 Skill —— 提交说明

## 好任务

科研人员需要反复把同一份论文/材料「翻译」成幻灯片：组会、开题、答辩、评审、基金。
这个场景的真实难点不在复制段落，而在**取舍与重排、局部修改不伤母版、证据可追溯、
导出后版式不塌**。现有 AI Agent 的典型失败集中在：整段塞入页面、关键数字按印象取整、
图注与图不对应、改一页顺手改坏母版和后续所有页、导出 PDF 后字体替换/文字溢出/图片被裁、
多轮迭代后无法回到上一版。

本作品针对「**已有 PPT 的精确局部编辑**」与「**从材料按模板生成可编辑 PPT**」两类任务，
给出一个可被 Agent 调用、零第三方依赖、可复跑的 Skill。它把最容易失分的点——编数字、
画假图、改坏母版、不查渲染——在**脚本层**变成可失败的校验门，而不是只靠提示词约束。

## 好作品

**交付物**：`SKILL.md`（编排指令）+ `references/`（纪律/语法/受众/异常/映射文档）+
`scripts/deck.py`、`scripts/decklib.py`（确定性工具，仅 Python 标准库 + soffice/pdftoppm/pdftotext）。

**内容纪律（写进 SKILL.md + references/，由工具硬校验）**：

1. **一页一主张，主张即标题**：拒绝「结果/方法」类话题标签，标题必须是可证伪的结论句；
   `build` 输出 `claim_titles` 校验，标签标题/过短标题自动告警。
2. **数字逐字溯源**：每个数字保留原文有效位数、禁止取整；找不到出处的数字写 `not reported`。
   `verify --source` 把页上每个数字与原文语料逐字比对，未命中报 `ungrounded_number` 并 exit 1
   （而非仅告警）。
3. **图表三态**：有数据表→原生图表重绘；照片/示意图/无数据→`figure` 占位 `cite-original`；
   不可读→占位 + uncertainty。**绝不画「近似像论文」的假曲线。**
4. **每页证据页脚**：每页底部自动写入 `slide N/M · Fig.N · §X.Y`，数字/主张可在几秒内被核对。

**工程能力（OOXML 部件级）**：

- **写白名单**：只写 slide / notesSlide / media / 关系 / `[Content_Types]`，绝不改写
  slideMaster / slideLayout / theme / notesMaster；保存后重开校验。
- **局部编辑**：改标题/正文（保留 run 样式）、原位换图（contain 等比适配）、插图片/原生表格、
  增删页、调页序、写备注；带受保护 token 守卫（数字/图号/表号增删告警）。
- **原生可编辑图表**：`c:chart` 柱状/折线 + 内嵌 Excel 数据表，cache 与 workbook 自动一致性审计。
- **diff 与不变量**：逐部件/逐页/逐形状字节级 diff；受保护部件哈希证明「母版未动」；输出确定性
  （同输入两次运行字节一致）。
- **渲染与校验**：soffice→PDF→pdftoppm→PNG + pdftotext -bbox 越界检查；无渲染文本高度估算
  （CJK/西文分宽）+ 每页字符量上限；无渲染器诚实降级。
- **可失败的 verify 门**：数字溯源、主张标题、证据完整性、溢出、页容量、母版未动六项，任一不过
  exit 1；`selftest` 注入缺陷断言「门」真的能检出，而非橡皮图章。
- **result.json**：原样保留 case_id 与全部 output_contract 字段（dict/list/schema 三形态），
  未产出字段补 null 并披露。

**调用方式**：`deck.py inspect|build|edit|diff|render|estimate|verify|selftest|finalize`。

**适用条件**：任务提供 PPTX/POTX（含母版+版式）与科研材料（PDF/文本/数据/图件）。**不适用**：
纯位图幻灯片矢量化、数据可视化算法本身、论文精读与文献综述。

## 好效果

**本地自测（synthetic fixture，非官方案例）**：仓库自带 `fixtures/`（合成论文约 60 个数字、
4 图 2 表、16:9 母版模板、output_contract 契约），`scripts/selftest.py` 一条命令复跑：

- 合格链 build → verify → render 全绿（8 页、0 溢出、0 页过密、数字全部溯源、证据页脚齐全）；
- 注入缺陷 3/3 全部被 `verify` 检出（编造数字 `99.9`、话题标签标题「结果」、证据缺 file/locator）。

**结构性增益（`scripts/gain_check.py`，诚实声明）**：同一合成论文上，本 Skill 产出 8 页
（页数约束 6–10 内、0 个不可溯源数字、0 母版违例）；确定性「按段落整段搬运」代理产出 17 页
（超约束 7 页）。唯一有区分度的可测指标是 `slides_over_constraint`（0 vs 17）。**未主张**：
页面质量提升、返工轮次减少、真实 base-agent 对照、官方评分——这些以平台在 3 个固定案例上的
对照测评为准，本提交不附带自造对照、正式案例答案或分数。

**真实运行证据（非平台评测）**：见 `references/measured-gain.md` 与仓库提交历史；核心机制
（幂等、母版不变量、数字溯源、渲染核验、契约保留）均可在本地复跑验证。

**不做的事**：不编造数据、不伪造渲染、不把位图猜成数值；材料缺失/无法判断/运行失败分别记录在
`uncertainty` 与 `result.json`。
