# 学术 PPT 生成与编辑（ppt-6ad93034）

玻尔高校挑战赛 · 郑大分站赛 · 第二期题目「学术 PPT 生成与编辑」的参赛 Skill。

题目页：<https://play.bohrium.com/challenge/ppt-6ad93034>

## 目录结构

```
ppt-6ad93034/
├── SKILL.md             # Skill 本体(评测器安装到 /skills/weekly-skill)
├── SUBMISSION.md        # 好任务 / 好作品 / 好效果
├── GITHUB_URL.txt       # 公开作品链接(第一行) + 作品文件(第二行)
├── problem.md           # 题面存档
├── references/          # 按需读取的纪律/语法/受众/异常/映射文档
│   ├── claim-evidence-guide.md   # 主张即标题、数字逐字、图表三态(强制)
│   ├── page-grammar.md           # 页序语法、页数分配、每页容量、标题写法
│   ├── audience-blueprints.md    # 答辩/组会/跨组/进度四类受众蓝图
│   ├── failure-modes.md          # 异常与诚实降级
│   ├── rubric-mapping.md         # 评分维度 → 真实产物/检查项映射
│   ├── prior-art.md              # 相对现有方案的划界
│   ├── measured-gain.md          # 诚实增益声明(synthetic fixture)
│   └── runbook.md                # 分阶段调试手册
├── scripts/
│   ├── deck.py          # CLI: inspect/build/edit/diff/render/finalize/estimate/verify/selftest
│   ├── decklib.py       # 零依赖 OOXML 部件级读写/编辑/校验库
│   ├── make_fixtures.py # 生成 synthetic fixture 自测套件
│   ├── selftest.py      # 端到端自测(注入缺陷, 断言全部检出)
│   └── gain_check.py    # 在 synthetic fixture 上度量相对朴素代理的结构增益
├── fixtures/            # synthetic 自测套件(非官方案例): 模板+论文+图件+契约
└── examples/            # 最小调用示例(outline/plan/outputs, 纯文本)
```

## 依赖

仅 Python 3 标准库 + 系统工具 `soffice` / `pdftoppm` / `pdftotext` / `pdfinfo`。
无第三方 Python 包依赖（`make_fixtures.py` 的图件生成用到 PIL，仅开发期）。

## 快速开始

```bash
python3 scripts/deck.py inspect DECK.pptx --json index.json
python3 scripts/deck.py build TEMPLATE.potx outline.json out.pptx --work work/
python3 scripts/deck.py edit START.pptx plan.json out.pptx --work work/
python3 scripts/deck.py render out.pptx render/ --json render.json
python3 scripts/deck.py verify out.pptx --source paper.txt --outline outline.json --json verify.json
python3 scripts/deck.py finalize case.json outputs.json result.json
```

完整调用说明见 `SKILL.md`；纪律与语法见 `references/`。

## 自测与增益度量（开发期，非提交包必需）

```bash
python3 scripts/make_fixtures.py                     # 生成 fixtures/
python3 scripts/selftest.py                          # 全链 + 缺陷注入(应 exit 0)
python3 scripts/gain_check.py                        # skill vs 朴素代理的结构增益
```

## 核心设计（一句话）

「一页一主张（主张即标题）+ 数字逐字溯源 + 图表三态 + 母版字节不变 + 可失败的 verify 门」——
把最容易失分的「编数字/假图/改坏母版/不查渲染」在**脚本层**变成可失败的门，而非仅靠提示词。

## 提交约定

- 提交包只收 UTF-8 文本文件（≤50 个、单文件 ≤500 KB、总计 ≤2 MB、无符号链接）；本目录不含
  PPTX/PDF 等二进制产物（本地测试产物与 `fixtures/` 不入提交包）。
- 本地验证依赖（python-pptx / pymupdf / PIL）仅用于开发期交叉校验与图件生成，不在提交脚本内使用。
