# REPORT — ppt-710fbc72（最终轮）

## 1. 量规 → 现状 → 对手 → 动作

| 量规点 | 改前 | 对手做法 | 动作 |
|---|---|---|---|
| 继承是否真实（正确性） | 仅关系链+主题指纹 | 模板部件哈希不变 | `template_integrity.json`：master/layout/theme 逐项字节或 c14n 比对 |
| 导出与 pptx 是否一致 | 无结构化产物 | 逐页 pass/fail 渲染报告 | `export_audit.json`（页数/可见文本/图片）+ `bounds_report.json`（越界、重叠） |
| 封面→结论页类型覆盖 | 无记录 | 多数对手无 | `coverage.json`（角色直方图+缺项+六类要素） |
| 能否独立复跑 | 仅 deviations | 环境报告+输入哈希 | `run_manifest.json`、`render_record.json`、`speaker_notes.md`；deviations 标"成品第 N 张" |
| 页级证据映射 | 页→来源标签 | claim→quote+locator | 逐条主张 `match/quote/locator`（含论文页码） |
| 状态模型 | PDF 缺失即 failed | complete 仅全通过时 | 统一 `success/partial/failed/blocked`+`status_label`，18 项 checks 驱动，咨询性发现只告警 |
| 调用易用性 | 需在安装目录运行 | 绝对路径入口 | 根 `run.py` 任意 cwd 可用，`--selfcheck` |

## 2. 改动

1. 状态模型：critical/major 决定状态，minor/info 只进 `warnings`；渲染失败降为 `partial`（非 `failed`），模板缺失为 `blocked`；支持契约 status 枚举映射。
2. 新增 `slidefit/audit.py` 与 8 个证据产物（完整性/导出/越界/覆盖/引文/diff/清单/备注）。
3. 版式修复：图表同页改图上表下分区（原重叠）；文本框回退置于标题下方；无标题占位符时标题改文本框（原丢弃）。
4. 解析修复：Markdown 标题、跨行摘要、`图 N` 图号、章节 PDF 页码（此前论文型案例只出 2 页）。
5. 一致性口径：起始稿为主、论文为副来源；`Fig. N`/`图 N` 按编号归一。
6. 页/幻灯片对齐修复（模板自带页导致错位）；安装根整理进 `submission/`（24 文件 / 242,840 B，SKILL.md 7,032 B），细节入 `references/`。

## 3. 验证（真实输出）

测试 12/12、58/58（基线一致）、新增 42/42。端到端（复制到 `/tmp/e2e-run/weekly-skill`，从 `/tmp` 运行）：`success (complete)`，`checks 18/18`，24 个文件，PDF 6 页 + 6 张 PNG。无 LibreOffice → `partial` 且继承校验仍通过；模板缺失 → `blocked`；损坏 → `failed`。论文型输入 8 页、9 条主张 100% 可定位。20 页耗时 11.9 s。全部 `.py` 通过 `py_compile`，包内无二进制。

## 4. 预期收益

**+3 ~ +9 分**（相对 76.33），置信度 0.55。依据：补齐量规点名的四类结构化证据与复跑清单（对应正确性/完整性/可核验性/增益可验证约 25 分）；状态不再被咨询性发现误降级；入口修复消除"装了跑不起来"。分数波动 ±6，单次测评可能不体现。

## 5. 风险

官方案例无法本地运行，行为改动仅在合成案例验证；契约含语义不明的文件类字段时仍判 `partial`（有意诚实降级）；扫描版 PDF 无文本层时引文会大量 `unmatched`；字体替换取决于评测机；收益区间为推断值。
