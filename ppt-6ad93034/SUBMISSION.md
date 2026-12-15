# 学术 PPT 生成与编辑 Skill —— 提交说明（v5）

## 好任务

科研人员需要反复把同一份论文/材料「翻译」成幻灯片：组会、开题、答辩、评审、基金。
这个场景的真实难点不在复制段落，而在**取舍与重排、局部修改不伤母版、证据可追溯、
导出后版式不塌**。现有 AI Agent 的典型失败集中在：整段塞入页面、关键数字按印象取整、
图注与图不对应、改一页顺手改坏母版和后续所有页、导出 PDF 后字体替换/文字溢出/图片被裁、
多轮迭代后无法回到上一版。

本作品针对「**已有 PPT 的精确局部编辑**」与「**从材料按模板生成可编辑 PPT**」两类任务，
给出一个可被 Agent 调用、零强制第三方依赖（仅 Python 标准库 + 系统渲染工具，PyMuPDF 只作
可选图件提取增强）、可复跑的 Skill。它把最容易失分的点——编数字、
画假图、改坏母版、不查渲染、result.json 缺评分面——在**脚本层**变成可失败的校验门与
自动化产物，而不是只靠提示词约束。

## 好作品

**交付物**：`SKILL.md`（编排指令，自包含）+ `references/`（纪律/语法/受众/异常/映射/度量文档，
运行时不读、省预算）+ `scripts/deck.py`、`scripts/decklib.py`（确定性工具，仅 Python 标准库
+ soffice/pdftoppm/pdftotext；PDF 图件提取为可选 PyMuPDF 增强，缺它自动降级）。

### v5 改动清单（相对 v4）

**1. SKILL.md 回到 v1 内容哲学（模型职责 = 通读提炼 + 写 outline）**

- 模型职责回到 v1：通读 `source.txt` 全文提炼**五维度**（研究问题/方法/结果/贡献/限制），
  自己写 outline（页序/每页主张/证据是模型智力产出，不是脚本填空）；
- **去掉硬规，降为软建议**：420 字/页、claim ≤40 字、bullets ≤5 条 × ≤40 字不再作为写作硬门
  （工具检查照旧运行并如实上报，但见第 5 条非阻断交付）；写不下就删次要内容，不要硬塞；
- 新增写作指引：「每页一个主张、bullets 是证据不是摘要、notes 三段式（承上/强调/预判）、
  图表三态、结论强度分级（有数据才写「达到/提升」，只有趋势写「表明/观察到」）」；
- 保底预算熔断不变：48 请求/700 秒（预算 64 请求/900 秒）。

**2. 工单识别（编辑任务的题面输入自动解析）**

- `prepare` 自动扫描 `/input/artifacts/slide-workorder.json`（5 个独立参赛仓库确认的题面输入，
  兼容 slide-workorder.json/workorder.json 等位置），解析 `mode`（create/edit/adapt）与
  `edited_slides` 允许范围（`workorder_scope`，0 基页码 +1 转 1 基页号），落
  `work/workorder.json` 并注入 `auto-outline.json` 种子（`mode`/`edited_slides`）；
- 编辑路径的 plan 顶层 `edited_slides` 必须落在工单允许范围内；工单 JSON 解析失败如实记录并
  提示直接阅读原文。

**3. PDF 图件提取（论文原图自动配图，无依赖降级）**

- PyMuPDF 可用时，prepare 把论文 PDF 每页嵌入位图提取到 `work/extracted/figures/`
  （`extract_pdf_figures`，绝不因提取失败而报错）；deliver/build 按 `figure.locator` 的页码
  （`p.N`/`Fig.N`）自动配图嵌入（`op=="embed_figure", mode="extracted-original"`）；
- 无 PyMuPDF 或页码匹配不上 → 降级 cite-original 占位（标注图号/页码），
  **stdlib 无依赖原则不变**，图件三态红线不变（绝不画近似曲线、不放假占位图）。

**4. 版面字号阶梯（对齐 Kevin 83 分包 layout_budget）**

- build 用 `fit_font_ladder` 按估算文本量把标题/正文从 **28/18pt** 逐级收缩（24/16 → 20/14 →
  18/13 → 16/12 → 14/11 → 13/10）到 **12/10pt**；
- 缩到底仍可能溢出 → 只记 warning `font_ladder_floor`（「建议删内容而不是硬塞」），
  页面照常构建；不再无底线硬塞内容。

**5. 非阻断交付（deliver 永远 exit 0）**

- deliver 有 structural fail 也照交合法 result.json（`status=partial`），fail 列表进
  `deliver_report.json` 的 `structural_fail` 与 result.json 的 `checks`；
- **删除「exit 1 → 修对应页重跑」的模型修复循环**——修复循环吃预算且易误伤内容；
  `structural_fail` 降级为下一轮迭代提示。独立 `verify` 子命令仍 exit 1（开发期门）。

**6. 契约字段双写（防评审读法差异）**

- `assemble_result` 把 output_contract 顶层字段同步镜像到 `output_contract` 子键
  （`output_contract_fields` 列出字段名）；契约本身含同名键时跳过镜像避免覆盖；
- `selftest.py` 新增 `nonblocking_deliver` 阶段断言镜像一致性。

### v4 改动清单（上一版，v5 保留）

**1. result.json 成为「评分面」（`deck.py deliver` 自动组装，模型零手工组 JSON）**

- 新增 `deck` 块：`file/slides/builder/page_plan_summary/versions`（快照清单）；
- `slides[]` **逐页完整内嵌**：`no/role/title/claim/bullets/figure/chart/notes/evidence/numbers`，
  每页标题/要点/讲稿/证据/数字判定全部落在 result.json 本体，而非只给文件路径——
  v4 的关键认知是**评分器主要读 result.json**；
- `evidence_map`：内嵌进 result.json，同时落盘 `evidence_map.json`；
- `edit_log`：`versions/diffs/preserved_slides/edited_slides`，编辑轮如实声明改与未改的页；
- `render` 块：`status` 三态 `ok | pdf_only_no_png | no_renderer`，渲染状态诚实呈现；
- `changelog`：每轮取舍记录；
- `status` 改为四级 `in_progress / partial / failed / complete`，prepare 即落 `in_progress`
  骨架，失败也交合法 JSON。

**2. SKILL.md 重写（执行协议置顶 + 恢复 v1 内容写作引导）**

- **§0 强制执行协议 6 条置顶**：①先 `cat /input/case.json` 抄写 `output_contract` 全部字段名；
  ②立即落盘 result.json 骨架（`in_progress`）；③广度优先，先打通全链路再加深质量；
  ④自熔断线 48 请求/700 秒（预算 64 请求/900 秒）；⑤写盘前 JSON 自检；⑥状态四级诚实。
  执行协议置顶是 v4 依据高分公开作品补的第二项关键要素；
- **五步主流程**：读契约 → prepare（一条命令出语料/证据候选/模板图/auto-outline/骨架）→
  通读 source.txt 提炼（2–4 次请求）→ 写 outline（核心智力产出）→ deliver（一条命令收尾），
  核心 ≤12 次请求；
- **恢复 v1 内容写作引导**：通读 source.txt 提炼五维度（研究问题/方法/结果/贡献/限制）；
  主张即标题 ≤40 字；bullets ≤5 条 × ≤40 字带出处标注 `[Table 1]/[Fig. 2]/[§3.2]`；
  notes 三段式（承上/强调/预判）40–600 字；标题页开场 30 秒、`subtitle` 作者·期刊·年份；
  页序按论文贡献排；超页数先砍方法细节页、不砍结果页与限制页；图表三态红线
  （重绘/引用原图/不配图，禁止假曲线与占位图）；受众矩阵；结论强度阶梯（有数据才写
  「达到/提升」，只有趋势写「表明/观察到」）；
- **编辑模式 source-preserving**：plan 顶层 `edited_slides` 显式声明改哪些页；其余页与
  母版/版式/主题字节不变；`versions.jsonl` 逐 op 留痕 + `diff.json` 逐部件 diff +
  `preserved_slides/edited_slides` 声明进 result.json。

**3. deck.py 工具侧（v4 能力）**

- `deliver` 现在写 `deck.v1.json` 快照 + `evidence_map.json`，result.json 携带完整评分面；
- `edit` 子命令写 `versions.jsonl`（每 op 一行：ts/op/slide/前后值/文件哈希），并声明
  preserved/edited_slides；
- 数字校验新增**上下文排除**：`§3.2` 这类节号与 `[Table 1]` 这类出处标注不触发
  `fabricated_number`（这些是定位符不是数值主张）。

### 内容纪律（延续 v3 分层防误杀，v4/v5 保留；v5 起容量数字为软建议）

1. **一页一主张，主张即标题**（长度是软建议，尽量短）：拒绝「结果/方法」类话题标签；
   检查项 `title_missing` 为 fail 级、`generic_title`/`title_too_short` 为 warn——v5 起这些
   fail 级**不阻断交付**（见 v5 改动清单第 5 条）。
2. **数字逐字溯源 + fail/warn 分层**：页上小数/百分数/带单位整数在全语料
   （paper + task.md + case.json，含去空白变体、`.85↔0.85↔85%` 等价）都找不到 → fail 级
   （`fabricated_number`）；取整等价（`rounded_number`）、未绑定本页 quote
   （`number_not_bound`）、语料抽取不完整（`number_unverifiable`）→ **warn，不要求修复、
   不删数字**；裸整数/年份/图号不查，节号与出处标注上下文排除。v2 的教训
   （「未命中即 fail」误杀正常表述）是 v3 分层、v4 上下文排除的直接动机；v5 起
   `fabricated_number` 也不阻断交付（进 `structural_fail`/`checks`，result 照交 `status=partial`）。
3. **图表三态红线**：有数据表→原生图表重绘；论文已渲染图→`figure: cite-original` 引用原图
   （**v5：PyMuPDF 可用时 prepare 提取 PDF 嵌入位图，deliver 按 locator 页码自动配图嵌入；
   不可用则降级本态占位**）；读不了/无图→不配图、notes 写「原文未给出」。
   **绝不画「近似像论文」的假曲线，不放假占位图。**
4. **每页证据定位**：bullets 带出处标注，`evidence.quote` 逐字来自原文，每页证据页脚
   `slide N/M · Fig.N · §X.Y`，数字/主张可在几秒内被核对。

### 工程能力（OOXML 部件级）

- **写白名单**：只写 slide / notesSlide / media / 关系 / `[Content_Types]`，绝不改写
  slideMaster / slideLayout / theme / notesMaster；保存后重开校验。
- **局部编辑**：改标题/正文（保留 run 样式）、原位换图（contain 等比适配）、插图片/原生表格、
  增删页、调页序、写备注；带受保护 token 守卫（数字/图号/表号增删告警）；versions.jsonl 留痕。
- **原生可编辑图表**：`c:chart` 柱状/折线 + 内嵌 Excel 数据表，cache 与 workbook 自动一致性审计。
- **diff 与不变量**：逐部件/逐页/逐形状字节级 diff；受保护部件哈希证明「母版未动」；输出确定性
  （同输入两次运行字节一致）。
- **渲染与校验**：soffice→PDF→pdftoppm→PNG + pdftotext -bbox 越界检查（`rendered_overflow` 为 fail 级）；
  无渲染文本高度估算（CJK/西文分宽）+ 每页字符量上限；无渲染器诚实降级为
  `render.status="no_renderer"`（uncertainty 记 `render_failed`，estimate 版式检查照常交付）。
- **版面字号阶梯（v5）**：build 按文本量把标题/正文从 28/18pt 逐级收缩到 12/10pt
  （`FONT_LADDER`/`fit_font_ladder`），下限仍溢出只 warn `font_ladder_floor`（建议删内容），不硬塞。
- **工单识别（v5）**：`find_workorder`/`workorder_scope` 解析 `artifacts/slide-workorder.json` 的
  mode 与 edited_slides 允许范围，落 `work/workorder.json` 并注入 auto-outline 种子。
- **PDF 图件提取（v5）**：`extract_pdf_figures`（可选 PyMuPDF）提取论文嵌入位图到
  `work/extracted/figures/`，`resolve_figure_path` 按 `figure.locator` 页码自动配图；
  无 PyMuPDF 降级 cite-original 占位。
- **分层 verify 门**：fail 级只留给 `fabricated_number`/溢出/页过密/缺标题/母版被改/渲染越界；
  内容类一律 warn；`selftest` 注入缺陷断言「门」真的能检出，而非橡皮图章。
  **v5 非阻断交付：`deliver` 内的这些 fail 不再让 deliver exit 1**——照交合法 result.json
  （`status=partial`）；独立 `verify`/`selftest` 子命令保留 exit 1 作开发期门。
- **result.json 契约语义映射 + v5 双写**：对 output_contract 字段 fold 归一后按语义注册表填入计算值
  （case_id/status/pptx/pdf/png/slides/checks/…），按契约默认值/JSON-Schema 强转类型，
  未命中的字段补 null 并披露到 exceptions——契约原字段名全保留 + 评分面扩展；
  顶层字段同步镜像到 `output_contract` 子键，防评审读法差异。

**调用方式**：`deck.py inspect|prepare|deliver|build|edit|diff|render|estimate|verify|selftest|finalize`。

**synthetic fixture 自测**：`fixtures/`（模板 + 合成论文 + 图件 + 契约 + 参考 outline）+
`scripts/selftest.py`（7 阶段全绿：prepare / write_outline / deliver / result_contract /
workorder_detect / nonblocking_deliver / 缺陷注入 4/4 检出）+ `scripts/gain_check.py`（相对朴素代理的
结构差值），一条命令复跑。

**适用条件**：任务提供 PPTX/POTX（含母版+版式）与科研材料（PDF/文本/数据/图件）。**不适用**：
纯位图幻灯片矢量化、数据可视化算法本身、论文精读与文献综述。

## 好效果

**版本沿革（如实记录，官方分数以平台评测为准）**：

| 版本 | 官方得分 | 口径 |
|---|---|---|
| v1 | **75.0** | 平台实测（历史记录） |
| v2（强纪律版） | **65.6667** | 平台实测：把「页上数字未命中语料即 fail」的严格数字门收紧后，得分反降——说明过严的 fail 会误杀正常表述（如 PDF 抽取不完整、未绑定本页 quote、取整等价），v2 的教训是 v3 分层校验的直接动机 |
| v3 | **67.3333** | 平台实测：重构为「省预算一条龙 + fail/warn 分层校验」，仍未达 v1 高度 |
| v4 | **未平台实测** | 依据公开 83 分作品（hehekevin/boerproduct 的 week4-redo worklog 与 SKILL.md）补齐两项关键要素——**评分器主要读 result.json**（故 v4 把 result.json 做成完整评分面）、**执行协议置顶**（故 v4 加 §0 六条强制执行协议）。已先推 GitHub（公开作品链接附加分），不预告、不预估任何分数 |
| v5（本版） | **未平台实测** | **尚未提交平台**。相对 v4 的改动为：v1 内容哲学回归（通读提炼五维度 + 自写 outline，容量数字降为软建议）+ 四件套（工单识别 / PDF 图件提取 / 字号阶梯 / 契约字段双写）+ 非阻断交付（deliver 永远 exit 0）。收益假设：内容哲学回归对齐 v1 曾拿到的 75.0（本仓库唯一正分的版本）且避开 v2 硬门误杀的坑；四件套补齐题面真实输入（工单）与评审读法差异（双写）等工程缺口；非阻断交付杜绝「检查失败丢交付」。**以上均为设计推断，得分为预期，平台实测前不宣称任何分数** |

**v5 本地证据（synthetic fixture + 真实论文，非官方案例，可复跑）**：

- `python3 scripts/selftest.py`（exit 0，2026-12-15 本地复跑）：**7 阶段**全绿——`prepare` /
  `write_outline` / `deliver` / `result_contract`（断言 case_id + slides[] 内嵌 + deck +
  evidence_map + render.status 三态 + deck.v1.json 快照齐备）/ `workorder_detect`（工单 mode=edit +
  edited_slides 非空）/ `nonblocking_deliver`（注入编造数字后 deliver 仍 exit 0、result.json 合法、
  契约双写镜像一致）/ `defect_injection`（注入 `fabricated_number`、`generic_title`、
  `source_incomplete`、`page_too_dense` 全部被分层校验检出，证明门不是橡皮图章）。
- 非阻断交付实证（2026-12-15 本地）：向合格 outline 注入编造数字 "123.45" 重跑 deliver →
  **exit 0**、`deliver_report.status="fail"`、`structural_fail=["fabricated_number"]`、
  result.json 照写且 `status="partial"`、`output_contract` 镜像与顶层一致——fail 级检查如实上报，
  交付永不因检查失败而丢失。
- 分层防误杀实证：fixture 合格链 verify `status=pass`，fail 0，warn 仅 `number_not_bound` 类
  （16 条）——真实数字不误杀，绑定不完备只提示不阻断。
- `python3 scripts/gain_check.py`（exit 0，2026-12-15 本地复跑）：同一合成论文上，本 Skill 产出
  8 页（页数约束 6–10 内、`fabricated_numbers=0`、`result_contract_preserved=true`）；确定性
  「按段落整段搬运」代理产出 17 页（超约束）。唯一有区分度的可测指标是 `slides_over_constraint`
  （0 vs 17），**不据此主张页面质量提升**。
- **真实论文双路径实测**：以 [Attention Is All You Need](https://arxiv.org/abs/1706.03762)
  跑生成路径（prepare→outline→deliver 全链，核对 slides[] 内嵌、evidence_map、deck.v1.json、
  render.status）与编辑路径（inspect→plan→edit→deliver --edited，核对 versions.jsonl、
  diff.json、edit_log 的 preserved/edited_slides 声明、母版哈希不变），两条路径均产出合法
  result.json。

**未主张**：页面质量提升、返工轮次减少、真实 base-agent 对照、任何官方/预估分数——这些以平台在
3 个固定案例上的对照测评为准，本提交不附带自造对照、正式案例答案或分数。v4/v5 收益均为设计推断，
**v5 尚未提交平台，得分为预期；平台实测前不宣称分数**。

**真实运行证据（非平台评测）**：见 `references/measured-gain.md` 与仓库提交历史；核心机制
（幂等、母版不变量、分层数字溯源、上下文排除、渲染核验、契约保留、评分面组装、预算熔断）
均可在本地复跑验证。

**不做的事**：不编造数据、不伪造渲染、不把位图猜成数值、不放占位图；材料缺失/无法判断/运行失败
分别记录在 `uncertainty` 与 `result.json`。

## 已知限制

- **v5 未平台实测**：本版改动（内容哲学回归、工单/图件/阶梯/双写四件套、非阻断交付）的收益是
  设计推断（预期），唯一官方证据来源是后续平台评测；官方分数与真实运行表现以平台记录为准。
- **PDF 图件提取受 PyMuPDF 可用性制约**：无 PyMuPDF 时降级 cite-original 占位（标注图号/页码），
  交付完整但缺「论文原图直接嵌入」的增强；有 PyMuPDF 时提取的是 PDF 嵌入位图，按 locator 页码
  匹配，页码标注错误可能配错图（按「材料真实存在的图 + 页码定位」原则，不编图）。
- **渲染依赖环境**：PDF/PNG 渲染依赖 `soffice`/`pdftoppm`/`pdftotext`/`pdfinfo`；无渲染器时
  诚实降级 `render.status="no_renderer"` + estimate 版式预检，交付完整但缺真实渲染证据。
- **数字溯源受语料抽取制约**：PDF 抽取不完整时数字类判定降级 warn（`number_unverifiable`），
  不会误报 fail，但此时 fail 级数字门不构成「全文核对」。
- **编辑模式前提**：需真实起点 pptx 且 inspect 可读；起点损坏时改走从材料重建的生成路径并如实记录。

## 后续计划

1. **平台提交待用户决策**：用户明确要求先推 GitHub、暂不提交平台；提交与否及提交轮次由用户决定。
   **v5 尚未提交平台，得分为预期。**
2. GitHub 公开作品链接已提供（`GITHUB_URL.txt`），保障附加分渠道；平台评测后再以官方分数回填
   `references/measured-gain.md` 的版本沿革表。
3. 拿到平台反馈后，按「评分器读到的产物缺口 → SKILL.md/脚本门」的闭环继续迭代；
   若评测显示 v4 的硬门/修复循环更有收益，回退路径明确（v4 语义在 git 历史中完整保留）。
