# 本地测试用例（提交包之外）

自建非正式材料，仅用于验证工具链，不构成正式答案，不冒充官方案例。

| 文件 | 验证点 |
|---|---|
| `material_signal.txt` + `spec_flow_signal.json` | flow 版式、四要素、机制链（抑制/因果箭头）、柱状图+误差线+单位+图例、来源与数字逐字回证、spec sha256、PNG/PDF 二进制校验 |
| `material_center.txt` + `spec_center_longtext.json` | center 版式、长文本压缩、缺关键数值（`missing_value`）、中心图表、画布自动加高 |
| `material_compare.txt` + `spec_center_drug.json` | center 版式的双条件对照（双实体+中心对比图） |
| `spec_staged.json` | staged 版式（纵向四栏、内容自适应高度、画布自动加高） |
| `spec_panel.json` | panel 版式（2×2 网格） |
| `spec_edit.json` | 局部编辑（set_label/recolor/move）与源保真 diff |
| `spec_negative.json` | 负例：伪造来源被 `unanchored_source` 拦截，status 降级 `partial` |
| `material_real.txt` + `spec_real.json` | **真实已发表论文**（Le 2015, NEJM, DOI 10.1056/NEJMoa1500596，PubMed 逐字摘要）：10 数字/16 来源全回证 |

## 复现

```bash
cd graphical-abstract-7030fff2
for t in flow_signal center_longtext center_drug staged panel edit negative real; do
  python3 submission/src/runner.py --spec tests/spec_$t.json --input tests \
    --work /tmp/w_$t --out /tmp/o_$t
done
```

预期：`flow_signal`/`center_drug`/`staged`/`panel`/`edit`/`real` 为 `success`；
`center_longtext`（缺关键数值）与 `negative`（伪造来源）为 `partial`（预期行为，演示诚实降级）。

## 机械断言（每轮自动执行，无需人工）

- **数字逐字回证**：图中每个数字 token 必须在文本材料中命中；未命中记 `number_check.unanchored` 并在 SVG 页脚列出。
- **来源逐字锚定**：每个实体/关系/结论的 `sources[].quote` 必须在材料中命中。
- **确定性**：spec 的 sha256 写入 SVG/result；两次渲染逐字节一致，否则报 `non_deterministic_render`。
- **真实文件**：PNG 逐块到 IEND、`pHYs`→DPI；PDF `%%EOF`/MediaBox/字体嵌入/文本算子。
- **契约**：`output_contract` 每个键回填，`unfilled_output_contract` 为空才算完整。
