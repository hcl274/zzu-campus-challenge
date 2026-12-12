# 制作可编辑的科研图形摘要 — Skill（graphical-abstract-7030fff2）

Bohrium Campus Challenge · ZZU 分站赛 p2 赛题。

把真实科研论文/研究材料提炼为一页「研究问题 → 方法 → 核心结果 → 结论」的科研图形摘要，
交付**可编辑 SVG + 真实 PNG/PDF + 来源可核验的 provenance/审计记录**。

## 目录结构

```
graphical-abstract-7030fff2/
├── problem.md           # 官方题面存档
├── submission/          # 提交包（Harbor 安装到 /skills/weekly-skill）
│   ├── SKILL.md         # Skill 本体（name/description frontmatter + 完整工作流）
│   ├── GITHUB_URL.txt   # 公开作品链接（第 1 行）+ 相对路径（第 2 行）
│   └── src/             # 确定性 Python 工具链（纯标准库 + 可选 numpy/matplotlib）
│       ├── model.py     # 关系类型→箭头语义、配色、字号、画布默认值
│       ├── extract.py   # spec 归一化 + 因果夸大/缺单位/缺基准/缺数值检测 + 数字抽取
│       ├── layout.py    # 4 种版式（flow/center/staged/panel）+ 内容自适应高度与画布自动加高
│       ├── svg.py       # 可编辑 SVG 生成 + 柱/折线图 + 源保真编辑 + diff
│       ├── validate.py  # 文字密度/溢出/出版字号/分层/位图嵌入 检查
│       ├── export.py    # SVG→PNG/PDF 渲染回退链 + 文件校验
│       └── runner.py    # 编排入口 + 来源/数字回证 + output_contract 回填 + --selfcheck
├── tests/               # 自建非正式测试材料 + 1 篇真实论文材料（提交包之外）
├── RESEARCH.md          # GitHub 检索结论与设计说明（含三轮吸收的方法）
├── SKILL_DETAIL.md      # Skill 详细说明 + 历次迭代（发现的问题/更新的内容）
└── log/session-log.md   # 开发会话记录（提交包之外）
```

## 评测环境视角的调用

评测时输入在 `/input/case.json` + `/input/task.md`，产物在 `/app/output`。
推理 Agent 读真实材料后写出 `/app/work/spec.json`，再执行：

```bash
python3 /skills/weekly-skill/src/runner.py \
  --case /input/case.json --task /input/task.md \
  --spec /app/work/spec.json --work /app/work --out /app/output
```

产出 `graphical_abstract.svg`（可编辑源）、`graphical_abstract.png`、`graphical_abstract.pdf`、
`result.json`（含 `case_id` 与全部 `output_contract` 字段、来源、不确定性、修改记录、诚实状态）。

## 本地自检

```bash
cd graphical-abstract-7030fff2
python3 submission/src/runner.py --selfcheck
python3 submission/src/runner.py --spec tests/spec_flow_signal.json --input tests --work /tmp/w --out /tmp/o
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
