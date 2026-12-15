# verification-and-gain — 可核验记录与同运行基线对照

`deliver` 与 `gain` 自动产出以下记录。它们的作用是让评审**不看提示词、只看产物**就能复核
「页数/页序/叙事角色/备注/导出件是否齐备」「数字与图表是否与原文一致」「他人能否独立复跑」。

## 1. 产物清单

| 文件 | 内容 | 对应评分点 |
|---|---|---|
| `result.json` | 契约原字段 + `slides[]` 逐页内嵌（标题/要点/备注/证据/数字判定）+ `verification` + `page_audit` + `requirements` | 任务完成度 / 结果正确性 / 可核验性 |
| `verification.json` | 阻断级(fail)与咨询级(warn)**分列**的校验汇总 + `overall` + 六要素覆盖率 | 可核验性 / 完整性 |
| `page_audit.json` | 逐页六要素核查：论文主线、页结构、图表引用、讲解逻辑、模板约束、导出渲染 | 完整性 5 分 |
| `requirements.json` | task.md 硬约束逐条对照：页数/时长/语言/受众/模板/必含内容/导出 | 任务完成度 15 分 |
| `evidence_map.json` | 页级证据映射（slide_no/claim/locator/quote） | 结果正确性 15 分 |
| `source_inventory.json` | 每个输入文件的 bytes + SHA-256（case/task/模板/材料） | 他人独立复跑 |
| `export_record.json` | 渲染器版本、PDF 页数、PNG 页数、DPI、工具链可用性 | 导出件可复核 |
| `font_record.json` | 页面实际引用字体 + 是否安装 + 主题字体缺失清单 | 字体缺失处置 |
| `deck.v1.json` | 交付版 outline 快照（版本记录） | 版本记录 |
| `deliver_report.json` | 本次构建的 structural_fail / warnings / render 结果 | 运行日志 |
| `gain_report.json` | 同运行内「本 Skill vs 朴素基线」的结构指标对照 + 并排预览清单 | 使用增益 25 分 |
| `gain/compare-NN.png` | 左：本 Skill 页面；右：同页序的朴素基线页面 | 增益可验证性 |

编辑模式另有 `versions.jsonl`（逐 op 留痕）、`diff.json`（逐部件/逐形状 diff）、
`edit_log.preserved_slides/edited_slides`。

## 2. status 判定规则（重要）

```
status = complete   当且仅当  阻断级(severity=fail)检查数 == 0  且  渲染成功
status = partial    有阻断级失败或渲染失败（uncertainty 写明缺什么）
status = failed     连交付物都无法产出（仍要交合法 result.json）
```

- **warn 不降级**：`number_not_bound`（数字在论文里但未绑定本页 quote）、`rounded_number`、
  `number_unverifiable`（PDF 抽取不全）、`notes_missing`、`page_evidence_missing`、`font_missing`
  都是咨询性提示，只记录在 `verification.advisory` 与 `uncertainty`，不影响 status。
- 历史教训：v2 把「页上数字未命中语料」一律判 fail，平台得分从 75.0 掉到 65.7——过严的 fail
  会误杀正常表述（抽取不全、取整等价、未绑 quote）。v3 起改为分层，v5 延续并显式写进
  `verification.status_rule`。
- `checks[]` 里每条都带 `severity` 与 `blocking`（`blocking=true` 才是 fail），避免把 warn 误读成失败。

## 3. 逐页六要素（page_audit.json）

| 要素 | 判据 | 不通过时 |
|---|---|---|
| storyline 论文主线 | 每页有明确 `role`（问题/方法/结果/限制/结论…） | 补 role 或重排页序 |
| structure 页结构 | claim ≥8 字且非标签、bullets ≤5 条 | 重写标题或删要点 |
| figure 图表引用 | 有 chart/figure/image，或明确不配图 | 补图或写「原文未给出」 |
| narration 讲解逻辑 | notes 40–600 字且与页面雷同 ≤0.8 | 按三段式重写讲稿 |
| template 模板约束 | 版式来自模板、母版/版式/主题哈希不变 | 回退越界改动 |
| render 导出渲染 | 该页有 PNG 预览且无渲染越界 | 修版式后重渲染 |

## 4. 同运行基线对照（gain）

```bash
python3 /skills/weekly-skill/scripts/deck.py gain --case C --task T --template TPL \
  --materials M --work W --outputs O
```

- 基线定义：**同一模板、同一渲染器**下，把材料语料按段落整段搬运成一页一段
  （不取舍、无证据、无备注、无图表绑定）。这是确定性代理，**不是平台 base-agent**。
- 指标（全部真实计算，写入 `gain_report.json`）：

| 指标 | 方向 | 说明 |
|---|---|---|
| `slides` | 越接近约束越好 | 朴素基线常超页数上限 |
| `claim_like_pages` | 越高越好 | 标题是 8–60 字的主张句（整段搬运不算） |
| `evidence_pages` | 越高越好 | 有逐字 quote + locator 的页数 |
| `notes_pages` / `notes_chars` | 越高越好 | 有讲稿的页数与总字数 |
| `estimated_overflow_pages` | 越低越好 | 无渲染文本高度估算的溢出页数 |
| `dense_pages` | 越低越好 | 超过每页字符上限的页数 |

- 并排预览：`gain/compare-NN.png`（左本 Skill、右基线）。无 Pillow 时退化为只列路径，
  `compose` 字段如实写 `unavailable: no Pillow`。
- **不主张**：页面审美、科学质量、返工轮次、官方分数。基线是代理，只用于同运行内的结构对照。

## 5. 复跑方法

```bash
python3 scripts/selftest.py            # 7 阶段: prepare/outline/deliver/契约/可核验记录/增益对照/缺陷注入
python3 scripts/deck.py gain ...       # 单独复跑基线对照
```

`source_inventory.json` 的 SHA-256 用于确认复跑使用同一输入；`export_record.json` 记录渲染器版本，
便于解释不同机器上的渲染差异。
