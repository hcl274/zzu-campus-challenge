# v2 实施开发日志（2026-12-13，提交 attempt 前的开发轮）

## 本轮目标

按 PLAN_v2.md 的 9 个提升项全部实施：SKILL.md 瘦身（14.4KB→6.5KB）+ 产物优先
主循环；模板全 master 继承 + 7 种分节版式 + EMU 字号阶梯；key_numbers 三重闸门 +
证据矩阵双向闭合；强制敌意问答 + 三态可答性；讲稿-页面隔离（4-gram 包含率）；
阶段截止线 + 数值有限性；A/B 增益实测（gain_check）；起始稿 preservative editing
（adapt）；文档与真实材料测试。只推 GitHub，不提交平台（本日志写于正式提交前）。

## 时间线（UTC 2026-12-13）

- 09:40–10:20 代码实施：model.py/checks.py/deck.py 重写、adapt.py/gain_check.py 新增、
  timing.py/run.py/result.py 强化、SKILL.md 重写。
- 10:20–10:45 测试迭代：test_v2/test_gain_check/test_adapt 新增；修复 4 个真实缺陷——
  ① result.py 形参 `checks` 遮蔽模块导入；② timing.py 中 `max(1.0, nan)` 吞掉 NaN
  （改为先校验有限性再 clamp）；③ notes 复读用 Jaccard 被 bullets 稀释（改 4-gram
  包含率）；④ 证据矩阵 1 字符 quote 被子串匹配误命中（限定 len≥16）。
- 10:45–11:10 真实材料：Attention（arXiv:1706.03762）Round 1 拦 2 处真实错误 →
  Round 2 success 0/0/0；Energies（10.3390/en16176328）Round 2 success 0/0/0。
- 11:10–11:25 提交与推送：git commit（f85eb4e）→ cherry-pick 至 origin/main 远端
  新 HEAD（远端并行代理未触碰本目录，无冲突）→ 推送 359bc01；PLAN_v2.md 状态表
  追加 → 推送 b47520d。
- 11:25–12:00 提交材料整理（本日志所在阶段）：下载最新题面核对交付要求
  （无 SUBMISSION.md 要求）、包审计（0 符号链接/17→26 文件/139KB/无二进制/无凭据）、
  GITHUB_URL 匿名可访问验证、submission/README.md 与最小示例补齐、
  agent-trace.json 重生成并通过 `playground trace validate`（82 步, valid=true）。

## 关键决策记录

1. **notes 复读度量改包含率**：Jaccard 会把 bullets 稀释进分母，导致「备注逐字复读
   claim」漏检；改为 core 的 4-gram 在页面文本中的包含率 ≥0.8 即告警。
2. **证据矩阵长引文子串匹配**：页面 quote 允许是来源 quote 的延伸（如补上定语从句），
   仅对 ≥16 字符的引文做双向子串匹配，避免短 quote 误命中。
3. **NaN 校验顺序**：先 `raw = est + reading`、`isfinite(raw)` 再 clamp，杜绝
   `max(1.0, nan)` 的静默吞值。
4. **SKILL.md 责任边界**：规则全部下沉到确定性 Python（闸门=代码），SKILL 只保留
   科学判断职责（取舍、叙事、亲眼看成品），避免「SKILL 越长留给产物的 token 越少」。

## 测试证据

- 4 套测试全绿（55 PASS，见 test-suite-outputs.txt）。
- 真实论文 2 篇 4 轮，最终 success 0/0/0（见 real-paper-results.md）。
- A/B 增益：基线 0/5 vs Skill 5/5（gain_report.json，两次运行一致）。

## 风险与边界

- 时间预算为语速下限估算，非实测试讲（全部产物已标注）。
- 沙箱环境多次重置（python-pptx 需要重装、/tmp 清空），与平台 worker 环境无关；
  worker 缺失 python-pptx 时 run.py 降级为文本交付，不崩溃。
- 未提交平台；正式提交动作单独记录。
