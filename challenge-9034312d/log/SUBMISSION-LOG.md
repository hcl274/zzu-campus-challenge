# 提交记录（challenge-9034312d）

## 提交概要

| 项 | 值 |
|---|---|
| 题目 | challenge-9034312d · 实验装置图与技术路线图 |
| 提交时间 | 2026-12-12 15:54:10 UTC |
| 提交方式 | Playground CLI 0.1.61（`playground submit`） |
| Attempt ID | **158297** |
| 作者账号 | bohrfb7d83（id 4768815，lhczzu@gs.zzu.edu.cn） |
| 模型 / 框架（自报） | claude / DSH |
| 状态 | `submitted` |
| 评分状态 | `queued`（Harbor 外部评测器队列，提交时位置 250） |
| 结果页 | https://play.bohrium.com/#challenge/challenge-9034312d |

## 提交材料

- Skill 本体：`submission/SKILL.md`（name: `apparatus-route-diagram`，含完整流程/数据模型/校验/异常处理/编辑操作）
- 运行脚本：`submission/src/{model,extract,layout,svg,validate,export,runner}.py`（7 个纯标准库模块，另可选 numpy/matplotlib）
- 作品链接：`submission/GITHUB_URL.txt`（第 1 行 GitHub 链接，第 2 行 `SKILL.md`）
- 提交包规模：9 个 UTF-8 文本文件、约 124 KB、0 符号链接（满足 Harbor 上限 50 文件/500 KB/2 MB）

## 官方预检结果

1. **`playground trace validate --trace log/trace.jsonl`**
   `{"format":"jsonl","jsonl_events":15,"usable_events":15,"valid":true}`
2. **`playground submit --dry-run`**（打包预检）
   - `status: dry_run`，bundle 131036 字节，sha256 `572467a5…c2cae1`
   - `skills/manifest.json`：1 个 skill，9 个文件，`"warnings": []`
   - `submission.json`：`privacy.contains_raw_credentials: false`（无凭据泄漏）
   - 产物清单含 `skills/skill/SKILL.md` + 7 个 `src/*.py` + `GITHUB_URL.txt`
3. **`playground task preflight`**：该命令校验的是 Harbor **任务授权包**（instruction.md/task.toml），与本 Skill 提交不同型，其 `REQUIRED_PATH_MISSING` 不适用于本题，未采用。

## 提交结果

`playground submit` 返回 `status: submitted`，attempt 158297 创建成功并进入 Harbor 外部评测队列
（`scoring.strategy = harbor_external_verifier`，backend=harbor）。平台将用 3 个固定案例
（3 次重复）加载 `/skills/weekly-skill` 运行，评分异步完成。

## 说明

- 未提交任何预制答案 / 正式测试案例 / 白板；正式案例与金标准由平台在评测时提供。
- 轨迹为会话真实工作记录（15 条对话事件），不含令牌或密钥。
- 提交后本地测试基线：**44/44 项通过**（合成样例 + 3 组真实科研材料 + 编辑路径回归）。
