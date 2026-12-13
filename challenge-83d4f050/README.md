# 生物机制与通路图绘制 — Skill（challenge-83d4f050）

Bohrium Campus Challenge · ZZU 分站赛 p2 赛题。

## 目录结构

```
challenge-83d4f050/
├── problem.md           # 官方题面存档
├── submission/          # 提交包（Harbor 安装到 /skills/weekly-skill）
│   ├── SKILL.md         # Skill 本体（name/description frontmatter）
│   ├── GITHUB_URL.txt   # 公开作品链接（第 1 行）+ 相对路径（第 2 行）
│   └── src/             # 确定性 Python 工具链
│       ├── model.py     # 实体/关系/区室数据模型 + SBGN 式端型语义
│       ├── extract.py   # 抽取归一化 + 方向/矛盾/反馈环检测
│       ├── layout.py    # 区室感知布局（compartments/flow/hierarchy/concept）
│       ├── svg.py       # 可编辑 SVG 生成 + 多端型 marker + 图例 + 保源编辑
│       ├── drawio.py    # draw.io/mxGraph 第二可编辑格式发射器（双源同 layout）
│       ├── icons.py     # 12 个通用生物学图标原语 + 双层膜带（纯标准库）
│       ├── validate.py  # 生物语义 / 图面质量 / 图例一致性检查
│       ├── export.py    # SVG→PNG/PDF 渲染（回退链 + 校验）
│       └── runner.py    # 编排入口（含 --selfcheck）
├── RESEARCH.md          # GitHub 检索结论与设计说明
├── log/session-log.md   # 本次开发会话记录（提交包之外）
└── tests/               # 本地合成测试用例（提交包之外）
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
python3 tests/run_tests.py
```

## 正式提交（本题按要求暂不提交平台）

```bash
playground submit --challenge-id challenge-83d4f050 \
  --outputs <答案目录> --skill submission \
  --trace <真实会话.jsonl> --model <MODEL> --harness <HARNESS>
# 先用 --dry-run 验证 bundle，不真正提交
```

> 约束：提交包 ≤ 50 个 UTF-8 文本文件、单文件 ≤ 500 KB、总计 ≤ 2 MB、无符号链接。
> 当前提交包 11 个文件、约 198 KB，满足要求。
