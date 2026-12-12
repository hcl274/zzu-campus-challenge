# 科研示意图生成与编辑 — Skill（challenge-98e5a474）

Bohrium Campus Challenge · ZZU 分站赛 p2 赛题。

## 目录结构

```
challenge-98e5a474/
├── problem.md           # 官方题面存档
├── submission/          # 提交包（Harbor 会安装到 /skills/weekly-skill）
│   ├── SKILL.md         # Skill 本体（含 name/description frontmatter）
│   ├── GITHUB_URL.txt   # 公开作品链接（第 1 行）+ 相对路径（第 2 行）
│   └── src/             # 确定性 Python 工具链
│       ├── model.py     # 实体/关系/来源数据模型
│       ├── extract.py   # 抽取归一化 + 矛盾/缺证检测
│       ├── layout.py    # 自动布局（flow/hierarchy/concept/grid）
│       ├── svg.py       # 可编辑 SVG 生成 + 局部编辑 + diff
│       ├── validate.py  # 科学一致性 / 图面质量检查
│       ├── export.py    # SVG→PNG/PDF 渲染（回退链 + 校验）
│       └── runner.py    # 编排入口（含 --selfcheck）
├── RESEARCH.md          # GitHub 检索结论与设计说明
├── log/session-log.md   # 本次开发会话记录（提交包之外）
└── tests/               # 本地测试用例（提交包之外）
```

## 用法（评测环境视角）

评测时输入在 `/input/case.json` + `/input/task.md`，产物在 `/app/output`。
推理 Agent 读取真实材料后写出 `/app/work/spec.json`，再执行：

```bash
python3 /skills/weekly-skill/src/runner.py \
  --case /input/case.json --task /input/task.md \
  --spec /app/work/spec.json --work /app/work --out /app/output
```

产出 `diagram.svg`（可编辑源文件）、`diagram.png`、`diagram.pdf`、`result.json`。

## 本地自检

```bash
python3 submission/src/runner.py --selfcheck
```

## 正式提交（需真实 trajectory，本题暂不提交）

```bash
playground submit --challenge-id challenge-98e5a474 \
  --outputs <答案目录> --skill submission \
  --trace <真实会话.jsonl> --model <MODEL> --harness <HARNESS>
# 先用 --dry-run 验证 bundle，不真正提交
```

> 约束：提交包 ≤ 50 个 UTF-8 文本文件、单文件 ≤ 500 KB、总计 ≤ 2 MB、无符号链接。
> 当前提交包 9 个文件、约 72 KB，满足要求。
