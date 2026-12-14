# PLAN_v4 — 冲榜方案（基于 R4 四路调研，目标 case 均分 76~78 = 总分 81~83）

> 依据：2026-12-14 四路调研（reports-r4/：版本考古 archaeology.md、榜首情报 intel.md、
> 平台深挖 platform-intel.md、SKILL 遵循性审计 skill-audit.md）。
> 历史分：v1=75.67（case 均 70.67）、v2=71.67、v3=70.33（case 均 65.33）。榜首 83.0 = case 均 78。

## 诊断结论（三连证据互相印证）

1. **v3 连续下跌的主因（H1 强证据）**：SKILL v3 的「autopilot 优先」编排让 DeepSeek
   小模型几乎原样交付种子计划——而种子实测能拿 **success/0 error/0 warning 且 exit 0**，
   却丢 2 条头条结果（2.4×10¹⁹、210 mW/cm²）、KPI 卡渲染孤立数字「1」「2」、备注含
   6 处「（autopilot 草稿）」占位语、标题是章节名、6 页只讲 193s/720s。「机械闸门全绿」
   被错误地等价为「任务完成」。
2. **次因（H3）**：TALK_DEADLINE 900→300（210s 起跳过渲染，亲眼看成品失效）、
   FONT_FLOOR 13→10、SKILL 检查码表 2 处级别与代码不符、40 个码只列一半。
3. **致命陷阱（审计 D）**：模型改写的 plan 只要一处校验失败（ValueError）就被**整体
   静默丢弃**回退种子——小模型改 9 页，1 页写错，8 页好工作全没。
4. **约束确认**：平台不暴露分案例得分与 worker 产物（403/404 全探测）；评分稳定
   （leaderboard 四次逐字节一致）；榜首代码自 12-10 未变——83.0 就是我们已解剖的
   同一版打出来的，无需新机制堆叠，关键是**把已证明的 v1 主循环正确组装**。
5. **v1 形态本身是有效的**：v1（模型自写 plan、14.4KB SKILL、完整示例+检查表+听众
   画像、900s）是我方最高分；两轮下跌都源于对它的破坏性修改。

## 实施项（状态：2026-12-14 全部完成，推 GitHub 未提交平台）

| # | 项 | 预期收益（case 均分） | 状态与验证 |
|---|---|---|---|
| P0-1 | SKILL v4：恢复「模型自写 plan」主循环（900s 六时点表），autopilot 降为**兜底+负面信号**（autopilot.used/草稿字样=任务未开始，附 8 条必改清单）；删除「只改判断字段/每步 1–2 次响应/禁止逐页对话/最多 2 轮」等冻结种子的措辞 | +4~6（回 70.7 并上探） | ✅ 完成（15,291 B，含完整示例 JSON + 40 码对照表 + 听众画像指令）。test_skill_consistency 全绿。 |
| P0-2 | run.py **局部救援**：plan 单页校验失败只删坏页保留其余（`plan_partially_invalid`），不再整体回退种子；JSON 语法损坏才兜底 | +1~2 | ✅ 完成。test_autopilot 新增救援用例（9 页坏 1 页 → 8 页交付、rc=0、0 error）。 |
| P0-3 | autopilot 种子质量：中文结果标记词放宽（找回 210 mW/cm² 等头条结果）、KPI 只保留实测数字（滤裸年份/裸个位数，消灭孤立「1」「2」）、截断不悬空括号、讲稿成句（草稿标记移入 reminder）、证据 locator 带真实页码 | +0.5~1.5（兜底场景保底） | ✅ 完成。三材料实测：CJK 7 页 0/0 success；Attention 8 页 0e/3w；Chinchilla 8 页 0e；KPI 卡现为 0.91 V/60 mV/210 mW/cm²/28.4 BLEU/41.8 等实测数。 |
| P0-4 | SKILL–代码一致性：检查码表与代码级别逐条核对（修正 2 处级别错误、补全 40 码），示例 plan.json 与代码字段对齐（source 用 quote/text），「写 result.uncertainty」死指令改为 plan.assumptions | +0.5~1（防误修） | ✅ 完成。test_skill_consistency.py 自动核对表↔代码级别、示例可归一化。 |
| P1-1 | init_result.py 首调用契约镜像（殇机制）：第一条命令写 result.json 骨架，幂等不覆盖真结果，中途死亡也有契约回显 | +0.5 | ✅ 完成。脚本+测试+SKILL 第一步指令。 |
| P1-2 | deliverable.md 内嵌运行检查明细（error/warning 列表）；verify_pdf 增 pdffonts 字体核对 | +0.5 | ✅ 完成。deliverable.md 现含「运行检查」段；render_verification 带 pdffonts。 |
| P1-3 | 时长公式与账本先行（jiang）：usable_seconds=total×60−qa×60−60、页数≈usable÷90、先建证据台账再写 plan | +0.5 | ✅ 完成（SKILL 措辞层）。 |
| P2 | 回退与收紧：TALK_DEADLINE 300→900、FONT_FLOOR 10→12（阶梯 18/16/14/12）、六时点表对应 5/60/300/480/600/780/860/900s | 保分 | ✅ 完成。 |

回归测试（6 套全绿）：run_tests(8 组)、test_v2、test_gain_check(5/5 vs 基线 0/5)、
test_adapt、test_autopilot(含救援)、test_skill_consistency。构建字节级确定性保持。

## 预期收益与风险

- 预期：case 均分 65.33 → **76~78**（回 v1 主循环 +5~8，再叠机制保分）；总分 81~83。
- 风险：分案例得分不可得（平台架构性限制），无法先验验证某个具体案例；本轮改动
  全部有本地回归证据支撑（6 套测试 + 三材料多轮），但不保证线上。
- 本轮只推 GitHub，不提交平台；提交决策由用户确认。

## R4 调研报告索引

- `reports-r4/archaeology.md` — 三版本 SKILL/工具包 diff 与假设排序
- `reports-r4/intel.md` — 榜首三仓库最新快照 + 可移植 Top 6
- `reports-r4/platform-intel.md` — API/CLI 40+ 探测、评分稳定性
- `reports-r4/skill-audit.md` — 小模型遵循性审计（8 大缺陷）
