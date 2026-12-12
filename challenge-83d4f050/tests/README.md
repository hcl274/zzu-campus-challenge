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

真实通路回归（`REAL` 表，材料在 `tests/real/<name>/material.txt`）：

| 夹具 | 通路 | 覆盖点 |
|---|---|---|
| `real/jakstat` | JAK-STAT 信号 | 希腊字母、结合+激活同对多边、磷酸化 P 徽标、胞质→核易位、SOCS 负反馈、2.5-fold 数字溯源 |
| `real/tgfb` | TGF-β/SMAD 信号 | 双受体磷酸化、SMAD 复合物入核、SMAD7 负反馈、COL1A1 靶基因 |

复现：

```bash
cd challenge-83d4f050
python3 tests/run_tests.py          # 全部合成夹具跑一遍，打印结果
python3 submission/src/runner.py --selfcheck
```

预期：6 个夹具 SVG/PNG/PDF 均真实生成；`spec_linear`/`spec_branch_feedback`/`spec_multicompartment` 为 `success`（0 问题）；`spec_samename` 报 1 条 info（同名异类保留）、`spec_unknown_direction` 报 1 条 warning（图例颜色）、`spec_complex_labels` 报 1 条 warning（自环）；全 0 error。
