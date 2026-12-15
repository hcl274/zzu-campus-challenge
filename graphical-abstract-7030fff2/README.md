# 制作可编辑的科研图形摘要 — Skill（graphical-abstract-7030fff2）

Bohrium Campus Challenge · ZZU 分站赛 p2 赛题。

把真实科研论文/研究材料提炼为一页「研究问题 → 方法 → 核心结果 → 结论」的科研图形摘要，
交付**可编辑 SVG + 真实 PNG/PDF + 来源可核验的 provenance/审计记录**。

## 目录结构

```
graphical-abstract-7030fff2/
├── problem.md           # 官方题面存档
├── run_tests.py         # 一键全量回归（21 用例 + 7 组结构断言 + 变异测试 + 字节保持断言 = 30 项）
├── submission/          # 提交包（Harbor 安装到 /skills/weekly-skill）
│   ├── SKILL.md         # Skill 本体（7KB：工作流 + 校验 + 失败处理 + 预算）
│   ├── README.md        # 快速上手（输入、一条命令、输出、依赖与回退）
│   ├── SUBMISSION.md    # 好任务/好作品/好效果 + 量规→证据索引 + 适用边界
│   ├── GITHUB_URL.txt   # 公开作品链接（第 1 行）+ 相对路径（第 2 行）
│   ├── references/      # 按需读：spec schema / 案例路由与预算 / 状态与检查项
│   ├── examples/        # 自带最小可运行示例（自建材料）
│   └── src/             # 确定性 Python 工具链（纯标准库 + 可选 numpy/matplotlib）
│       ├── model.py     # 关系类型→箭头语义、实体角色词表、配色、字号、画布默认值
│       ├── extract.py   # spec 归一化 + 因果夸大/缺单位/缺基准/缺数值检测 + 数字抽取
│       ├── layout.py    # 4 种版式（flow/center/staged/panel）+ 机制区室/膜带 + 内容自适应加高
│       ├── svg.py       # 可编辑 SVG 生成 + 柱/折线/表驱动图表 + 源保真编辑 + diff
│       ├── validate.py  # 文字密度/溢出/出版字号/分层/位图嵌入/几何碰撞审计 + rubric16
│       ├── export.py    # SVG→PNG/PDF 渲染回退链 + 文件校验
│       ├── tables.py    # 纯标准库 CSV/TSV/JSON/XLSX 读取 + 序列抽取 + 渲染回读核对
│       ├── facts.py     # 证据台账 ref-by-id（加载/展开/校验）
│       ├── fontmetrics.py  # 沙箱实测字体度量（FT2Font）+ 线段裁剪 + 包围盒相交比
│       ├── audit.py     # 状态模型（blocking vs 咨询性）+ 四要素/辅助信息覆盖 + 版面度量
│       ├── baseline.py  # 同一次运行内的朴素基线渲染 + gain_report 组装
│       └── runner.py    # 编排入口 + 来源/数字回证（含 PDF 逐页）+ output_contract 回填 + --selfcheck
├── tests/               # 21 个用例（自建材料 + 合成 PDF + 比例尺 + 两篇真实论文 + CI/显著性图表 + 保源编辑 + PPTX 契约 + 6 个负例）
├── RESEARCH.md          # GitHub 检索结论与设计说明（含三轮吸收的方法）
├── SKILL_DETAIL.md      # Skill 详细说明 + 历次迭代（发现的问题/更新的内容）
└── log/session-log.md   # 开发会话记录（提交包之外）
```

## 评测环境视角的调用

评测时输入在 `/input/case.json` + `/input/task.md`，产物在 `/app/output`。
推理 Agent 读真实材料后写出 `/app/work/spec.json`（推荐配合证据台账 `facts.json`，见 SKILL.md §3.4），再执行：

```bash
python3 /skills/weekly-skill/src/runner.py \
  --case /input/case.json --task /input/task.md \
  --spec /app/work/spec.json --work /app/work --out /app/output
```

产出 `graphical_abstract.svg`（可编辑源）、`graphical_abstract.png`、`graphical_abstract.pdf`、
`result.json`（含 `case_id` 与全部 `output_contract` 字段、`chart_check`/`facts`/`tables`/`rubric16`、
来源、不确定性、修改记录、诚实状态）。

## 本地自检

```bash
cd graphical-abstract-7030fff2
python3 submission/src/runner.py --selfcheck
python3 run_tests.py     # 全量回归（21 用例 + 7 组结构断言 + 变异测试 + 字节保持断言）
```

## 正式提交（需真实 trajectory；本仓库只存档，未提交平台）

```bash
playground submit --challenge-id graphical-abstract-7030fff2 \
  --outputs <答案目录> --skill submission \
  --trace <真实会话.jsonl> --model <MODEL> --harness <HARNESS>
# 先 --dry-run 验证 bundle，不真正提交
```

> 约束：提交包 ≤ 50 个 UTF-8 文本文件、单文件 ≤ 500 KB、总计 ≤ 2 MB、无符号链接、不含凭据；
> 运行期生成的二进制图稿不放文本提交包。
