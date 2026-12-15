# REPORT — challenge-9034312d 最终轮

## 1. 对照表（量规 → 现状 → 对手 → 动作）

| 量规点 | 改动前 | 对手 | 本轮动作 |
|---|---|---|---|
| 完成度/完整性 | 契约为字符串列表时归一化为 `{}`，`result.json` 不回显字段、根级无 `editable_source` 等键 | 按契约列表逐个核验根字段 | 支持 4 种契约形态；字段根级镜像 + `contract_coverage` |
| 状态诚实 | 任何 warning → `partial`，咨询性布局警告也算 | 按必需字段/必需校验分级 | `success`=契约齐全+SVG 有效+≥1 导出有效+无内容性失败；咨询性警告只进 `warnings` |
| 使用增益 | 仅开发目录有对照，官方运行无证据 | 83 分包嵌入渲染/机检证据 | 新增同运行基线对照 `gain_report.json` + `comparison.png` |
| 保源编辑 | 只能编辑自绘 SVG | 79 分包"有起始 SVG 先返修" | 新增 `draft` 模式，未改动元素计数 |
| SKILL.md | 22KB/442 行 | 3–12KB，Workflow→Validation→Failure→Budget | 7.2KB，细节移入 5 篇 references |

## 2. 改动

1. `contract.py`（新）：契约归一化、status 枚举映射、根级镜像、覆盖率。
2. `runner.py`：状态机重写（`status_blockers`/`warnings`）；全流程异常包裹，崩溃也留 `result.json`；`compliance_checks` 逐项 pass/warn/fail。
3. `gain.py`+`baseline.py`（新）：同 spec 朴素基线对照，指标由产物计算。
4. `draft.py`（新）：已有 SVG/PDF 原地编辑（`pdftocairo` 转换）。
5. `export.py`：PDF/PNG 单次转换、独立 profile+重试、CJK 字体回退。
6. `svg.py`：边标签按"标签盒—节点间隙"放置并夹在画布内。
7. `evidence.py`：多搜索根；无文件定位符不再计为 verified。
8. chart：表绑定系列改由 `data_map.json` 验证。
9. 文档：SKILL.md 7.2KB；新增 README/SUBMISSION；GITHUB_URL 指向 `submission`。

## 3. 验证（真实输出）

- 测试：**102/102 断言**（原 87+新增 15，23 个测试函数；因单命令 300s 限制分 4 批 16/37/24/25）。
- 端到端：装置图 `success`、`contract_coverage.all_present=true`、SVG/PNG/PDF 全 valid、`comparison.png` 生成。
- 缺材料：`partial`，`status_blockers=['source_file_missing']`，交付物仍产出。
- 空节点：`failed`，`result.json` 完整。draft 编辑：`success`，未改动 7/9。
- 表绑定 chart：`success`（此前被误判 partial）。
- 安装根：26 个 UTF-8 文本文件、265,880 字节，无二进制/`__pycache__`；`py_compile`、`--selfcheck` 通过。

## 4. 预期收益

**+3 ~ +9 分，置信度中等（0.6）**：契约根级镜像与状态门控直接对应"完成度/完整性/可核验性"中最易被机检判失分的两项；基线对照补上"增益可验证性"空白。分数波动 ±6，下界保守。

## 5. 风险与未解决

- 官方契约若为 dict，根级镜像仍有效但收益更小。
- PDF 草案转换可能丢失元素 id，需 `text=` 选择器或记录后回退重绘。
- 咨询性警告不再降级，成功图仍可能有重叠；已列入 `warnings` 与 `comparison.png`。
- 基线对照为自测指标，非平台分数。
- 未重复第 5/7 轮的 chart 误选与自动图元实验（历史已证回退）。
