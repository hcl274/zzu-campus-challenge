# SOURCES.md — tests/real/ 测试材料的真实出处与取数说明

本目录为科研图形摘要 Skill 的**真实文献测试材料**。所有数值与引文均来自开放获取论文原文，未做任何编造或修改。两条事实台账（facts_mechanism.json / facts_table.json）中的 fact id 分别在各自 spec（spec_mechanism.json / spec_table.json）内解析，互不混用。

---

## 1. 机制图材料（material_mechanism.txt / facts_mechanism.json / spec_mechanism.json）

**论文**：Tomita M, Kawakami H, Uchihara J, Okudaira T, Masuda M, Matsuda T, Tanaka Y, Ohshiro K, Mori N.
*Inhibition of constitutively active Jak-Stat pathway suppresses cell growth of human T-cell leukemia virus type 1-infected T-cell lines and primary adult T-cell leukemia cells.*
Retrovirology 2006;3:22. **开放获取（BioMed Central）**
- PMCID: [PMC1483830](https://pmc.ncbi.nlm.nih.gov/articles/PMC1483830/)
- DOI: [10.1186/1742-4690-3-22](https://doi.org/10.1186/1742-4690-3-22)

**全文来源**：Europe PMC 全量 JATS XML（`https://www.ebi.ac.uk/europepmc/webservices/rest/PMC1483830/fullTextXML`，2026-12-13 下载）。material_mechanism.txt 中每个句子都是该 XML 的逐字句（含原文的 `[n]` 引文标记与 `Figure x` 标记），句末 `[来源定位]` 为 XML 中的节名+段号：
- `Background, p1–p3` = 论文 Background 节第 1–3 段；
- `Results §"…", p1` = Results 下相应小节标题的第 1 段（小节标题为论文原文，例：`Constitutive tyrosine phosphorylation of Stat3 and Stat5 in HTLV-1-infected T-cell lines`）；
- `Conclusion, p1` = Conclusion 第 1 段；`Abstract` = 摘要原文。

**取数说明（机制材料中的数值）**
- G1/S 期比例（52%→72%、51%→83%、35%→44%；36%→18%、36%→8%、51%→43%）：取自 Results §"AG490 induces cell-cycle arrest and apoptosis of HTLV-1-infected T-cell lines" p1 的长句（即 Fig 4C 数值句），原文为单句；因事实台账要求 ≤30 词，F2/F3 引用该句中的两个连续逐字片段（`the increased proportion of cells in G1 phase […]` 与 `decreased percentage of cells in S phase […]`），材料中保留完整原句。
- 13 months：Background p1 句 `The prognosis of ATL patients remains poor with a median survival time of 13 months in aggressive cases [5].`
- 25/50 μM、24/48 h：Results §"AG490 inhibits the cell growth…" p1 句（F4）。
- F14（`Constitutive phosphorylation of Jak1, Jak2 and Jak3 was observed in MT-2 and HUT-102 cells`）与 F30（EMSA 探针描述）同 F2/F3 一样是长句中的连续逐字片段，材料中保留了完整原句。

**spec 与事实一致性约定**
- spec_mechanism.json 中所有 `sources` 引用的 F 编号全部存在于 facts_mechanism.json；每条 fact 的 `text` 均逐字出现在 material_mechanism.txt 中（空白折叠后逐字比对）。
- 论文明确给出的关系用受控 kind 表示：Jak 磷酸化 Stat（phosphorylates，F11/F20）、Stat 二聚化入核（translocation，F11）、Stat-DNA 结合（binds，F18/F19）、Stat 直接靶基因 pim-1/c-myc（transcription_up，F22）、Stat 调控 XIAP/survivin（transcription_up，F23）；AG490 抑制 Jak（inhibits，F6/F21）、AG490 下调 cyclin D2/Cdk4/XIAP/survivin/Pim-1/c-Myc（inhibits，F9/F10/F24/F29）、AG490 上调 p53/p21（activates，F12/F13）。
- IL-2R→Jak 的 `activates`（r1）依据 F8（`One of the well-documented signalling pathways mediated by IL-2R is Janus kinase (Jak)-Signal transducers and activators of transcription (Stat) [7].`）。
- 论文未直接陈述的上下游关系（例如 Jak→cyclin D2 的直接调控）**未写入** spec；cyclin D2/Cdk4/p53/p21 仅通过 AG490 的直接效应入图。
- 下游蛋白（cyclin D2、Cdk4、p53、p21、XIAP、survivin、Pim-1、c-Myc）的 compartment 为教科书常规定位（论文未明示其亚细胞定位），仅用于版面布局，已在 spec notes 中注明。
- 事实 F1、F25–F28 为材料中的背景/核心结果/结论句，spec 未直接引用（已在其 note 字段标注）。

---

## 2. 图表数据材料（table_response.csv / facts_table.json / spec_table.json）

**论文**：Oliveira KM, Binda NS, Lavor MSL, Silva CMO, Rosado IR, Gabellini ELA, Da Silva JF, Oliveira CM, Melo MM, Gomez MV, Melo EG, Ceña V.
*Conotoxin MVIIA improves cell viability and antioxidant system after spinal cord injury in rats.*
PLoS ONE 2018;13(10):e0204948. **开放获取（CC BY 4.0）**
- PMCID: [PMC6171875](https://pmc.ncbi.nlm.nih.gov/articles/PMC6171875/)
- DOI: [10.1371/journal.pone.0204948](https://doi.org/10.1371/journal.pone.0204948)

**全文来源**：Europe PMC 全量 JATS XML（`https://www.ebi.ac.uk/europepmc/webservices/rest/PMC6171875/fullTextXML`，2026-12-13 下载）。

**取数位置**：Results 节 §1.5 "Cell death"（属于 "First stage: Determining the best MVIIA dose"）中 Fig 4D 数值句，逐字原文：

> Cell death values (mean ± standard deviation) were 85.81% ± 15.62, 93.96% ± 14.99, 77.43% ± 3.62, and 84.97% ± 13.47 for MVIIA 2.5 μM rats, MVIIA 5 μM rats, MVIIA 10 μM rats, and MVIIA 20 μM rats, respectively (Fig 4D) (S1 Fig).

table_response.csv 即该句的逐字转录（4 个剂量组 × mean ± SD），未改动任何数值；**无图读数、无近似**。CSV 表头为 `Group,Mean,SD`。

**口径说明**
- 数值为细胞死亡比例（cell death），以 PLA 安慰剂组归一化为 100%，依据 Fig 4 图注末句：`The data were normalized in relation to PLA (100).`（F3）。因此 chart 的 unit 为 `%`（% of PLA），spec notes 已注明。
- 原文同段上一句对 10 μM 组写为 `MVIIA 10 μM rats had lower cell death values than PLA rats (22.57% ± 3.62 and 100%, respectively; p < 0.05)`，与 Fig 4D 数值句及图注 d) 的 `77.43% ± 3.62` 不一致，疑为原文口径混用/笔误；本材料**忠实采用 Fig 4D 数值句与图注**，并在 SOURCES.md 此处注明，未自行调和数值。
- 实验设计依据 Fig 3 图注（F5：SCI 后 4 h 给药，4 个剂量组）；检测方法依据 Materials and methods §8.2 Cell death（F6：ethidium homodimer-1 live/dead 染色）。

**spec 与事实一致性约定**
- spec_table.json 中 chart 采用表驱动写法：`"source_file": "table_response.csv", "category_column": "Group", "value_column": "Mean", "error_column": "SD"`，不内联数值。
- spec_table.json 的 `sources`（F1/F2/F3）在 facts_table.json 中解析；F1+F2 拼接后恰为论文 Fig 4D 数值句全文。
- 检查脚本 check_consistency.py 会验证：CSV 数值可从 F1 文本中解析得到且一致。

---

## 3. 文件清单（tests/real/）

| 文件 | 作用 |
|---|---|
| material_mechanism.txt | 机制图材料的逐字摘录（PMC1483830） |
| facts_mechanism.json | 机制 spec 的事实台账（F1–F30） |
| spec_mechanism.json | 机制图 spec（schema 2，entities/relations/numbers/compartments） |
| table_response.csv | 真实分组数据（PMC6171875，4 组 × mean ± SD） |
| facts_table.json | 表格 spec 的事实台账（F1–F6，辅助文件） |
| spec_table.json | 表驱动图表 spec（schema 2，charts.source_file 指向 CSV） |
| check_consistency.py | 一致性校验脚本（fact id 覆盖 / 逐字包含 / CSV 数值核对） |

> 任务要求的 6 个文件之外，facts_table.json 与 check_consistency.py 为自加的辅助文件（同样位于 tests/real/ 下），供 spec_table.json 的事实解析与回证测试使用。
