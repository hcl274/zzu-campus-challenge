# 冲榜提升规划（当前 70 → 目标 83+）

## 0. 差距分析（得分机制与现状）

- 得分 = `harbor_reward × 100`；reward = 3 个固定案例的 LLM 评测指标均值（trace 不评分）。
- 本作品 70.0（reward 0.7）；赛题最高 83.0（老鼠/小猫钓鱼）。差 13 分。
- 已确认的 83 分样本「公式」（hehekevin/boerproduct worklog + wxbde RUBRIC_MAPPING）与
  本作品的逐项差距如下。

| # | 83 分样本具备 | 本作品现状 | 差距 |
|---|---|---|---|
| 1 | **图表支持**（bar/line/scatter + data_map + 值回读） | 无 | ✗ 大（题面明示 "actual source data for charts"） |
| 2 | `render_evidence{png_width,png_height,nonbg_ratio,pdf_bytes,checker}` **嵌入** result.json | 仅 width/height/size，无 nonbg_ratio/checker | ✗ 中 |
| 3 | `verify_report.json` 机检（≥4 层/语义 id/纯 text/legend/content_map↔SVG 双向一致）嵌入 result.json | 有 checks 但无双向一致核对报告 | ✗ 中 |
| 4 | 逐元素 `edit_diff{element_id,changed,before,after}` 嵌入 | 仅 changed/added/removed 集合 | ✗ 小-中 |
| 5 | skeleton-first（先写全部 output_contract 键 + status=partial，再细化） | 结束时一次性写 | ✗ 中（崩则零分） |
| 6 | 预算护栏（48 请求/700s 警戒线、breadth-first） | SKILL.md 未强制 | ✗ 小-中 |
| 7 | 生物**区室/膜**表达（figure03 通路图） | 仅实体/关系，无 compartment | ✗ 中 |
| 8 | RUBRIC_MAPPING（评分点→实现→自检→证据）+ 失败清单 | 无 | ✗ 小-中 |
| 9 | 导出证据（300dpi/pHYs、PDF 字体、renderer 记录） | 有回退链+renderer 记录，无 DPI/字体检查 | ✗ 小 |

## 1. 提升项与预期收益（P0 先行）

| 项 | 内容 | 预期收益 | 依据 |
|---|---|---|---|
| **P0-1 图表支持** | 新增 chart 类型：从表格数据画 bar/line/scatter；data_map 数据↔图形映射；bar 高度/数值**回读校验**（对照来源）；数值一致性核验（数字篡改→partial）；图例与系列色一致 | **+5~12** | 题面 "actual source data for charts"；wxbde/hehekevin-grok/zahdyre 均有；若某案例含图表为关键分 |
| **P0-2 83 公式对齐** | render_evidence 五元组嵌入；svg_verify 五检查（分层/语义 id/纯 text/legend/content_map 双向）；逐元素 edit_diff（before/after） | **+3~5** | hehekevin worklog 要素 2/3；"打印了事"失分 |
| **P0-3 skeleton-first + 预算护栏** | runner 读 case.json 后立即落 result.json 骨架（全部契约键+case_id+status=partial），逐步回填；SKILL.md 强制 48 请求/700s 警戒 + 早存 | **+2~4** | 83 公式要素 1；Harbor 预算 64/900 |
| **P1-4 生物区室支持** | compartment/membrane 容器（胞外/膜/胞质/核）+ SBGN 端型；figure03 编辑场景强化（pdf-render-tool 读原图→保源编辑） | **+2~4** | 题面 figure03；83d4f050 同题实现 |
| **P1-5 评分点文档** | RUBRIC_MAPPING.md（40/25/15/10/10 各点→实现→自检→证据）+ 失败清单 + 金标准示例 | **+2~4** | 生态贡献 10 / 创新证据 5 / 增益可验证性 5 |
| **P1-6 导出证据** | PNG 300dpi/pHYs 检查、PDF 字体嵌入检查、字体发现（font-discovery 工具）记录 | **+1~2** | 导出规范评分点 |
| 合计 | | **+13~28 → 目标 83~90** | |

## 2. 执行顺序

1. P0-1 图表模块（model/extract/layout/svg/validate/export 全链 + chart 测试）。
2. P0-2 verify_report + render_evidence + 逐元素 edit_diff。
3. P0-3 skeleton-first + 预算护栏。
4. P1-4 区室 + figure03 编辑指引。
5. P1-5/6 文档与导出证据。
6. 全量回归（44 项 + 新增）→ GitHub → 官方预检 → 重提（不扣次数）。

## 3. 原则

- 只借鉴思想并重写实现（同前几轮）；不照搬 83 分样本代码。
- 不预写正式案例答案；只用合成 + 已许可的真实材料回归。
- 每次提交前跑 `trace validate` + `submit --dry-run`；格式预检失败不扣次数。
