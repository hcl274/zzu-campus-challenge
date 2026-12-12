# 科研示意图生成与编辑 — Skill（challenge-98e5a474）

Bohrium Campus Challenge · ZZU 分站赛 p2 赛题。

## 目录结构

```
challenge-98e5a474/
├── problem.md           # 官方题面存档
├── submission/          # 提交包（Harbor 会安装到 /skills/weekly-skill）
│   ├── SKILL.md         # Skill 本体（含 name/description frontmatter + 来源声明）
│   ├── GITHUB_URL.txt   # 公开作品链接（第 1 行）+ 相对路径（第 2 行）
│   └── src/             # 确定性 Python 工具链
│       ├── model.py     # 实体/关系/区室/来源数据模型
│       ├── extract.py   # 抽取归一化 + 区室 + 矛盾/缺证检测
│       ├── layout.py    # 自动布局（flow/hierarchy/concept/grid/区室）+ 反馈环
│       ├── svg.py       # 可编辑 SVG（嵌套容器/反馈曲线）+ 局部编辑 + diff
│       ├── chart.py     # 数据驱动图表（bar/line/scatter + data_map）
│       ├── validate.py  # 科学一致性 / 图面质量检查
│       ├── export.py    # SVG→PNG/PDF 渲染（回退链 + 校验，300 DPI）
│       ├── figeye.py    # 渲染级几何质检（PNG 空白/裁边、PDF 文本层/边界）
│       └── runner.py    # 编排入口（基线 result 骨架 + 安全草稿 + PDF 源页渲染）
├── ANALYSIS.md          # 7 个参考仓库竞品分析（架构/算法/缺陷/改进方向）
├── RESEARCH.md          # GitHub 检索结论与设计说明
├── log/session-log.md   # 开发会话记录（提交包之外）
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

产出 `figure.svg`（可编辑源文件）、`figure.png`（300 DPI）、`figure.pdf`、`result.json`、
`provenance.json`、`preflight.json`、`source_check.json`、`materials.json`、`probe.json`；
chart 案例另产出 `data_map.json`。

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
> 当前提交包 11 个文件、约 122 KB，满足要求。
