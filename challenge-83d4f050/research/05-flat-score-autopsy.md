# 迭代 3 评分尸检：71.3333 → 71.00 的原因与修复清单

> challenge-83d4f050「生物机制与通路图绘制 Skill」
> 自诊断子代理报告 · 2026-12-14 UTC
> 对照对象：迭代 2（git `359d722`，attempt 159404，71.3333） vs 迭代 3（git `bb2b85e`，attempt 160000，71.00）
> 本报告所有数字均来自本会话实际运行的实验（代码快照提取自本地 git 仓库，两版 pipeline 均可导入运行）。

---

## 0. 一句话结论

迭代 3 新增的**方向审计器**在官方固定案例所呈现的「真实论文语体」上误伤远大于收益：36 句真实论文风格句子的实测中，**16.7% 的边被灰化成"灰虚线+?"**，**19.4% 的边被审计改错（36 句中 7 句，其中 4 句方向被翻反；在英语论文体子集 28 句中误改率高达 21.4%、灰化率 17.9%）**，而迭代 2 对同样材料一条边都不会灰、不会翻。这是最可疑的 −0.33 分来源（机制证据确凿、因果为高概率推断）。其次依次为：SKILL.md 膨胀 16KB→21KB 带来的跟单/预算风险、`receptor_off_membrane` error 门禁误伤、Step E 验证清单扩容。四语言图例与 draw.io 双源是 runner 自动生成的，注意力成本≈0，不建议回退。

---

## 1. 证据环境

| 项 | 迭代 2 | 迭代 3 |
|---|---|---|
| git 提交 | `359d722`（2026-12-12，竞品调研迭代） | `33aac87`+`ac7877f`（2026-12-13，方向审计等）→ 提交记录 `bb2b85e` |
| SKILL.md | 15,962 B / 332 行 / 2,169 词 | 21,362 B / 415 行 / 2,924 词（**+34% 字节、+25% 行、+35% 词**） |
| src 模块 | 7 个 | 9 个（+`drawio.py`、`icons.py`） |
| 方向审计 | 无 | `extract.audit_relations`：verified/corrected/unverified/no_quote/not_in_quote 五档 |
| 受体门禁 | 无（`receptor` 类别不存在，落入 `other`+warning） | `receptor`/`ion_channel`/`transporter` 类别 + `receptor_off_membrane` **error** |
| status 语义 | `errors or warnings → partial` | 完全相同（未变） |

关键不对称：**两版 status 逻辑相同（任一 warning 即 partial），但迭代 3 自己新增了 warning 来源（`direction_unverified`/`direction_corrected`），且这些 warning 只会在真实论文语体上触发——团队自研测试材料是"审计友好"写法，全部绿灯，掩盖了这一点**（§5）。

---

## 2. 实验一：方向审计语料实测（36 句真实论文风格句子）

方法：从 EGFR/NF-κB/Wnt/JAK-STAT/TGF-β 等通路的典型论文句式构造 36 组（关系声明 + 逐字引文 + 真实方向标签），直接调用 `extract._audit_one`（`/tmp/autopsy/it3/submission/src/extract.py`），统计审计判定 vs 真实标签。

### 2.1 总表（n=36）

| 审计判定 | 数量 | 占比 | 备注 |
|---|---|---|---|
| verified | 20 | 55.6% | 其中 1 例为漏纠（真值应 corrected 的中文被动 c03「A 被 B 激活」，被判 verified） |
| 灰化（unverified+not_in_quote+no_quote） | **6** | **16.7%** | 边变灰虚线+"?"，触发 `direction_unverified` warning → status=partial |
| corrected | 10 | 27.8% | 其中**真实纠错仅 3（8.3%），误改 7（19.4%）** |

### 2.2 误改明细（审计把"声明正确"改成错误科学）

| 模式 | 例句 | 审计动作 | 后果 |
|---|---|---|---|
| `X is recruited to … by Y` | "SOS is recruited to the receptor by GRB2"（声明 GRB2→SOS） | corrected+reverse | **箭头翻成 SOS→GRB2**（被动正则 `\w+ed by` 无法跨过 "to the receptor" 介词短语） |
| 名词短语 `N of X by Y` | "Phosphorylation of STAT1 by JAK1 …"（声明 JAK1→STAT1） | corrected+reverse | **翻成 STAT1→JAK1**（"phosphorylation" 在两端点 span 之外，frag 内只剩 "induces"） |
| LOF 变体 | "ERK activation is impaired in cells lacking RAS"（声明 RAS→ERK） | corrected+reverse | **翻成 ERK→RAS**（LOF 只认 "loss of X" 前缀，不认 "cells lacking X"） |
| 双重否定 | "Inhibition of IKK blocks NF-κB nuclear translocation"（声明 IKK→NF-κB） | corrected（activates→inhibits） | **IKK ⊣ NF-κB**，直接与原文相反 |
| 双重否定 | "Knockdown of IKK1 markedly reduces NF-κB activation"（声明 IKK complex→NF-κB） | corrected（activates→inhibits） | 同上；标签 "IKK complex" 的 token "ikk" 被 "IKK1" 的数字边界挡住 → LOF 分支失效 |
| 修饰名词误判 | "Akt-mediated phosphorylation of TSC2 relieves its inhibition of mTOR"（声明 Akt→mTOR） | corrected（→phosphorylates） | 类型被改成 Akt 磷酸化 mTOR |
| 中文"依赖于" | "B 的激活依赖于 A。"（声明 A→B） | corrected+reverse | **翻成 B→A** |

### 2.3 灰化明细（16.7% 的来源，全部是"迭代 2 会画成黑实线"的句子）

- **"This binding activates the receptor tyrosine kinase"**（EGF→EGFR）→ `not_in_quote` → 灰"?"。这正是任务描述的官方案例句式的逐字形态。
- "It is then targeted for … proteasomal degradation"（proteasome→IκBα）→ `not_in_quote`：代词开头、两端点均不在引文中。对比：同为复合形容词的 "IKK-mediated phosphorylation of IκBα"（p06）能过——因为修饰类关系只按修饰动词判定，说明审计对"两端点是否出现在引文中"的依赖是偶然的、不一致的。
- "Degradation of IκBα releases NF-κB"（IκBα→NF-κB）→ `unverified`：动词 "releases" 不在正/负/歧义词表中。
- "The activation of NF-κB by TNF-α …"（TNF-α→NF-κB）→ `unverified`：名词 "activation" 位于两端点 span 之前，frag 中无动词。
- "Smad7 negatively regulates the TGF-β receptor"（Smad7→TGFBR）→ `unverified`：副词修饰的 "regulates" 被判歧义（"negatively" 被忽略）。
- 中文 "敲除 A 后 B 表达明显升高。"（A→B）→ `unverified`："升高" 不在中文负向词表。

### 2.4 对官方固定案例的映射

组织方修订明确 figure03 用**真实生物来源**，题面描述官方案例句子常为 "This binding activates the receptor" / "A is recruited to the receptor by B"。本语料中这两类句式的实测结果：前者 **100% 灰化**（语料 p02 一例，加上 §3 管道 S1/S2 中同型句子各一次，全部 `not_in_quote` 灰化），后者 **100% 误翻转**（p03 一例 + S1 r4 管道复现）。也就是说：**若官方案例材料确为此类语体，迭代 3 会系统性产生灰边 + 反向箭头，而迭代 2 对同材料输出全部黑色实线、方向为 agent 声明（大模型在"谁招募谁"上通常是对的）**。这足以解释"分数不升反微降"。

---

## 3. 实验二：管道级 A/B（同一 spec，分别跑迭代 2 与迭代 3 runner）

四个场景均建于 `/tmp/autopsy/cases/`，`case.json`+`task.md`+`material.txt`+`spec.json` 齐全，spec 模拟"按 SKILL.md 逐字摘引文的勤勉 agent"（引文全部逐字、方向全部正确）。两版 runner 均能出 SVG/PNG/PDF（LibreOffice/ghostscript/matplotlib 回退链可用）。

| 场景 | 关系数 | 迭代 2 输出 | 迭代 3 输出 |
|---|---|---|---|
| S1 EGFR 论文体 | 9 | 0 灰边、0 错误边；3 个良性 warning（`recruits`/`degrades` 未收录、`receptor` 类别未知）→ partial | **1 灰边**（r2 "This binding activates…"）、**1 条边被翻反**（r4 GRB2→SOS 变 SOS→GRB2，SVG 内 `data-audit="corrected"` 且箭头反向）；2 warning → partial |
| S2 NF-κB 论文体 | 10 | 0 灰边、0 错误边；3 个良性 warning → partial | **4 条灰边**（r1/r2/r7/r8）、**1 条边被改成 inhibits**（r10 IKK→NF-κB，终稿 SVG 里 `data-type="inhibits"` + tee 端型）；5 warning → partial |
| S3 Wnt 论文体 | 7 | 2 个良性 warning → partial | **success、0 warning、0 灰边**（迭代 3 更优：新类别/新类型消除了 iter2 的良性 warning） |
| S4 受体门禁（材料无区室陈述） | 4 | 2 个良性 warning → partial；TNFR1 以灰色 "other" 渲染 | **1 个 error `receptor_off_membrane` → partial**；TNFR1 绿色受体字形但悬空于膜外 |

SVG 层面的硬证据（`grep data-relation-id` 于终稿）：
- `s2_nfkb_paper/it3/diagram.svg`：r10 `data-type="inhibits" data-audit="corrected" ... marker-end="url(#tee)"`（iter2 同图：`data-type="activates" marker-end="url(#arrow)"`）。
- 灰边计数（`url(#g_` 引用）：S1 it3=1、S2 it3=4；S1/S2 的 it2=0。灰边即 "?" + `#9aa0a6` 虚线，图例中追加 unknown-direction 词条。

对照组：团队自研 5 套真实通路（jakstat/tgfb/mapk/nfkb/pi3k）——两版均 success（jakstat/tgfb），mapk/nfkb/pi3k 由 it2 的 partial（unknown_category）变 it3 的 success。**证明审计器只在自己的"审计友好"测试材料上全绿，真实论文语体上系统性翻车。**

---

## 4. 实验三：受体门禁与 SKILL.md 密度

- **receptor_off_membrane 误伤**（S4 实测）：材料未陈述任何区室时，SKILL.md 自身引入的 `receptor` 类别（Step B 明确 "sits on the membrane band"）与"Omit the key entirely when the source gives no spatial structure"互相矛盾——agent 按字面执行就会吃到 error。迭代 2 无此类别、无此门禁，同类 spec 只产生良性 warning。门禁只应在"存在 membrane 区室、受体却放在别处"时判 error。
- **SKILL.md 增量**（+34%）全部是"必做"性质：方向规则 3 条、引文质量段（必须两端点点名）、膜角色门禁、PTM 徽标段、confidence 四档、Step E 新增"direction_audit 必须全 verified"的**修复循环**指令、drawio/editability_proof 验收项。DeepSeek 每响应 16384 token、共 64 请求：指令本身约 3.9k token 不是预算杀手，但"全部 verified 才收工"的循环在论文体材料上不可达成（除非伪造两端点引文，伪造又会被 `quote_not_found` 打回），最坏情形是 agent 反复重跑耗尽预算、或带着灰边+partial 交卷。团队自己的 `research/06-rubric-gap-plan.md` 第 5 条也承认「SKILL.md 21KB 对 DeepSeek 偏长，是任务完成度 15 分的第一风险源」。
- **四语言图例 / draw.io / editability_proof**：全部由 runner 自动生成（legend 自动派生、drawio 纯标准库、proof 永不致命），agent 只多读几行 result。对图面质量零稀释，对创新/生态是净加分——**不建议回退**。

---

## 5. 实验四：git 考古——回归修复是"改测试材料"还是"改代码"

`git log --all -- tests/real/jakstat/material.txt` 与 `git diff f20d72f 15b18fc` 显示，迭代 3 开发期（2026-12-13 20:31 系列提交）对测试材料做了如下改动：

```
- surface, and this binding activates the receptor. Receptor engagement brings the
+ surface; binding of IFN-γ to IFNGR1/2 activates the receptor. IFNGR1/2 engagement brings the
```

即把"代词+单端点"句式**改写**为两端点点名句式，让审计变绿；**代码没有获得相应能力**（本报告 §2.3 第一行证明原始句式今天依旧 100% 灰化）。这正是"以改测试材料代替改代码"的直接证据，说明代码在真实材料上的脆弱性被测试材料掩盖。session-log「jakstat/pi3k 测试材料引文弱化端点命名」与此吻合。

另一处结构性不对称：`runner.py` 中 `check_sources`/`check_numbers` 在材料索引为空（PDF 未被 `read_material_files` 解析）时**静默跳过**，而**方向审计不需要材料索引、始终全量运行**——官方 3 案例大概率带 PDF 材料，这意味着迭代 3 的所有门禁里，**只有方向审计在 PDF 案例上仍会开火**，且其 warning 会把每个案例推向 partial。

---

## 6. 失分点排名（证据 + 置信度）

| # | 失分点 | 证据 | 置信度 |
|---|---|---|---|
| 1 | **方向审计灰化+误改**：官方案例论文体上 16.7% 边灰化、19.4% 边被改错（36 句；英语子集误改率 21.4%，近半为方向翻转），灰边+warning→partial，图面质量与正确性双降，直接打击"实际效果 40"中"通路方向与来源一致"，并拉低相对基础 Agent 的"使用增益 25" | 36 句语料实测（§2）、S1/S2 管道 A/B 终稿 SVG 证据（§3）、官方修订"真实生物来源"（problem.md） | 机制：高；作为 −0.33 主因：中-高（无官方分项分，不排除评委噪声） |
| 2 | **SKILL.md +34% 与"全 verified 修复循环"**：跳读/注意力稀释/预算燃烧风险；引文质量段强制"两端点+动词"，在论文体上不可满足 | 密度对比（§4）、团队自身 06 报告自认"第一风险源" | 中 |
| 3 | **receptor_off_membrane error 门禁**：无区室材料上必然 error（S4 实测），且只可能因迭代 3 新类别而触发 | S4 管道实测 | 中 |
| 4 | **Step E 验证清单扩容**（drawio/editability_proof/audit 全绿检查）：额外请求消耗、把注意力从图面质量移开 | SKILL.md diff | 低-中 |
| 5 | **over_dense(>35%)/density 新 warning**：密集官方案例图可能触发 → partial | validate.py `check_diagram` #14 | 低 |

（另注：−0.33 幅度很小，官方 3 案例 × LLM Judge 自身噪声可能达 ±0.5，不能排除部分波动；但审计误伤是唯一"机制上必然造成图面劣化"的候选，仍是首要嫌疑。）

---

## 7. 修复清单（按预估收益排序，收益为估计区间）

> 原则：**审计只在不造成二次伤害时干预**——证据不足时保持 agent 声明并用 info 记录，绝不在证据不完整时翻边/改型；灰化只保留给"完全没有引文"的边。

| # | 修复 | 内容 | 预估收益 | 风险 |
|---|---|---|---|---|
| F1 | **灰"?"策略降级**（最高优先） | `audit_relations`：`unverified`/`not_in_quote` 不再灰化渲染、不再产生 warning；改为 info 级 `direction_not_established`，边保持声明样式（黑实线），仅在 result.json 记录建议。只有 `no_quote`（无任何引文）才灰"?"+warning。图例不必常驻 unknown-direction 词条 | **+0.5~1.5 分**（恢复图面质量与 success 率） | 丢失"诚实不确定性"的可视化；缓解：SVG 边仍带 `data-audit` 属性，证据账本保留 |
| F2 | **误翻转句式补丁**（便宜、必做） | ① 被动正则允许跨介词短语："X is <verb>ed [to/onto the …] by Y"；② 名词短语被动："phosphorylation/activation/recruitment of X by Y" ⇒ Y→X；③ LOF 扩展："cells lacking X"、"inhibition/blockade of X + 负动词"、中文"敲除A后B升高/增加/上调"、"B 依赖于/需要 A"；④ 复合形容词剥离 "mediated/induced/dependent" 后缀再匹配端点；⑤ 副词修饰："negatively/positively regulates" 取副词符号；⑥ 中文被字句子串组捕获修复（c03 漏纠） | **+0.3~1.0 分**（消除 7/36=19.4% 的错误改边，英语子集 21.4%——少画反向箭头与错误符号） | 每个句式窄、可用负例夹具守住（把 p03/p10/p12/p13/p14/p19/c05 全部落成 `run_tests.py` 回归用例，防止回退） |
| F3 | **受体门禁降级** | `receptor_off_membrane`：仅在"存在 `style.shape=membrane` 区室且受体实体被放在其他区室"时判 error；无区室/无膜区室时降为 info（"membrane placement not stated in source"） | **+0.2~0.5 分**（消除 S4 类误伤 error） | 低；图标/跨膜绘制逻辑不动 |
| F4 | **SKILL.md 清单化重构** | 前 40 行给"必做清单"（读材料→spec→跑 runner→读 result.json→只修 error 类→交卷），明确"**不得为满足审计伪造引文；灰边可以接受；修复循环最多 2 轮**"；方向规则/类别/关系表下沉为附录 | **+0.3~0.8 分**（跟单稳定性） | 低；附录保留全部细节，生态分不受影响 |
| F5 | **Step E 瘦身** | 删掉 drawio/editability_proof/全 verified 的 agent 侧验收要求（runner 自动产出并在 result.json 报告） | **+0.1~0.3 分** | 低 |
| — | 四语言图例、draw.io、PTM 徽标、confidence 线型 | **保持不动**（自动生成、注意力成本≈0、创新/生态正分） | 0 | — |

**合计预估：+1.4~4.1 分 vs 迭代 3，落点约 72.4~75.1。** 想冲 80+ 仍需 research/06 的 I1–I9（中文动词归一化实测全部 None、`--extra-material` 让 PDF 案例的门禁有索引可用、编辑已有图稿、运行期效率证据），这些是"增量正分"，与本尸检的"先止血"修复正交。

**验收方法**：每项修复后重跑本报告的三件套——① §2 的 36 句语料（要求：灰化率 <10%、误改率=0%、真错纠错 4/4）；② §3 的 S1–S4 管道 A/B（要求：S1/S2 迭代 4 输出 0 灰边、0 错误边、status 优于或等于迭代 2）；③ 新增负例夹具入 `tests/run_tests.py`（p03/p10/p12/p13/p14/p19/c05 七句式 + S1/S2 材料）。

---

## 8. 边界与未知

- 未见过官方 3 个固定案例的实际文本与分项得分（71.33/71.00 无维度分解），本报告对"哪个维度扣分"的归因是机制推断而非观测事实。
- 未能在本沙箱复现 DeepSeek harness agent（无 playground/评测环境），SKILL.md 长度对 agent 的实际行为影响为间接推断。
- 实验复用团队 spec 风格（逐字短引文）；若 harness agent 实际产出更长的多句引文，灰化率会不同（方向不变：单端点/代词句式仍灰，翻转句式仍翻）。
- 迭代 3 相对迭代 2 也有真改进（新关系原语、receptor 类别、Wnt 场景 success、S3 全绿、drawio/往返证明），本报告不主张整体回滚，只主张对新增**门禁的触发策略**做上述外科手术。

## 附：实验复现命令

```bash
# 快照提取
git archive 359d722 submission/ | tar -x -C /tmp/autopsy/it2   # 迭代2
git archive bb2b85e submission/ | tar -x -C /tmp/autopsy/it3   # 迭代3
# 36 句语料审计（§2）
cd /tmp/autopsy/it3/submission/src && python3 <audit-corpus.py>
# 管道 A/B（§3）
python3 /tmp/autopsy/ab.py cases/s1_egfr_paper cases/s2_nfkb_paper cases/s3_wnt_paper cases/s4_receptor_gate
# 测试材料考古（§5）
git -C challenge-83d4f050 diff f20d72f 15b18fc -- tests/real/
```
