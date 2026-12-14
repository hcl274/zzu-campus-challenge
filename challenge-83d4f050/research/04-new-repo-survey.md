# 04 · 第二轮公开仓库调研：2026-12-10 之后的新增/更新仓库与高分选手线索

> 日期：2026-12-14。方法：`api.github.com` 仓库/用户搜索（未认证，search 10 次/分钟）+ 全部浅克隆到本地逐一读 README/SKILL.md/脚本；并抓取官方 `play.bohrium.com/api/challenges/challenge-83d4f050`（公开，无需登录）。搜索面：`challenge-83d4f050`(12)、姊妹题 `challenge-98e5a474`(13)/`challenge-9034312d`(10)/`challenge-1bd90d8a`(12)、`bohrium+campus+challenge`、`zzu-campus`、`paper2arm`、`harbor+skill+figure`、`challenge-83d4f050 in:readme`(25)、`生物机制图`(筛 107 命中)。本轮新读约 30 个仓库（第一轮 48 个之外的增量）。
> 许可纪律：本报告只提取**事实、公开分数、通用工程惯例与概念级做法**，不复制任何代码。所引仓库大多无 LICENSE 或为 MIT；个别仓库（Zrescent、zgongzhang674-dotcom）明确记录上游为 Apache-2.0/MIT 的借鉴方法。本报告不含任何 token/凭据。

---

## a) 新发现仓库清单

### a.1 有公开分数记录的仓库（本轮最大收获）

| 仓库 | URL | 更新/推送 | 公开分数 | 备注 |
|---|---|---|---|---|
| 2109163122s-svg/zzu-p2-03-biological-pathway | https://github.com/2109163122s-svg/zzu-p2-03-biological-pathway | 创建 2026-12-14T05:11Z，push 05:56Z；无 LICENSE | **平台本期最高分 79.00**（用户 `bohrd425b9`，提交 156367）；**该题可下载最高分 72.67** | 收集者仓库：收录 12 份同题公开作品，`--` 前缀为未核到分数的（含我方 `--hcl274` 47 文件 415KB），带分数前缀的是已确证分数。分数信息在其根 `_本题说明.md` |
| yuhangshi888/zzu-bohrium-period2-science-skills | https://github.com/yuhangshi888/zzu-bohrium-period2-science-skills | 2026-12-11T08:21Z；无 LICENSE | **skills/03-mechanism = 72.67 分提交包**（与收集者收录版本逐文件一致） | 师宇航的九题套件。该题（challenge-83d4f050）公开可下载作品中的最高分 |
| asdggjskd/source-bound-schematic-v7-challenge-98e5a474 | https://github.com/asdggjskd/source-bound-schematic-v7-challenge-98e5a474 | 12-10 | 描述自称 **"Audited 77-point-baseline"**（姊妹题 98e5a474 曾拿 77 分） | v8（12-12）只加 1 条视觉证据规则；v9（12-14）只改 `lib/chart.py` 误差棒。见 b.2 |
| asdggjskd/source-bound-schematic-v8 / v9-challenge-98e5a474 | 同上仓库名 v8、v9 | 12-12 / 12-14 | 同上（77 分基线后的两轮迭代） | 高分后的做法是"单点精确补丁"，不是推倒重来 |

**注意**：收集者记录的"本期最高分 79.00"与我方观察到的榜首 83.0 口径可能不同（79.00 可能未含 GitHub 公开链接 +5 附加分，或为 12-14 早间的时点值）。两者都记录下来供对照；收集者的 `_本题说明.md` 是目前唯一可引用的公开分数实证来源。

### a.2 本题（83d4f050）12-10 之后新增/更新仓库

| 仓库 | URL | 更新/推送 | 备注 |
|---|---|---|---|
| hdciabichb/zzu-q3-bio-mechanism-pathway | https://github.com/hdciabichb/zzu-q3-bio-mechanism-pathway | push 12-14T07:16Z | **v2 大改**：提交信息 "v2 with routing, render chain and local comparison"；SKILL.md 83 行 10.3KB，含被动句还原、T-bar 指向转化过程、mm×dpi/25.4 换算、三重反向核验（原文→画面 / 画面→原文 / 成品→源稿） |
| Zrescent/zzu-p2-03-pathway / -2 / -3 | https://github.com/Zrescent/zzu-p2-03-pathway（-2、-3 同前缀） | 12-13T16:46Z、12-14T02:14Z、12-14T02:33Z | 三版迭代（Kimi/Kimi2）；v3 含 LEDGER.md（证据账本字段说明）与 NOTICE.md（独立实现声明 + 上游许可记录：PathVisio Apache-2.0、libsbgnpy MIT 等） |
| xiaoyeqiannian/product-period-3-bio03-challenge-83d4f050 | https://github.com/xiaoyeqiannian/product-period-3-bio03-challenge-83d4f050 | 12-11T16:43Z | 单文件 SKILL.md（82 行 7.7KB）：6 步 SOP + "create result.json early" + data-id/data-source-ref + unknown≠passed |
| myanb7001-dot/zzu-p2-skills + 9 个单题仓库 | https://github.com/myanb7001-dot/zzu-p2-skills（q03: …/zzu-p2-q03-biological-mechanism-pathway） | 12-13T11:42Z 起 | **转载官方题面全文**（含评分细目与 Harbor 运行时契约，见 b.3）；q03 自检记录"2026-12-14 本地实际结果"；SKILL.md 63 行 6KB + core.py 57KB（九类图元语法、否定剔除账本、跨膜几何审计、三通道数据编码） |
| jiachaodong1/zzu-playground-skills | https://github.com/jiachaodong1/zzu-playground-skills | push 12-14T06:29Z | 第一轮评"最像 83 分档"的 jiachaodong1 的九题总库；含 `github-only-resubmissions/`（只为更新 GitHub 链接拿 +5 分而重提的最终包）；主分支 c83 SKILL 新增**契约硬化段**（见 c.7）与 adversarial_selftest.py |
| Xutomatoking/zzu-p2-skills | https://github.com/Xutomatoking/zzu-p2-skills | 12-12T15:35Z | 九题套件（p3-biological-pathway）；无分数记录 |
| Lbwstudy/zzu-bohrium-p2-skills | https://github.com/Lbwstudy/zzu-bohrium-p2-skills | 12-14T10:23Z | 九题套件（q03_bio_pathway）；无分数记录 |
| Quanta-Byte/biology-drawing | https://github.com/Quanta-Byte/biology-drawing | 12-10T09:10Z | 本题；无分数记录 |
| Spaceburial/pathway-skill-challenge-83d4f050 | https://github.com/Spaceburial/pathway-skill-challenge-83d4f050 | push 12-12T07:31Z | 第一轮已读；新提交 "Add templates/pathway.json"，SKILL.md 未变 |
| xuanyuanhu00-crypto/bohrium-biological-mechanism-and-pathway-diagrams | https://github.com/xuanyuanhu00-crypto/bohrium-biological-mechanism-and-pathway-diagrams | push 12-14T01:35Z | 第一轮已读，浅克隆未见 12-10 后新增提交（可能仅 README/描述变更） |
| yourhoneypomelo-cell/bio-pathway-figure-skill | https://github.com/yourhoneypomelo-cell/bio-pathway-figure-skill | push 12-12T10:59Z；MIT | 提交信息 **"Sync v5.4.2-s36r4 for Online #38 resubmission"**——该作者在线上连续第 38 次重提，SKILL.md 与第一轮相比未变 |
| --NCW-0218 / --XiaoMa77777 / --studentlzy-spec | 收录于 2109163122s-svg 仓库内 | 12-14 | 第一轮未见的新选手作品（见 c.13 微语义差异） |

### a.3 姊妹题 12-10 之后新增/更新仓库（harbor 通用技巧来源）

| 仓库 | URL | 更新 | 备注 |
|---|---|---|---|
| zxcv905/scifigure-guard | https://github.com/zxcv905/scifigure-guard | 12-14T08:26Z（98e5a474） | SKILL.md 28 行 5KB 7 步 SOP；**"Repair at most twice"** 修复上限、preview→hash 绑定 review、run_history.json 记录每阶段耗时与参数 |
| xuxu88239/scientific-diagram-skill | https://github.com/xuxu88239/scientific-diagram-skill | 12-11/12-12（98e5a474） | prepare 阶段**立即落 partial result.json**；prepare/check/run 分离；matplotlib svg.fonttype=none + pdf.fonttype=42 |
| hdciabichb/traceable-schematic | https://github.com/hdciabichb/traceable-schematic | 12-12T15:05Z（98e5a474） | 12KB SKILL + VALIDATION.md + SUBMISSION.md |
| wxbde/science-diagram-skill | https://github.com/wxbde/science-diagram-skill | 12-13T15:46Z（98e5a474） | **SCORE_ALIGNMENT.md 评分点逐分对齐表**；baseline_compare.py 生成 naive 基线 8 维对照；LLM 复核定稿通道；披露该题 3 固定案例名（figure03 生物 / charts 源数据图表 / own16rubric 结构） |
| hdciabichb/zzu-challenge-9034312d-apparatus-route | https://github.com/hdciabichb/zzu-challenge-9034312d-apparatus-route | 12-14T10:30Z | 装置/路线题；"最短出图路径"决策树；多次强调 resources.yaml |
| wxbde/apparatus-workflow-diagram、wxbde/scientific-figure-authoring | https://github.com/wxbde/apparatus-workflow-diagram ; https://github.com/wxbde/scientific-figure-authoring | 12-12 | scientific-figure-authoring 含 **RUBRIC_MAPPING.md**（得分点→脚本→自检→产物证据四列表） |
| hdciabichb/zzu-p2-02-source-value-charts | https://github.com/hdciabichb/zzu-p2-02-source-value-charts | 12-14T09:18Z（1bd90d8a） | 纯标准库图表工具；无渲染器时**不生成占位预览** |
| zgongzhang674-dotcom/source-linked-scientific-figures-skill | https://github.com/zgongzhang674-dotcom/source-linked-scientific-figures-skill | 12-11（1bd90d8a） | 真实论文对照（palmerpenguins 等）作为创新证据；stale-edit 守卫；credits.md 记录上游 MIT 许可 |
| lishenginzzu/apparatus-route-figure-skill | https://github.com/lishenginzzu/apparatus-route-figure-skill | 12-10 | 装置/路线题 |
| wangjiahuan-c/scientific-figure-text-bilingual | https://github.com/wangjiahuan-c/scientific-figure-text-bilingual | 12-13T10:46Z（G04 图稿文字题） | SUBMISSION.md 为**好任务/好作品/好效果三段式**；明确"3–4 轮受控迭代落在 64 请求/900 秒预算内"；crop+composite 局部编辑 |

---

## b) 高分选手做法总结

### b.1 72.67 分选手（师宇航/yuhangshi888，本题公开可下载最高分）

提交包结构（skills/03-mechanism，40 文件 173KB）：`SKILL.md`（**仅 3.4KB/40 行**）+ `REFERENCE.md`（6.7KB 细则）+ `SUBMISSION.md`（2KB）+ `scripts/`（case_delivery.py、draw.py、pathway_notation.py、scope_guard.py、svg_label_edit.py 等 8 个）+ `examples/`（typed-pathway 等 5 组自编示例）。

关键做法：
1. **SKILL.md = 极简三段命令式 SOP**：`case_delivery.py start`（取证，读 case.json 的 output_contract、task.md、源文件）→ 人工写 `/app/work/plan.json` → `build`（交付+回读）→ `review --apply`。所有规则细节下放 REFERENCE.md，SKILL 只留执行主干。
2. **plan.json 单一事实源**：节点 `id,label,group,kind,detail,refs`（kind 区分 gene/rna/protein/complex/ligand/receptor/membrane-receptor/phenotype）；边 17 种 kind（flow/activation/inhibition/binding/interaction/modification/transport/temporal/feedback/information/energy/dependency/uncertain）；证据 refs 每项 `{path(相对/input), locator, quote}`；实测值走 `pathway_measurements` 绑 `source_cell{table,where,value}`（唯一筛选条件）；专用结果字段走 `contract_values`（按原层级填）。
3. **真尺寸契约**：画图前按题给物理尺寸填 `width_mm/height_mm/dpi`。
4. **源 SVG 编辑守卫**：`edit_source`+`edits`，每项 `id + expect_text + text 或 replace_fragment(old/new/occurrence) + expect_attributes`；序列化后由 `figure-map.json` 的 scope_check 给出差异（其自述：16 个元素改 1 处，15 个完全一致）。
5. **先落盘**："先保存可编辑的最小可用产物及诚实的 result.json，再补齐证据和渲染检查"。
6. **SUBMISSION.md 三段式**（好任务/好作品/好效果）并给出**实测增益数字**："相同的自编通路 12 实体 11 关系，示意图宽度从 2661 缩至 2003 SVG 单位……30 分钟的实际单元格给出 1.20 倍。错误的预期值和匹配多行的选择均被拒绝。"——即"同输入对照 + 拒绝负例"作为增益可验证性证据。
7. 布局保序：`preserve_order:true` / 节点级 `lock_order:true`；跨区室转运默认纵向对齐；`source_port/target_port` 仅在原文支持时设置。

### b.2 77 分基线（asdggjskd，姊妹题 98e5a474）的迭代轨迹

v7（12-10）→ v8（12-12）→ v9（12-14）。v8 对 SKILL.md 的**唯一增量**是一条规则：
> 若箭头只出现在源图里（文字层没有），用图的真实图注或邻近文字 + 精确定位作为其证据引文，并把观察到的 panel、端点、箭头类型与方向显式记入 `visual_review.findings`；引文只用于定位来源，**不得改写它以宣称文字未陈述的机制语义，不得从典型生物学推断关系**。
v9 只改 `lib/chart.py`（误差棒）。→ 高分选手在 77 分后靠**单点精确补丁**迭代，说明评分对"仅图示关系的证据处理"与"图表误差棒"这类细节敏感。

### b.3 官方评分细目与 Harbor 运行时契约（本题完整版，转录自官方 API）

myanb7001-dot 的 `references/official_statement.md` 全文转载了 `https://play.bohrium.com/api/challenges/challenge-83d4f050`（我本轮已独立抓取核实），要点：
- 满分 100 + GitHub 公开链接附加分 5。**实际效果 40**（任务完成度 15、结果正确性 15、结果完整性 5、结果可核验性 5）；**使用增益 25**（质量增益 15、效率增益 5、增益可验证性 5）；**创新增益 15**（新增能力 5、方法改进 5、创新证据 5）；**可靠体验 10**（调用易用 3、运行稳定 4、异常处理 3）；**生态贡献 10**（文档完整 3、资源复用 4、分享推广 3）。
- 结果正确性 15 分点名考察："实体是否画对（基因与蛋白、复合物与家族成员、细胞类型与区室不混用），相互作用类型是否画准（激活、抑制、结合、修饰、转运可区分），**通路方向与数据编码是否与输入和来源一致**"。
- Harbor 运行时契约（官方原文要点）：DeepSeek Harness 跑 3 个固定案例 ×3 重复；预算 **64 次模型请求 / 900 秒 / 每响应 16384 tokens（含 reasoning）**；Skill 资源 ≤50 个 UTF-8 文本文件、单文件 500KB、总量 2MB、无符号链接；"**Save honest partial deliverables early and improve incrementally**"；result.json 必须含 case_id + 原 output_contract 全部字段；"scientific judgement remains native/LLM Judge, not a literal quote or export pass"（科学正确性由 LLM Judge 判，不是引文/导出通过就能过关）。
- 官方环境资源清单（challenge API `resources` 字段）：`official-deepseek-harness`、`pdf-text-tool`、`pdf-render-tool`、`ocr-tool`、`latex-compiler`、`office-renderer`、`browser-automation`、`font-discovery`、`scientific-python`、`interface-example`、`execution-contract`。→ SKILL.md 应指导 harness 用 pdf-render-tool 看图页、font-discovery 选 CJK 字体、browser-automation 做渲染目检。

### b.4 未找到 75+ 选手公开仓库（负面结论）

- 殇、小猫钓鱼、范柏轩、张正明：`api.github.com/search/users` 均为 0 命中（小猫钓鱼/范柏轩/张正明 total=0；"殇"367 命中均为无关用户名）；web_search（cn）无任何相关公开文章/仓库。结论：**这几位未公开作品**。
- 平台实时排行榜 API（前端 JS 中的 `bohr-product/periods/{period}/leaderboard`、`challenges/{id}/…-leaderboard`）需要登录态，未认证 404；本轮无法直接抓实时榜单。目前唯一公开分数实证 = 2109163122s-svg 收集者的标注（79.00 最高 / 72.67 可下载最高）。

---

## c) 与我方迭代 3 的差距清单（每条附证据 URL）

1. **无 early-partial result.json**。我方 `src/runner.py` 仅在第 445 行（构建全部完成后）写一次 result.json；SKILL.md 第 49 行只说"Save the spec and SVG early"。官方契约明确要求 early partial 交付。
   证据：myanb7001 `scripts/run.py`（"A contract-valid snapshot remains if a later renderer/parser fails"，构建前 `finalize_result` 落盘）https://github.com/myanb7001-dot/zzu-p2-q03-biological-mechanism-pathway ；xuxu88239 SKILL.md Step1（"立即落一份 partial 的 /app/output/result.json"）https://github.com/xuxu88239/scientific-diagram-skill ；师宇航 REFERENCE.md（"先保存可编辑的最小可用产物及诚实的 result.json"）https://github.com/yuhangshi888/zzu-bohrium-period2-science-skills 。→ 命中：可靠体验·异常处理 3、任务完成度 15。
2. **SKILL.md 无分阶段请求预算 SOP**。我方只在第 48 行提一句 64/900/16384。竞品普遍给出"修复上限"与"轮次上限"：zxcv905（"Repair at most twice… reserve time for review and exports"）https://github.com/zxcv905/scifigure-guard ；wangjiahuan-c（"最多 3–4 轮受控迭代以稳妥落在 64 次请求 / 900 秒预算内"）https://github.com/wangjiahuan-c/scientific-figure-text-bilingual 。→ 运行稳定 4 + 任务完成度。
3. **无完整"图例与数据编码"节**（表达量→填充、显著性→边框宽、时间→节点大小、NA≠0、实体名精确匹配、**无数据时 manifest 不含 data_encoding**、回读 SVG 核对实际填充/线宽/尺寸）。我方仅有 §6 的 `style.fill` 覆盖 + 图例一致性校验。官方 rubric 结果正确性 15 分点名数据编码。证据：myanb7001 q03 SKILL.md「显式数据编码」表与 SELF_CHECK.md「数据与图例」节 https://github.com/myanb7001-dot/zzu-p2-q03-biological-mechanism-pathway ；wxbde/science-diagram-skill SCORE_ALIGNMENT（相对比例→节点大小、p→填充深浅含单位）https://github.com/wxbde/science-diagram-skill 。
4. **无否定句剔除账本**（`rejected_negated_statements`：紧邻触发词的否定不生成正向边，并逐条列账）。我方 extract.py 有被动/LoF 双否处理，但未确认是否输出"剔除账本"（与"反向"是两回事）。证据：myanb7001 q03 SKILL.md 第 3 条（被动、否定各走 rejected 账）https://github.com/myanb7001-dot/zzu-p2-q03-biological-mechanism-pathway ；xuxu88239 SKILL.md（"伪造 quote → completed_with_review + 警告"）https://github.com/xuxu88239/scientific-diagram-skill 。
5. **无"过程目标"语义**："A 抑制 B→C 的转化"时 T-bar 应指向转化过程（边/过程节点），不能画成 A 抑制 B。证据：hdciabichb zzu-q3 v2 SKILL.md §2（"若 A 抑制的是 B 向 C 的转化，横杠指向转化过程，不能据此画成 A 抑制 B"）https://github.com/hdciabichb/zzu-q3-bio-mechanism-pathway 。→ 结果正确性 15 的硬扣分点。
6. **无"仅图示关系"的视觉证据规则**。当箭头只在源图里出现时，需用图注/邻近文字+精确定位做引文、visual_review 记录 panel/端点/kind/方向，不得篡改引文。证据：asdggjskd v8 SKILL.md 新增条（v7→v8 唯一差异）https://github.com/asdggjskd/source-bound-schematic-v8-challenge-98e5a474 。→ 结果可核验性 5 + 正确性。
7. **契约硬化缺失**：①物理尺寸 mm×dpi/25.4 换算（师宇航 width_mm/height_mm/dpi；hdciabichb §6）；②list/map 两种 output_contract 绑定；③"artifact contains tif" 之类的 prose 不是 TIFF 请求，不能靠改后缀冒充；④引文必须落在所引区块内（"a quote borrowed from another block is a major failure"）；⑤borderless-table 溯源；⑥按契约原文件名 verbatim 产出（如 Figure3.svg）。证据：jiachaodong1 主分支 SKILL.md 相对 github-only-resubmissions 版的新增段与 adversarial_selftest.py https://github.com/jiachaodong1/zzu-playground-skills ；师宇航 REFERENCE.md（source_cell{table,where,value}、contract_values）https://github.com/yuhangshi888/zzu-bohrium-period2-science-skills 。→ 任务完成度 15 直接丢分项。
8. **无"评分点逐分对齐表"**（得分点→负责脚本/规则→自检项→产物证据，四列；做不到的写边界）。我方有 8 类缺陷矩阵，但没有按官方 40/25/15/10/10 结构逐分对齐、也没标"产物证明"。证据：wxbde/scientific-figure-authoring/RUBRIC_MAPPING.md 与 wxbde/science-diagram-skill/SCORE_ALIGNMENT.md https://github.com/wxbde/scientific-figure-authoring 、https://github.com/wxbde/science-diagram-skill 。→ 可核验 5 + 创新证据 5 + 生态贡献。
9. **无运行时"同输入 naive 基线对照"产物**。增益可验证性 5 分要求"同输入对照证明质量改善"；wxbde 的 `baseline_compare.py` 在同一 mechanism 上自动生成 naive 基线图并从实际文件算 8 维 delta 写 `compare_report.json`；师宇航在 SUBMISSION 写实测数字（1.20×、15/16 元素一致）。我方 gain_check.py 未在 result.json 附同输入对照报告。证据：wxbde/science-diagram-skill（README+SCORE_ALIGNMENT）https://github.com/wxbde/science-diagram-skill ；师宇航 SUBMISSION.md https://github.com/yuhangshi888/zzu-bohrium-period2-science-skills 。
10. **stale-edit 守卫不完整**：改图需 `expect_text/expect_attributes/occurrence` + 原文件哈希双重前置。证据：师宇航 REFERENCE.md（replace_fragment 的 occurrence 规则）；zgongzhang674-dotcom README（"original hash and expected old values to detect stale edits"）https://github.com/zgongzhang674-dotcom/source-linked-scientific-figures-skill 。
11. **无 credits/NOTICE 许可与上游方法记录**（生态贡献·分享推广 3 分）。证据：Zrescent v3 NOTICE.md（PathVisio Apache-2.0 / libsbgnpy MIT / syblars MIT，固定 commit 与借鉴决定记录）https://github.com/Zrescent/zzu-p2-03-pathway-3 ；zgongzhang references/credits.md https://github.com/zgongzhang674-dotcom/source-linked-scientific-figures-skill 。
12. **自述格式**：两位有分数/高频重提的作者（师宇航、wangjiahuan-c）都用"好任务/好作品/好效果"三段式 SUBMISSION.md——疑似平台自述模板，建议我方提交页自述对齐该结构。
13. **微语义扩展**（可选）：NCW-0218 区分 association（无向虚线）vs binding（无向实线）、indirect/indirect-inhibition 边、proposed 边（"待验证"）、未知定位区（"定位未知"区）、complex 双边框；wxbde 的"改关系自动重算端点"。证据：收录于 https://github.com/2109163122s-svg/zzu-p2-03-biological-pathway 的 `--NCW-0218/SKILL.md`。

---

## d) 建议优先级（可执行清单）

> 背景约束：myanb7001 README 载明赛期 **2026-12-09 至 2026-12-15**——今天已是 12-14，可能只剩 1 天窗口，P0 请按"半天内可完成"的粒度执行。另外收集者已收录我方公开仓库（`--hcl274`），同场选手在互相研究，P0 项多为当前场上的差异化能力。

**P0（先做，直接命中评分点、低风险、半天级）**
1. **early-partial result.json**：runner 在读取 case 后立即写一版契约完整（case_id+全部 output_contract 字段留空并注明）的 partial result.json 到 /app/output；构建成功后覆盖为 final；stdout 最后一行恒为合法 JSON。改 `src/runner.py` 约 20 行。
2. **harness 预算 SOP**：SKILL.md 增一小节：阶段化请求预算（读材料+PDF 渲染 ≤15、抽取/写 spec ≤20、渲染与几何检查 ≤8、修复 ≤2 轮、预留 3-5 次给最终目检与重导出），任一步超预算即按当前产物 partial 交付并写明。
3. **契约硬化**（从 c.7 抄概念实现）：物理尺寸换算（px=mm×dpi/25.4）；output_contract list/map 双形态绑定；按契约 verbatim 文件名复制产物；引文必须落在所引文件/页/区块内（区块外引文=校验 fail）；表格溯源带唯一筛选条件 where；"tif" 类子串陷阱不触发格式转换。
4. **数据编码节 + 校验器**：三通道映射（expression→填充、significance→边框宽、time→节点大小）、实体名精确匹配才编码、NA≠0、无数值表时 manifest 不含 data_encoding；校验器回读 SVG 实际填充/线宽/尺寸与图例一致。

**P1（次日）**
5. **RUBRIC_MAPPING.md**：按官方 40/25/15/10/10 细目逐分写"谁负责/怎么验/产物证明"，把现有 8 类缺陷矩阵重排进该结构；把"边界（平台 A/B 判定项）"显式列出。
6. **visual_review 账本 + 否定剔除账本 + 过程目标语义**：c.4/c.5/c.6 三条合并为一次"语义审计 v2"。
7. **naive 基线对照工具**：同一 spec 生成 naive 基线（无区室/无图例/无证据映射版）图，计算客观 delta（节点数、边方向错误数、图例项匹配、可编辑文本数等 6-8 维）写入 result.json 或对照报告。
8. **stale-edit 守卫**：编辑操作加 expect_text + occurrence + 源哈希前置校验。
9. **SKILL.md 瘦身**：现 21KB/415 行 → 目标 ≤12KB 命令式 SOP（start/plan/build/review 四步），细则移入 references/。

**P2（有余力）**
10. NOTICE/credits（上游许可与借鉴决定记录）；SUBMISSION 三段式自述对齐；SKILL.md 指引 harness 使用 font-discovery 选 CJK 字体、pdf-render-tool/browser-automation 做渲染目检；indirect/proposed/未知定位区微语义。

**风险提示**：收集者仓库（2109163122s-svg）无 LICENSE 且收录他人作品；本报告只从中提取分数事实与概念，不引用其代码。yuhangshi888、myanb7001-dot 等仓库无 LICENSE——同样只借概念（early-partial、账本字段、三通道编码等均为通用工程惯例），不复制任何源码。
