# 正式提交记录（challenge-20870c35）

| 项 | 值 |
|---|---|
| Attempt ID | **159804** |
| 提交时间 | 2026-12-13T11:26:24+00:00（UTC） |
| 提交方式 | Playground CLI 0.1.61（`playground submit`，非 bundle 接口） |
| challenge | challenge-20870c35（A Skill for Organizing Evidence-Based Academic Presentations） |
| harness / model | SciMaster / claude-sonnet-4-5（仅溯源；worker 实际模型由平台固定） |
| bundle_sha256 | 5a0bd74442e589e825ce0d40063f3b9a94ffbf33d822cf93a7aec5f411023df0 |
| bundle_bytes | 389 420 |
| native_trace_sha256 | 80dad530b123ee9a90c428c9b5f2ba4a90bdb4adc9ff6079becb17567204e610 |
| 预检 | `--dry-run` 通过（bundle_sha256 bd77c6b3…，26 个产物全量打包）；`playground trace validate` valid=true（82 步） |
| 提交包 | `challenge-20870c35/submission/`（26 个 UTF-8 文本文件，139 KB；无符号链接、无二进制、无凭据） |
| GitHub | https://github.com/hcl274/zzu-campus-challenge（main @ 9048c4d，与提交包一致；匿名可访问已验证） |
| 平台状态查询 | `playground status --attempt-id 159804`；`playground attempt list` |
| 前次提交 | attempt 158323（75.67/100），本次为 v2 强化后的第一次新提交 |

## 2026-12-13 v3 提交（autopilot + 闸门分级 + 产物内嵌报告）

| 项 | 值 |
|---|---|
| Attempt ID | **160551** |
| 提交时间 | 2026-12-13T17:19:28+00:00（UTC） |
| 提交方式 | Playground CLI 0.1.61（`playground submit --outputs submission --trace agent-trace.json --model claude-sonnet-4-5 --harness SciMaster`） |
| bundle_sha256 | b2b4fdadcb5f9f80f46d82b69f1d56d1cacb7248d1cf7f24f6d6dedcae014971 |
| bundle_bytes | 547 279 |
| native_trace_sha256 | bfcf15aca50b12f8188882c370166aa69bfd58c589d3c652377718e3f3e702e7 |
| 预检 | trace validate valid=true（109 步，v2 82 步 + v3 27 步）；dry-run 通过（sha256 8971f762…，547 279 B） |
| 提交包 | 31 个 UTF-8 文本文件，192 591 B；无符号链接/二进制/凭据（自检全过） |
| GitHub | main @ 22ca7d50（与提交包一致；repo/目录/SKILL.md 匿名访问均 200） |
| 前次 | 159804=71.67（v2 回归）；158323=75.67（历史最佳） |

## 2026-12-14 v4 提交（回 v1 主循环 + 修复 v3 三处致命伤；第 4/5 次有效提交）

| 项 | 值 |
|---|---|
| Attempt ID | **161127** |
| 提交时间 | 2026-12-14T03:5x+00:00（UTC） |
| 提交方式 | Playground CLI 0.1.61（`playground submit --outputs submission --trace agent-trace.json --model claude-sonnet-4-5 --harness SciMaster`） |
| bundle_sha256 | 4fdd041ed4e95b8e5cdfb9560097d2de9e7586dbc1107910bc5fac51febfc70e |
| dry-run | 通过（sha256 b3c028ad…，614 508 B） |
| 预检 | trace validate valid=true（137 步：v2 82 + v3 27 + v4 28）；6 套测试全绿；32 文件 206 KB 全 UTF-8、无凭据/符号链接/二进制；GitHub 匿名访问 200（main @ e6616d8） |
| GitHub | main @ e6616d8（与提交包一致） |
| 前次 | 158323=75.67（最佳）/ 159804=71.67 / 160551=70.33 |
