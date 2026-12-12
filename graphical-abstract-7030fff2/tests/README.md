# 本地测试用例（提交包之外）

自建非正式材料，仅用于验证工具链，不构成正式答案，不冒充官方案例。

| 文件 | 验证点 |
|---|---|
| `material_signal.txt` + `spec_flow_signal.json` | flow 版式、四要素、机制链（抑制/因果箭头）、柱状图+误差线+单位+图例、来源与数字逐字回证 |
| `material_center.txt` + `spec_center_longtext.json` | center 版式、长文本压缩、缺关键数值（`missing_value`）、比较基准、中心图表 |
| `spec_edit.json` | 局部编辑（set_label/recolor/move）与源保真 diff |

## 复现

```bash
cd graphical-abstract-7030fff2
python3 submission/src/runner.py --spec tests/spec_flow_signal.json --input tests --work /tmp/w1 --out /tmp/o1
python3 submission/src/runner.py --spec tests/spec_center_longtext.json --input tests --work /tmp/w2 --out /tmp/o2
python3 submission/src/runner.py --spec tests/spec_edit.json --input tests --work /tmp/w3 --out /tmp/o3
```

预期每个 `/tmp/o*` 生成 `graphical_abstract.svg/png/pdf` + `result.json` +
`provenance.json` + `source_check.json` + `preflight.json`；
`flow_signal` 与 `edit` 的 `result.json.status` 应为 `success`，
`center_longtext` 应因「缺数值 + 面板溢出」为 `partial`（这是预期行为）。
