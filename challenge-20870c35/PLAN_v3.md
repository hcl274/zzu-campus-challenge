# PLAN_v3 — 冲榜方案（目标 case 均分 78 = 总分 83，并列榜首）

> 依据：2026-12-13 第二轮调研（4 个 agent 并行深读：jiang 78.67 全档案、榜首
> 殇/Kevin 仓库、4 机制仓库、平台侧）。总分 = 3 案例整数分均值 + GitHub 5 分；
> 83.0 = 78.0 + 5。我的最佳 case 均分约 70.67（含 +5），距榜首 7.3 分。

## 调研核心结论

1. **榜首独有且我方缺失的最大机制：autopilot 确定性 IR 兜底**（Kevin）——材料直接
   确定性抽取完整 plan（claim/bullets/key_numbers/QA 自动生成，判断字段标
   human_confirm），一条命令 validate+build+check+export；**模型零产出仍有完整可交付
   产物**。把「模型质量方差」变成「有下界的编辑任务」。
2. **SKILL.md 取舍的正确答案**（jiang 7.2KB 版）：保留 可执行命令 + 完整 JSON 示例 +
   阈值数字 + 检查码→修复对照表；删除 自述性段落。我的 v2 回归根因 = 把高价值引导
   也删了 + 新 error 级闸门让模型小失误拖垮整案例。
3. **评测是语义级**：「Technical file checks do not certify presentation science」——
   可编辑 PPTX 必须带真实渲染 PDF/PNG；result.json 必须含 case_id + 全部
   output_contract 字段；主产物内嵌完整报告（Kevin：评审不打开附件即可核对）值得做。
4. 可移植细节：E903 数字必须在自己的 quote 内 + Unicode 数学归一（上标/±/×10^n/
   千分位/百分号）；字号阶梯 18→16→14→12→11→10（CJK 1.0em/Latin 0.55em）；
   claim≤25 字上限（C5）；弱证据禁强断言词（C8）；QA≥4 条且 pointer 真实存在（C11）；
   敌意探针关键词双条件（fairness/generalization）；300s 六时点截止表；契约先行
   （首次工具调用镜像 output_contract 写 result.json）。

## 实施项（状态：2026-12-13 全部完成并推 GitHub，未提交平台）

| # | 项 | 预期收益（case 均分） | 状态与验证 |
|---|---|---|---|
| P0-1 | `autopilot.py` 确定性 IR 抽取 + run.py 无 plan 时兜底构建 | +2.5~3.5 | ✅ 完成。三篇真实论文实测：Attention（8 页，0 error/3 warning）、Chinchilla（8 页，0 error）、CJK 合成材料（6 页，0 error/0 warning，status=success）；缺失 plan 与损坏 plan 均自动兜底且 rc=0；句子级 IR 经 5 轮精修（arXiv 作者块/致谢/页眉清洗、前导语跳过、年份-引文句排除、数字感知截断、中英双标记）。`tests/test_autopilot.py` 全绿。 |
| P0-2 | SKILL.md v3（~10KB）：恢复完整 JSON 示例/听众画像读取/检查对照表 + autopilot 优先工作流 + token 纪律 + 300s 时点表 + edit_map 触发 | +1.5~2.5 | ✅ 完成（10,152 B）。产物优先主循环：不带 --plan 先跑构建得种子，模型时间只花在改判断字段；保留最小完整 plan.json 示例 + 检查码→修复表。 |
| P0-3 | 闸门分级修正：模型输入依赖闸门全降 warning，材料真值闸门保留 error | +1~2（止血 -4 回归） | ✅ 完成。`key_number_not_visible`/`deck_key_number_missing`/`qa_not_answerable_no_reason` 降 warning；`quote_not_verbatim`/`claim_number_not_in_quote`/`locator_file_unknown`/`template_missing`/`slide_count_over_limit`/`still_over_budget`/非有限时长保持 error。sloppy-model 测试断言「不完美 plan → warning 非 error、rc=0」。 |
| P1-1 | deliverable.md 主产物内嵌完整报告 + PDF 文本回读核验（pdftotext） | +0.5~1 | ✅ 完成。`write_deliverable` 输出单文件可复核报告；`verify_pdf` 回读 PDF 核对 claim 探头、CJK 字形；result.json 带 `render_verification`。三篇实测 claims_found/checked 8/8。 |
| P1-2 | 字号阶梯 18→10、行高 1.32；claim 长度/数字单现/弱证据强词/敌意探针关键词 4 个新检查 | +0.5~1 | ✅ 完成。`_fit_size` 沿 18→16→14→12→11→10 阶梯；`claim_too_long`(>45)/`number_repeated_across_claims`/`weak_evidence_strong_claim`/`qa_adversarial_*_weak` 落地为 warning/info。 |
| P1-3 | 数字 Unicode 数学归一（上标/±/×10^n/千分位/百分号）用于数字-引文匹配 | +0.5（减误报） | ✅ 完成。`normalize_for_match` 折叠上标 ⁰¹²³⁴⁵⁶⁷⁸⁹⁻→0-9-、±→+/-、×10^n→e 表示、千分位去逗号。 |
| P2 | 听众画像 assets 增补 section_time_ratios/秒页/先砍项；autopilot+sloppy-model 测试；真实论文多轮 | 保分 | ✅ 完成。6 画像增补三段字段；新增 `tests/test_autopilot.py`（无 plan/坏 plan/sloppy plan 三组）；真实论文三篇多轮（arXiv×2 + CJK 合成）。 |

回归测试（5 套全绿）：`run_tests`（8 组）、`test_v2`、`test_gain_check`（5/5 vs 基线 0/5）、
`test_adapt`、`test_autopilot`。构建字节级确定性（zip 归一化 + 双跑 sha256）。

预期：case 均分 70.67 → 76~78.5，总分 81~83.5。本轮只推 GitHub，未提交平台
（提交决策由用户另行确认）。
