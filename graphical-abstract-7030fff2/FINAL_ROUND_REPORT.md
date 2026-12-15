# REPORT — graphical-abstract-7030fff2（最终轮）

## 1. 对照表（量规 → 原状 → 对手 → 动作）

| 量规点 | 原状 | 对手 | 动作 |
|---|---|---|---|
| 完成度 15 | 任一 warning 即 partial | SanJin-Z 警告不降级 | `derive_status()`：仅 error/blocking/未填契约/交付物无效才降级 |
| 正确性 15 | PDF 记为不可读，无法回证 | NCW/zrescent 用 pdftotext | 真解析 PDF + 逐页索引，引文带页码 |
| 完整性 5 | 四要素来源覆盖无记录 | jiang123asad 有覆盖校验 | `coverage.four_elements` + 辅助信息检查 |
| 可核验 5 | 有 provenance | export_checks 绑定 sha256 | `visual_inspection.json` + 预览哈希 |
| 使用增益 25 | 仅自述清单 | 多为自述 | 同运行朴素基线实测对照 + 并排预览 |
| 创新 15 | 关系语义/台账/表驱动 | Zrescent 编码规则 | 新增 `scale_bar`；结果栏加宽高亮 |
| 可靠 10 | 回退链 + 兜底 | 契约/占位符校验 | 契约 5 种形状兼容 + 占位符扫描 |
| 生态 10 | SKILL.md 21.3KB | 3–12KB + references | 7.2KB + 3 篇 references + README/SUBMISSION |

## 2. 关键修复（代码与运行证实）

1. **成功路径到不了 success**：PDF 被记为不可读 → `anchor_blob` 空 → warning → partial；排版 warning 同样降级。现 PDF 可解析、警告分级，PDF 案例实测 `success`。
2. **spec 未写 materials 时忽略 case.json 材料**：`normalize_spec` 总建空列表使 `setdefault` 失效。已显式回退（缺材料现报 `material_missing`）。
3. **契约形状**：`{"required_fields":[...]}` 旧实现把键名当字段，值全 None。现兼容并回填（实测 7/7 有值）。

## 3. 验证（真实输出）

- `run_tests.py`：**30/30**（21 用例 + 7 组结构断言 + 变异 + 字节保持）；改动前 21/21。
- 新用例 `spec_pdf.json`（9 条引文带 page、契约全填 → success）、`spec_scalebar.json`（比例尺入图且长度回证 → success）。
- 异常路径：缺 spec / spec 损坏 / 材料全缺 / 无文本层 → 均留下合法 `result.json`（failed/partial + code）。
- 端到端：复制到 `/tmp/e2e-<cid>/weekly-skill` 按 SKILL.md 运行 → success，产物齐全，不依赖原目录。
- 包检查：23 个 UTF-8 文本文件、363KB、无二进制/符号链接/`__pycache__`，`.py` 全过 `py_compile`。

## 4. 预期收益

**+3 ~ +8（约 79–84），置信度 65%。** 依据：状态修复直接改善完成度观感；PDF 回证补上机器证据；SKILL.md 减重 66%；基线对照填补增益空白。历史 68–76.33、近期最高 81.67、中位 72.7。

## 5. 风险与未解决

- 官方案例本地不可运行，真实分数未验证；`gain_report.json` 标注为自测对照。
- 扫描件 PDF 无文本层 → `sources_not_verifiable` → partial（诚实降级）。
- flow 改不等宽（结果栏 1.24×），5 个 flow 用例已目检；短文本图下方留白仍多（未做字号自适应）。
- 并排 PNG 多一次 LibreOffice 转换（约 8s，<1% 预算；`GA_GAIN_COMPARE_PNG=0` 可关）。
- 机制图实体密集时关系线仍可能贴边（既有检查仅 info）。
