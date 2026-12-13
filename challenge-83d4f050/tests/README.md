# 本地测试用例（提交包之外）

非正式、抽象/合成材料，仅用于验证工具链，不构成正式答案，不冒充官方案例。

| 夹具 | 覆盖点 |
|---|---|
| `spec_linear.json` | 线性激活链 A→B→C→D（flow） |
| `spec_branch_feedback.json` | 分支 + 抑制性反馈环（flow） |
| `spec_multicompartment.json` | 多区室（extracellular/membrane/cytosol/nucleus）+ 结合/激活/磷酸化/易位/抑制 + 负反馈 |
| `spec_samename.json` | 同名不同类型节点（TP53 基因 vs TP53 蛋白，保持独立，info 提示） |
| `spec_unknown_direction.json` | 无向结合边 + 未知方向关联（associates + uncertainty）+ 图例未解释的自定义颜色（warning） |
| `spec_complex_labels.json` | 超长标签换行 + 自环（autoregulation，warning） |

负例（`run_tests.py` 断言其触发预期检查码，见 `NEGATIVE` 表）：

| 夹具 | 覆盖点 | 预期检查 |
|---|---|---|
| `spec_unsourced.json` | 某实体无来源 | `unsourced` |
| `spec_fabricated_number.json` | `attrs` 数值不在材料中（带 `_material_text`） | `number_not_in_materials` |
| `spec_paraphrased_quote.json` | 改写后的引用逐字不匹配材料 | `quote_not_found` |
| `spec_direction_flip.json` | 声明方向与自身引文相反（y→x 但引文为 "Kinase X activates protein Y"） | `direction_corrected`（并自动更正为 x→y） |

真实通路回归（`REAL` 表，材料在 `tests/real/<name>/material.txt`）：
除 0 error、三格式导出有效外，`run_tests.py` 还断言：同 spec 二次渲染 SVG **字节一致**（确定性）、`editability_proof.json` 为 `proven`（副本改名→重导出→像素校验）、`diagram.drawio` 存在。

| 夹具 | 通路 | 覆盖点 |
|---|---|---|
| `real/jakstat` | JAK-STAT 信号 | 希腊字母（IFN-γ/IFNGR1/2 转写匹配）、结合+激活同对多边、磷酸化 +P 徽标、胞质→核易位、SOCS 负反馈、2.5-fold 数字溯源、方向审计全 verified |
| `real/tgfb` | TGF-β/SMAD 信号 | 双受体磷酸化、SMAD 复合物入核、SMAD7 负反馈、COL1A1 靶基因 |
| `real/mapk` | EGFR→RAS→RAF→MEK→ERK 级联 | EGFR **受体图标跨膜带（双层缺口）**、同对多边、被动语态招募、required-for / downstream / upstream 句式、自磷酸化（autophosphorylates）、+P/−P 徽标、DUSP6 负反馈、3.1-fold 数字溯源 |
| `real/nfkb` | TNF→TNFR→IKK→IκB→NF-κB 经典通路 | TNFR1 受体图标、被动语态激活、IκBα 磷酸化/泛素化/蛋白酶体降解（Ub 徽标）、loss-of-function 句式、NF-κB 入核、IκBα 负反馈、2.5-fold 数字溯源 |
| `real/pi3k` | PI3K/AKT/mTOR 通路 | INSR 受体图标、PIP2→PIP3 转化、Thr308/Ser473 双位点磷酸化、PTEN 去磷酸化、AKT 抑制 FOXO（被动语态 + 最早动词优先：inhibited by phosphorylation 判为抑制而非修饰）、S6K→IRS1 磷酸化负反馈、3.2-fold 数字溯源 |

复现：

```bash
cd challenge-83d4f050
python3 tests/run_tests.py          # 全部合成夹具跑一遍，打印结果
python3 submission/src/runner.py --selfcheck
```

预期：15 个用例全通过（exit 0）；真实通路 5 例为 `success`（0 error、0 warning、stable、editability=proven、drawio=true）；`spec_unknown_direction` 报 1 条 warning（图例颜色）、`spec_complex_labels` 报 1 条 warning（自环，方向审计对自环判 verified）；全 0 error。
