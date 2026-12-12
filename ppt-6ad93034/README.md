# 学术 PPT 生成与编辑（ppt-6ad93034）

玻尔高校挑战赛 · 郑大分站赛 · 第二期题目「学术 PPT 生成与编辑」的参赛 Skill。

题目页：<https://play.bohrium.com/challenge/ppt-6ad93034>

## 目录结构

```
ppt-6ad93034/
├── SKILL.md             # Skill 本体(被评测器安装到 /skills/weekly-skill)
├── SUBMISSION.md        # 好任务 / 好作品 / 好效果
├── GITHUB_URL.txt       # 公开作品链接(第一行) + 作品文件(第二行)
├── problem.md           # 题面存档
├── scripts/
│   ├── deck.py          # CLI: inspect/build/edit/diff/render/finalize
│   └── decklib.py       # 零依赖 OOXML 部件级读写/编辑/校验库
└── examples/            # 最小调用示例(outline/plan/outputs, 纯文本)
```

## 依赖

仅 Python 3 标准库 + 系统工具 `soffice` / `pdftoppm` / `pdftotext` / `pdfinfo`。
无第三方 Python 包依赖。

## 快速开始

```bash
python3 scripts/deck.py inspect DECK.pptx --json index.json
python3 scripts/deck.py build TEMPLATE.potx outline.json out.pptx --work work/
python3 scripts/deck.py edit START.pptx plan.json out.pptx --work work/
python3 scripts/deck.py diff BEFORE.pptx AFTER.pptx --json diff.json
python3 scripts/deck.py render out.pptx render/ --json render.json
python3 scripts/deck.py finalize case.json outputs.json result.json
```

完整调用说明见 `SKILL.md`。

## 提交约定

- 提交包只收 UTF-8 文本文件（≤50 个、单文件 ≤500 KB、总计 ≤2 MB、无符号链接）；
  本目录不含 PPTX/PDF 等二进制产物（本地测试产物不入库）。
- 本地验证依赖（python-pptx / pymupdf）仅用于开发期交叉校验，不在提交脚本内使用。
