# 提交记录（challenge-9034312d）

## 提交概要

| 项 | 值 |
|---|---|
| 题目 | challenge-9034312d · 实验装置图与技术路线图 |
| 最终提交时间 | 2026-12-13 01:13 UTC（重提） |
| 提交方式 | Playground CLI 0.1.61（`playground submit`） |
| **最终 Attempt ID** | **158752** |
| 作者账号 | bohrfb7d83（id 4768815，lhczzu@gs.zzu.edu.cn） |
| 模型 / 框架（自报） | deepseek-v4-pro / DSH |
| 状态 | `submitted` → `evaluating`（Harbor 评测进行中） |
| 结果页 | https://play.bohrium.com/#challenge/challenge-9034312d |

## 提交材料（修正后）

提交目录（作为 `--outputs` 与 `--skill`，SKILL.md 位于**顶层**）：

```
submission/
├── SKILL.md          ← 顶层（Harbor 要求 outputs/ 与 results/ 顶层都含 SKILL.md）
├── GITHUB_URL.txt    ← 第 1 行 GitHub 链接，第 2 行 SKILL.md
└── src/{model,extract,layout,svg,validate,export,runner}.py
```

提交包规模：9 个 UTF-8 文本文件、约 124 KB、0 符号链接（满足 Harbor 上限）。

## 首次提交与失败原因

- 首次提交 Attempt **158297**（2026-12-12 15:54 UTC）：`execStatus=failed`。
- 平台回执：`【未进入沙箱评测 · 格式不匹配（不扣次数）】提交格式不匹配（预检未通过）：
  outputs/ 缺少顶层 SKILL.md 文件；results/ 缺少顶层 SKILL.md 文件。`
- 根因：首次把 SKILL.md 只放进 `--skill` 目录（打包为 `skills/skill/SKILL.md`），
  `--outputs` 目录仅含 GITHUB_URL.txt/README.md，导致 `outputs/`、`results/` 顶层缺 SKILL.md。
- 修正：把 SKILL.md + src/ + GITHUB_URL.txt 整体作为 `--outputs` 提交目录，使
  `outputs/SKILL.md` 与 `results/SKILL.md` 均位于顶层；`--skill` 同时指向该目录。

## 官方预检结果（重提前）

1. `playground trace validate` → `valid: true`（18 events）。
2. `playground submit --dry-run` → `status: dry_run`，bundle 344312 字节；
   确认 `outputs/SKILL.md` 与 `results/SKILL.md` 均存在、`skills/manifest.json` 无 warning、
   `privacy.contains_raw_credentials: false`。

## 重提结果

- Attempt **158752**：`status=submitted`，`scoring.state=evaluating`，
  `scoringQueue.stage=received`（Harbor 外部评测器已接收并开始评测）。
- 平台以 3 个固定案例（3 次重复）加载 `/skills/weekly-skill` 运行，评分异步完成。

## 说明

- 未提交任何预制答案 / 正式测试案例 / 白板；正式案例与金标准由平台评测时提供。
- 轨迹为会话真实工作记录（18 条对话事件），不含令牌或密钥。
- 提交后本地测试基线：**44/44 项通过**（合成样例 + 3 组真实科研材料 + 编辑路径回归）。


## attempt 159472 — 第 5 轮（chart + 83 公式证据 + 区室）提交于 2026-12-13T08:34Z

- 命令：`playground submit --challenge-id challenge-9034312d --outputs submission --skill submission --trace log/trace.jsonl --model deepseek-v4-pro --harness DSH`
- 预检：dry-run bundle 确认 outputs/SKILL.md + results/SKILL.md + src/chart.py 就位。
- 注意：`--challenge-id 9034312d`（短 id）现在 404，须用全量 `challenge-9034312d`。
- 状态：submitted，排队等待评分（execStatus=None）。同批 159404（83d4f050）已排队约 1 小时未执行；
  `playground task list` 已不再列出赛题，疑似评分队列暂停或赛期截止后不再调度。


## attempt 159822 — 第 6 轮（回归修复）2026-12-13T11:36Z 提交，已出分

- 得分 **70.0**（harbor_reward 0.7）——从 159472 的 66.6667 恢复。
- 结论：第 5 轮回退确由行为性改动引起（chart 误选 / 假警告致 partial / 预算护栏），
  本轮收紧后恢复；但 83 公式附加证据与区室支持未带来增量（70.0 平台）。
- 与榜首差距 13.0（榜首 83.0）。当前 70.0 未进入前 100（前 100 全部 >70）。


## attempt 161191 — 第 7 轮（图元/形状/边语义升级）提交于 2026-12-14T04:26Z（唯一一次）

- 预检全过：70/70 测试、selfcheck、11 文件 164KB、trace 18 事件、dry-run bundle
  （outputs/SKILL.md + results/SKILL.md 顶层 + glyphs.py 打包）。
- 提交内容：iter7（设备图元、节点形状、sub 副标签、关系语义+自动边图例、边标签、
  300 dpi），详见 R7-UPGRADE.md。
- 状态：submitted，等待评分。

## 2026-12-14 12:19 UTC — 最后一次提交（iter9-final）
- Attempt: **162438** | challenge-9034312d | model deepseek-v4-pro / DSH
- bundle sha256 247cfffd… | 517826 bytes | trace 18 events | 72/72 tests
- 内容：默认观感回第 6 轮 70 分样式；visual_grammar 显式开关；保留步骤徽标、chart data_map、重叠/图例修复
- 状态：submitted，等待评分

## 2026-12-15 — iter10 提交（新能力补齐轮）
- Attempt: **163603** | challenge-9034312d | deepseek-v4-pro / DSH
- bundle sha256 f216a2b4… | 801 KB | 87/87 tests | trace 18 events
- 内容：evidence 机器回查 / task audit / probe / chart 读表+聚合 / uncertain 诚实编码 /
  虚线显式子路径 / validation 基线对照+17 条缺陷日志 / references / SKILL 行为规则
- 状态：submitted，等待评分
