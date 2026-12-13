# 增益测量报告（A/B 实测）

A = 同 spec 用 matplotlib 默认值直绘；B = 本 Skill 全流水线（合成输入，非官方案例）。

| 指标 | 基线 A | 本 Skill B |
|---|---|---|
| 可编辑 `<text>` 数 | 0 | 23 |
| 元素可寻址 id 数 | 0 | 11 |
| 逐元素来源映射 | 0 | 5 |
| 机器检查项 | 0 | 0 |
| 合约字段回填 | 0 | 3 |
| 状态 | — | success |

- 复现性：同 spec 两次渲染 SVG **字节一致** = `True`。
- 可编辑性闭环证明（副本改名→重导出→像素校验）= `proven`；draw.io 第二源 = `True`。

## 缺陷注入矩阵（8 类，基线全部静默直绘）

| 注入缺陷 | 预期拦截检查 | 拦截成功 | 实际触发 |
|---|---|---|---|
| unsourced | `unsourced` | True | missing_source, unsourced |
| fabricated_number | `number_not_in_materials` | True | attr_missing_source, number_not_in_materials |
| paraphrased_quote | `quote_not_found` | True | quote_not_found |
| flipped_direction | `direction_corrected` | True | direction_corrected |
| dangling_relation | `dangling_relation` | True | dangling_relation |
| receptor_off_membrane | `receptor_off_membrane` | True | compartment_empty, receptor_off_membrane |
| contradiction | `contradiction` | True |  |
| unknown_category | `unknown_category` | True | unknown_category |

- 拦截成功率 = **8/8**。翻转方向缺陷不仅被拦截，还由方向审计自动更正为 `[None, None, {'source': 'kinase', 'target': 'tf', 'type': 'phosphorylates'}]`。
