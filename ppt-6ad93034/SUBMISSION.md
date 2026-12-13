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

**交付物**：`SKILL.md`（编排指令，自包含）+ `references/`（纪律/语法/受众/异常/映射文档，
运行时不读、省预算）+ `scripts/deck.py`、`scripts/decklib.py`（确定性工具，仅 Python 标准库
+ soffice/pdftoppm/pdftotext）。

**v3 编排（prepare→写 outline→deliver 一条龙，模型侧核心 ≤10 次请求）**：

1. **prepare 一条命令出骨架**：材料语料（source.txt）+ 句子级证据候选 + 模板图 + 按 task
   页数要求排好页数/角色序的 auto-outline 草稿 + **result.json 骨架先落盘**——任何一步失败
   都保留骨架，partial 是有效交付。
2. **deliver 一条命令收尾**：build + 分层校验 + soffice 渲染 + result.json 组装一次完成；
   模型唯一智力产出是写 outline（就地逐页填 claim/bullets/notes/evidence）。
3. **预算熔断（硬规则）**：已用 ≥40 次请求或 ≥700 秒 → 立即对当前 outline 跑 deliver 并结束；
   修复循环只允许一轮（deliver exit 1 只修对应页、重跑最多一次）。

**内容纪律（写进 SKILL.md + references/，由工具分层校验）**：

1. **一页一主张，主张即标题**：拒绝「结果/方法」类话题标签，标题必须是可证伪的结论句；
   `title_missing` 为 fail，`generic_title`/`title_too_short` 为 warn。
2. **数字逐字溯源 + fail/warn 分层防误杀**：页上小数/百分数/带单位整数在全语料
   （paper + task.md + case.json，含去空白变体、`.85↔0.85↔85%` 等价）都找不到 → fail
   （`fabricated_number`）；与语料 1% 取整等价（`rounded_number`）、未绑定本页 quote
   （`number_not_bound`）、语料抽取不完整（`number_unverifiable`）→ **warn，不要求修复、
   不删数字**；裸整数/年份/图号不查。v2 的经验（见「好效果」）表明「未命中即 fail」会误杀
   正常表述，v3 据此分层。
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
- **渲染与校验**：soffice→PDF→pdftoppm→PNG + pdftotext -bbox 越界检查（`rendered_overflow` 为 fail）；
  无渲染文本高度估算（CJK/西文分宽）+ 每页字符量上限；无渲染器诚实降级（uncertainty 记
  `render_failed`，estimate 版式检查照常交付）。
- **分层 verify 门**：fail 只留给 `fabricated_number`/溢出/页过密/缺标题/母版被改/渲染越界；
  内容类一律 warn；`selftest` 注入缺陷断言「门」真的能检出，而非橡皮图章。
- **result.json 契约语义映射**：对 output_contract 字段 fold 归一后按语义注册表填入计算值
  （case_id/status/pptx/pdf/png/slides/checks/…），按契约默认值/JSON-Schema 强转类型，
  未命中的字段补 null 并披露到 exceptions——模型零手工组 JSON。

**调用方式**：`deck.py inspect|prepare|deliver|build|edit|diff|render|estimate|verify|selftest|finalize`。

**synthetic fixture 自测**：`fixtures/`（模板 + 合成论文 + 图件 + 契约 + 参考 outline）+
`scripts/selftest.py`（good 链全绿 + 缺陷注入全检出）+ `scripts/gain_check.py`（相对朴素代理的
结构差值），一条命令复跑。

**适用条件**：任务提供 PPTX/POTX（含母版+版式）与科研材料（PDF/文本/数据/图件）。**不适用**：
纯位图幻灯片矢量化、数据可视化算法本身、论文精读与文献综述。

## 好效果

**版本沿革（如实记录，官方分数以平台评测为准）**：

| 版本 | 官方得分 | 口径 |
|---|---|---|
| v1 | **75.0** | 平台实测（历史记录） |
| v2（强纪律版） | **65.67** | 平台实测：把「页上数字未命中语料即 fail」的严格数字门收紧后，得分反降——说明过严的 fail 会误杀正常表述（如 PDF 抽取不完整、未绑定本页 quote、取整等价），v2 的教训是 v3 分层校验的直接动机 |
| v3（本版） | **不预告** | 重构为「省预算一条龙 + fail/warn 分层校验」；官方分数以平台评测为准，本提交不预告、不预估 |

**v3 本地证据（synthetic fixture，非官方案例，可复跑）**：

- `python3 scripts/selftest.py`（exit 0）：4 阶段全绿——build_good / verify_good / render_good /
  defect_injection "**detected 4/4**"（注入 `fabricated_number`、`generic_title`、
  `source_incomplete`、`page_too_dense` 全部被分层校验检出，证明门不是橡皮图章）。
- 分层防误杀实证：fixture 合格链 verify `status=pass`，fail 0，warn 32（全部 `number_not_bound`）
  ——真实数字不误杀，绑定不完备只提示不阻断。
- `python3 scripts/gain_check.py`（exit 0）：同一合成论文上，本 Skill 产出 8 页（页数约束 6–10 内、
  0 个 fabricated 数字、0 母版违例）；确定性「按段落整段搬运」代理产出 17 页（超约束）。唯一有
  区分度的可测指标是 `slides_over_constraint`（0 vs 17），**不据此主张页面质量提升**。

**未主张**：页面质量提升、返工轮次减少、真实 base-agent 对照、任何官方/预估分数——这些以平台在
3 个固定案例上的对照测评为准，本提交不附带自造对照、正式案例答案或分数。

**真实运行证据（非平台评测）**：见 `references/measured-gain.md` 与仓库提交历史；核心机制
（幂等、母版不变量、分层数字溯源、渲染核验、契约保留、预算熔断）均可在本地复跑验证。

**不做的事**：不编造数据、不伪造渲染、不把位图猜成数值；材料缺失/无法判断/运行失败分别记录在
`uncertainty` 与 `result.json`。
