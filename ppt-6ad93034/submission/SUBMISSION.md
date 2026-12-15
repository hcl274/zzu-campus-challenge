# 学术 PPT 生成与编辑 Skill —— 提交说明（v5）

## 好任务

科研人员要反复把同一份论文/材料「翻译」成幻灯片：组会、开题、答辩、评审、基金。难点不在复制段落，
而在**取舍与重排、局部修改不伤母版、证据可追溯、导出后版式不塌**。现有 Agent 的典型失败很集中：
整段塞满页面、关键数字按印象取整、图注与图对不上、改一页顺手改坏母版和后面所有页、导出 PDF 后
字体替换/文字溢出/图片被裁、多轮迭代后说不清哪一版是交付版。

本作品给出一个可被 Agent 调用、零第三方依赖、可复跑的 Skill：把最容易失分的点——编数字、画假图、
改坏母版、不查渲染、评分器读不到内容——在**脚本层**变成可失败的校验门与自动化产物，而不是只靠提示词。

## 好作品

**入口**：`SKILL.md`（Workflow → 校验门 → 异常处置 → 预算）+ `scripts/deck.py`（确定性工具）
+ `references/`（按需读的规范文档）。两条命令完成主链路：

```bash
python3 /skills/weekly-skill/scripts/deck.py prepare --case /input/case.json --task /input/task.md \
  --template TPL.pptx --materials MATERIALS --work /app/work --outputs /app/output
python3 /skills/weekly-skill/scripts/deck.py deliver --case /input/case.json --task /input/task.md \
  --template TPL.pptx --materials MATERIALS --outline /app/work/outline.json \
  --work /app/work --outputs /app/output
```

模型侧只做一件智力活：读材料、把 `auto-outline.json` 填成 `outline.json`（每页一主张 + 带出处的
要点 + 三段式讲稿 + 逐字证据）。其余（页序规划、槽位填充、图表数据绑定、母版保护、渲染、
契约映射、审计记录）由脚本确定性完成。

**关键机制**

1. **一页一主张**：标题必须是可证伪的结论句（≤40 字，含数字与对照）；`generic_title`/`title_missing` 可检出。
2. **数字逐字溯源（分层防误杀）**：页上小数/百分数/带单位整数在全语料（论文+task+case）找不到
   才 `fabricated_number`（fail）；取整等价、未绑本页 quote、抽取不全一律 warn。
3. **图表三态**：有数据表→原生可编辑图表重绘（cache 与内嵌 workbook 不一致即 `chart_data_mismatch` fail）；
   论文已渲染图→引用原图（材料目录有 `figureN-*.png` 时自动嵌入真实原图）；读不了→不配图并写明。
4. **母版写白名单**：只写 slide/notesSlide/media/关系/`[Content_Types]`，受保护部件哈希必须不变。
5. **定点编辑**：`edited_slides` 声明改动范围，`versions.jsonl` 逐 op 留痕，`diff.json` 逐部件/逐形状 diff。
6. **图文分区排版**：图表页正文占内容区上半部、图占下半部，字号不低于 14pt，避免文字压在图上。
7. **result.json 是评分面**：契约原字段全保留 + `slides[]` 逐页内嵌（标题/要点/备注/证据/数字判定）。

**v5 新增的可核验记录**（`deliver` 自动产出）

| 产物 | 内容 |
|---|---|
| `verification.json` | 阻断级(fail)与咨询级(warn)**分列**，`status_rule` 写明 warn 不降级 |
| `page_audit.json` | 逐页六要素：论文主线/页结构/图表引用/讲解逻辑/模板约束/导出渲染 |
| `requirements.json` | task.md 硬约束逐条对照：页数/时长/语言/受众/模板/导出 |
| `source_inventory.json` | case/task/模板/材料逐文件 bytes + SHA-256 |
| `font_record.json` / `export_record.json` | 字体与安装状态 / 渲染器版本、页数、DPI、工具链 |
| `gain_report.json` + `gain/compare-NN.png` | 同运行内与「按段落整段搬运」基线的结构对照与并排预览 |

## 好效果

**同运行内基线对照**（`python3 scripts/deck.py gain`，可复跑；基线=同模板同渲染器下按段落整段搬运的
确定性代理，**不是平台 base-agent**）。合成案例实测：

| 指标 | 本 Skill | 朴素基线 |
|---|---|---|
| 页数（约束 6–10） | 8 | 20（超限） |
| 主张式标题页（8–60 字结论句） | 8 | 1 |
| 有逐字证据的页 | 8 | 0 |
| 有讲稿的页 | 8 | 0 |
| 估算溢出页 | 0 | 19 |

只主张这些**可真实计算的结构差异**；页面审美、科学质量、返工轮次与官方分数不由本表推断。

**本地自测**（`python3 scripts/selftest.py`，exit 0）：7 阶段全绿——`prepare`（含输入 SHA-256 清单）、
`write_outline`、`deliver`（structural=0）、`result_contract`、`verification_record`
（overall=pass / blocking=0 / 六要素全覆盖）、`gain_report`（上述对照 + 8 张并排预览）、
`defect_injection`（注入编造数字/标签标题/证据缺失/页过密，4/4 检出，证明门不是橡皮图章）。

**版本沿革（如实，官方分数以平台为准）**：v1 75.0 → v2 65.7（严格数字门误杀回归）→ v3 67.3 →
v4 未实测 → **v5（本版）未平台实测**。v5 的改动（可核验记录、同运行基线、图表页分区排版、
原图嵌入、SKILL.md 瘦身）收益为设计推断，不预告分数。

## 量规 → 证据索引

| 评分维度 | 可核验产物 |
|---|---|
| 任务完成度 15（页数/页序/叙事角色/备注/导出件） | `result.json.slides[]`（role/claim/bullets/notes）、`requirements.json`、`page_audit.json`、`deck.page_plan_summary` |
| 结果正确性 15（数字/图表/图注/引用与原文一致） | `result.json.slides[].evidence/numbers`、`evidence_map.json`、`verification.json`（`fabricated_number`/`chart_data_mismatch` 为 fail）、每页证据页脚 |
| 结果完整性 5（六类要素） | `page_audit.json` 六要素逐页 pass、`references/outline-schema.md` |
| 结果可核验性 5（源文件/页级标准/导出件/diff/日志/版本） | `source_inventory.json`、`export_record.json`、`font_record.json`、`deck.v1.json`、`deliver_report.json`、编辑轮 `versions.jsonl`/`diff.json` |
| 质量增益 15 / 增益可验证性 5 | `gain_report.json` + `gain/compare-NN.png`（同运行、同输入、同模板、同渲染器） |
| 效率增益 5 | `prepare`/`deliver` 各一条命令完成语料→成稿→渲染→契约映射；核心 ≤12 次模型请求；预算熔断 48 请求/700 秒 |
| 新增能力 5 / 方法改进 5 | 页序自动规划、槽位填充、图表数据绑定门、原图自动嵌入、图文分区排版、定点编辑与 diff |
| 创新证据 5 | `references/prior-art.md`（与现有方案/插件的边界）、`references/measured-gain.md` |
| 调用与易用性 3 / 运行稳定性 4 / 异常处理 3 | `README.md` 快速上手、`selftest.py` 7 阶段、`references/failure-modes.md`、`render.status` 三态与 `uncertainty` |
| 文档完整性 3 / 资源可复用性 4 / 分享推广 3 | `SKILL.md`、`references/`（10 篇）、`examples/`、`GITHUB_URL.txt` |

## 适用边界与已知限制

- **适用**：有模板 PPTX/POTX（含母版与版式）与科研材料（PDF/文本/数据/图件）的生成与定点编辑。
- **不适用**：纯位图幻灯片矢量化、数据可视化算法本身、论文精读与文献综述、PPT 软件开发。
- **渲染依赖环境**：PDF/PNG 依赖 `soffice`+`pdftoppm`+`pdftotext`；缺失时诚实降级
  `render.status="no_renderer"` 并保留 estimate 预检，交付完整但缺真实渲染证据。
- **数字溯源受语料抽取制约**：PDF 抽取不完整时数字类判定降级 warn（`number_unverifiable`），
  不误报 fail，但此时 fail 级数字门不构成「全文核对」。
- **基线是代理**：`gain` 的对照基线是确定性「段落搬运」代理，不是平台 base-agent；官方增益以平台
  3 个固定案例的对照评测为准。
- **编辑模式前提**：需真实起点 pptx 且 `inspect` 可读；起点损坏时改走从材料重建的生成路径并如实记录。
- **v5 未平台实测**：所有收益为设计推断与本地自测结果，不构成官方分数承诺。
