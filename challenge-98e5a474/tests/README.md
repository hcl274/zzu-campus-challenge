# 本地测试用例（提交包之外）

非正式小型材料，仅用于验证工具链，不构成正式答案。

- `spec_flow_signal_pathway.json` — 5 节点信号通路（激活/抑制），flow 布局
- `spec_hierarchy_cell.json` — 细胞/细胞器/代谢物层级（含中文标签），hierarchy 布局
- `spec_concept_network.json` — 4 节点无向网络（含缺证与双向因果矛盾），concept 布局
- `spec_compartment_circadian.json` — 昼夜节律负反馈（细胞核/细胞质两区室 + 反馈环），compartment 布局

复现：

```bash
cd challenge-98e5a474
python3 submission/src/runner.py --spec tests/spec_flow_signal_pathway.json --work /tmp/w --out /tmp/o
python3 submission/src/runner.py --spec tests/spec_compartment_circadian.json --work /tmp/w2 --out /tmp/o2
```

预期：`figure.svg/png/pdf` + `result.json` + `provenance.json` + `preflight.json`
+ `source_check.json`；`result.json.checks.figeye.summary` 含渲染级质检结果。
