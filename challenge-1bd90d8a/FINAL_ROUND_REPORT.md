# REPORT — challenge-1bd90d8a（科研数据图表生成与编辑）

## 对照表（精简）

| 量规点 | 原状 | 对手做法 | 动作 |
|---|---|---|---|
| 可核验性 | 27 项检查、映射单向 | 81 分包有 `cell_to_ids` 双向索引、冻结数据 | 新增 `cell_index.json` 与双向检查；写出 `spec.json`/`chart_data.csv`/`run_command.txt` |
| 增益可验证 | 仅仓库 `evidence/`，运行时不可见 | 多数无运行时对照 | 每次绘图同输入渲染朴素基线，写 `gain_report.json` 与并排预览（标注自测） |
| 状态诚实 | 仅 hard 门控，`case_status` 口径不一致 | 契约齐全才 complete | 三条门控：hard 全过 + 契约有值 + 交付物可打开；加 `status_reason` |
| 异常处理 | 崩溃则无 `result.json` | 先写 init-result | `--init` 早期骨架 + 异常回退 `status=failed` |
| SKILL.md | 13.0KB，缺两个小节 | 3–12KB 四段式 | 重写 7.7KB：Workflow/Validation/Failure modes/Budget，细节移入 references |
| 安装根 | 题目录含二进制示例 | 独立 submission | 运行文件整理进 `submission/`（33 个文本文件） |

## 所做改动

1. 重组：`submission/` 含 SKILL.md、`run.py`、figskill(18)、styles(7)、references、checklist、README、SUBMISSION、GITHUB_URL、tools(2)；测试与证据留在题目录。
2. 状态模型：`complete` 需三条同时成立；`warn`/`unverified` 只进 `uncertainty`；新增 `deliverables`（逐个真实打开）与 `status_reason`，修正 `case_status`。
3. 双向映射：`cell_index.json`（单元格→图元）与 `bidirectional_mapping_resolvable`（hard）。
4. 同输入增益：`figskill/naive.py` + `gain.py`，机测写 `gain_report.json` 与 `baseline/`。
5. 早期落盘与异常回退：`figskill/skeleton.py`；崩溃仍留契约镜像的 `result.json`。
6. 编辑加固：中文长指令的引号源文本抢救、配色词改走 `set_palette`、LibreOffice 私有 profile（并发不再丢预览）、缺预览降 `partial`。
7. `run.py` 入口可在任意工作目录调用。

## 验证证据（真实输出）

- 测试：改前 `20/20 passed`；改后 `25/25 passed`（新增契约缺口、双向索引、增益、交付物门控、骨架/回退 5 项）。
- 端到端（`/tmp/e2e-final/weekly-skill`，合成数据，不引用题目录）：绘制 `complete`、28/28 pass、`deliverables 4/4 openable`、增益 measured（绑定 0→15、映射 0→3、检查 0→28）；编辑 `complete`、2 条编辑生效、`untouched_verified=true`、预览 `soffice+pdftoppm`；restyle `data_unchanged=true`；3 个并发编辑全部 complete。
- `compileall` 通过；33 个文件均为 UTF-8、无二进制、无 `__pycache__`；3 个存档证据案例仍全部 complete。

## 预期收益

**+0.5 ~ +3 分**，置信度**中低（约 55%）**：改动集中在可核验性、增益可验证性与异常处理，未重写核心；但评审波动约 ±6，且新门控在契约含未知字段或环境无渲染器时会诚实降级，可能抵消部分收益。

## 风险与未解决项

- 官方案例契约若含无法产出的字段，将如实降为 `incomplete`（符合简报 3.1，但可能损失完成度分）。
- 官方环境若无 SVG 渲染器，编辑模式交付 `partial`（SVG 仍完整）。
- 增益数字为同机自测，非官方基准，已在产物中标注。
- `io/spec/render/svg` 未改动，几何反解与渲染行为与原版一致。
