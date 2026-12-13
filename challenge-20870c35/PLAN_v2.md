# challenge-20870c35 提升规划（目标：榜首 83.0+，本次仅规划）

> 生成日期 2026-12-13。基于对全场第 3 名（jiang, 78.67，唯一完整公开分+迭代史）与约 30 个公开参赛仓库、以及榜首两位（nailong / 殇，83.0）可观测线索的二次调研。

## 0. 现状与差距

| 项 | 值 |
|---|---|
| 我的提交 | attempt 158323，**75.67 / 100** |
| harbor_reward | 0.7567；harbor_errors = 0；trace_factor = 1.0 |
| 榜首 | 83.0（nailong、殇并列）|
| 第 3 | 78.67（jiang，公开仓库）|
| 差距 | **7.33 分，全部在 harbor_reward**（轨迹门槛已满分，不是瓶颈）|

结论：trace 已过关，可靠性（0 错误）也基本不丢分。**失分集中在「最终产物被 worker 直接评分」的质量**——即实际效果（40）与使用增益（25）、创新增益（15）。

## 1. 本轮调研的关键结论（新增证据）

1. **jiang 的元结论（最硬的一条）**：他 8 题实测后明确写「**前 80 分全由最终产物决定，没有任何评分项奖励台账齐全；SKILL.md 越长，模型留给产物的 token 预算越少**」。v14 据此做三件事：SKILL.md 瘦身（19–21KB→5.9–11.1KB）、产物优先主循环（IR→构建→**打开渲染 PNG 亲眼看**→修 IR→重建）、把主观审美转成可测量门禁（溢出/重叠/对比度/最小字号/时间精确求和）。
2. **分数与「是否自带确定性生成器」强相关**：他 02=80.33（有 chart_tool）、05=78（有 render_scene）、08=77（有 build_talk）；03/04 无生成器、分数最低。→ 确定性产物生成器是 80 分段的入场券，我已具备，但**视觉/编辑质量决定 80→83**。
3. **殇（83.0）疑似仓库 shufushiwuzuide/audience-time-talk-planning-skill** 独有：契约先行（首步即镜像 output_contract 写 result.json）、**300 秒硬性阶段截止线**（6 个时点，超时降级 partial 而非耗尽预算）、真实 Office 导出、起始稿 preservative editing。nailong（83.0）无公开代码。
4. **四个已读仓库的独有机制**（sprw-li / lishenginzzu / hdciabichb / CFZWzsc）已逐条归档，见 RESEARCH.md 与两份调研报告；最可迁移的是：E903「数字必须出现在自己的引文内」、字节级确定性闸门、6 类听众画像含时间占比/优先砍什么、两条强制敌意问答、纯 OOXML 模板移植、讲稿-页面隔离证明。

## 2. 差距诊断（映射评分维度）

| 维度 | 满分 | 我现状 | 判断 |
|---|---|---|---|
| 实际效果 | 40 | 有确定性构建+证据闸门，但 deck 偏「标题+要点」、视觉单一、可能无真实模板继承 | **最大失分源** |
| 使用增益 | 25 | 可编辑 PPTX+三段备注+QA，但缺讲稿-页面隔离、缺起始稿 preservative editing | 第二失分源 |
| 创新增益 | 15 | 已有 5 个差异化点，但未做「可测增益 A/B」这类硬证据 | 中等失分 |
| 可靠体验 | 10 | 0 错误、确定性、诚实降级已具备 | 接近满，小升 |
| 生态贡献 | 10 | 已公开 GitHub（+5），文档可再补迭代史/实测增益 | 小升 |

## 3. 提升项（按优先级）

### P0 — 高置信、先做（预计 +4~5 分）

**① SKILL.md 瘦身 + 产物优先主循环**（实际效果+可靠）
- 把 SKILL.md 从当前篇幅压到 ≤10KB，去掉与代码重复的文档；把规则下沉到确定性 Python，SKILL 只留「科学判断」职责。
- 主循环改为：IR→build→render→**用 read_image 打开每页 PNG 逐页看**→发现溢出/对比度/空页/重复标题就修 IR→重建，直到渲染干净。把「亲眼看成品」写成强制步骤。
- 预估：+1.5~2 分（jiang v14 实测 +1.67 且他当时是从 77→78.67）。

**② 真实模板继承 + 视觉打磨**（实际效果+使用增益）
- `Presentation(template)` 真继承母版/主题/版式；遍历**所有 master 的所有 layout**选版式、重名用 partname 消歧；缺占位符时从 master 克隆保留 `<p:ph>`。
- 增加 4~5 种版式构建器：标题页/议程/证据卡片（kpi 高亮关键数字）/对比/局限页/结论，含抗溢出（EMU 宽度估算 + 18→10pt 字号阶梯 + 超限拆页，绝不无限缩字）。
- 关键数字用高亮样式呈现（与证据 quote 一致）。
- 预估：+1.5~2.5 分。

**③ 关键数字「逐字可见」闸门 + 双向证据矩阵闭合**（实际效果+可靠）
- 每条证据加 `key_numbers[].display`，强制**必须逐字出现在该页可见文本**（不止出现在 quote 里），`value` 必须有限数值。
- 建 page→source 与 source→page/qa/backup/disposition 双向矩阵，审计强制闭合：included 但无处用、used 但 excluded 都算错误。
- 预估：+1~1.5 分。

### P1 — 冲刺项（预计 +3~4 分）

**④ 强制两条敌意问答 + 三态可答性 + 问答-页面共享 locator**（使用增益+创新）
- Q&A 强制含「混杂/基线公平性」与「OOD 泛化」两条敌意探针；`answerability ∈ {answerable, partially, not_answerable}`，not_answerable 必须显式写缺什么证据；QA 答案里的数字必须落在其证据 quote 内；问题与 backup 页共享精确 locator。
- 预估：+1~1.5 分。

**⑤ 讲稿-页面隔离证明（备注不复述可见文本）**（使用增益）
- 加机械检查：speaker notes 与 bullets 文本相似度 <0.8（或 4 重叠度量），证明备注是「补充 transition/强调/backup」而非复读页面。
- 预估：+0.5~1 分。

**⑥ 硬性阶段截止线 + 诚实状态机 + result.json 骨架初始化**（可靠体验）
- 设 6 个硬时点（读例→建 IR→校验→构建→渲染→审计），超时诚实降级 partial；result.json 从 output_contract 生成骨架（number/bool→null 不编造、string→""、array→[]），status 默认 partial；「审计有错却称 complete」追加错误。
- 预估：+0.5~1 分。

**⑦ 受控 A/B 增益实测（gain_check）+ 注入缺陷负例**（创新+生态）
- 写「无 Skill 基线 vs 有 Skill」受控 A/B（注入 D1–D5 缺陷，基线漏检、本 Skill 全拦截），连同 measured-gain 结论写进 README。
- 预估：+0.5~1 分。

### P2 — 锦上添花（预计 +1 分）

**⑧ 起始稿 preservative editing**（使用增益）：case 给起始 deck 时原地改写（保留源形状/`source_slide_number`/change_log），不重建。
**⑨ 文档补齐**（生态）：README 加迭代史、实测秒数、许可证声明、公开链接。

## 4. 收益汇总

| 档 | 项 | 预估收益 | 累计 |
|---|---|---|---|
| 现状 | 75.67 | — | 75.67 |
| P0 | ①瘦身+产物优先 ②模板+视觉 ③数字可见+矩阵闭合 | +4~5 | 79.7~80.7 |
| P1 | ④敌意问答 ⑤讲稿隔离 ⑥截止线 ⑦A/B实测 | +3~4 | 82.7~84.7 |
| P2 | ⑧起始稿 ⑨文档 | +1 | 83.7~85.7 |

> 收益为**预估区间**，非承诺。目标是把 harbor_reward 从 0.7567 提到 ≥0.83（冲 83.0 并争取超越）。

## 5. 执行顺序与验证（本轮不改，仅列计划）

1. P0 一次性落地 → 重跑本地 8 类自测 + 真实论文（Attention / Energies 两篇）多轮 → 官方 precheck（trace validate + submit --dry-run）。
2. P1 落地 → 同上回归 + 注入缺陷负例全绿。
3. 提交一次，观察分数；**低于 75.67 就字节级回退**（采纳 jiang 的版本纪律：每轮只改本题、低于历史最佳即回退）。
4. 不抄袭：所有机制只借鉴「思路」独立重实现，证据/数字只来自真实材料，绝不伪造。

## 6. 风险

- 视觉打磨若引入渲染环境差异（字体缺失/母版差异），反而可能降可靠分 → 需保留字体检测与占位符回退。
- SKILL 瘦身若删掉关键约束，可能丢实际效果 → 规则下沉到代码并用测试兜底，不裸删。
- 收益预估有不确定性（worker 打分无公开逐维明细）→ 以「低风险先上、每步可回退」为原则。

## 7. 实施状态（2026-12-13 更新：全部 P0/P1/P2 已实现并推送 GitHub，未提交平台）

| 项 | 内容 | 状态 |
|---|---|---|
| ① SKILL.md 瘦身 + 产物优先 | 14.4KB → **6.5KB**；主循环含 read_image 逐页检查、≤3 轮修复、300s 首次构建纪律 | ✅ |
| ② 模板继承 + 视觉升级 | 遍历全部 slide master 选版式（partname 消歧）；7 种版式（标题/议程/证据/KPI 卡片/对比/局限/结论）；字号阶梯 18→13pt 地板 + 溢出上报；zip 归一化保证字节级确定性 | ✅ |
| ③ key_numbers 三重闸门 + 证据矩阵 | `key_numbers` display 逐字源于材料→上屏校验→成品回读（`key_number_not_visible`/`deck_key_number_missing` 均 error）；证据矩阵双向闭合 + `source_item_unused` | ✅ |
| ④ 敌意问答 + 三态可答性 | 强制 `adversarial_confounding` + `adversarial_generalization`；`not_answerable` 必须写明缺什么证据；答案数字必须在自身 quote 内 | ✅ |
| ⑤ 讲稿-页面隔离 | 备注 4-gram 包含率 ≥0.8 报 `notes_duplicate_visible`（warning） | ✅ |
| ⑥ 截止线 | 900s 阶段时钟 + 渲染截止保护 + 数值有限性拒绝（NaN/Inf） | ✅ |
| ⑦ 可测增益 A/B | `talkskill/gain_check.py`：同材料注入 5 类缺陷，基线 0/5 vs Skill **5/5**，两次运行决策一致 | ✅ |
| ⑧ 起始稿 preservative editing | `talkskill/adapt.py`：副本上 keep/modify/append + change_log，原稿永不覆盖 | ✅ |
| ⑨ 文档与实测记录 | README 更新 v2 能力清单；两份真实论文全链路（Attention + Energies）均 success/0 错误/0 警告 | ✅ |

**测试矩阵**：4 套测试全绿（run_tests 8 组、test_v2 10 组、test_gain_check、test_adapt）。
**真实材料**：arXiv:1706.03762（9 页 KPI+局限页，Round 1 拦截 2 处真实错误→Round 2 干净）；Energies 10.3390/en16176328（7 页，Round 2 干净）。
