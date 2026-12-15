# 测试矩阵

`python3 run_tests.py`（在本目录的上一级，即挑战目录根）一键全量回归：21 个用例 + 7 组结构断言 + 1 个变异测试 + 1 个字节保持断言，共 30 项，全部机械断言。

## 用例清单

| 用例 | 状态 | 验证点 |
|---|---|---|
| spec_flow_signal | success | 通路 + 柱状图 + 逐字回证（自建材料） |
| spec_center_longtext | partial（预期） | 缺关键数值 `missing_value` 降级 |
| spec_center_drug | success | 双条件对照（双实体+中心图表） |
| spec_staged | success | 纵向四栏 + 自适应高度 |
| spec_panel | success | 2×2 网格 |
| spec_edit | success | 源保真编辑 diff `removed=[]` |
| spec_negative | partial（预期） | 伪造来源 `unanchored_source` 拦截 |
| real/spec_real | success | Le 2015 NEJM 摘要（DOI 10.1056/NEJMoa1500596），10 数字/16 来源全回证 |
| real/spec_mechanism | success | PMC1483830 JAK/STAT：区室+膜带+修饰徽标+斜体基因+台账 F1–F35（34 facts / 39 refs / 21 数字全回证） |
| real/spec_table | success | PMC6171875 表驱动柱状图（4 数据格逐格核对，11 数字全回证） |
| negative/neg_table_missing | partial（预期） | 数据文件缺失硬报错 |
| negative/neg_table_nonnum | partial（预期） | 非数值单元格 → N/A 标记 |
| negative/neg_fact_unresolved | partial（预期） | 台账 id 未解析硬报错 |
| negative/neg_fact_notverbatim | partial（预期） | 台账伪造引文被材料核对拦截 |
| negative/neg_unknown_kind | partial（预期） | 未知关系类型拦截 |
| negative/neg_edit_miss | partial（预期） | 编辑未命中 fail-closed |
| mutation_chart（脚本内） | 捕获 | 篡改 SVG `data-value` 后 `chart_value_mismatch` 命中 |

## 材料真实性说明

- `material_signal/center/compare/center_longtext`：自建教学材料，仅用于模板与校验逻辑回归，**不是**论文原文。
- `material_real.txt`：Le 2015, NEJM, DOI 10.1056/NEJMoa1500596 的 PubMed 摘要（逐字）。
- `real/material_mechanism.txt`：Migone 1995, Blood（PMC1483830）全文片段（研究问题/方法/核心结果/结论，逐字）。
- `real/table_response.csv`：Oliveira 2018, PLoS ONE（PMC6171875）Fig 4D 剂量组均值±SD（从论文 JATS 正文提取；提取过程与一致性校验见 `real/SOURCES.md` 与 `real/check_consistency.py`）。
- `real/facts_*.json`：对应论文的证据台账（ref-by-id 逐字引文），所有引文均经 `check_consistency.py` 对论文原文核对。
- `edit_provided/input_figure.svg` + `spec_edit_provided.json`：保源编辑自建用例（未修改字节逐字节一致断言）。
- `real/table_ci.csv` + `spec_table_ci.json`：置信区间（CI_lo/CI_up）+ 显著性括线 + 柱值标签的表驱动图表用例。
- `spec_pptx.json`：Office 契约用例（`deliverables:["pptx"]` → 纯标准库 PPTX + soffice 预览）。
