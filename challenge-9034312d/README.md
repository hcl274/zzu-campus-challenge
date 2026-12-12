# 实验装置图与技术路线图（challenge-9034312d）

玻尔产品周赛 · 郑大分站赛 · 第二期「科研绘图与学术PPT」赛题之一。

本目录是 `apparatus_and_technical_route` 工单的解题作品：一个可被 Agent 调用的
Skill，把真实科研材料（实验装置说明、工艺描述、技术路线段落）转成**可编辑、可溯源、
可导出**的装置图或技术路线图。

## 目录结构

```
challenge-9034312d/
├── problem.md           官方题面（含评分与 Harbor 运行约定）
├── README.md            本文件
├── RESEARCH.md          调研记录（GitHub 检索 + 开源组件分析）
├── SUBMISSION.md        提交说明
├── submission/          提交物（Skill 本体）
│   ├── SKILL.md         Skill 指令（YAML frontmatter + 完整流程）
│   ├── GITHUB_URL.txt   作品链接
│   └── src/             确定性绘图管线（纯 Python 标准库 + 已装库）
│       ├── model.py      部件/端口/连接/阶段/步骤数据模型
│       ├── extract.py    抽取规范化 + 冲突检测
│       ├── layout.py     分层布局 + 端口锚定 + 正交布线
│       ├── svg.py        可编辑 SVG 生成/编辑
│       ├── validate.py   一致性自检
│       ├── export.py     PNG/PDF 渲染与校验（多级回退）
│       └── runner.py     编排入口
└── tests/
    └── run_tests.py      合成样例测试（双支路汇合/多阶段/并行/端口冲突等 18 项）
```

## 快速使用

```bash
# 1. 编写 spec.json（从材料中提取 nodes/edges，见 submission/SKILL.md）
# 2. 运行管线
python3 submission/src/runner.py \
  --case /input/case.json --task /input/task.md \
  --spec spec.json --work /app/work --out /app/output

# 3. 本地测试
python3 tests/run_tests.py

# 4. 自检
python3 submission/src/runner.py --selfcheck
```

## 核心设计

- **结构化中间表示**：部件（含端口方向/数量/属性）＋连接（端口到端口、物料/能量/
  信号/机械流）／阶段＋步骤＋连接（先后/并行/分支/汇合/反馈），先建模再绘图；另
  支持生物机制图（`activates/inhibits/binds/regulates/...` 与蛋白质/基因/受体等实体）。
- **布局与布线**：有向分层布局；装置图用 **A\* 正交布线**（端口锚定、避开节点、
  转弯惩罚），技术路线用阶段带＋分支/汇合/反馈路由。
- **图结构一致性自检**：端口不匹配/方向错误、悬空连接、孤立节点、来源缺失、文字
  溢出、画布溢出、汇合缺失、自环、双向冲突等自动标出，不臆造缺失信息。
- **可编辑与可核验**：分层 SVG、稳定对象 ID、`data-*` 溯源属性、`<metadata>` 内嵌
  完整模型；另输出 `element_map.json`（svg-id→对象）与 `provenance.json`；PNG/PDF
  多级渲染回退并记录所用渲染器。
