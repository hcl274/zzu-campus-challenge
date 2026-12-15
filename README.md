# 玻尔高校挑战赛·第二期·郑州大学分赛 — 九题 Skill 作品集

本仓库收录九道「科研绘图与学术 PPT」周赛题的解题作品。每题一个目录，题面见各目录下的 `problem.md`。

## 目录约定

每个题目录的结构相同：

| 位置 | 内容 |
|---|---|
| `<题目录>/submission/` | **提交与安装根目录**：平台把它安装为 `/skills/weekly-skill`。含 `SKILL.md`、运行脚本、按需读取的参考文档、`README.md`（快速上手）、`SUBMISSION.md`（好任务 / 好作品 / 好效果 + 「量规→证据」索引）、`GITHUB_URL.txt` |
| `<题目录>/FINAL_ROUND_REPORT.md` | 最后一轮改进报告：量规对照、改动清单、本地验证证据、预期收益与风险 |
| `<题目录>/tests/`、合成案例、开发记录 | 本地回归测试与开发材料，不随 Skill 安装 |

九个安装根目录均为纯 UTF-8 文本文件，单包不超过 45 个文件、不超过 2MB，不含二进制与符号链接。

## 九题一览（分数为平台已获最高分，截至 2026-12-15）

| 题目 | 安装根目录 | 已获最高分 | 本题近期最高分 |
|---|---|---|---|
| 科研数据图表生成与编辑 | [`challenge-1bd90d8a/submission/`](challenge-1bd90d8a/submission/) | 81.0 | 82.0 |
| 论文转学术 PPT | [`ppt-c7b80f0d/submission/`](ppt-c7b80f0d/submission/) | 76.67 | 82.0 |
| 学术 PPT 模板与格式适配 | [`ppt-710fbc72/submission/`](ppt-710fbc72/submission/) | 76.33 | 79.0 |
| 制作可编辑的科研图形摘要 | [`graphical-abstract-7030fff2/submission/`](graphical-abstract-7030fff2/submission/) | 76.33 | 81.67 |
| 按听众与时长组织学术汇报 | [`challenge-20870c35/submission/`](challenge-20870c35/submission/) | 75.67 | 78.67 |
| 学术 PPT 生成与编辑 | [`ppt-6ad93034/submission/`](ppt-6ad93034/submission/) | 75.0 | 79.0 |
| 科研示意图生成与编辑 | [`challenge-98e5a474/submission/`](challenge-98e5a474/submission/) | 72.0 | 80.33 |
| 生物机制与通路图绘制 | [`challenge-83d4f050/submission/`](challenge-83d4f050/submission/) | 71.33 | 79.0 |
| 实验装置图与技术路线图 | [`challenge-9034312d/submission/`](challenge-9034312d/submission/) | 70.33 | 80.33 |

「本题近期最高分」取自平台各题排行榜，用来说明剩余空间；平台评分由 LLM 评审给出，同一提交重复评分的波动约为 ±6 分。

## 共同的运行约定

- 输入：`/input/case.json`（含 `case_id`、材料路径、`output_contract`）与 `/input/task.md`；工作目录 `/app/work`；交付目录 `/app/output`。
- 单命令入口：Agent 第一步运行入口脚本，立即写出 `result.json` 骨架与可打开的初版交付物，再迭代改进；任何异常都留下 `result.json`。
- 状态由校验决定：只有「`output_contract` 每个字段都有真实值 + 关键校验通过 + 必需交付物存在且可打开」才写完成态；咨询性提示写入 `warnings` / `uncertainty`，不降低状态；缺失或关键校验失败时如实降级并写明原因。若案例的 `output_contract` 声明了 `status` 枚举，按该枚举映射。
- 证据可核验：页面、节点、边、图元等每条内容主张都带逐字引文与定位（页码 / 章节 / 表格行列），并有一份逐项 pass / fail 的校验记录。
- 使用增益：同一次运行内用相同输入跑朴素基线，输出真实计算的对照报告（`gain_report.json` 与并排预览），并注明是自测对照。
- 预算：单案例 900 秒、64 次模型请求；渲染器（LibreOffice 等）缺失时按包内记录的回退链执行并如实降级。

## 本地验证

各包 `README.md` 的「自测」一节给出命令。通用做法：在题目录运行 `python3 tests/run_tests.py`（部分包另有扩展测试），并把 `submission/` 复制到临时目录按 `SKILL.md` 的命令跑一遍合成案例。测试依赖 Python 3、matplotlib、Pillow、pypdf、lxml，PPT 类另需 python-pptx；渲染校验需要 LibreOffice 与 poppler。

## 许可证

MIT，见各安装根目录下的 `LICENSE`（如有）。
