# 本地测试用例（提交包之外）

非正式小型材料，仅用于验证工具链，不构成正式答案。

- `spec_flow_signal_pathway.json` — 5 节点信号通路（激活/抑制），flow 布局
- `spec_hierarchy_cell.json` — 细胞/细胞器/代谢物层级（含中文标签），hierarchy 布局
- `spec_concept_network.json` — 4 节点无向网络（含缺证与双向因果矛盾），concept 布局
- `spec_compartment_circadian.json` — 昼夜节律负反馈（细胞核/细胞质两区室 + 反馈环），compartment 布局
- `spec_chart_bar.json` — 柱状图（series/rows + 误差 + 逐点来源），chart 案例

复现：

```bash
cd challenge-98e5a474
python3 submission/src/runner.py --spec tests/spec_flow_signal_pathway.json --work /tmp/w --out /tmp/o
python3 submission/src/runner.py --spec tests/spec_compartment_circadian.json --work /tmp/w2 --out /tmp/o2
python3 submission/src/runner.py --spec tests/spec_chart_bar.json --work /tmp/w3 --out /tmp/o3
```

预期：`figure.svg/png/pdf` + `result.json` + `provenance.json` + `preflight.json`
+ `source_check.json` + `materials.json` + `probe.json`；chart 案例另产出
`data_map.json`。`result.json` 含基线字段 `parse.status`/`case_status`/
`artifact`/`evidence`/`verification`/`change_log`/`missing_information`/
`uncertainty`，且 `checks.figeye.summary` 含渲染级质检结果。

## 真实材料测试（real-materials/）

用真实科学通路材料（自噬/昼夜节律/UPR/FOXO3/数据表）做端到端测试，spec 中的
quote 均为材料逐字摘录，验证 100% 溯源锚定、反馈环/区室/图表正确性。

```bash
cd challenge-98e5a474
for t in autophagy circadian upr foxo3 chart; do
  python3 submission/src/runner.py --spec real-materials/$t/spec.json \
    --input "$(pwd)" --work /tmp/rm_$t --out /tmp/rmo_$t
done
```
