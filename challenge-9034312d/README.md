# 实验装置图与技术路线图（challenge-9034312d）

> 提交与安装根目录为 [`submission/`](submission/)（`SKILL.md`、`README.md`、`SUBMISSION.md`、`GITHUB_URL.txt` 均在其中）；最后一轮改进报告见 [`FINAL_ROUND_REPORT.md`](FINAL_ROUND_REPORT.md)。


玻尔产品周赛 · 郑大分站赛 · 第二期「科研绘图与学术PPT」赛题之一。

本目录是 `apparatus_and_technical_route` 工单的解题作品：一个可被 Agent 调用的
Skill，把真实科研材料（实验装置说明、工艺描述、技术路线段落、表格数据或已有图稿）
转成**可编辑、可溯源、可导出**的装置图 / 技术路线图 / 机制图 / 数据图，或对已有图做
保源编辑。

## 目录结构

```
challenge-9034312d/
├── problem.md            官方题面（含评分与 Harbor 运行约定）
├── README.md             本文件（开发目录说明）
├── RESEARCH.md           调研记录
├── SUBMISSION.md         提交说明（历史版本，最新见 submission/SUBMISSION.md）
├── ITERATIONS.md         迭代台账（含每轮分数与归因）
├── IMPROVEMENT_PLAN.md   提升规划
├── RUBRIC_MAPPING.md     评分点 → 实现 → 证据
├── DEFECT_LOG.md         （见 validation/）
├── submission/           安装根（平台安装 /skills/weekly-skill）
│   ├── SKILL.md          Agent 指令（7KB：Workflow → Validation → Failure modes → Budget）
│   ├── README.md         快速上手、输入输出、依赖与回退
│   ├── SUBMISSION.md     好任务/好作品/好效果 + 量规→证据索引
│   ├── GITHUB_URL.txt    作品链接
│   ├── references/       按需读取的细节：figure-schema / extraction-playbook /
│   │                     editing / qc-codes / worked-patterns
│   └── src/              确定性引擎（纯标准库，可选 matplotlib/PIL）
│       ├── runner.py         编排入口（skeleton-first、契约镜像、状态机）
│       ├── contract.py       契约归一化 + 状态门控
│       ├── model.py          部件/端口/连接/阶段/步骤数据模型
│       ├── extract.py        抽取规范化 + 冲突检测
│       ├── layout.py         分层布局 + 端口锚定 + 正交布线
│       ├── svg.py            可编辑 SVG 生成/编辑
│       ├── glyphs.py         可选图元库
│       ├── validate.py       几何/结构自检
│       ├── audit.py          任务级审计（连通性/编号/流向）
│       ├── evidence.py       逐字引文回查（PDF/文本/CSV/JSON）
│       ├── chart.py          bar/line/scatter + 读表 + data_map
│       ├── draft.py          已有 SVG/PDF 的保源编辑
│       ├── gain.py           同一次运行内的朴素基线对照
│       ├── baseline.py       朴素基线渲染器
│       ├── export.py         PNG/PDF 渲染与校验（多级回退）
│       └── probe.py          工具链/字体/输入哈希
├── validation/           基线对照 harness + 缺陷日志（开发用，不安装）
└── tests/                合成样例测试（run_tests.py，101 条断言）
```

## 快速使用

```bash
# 1. 编写 spec.json（从材料中提取 nodes/edges，见 submission/SKILL.md）
# 2. 运行管线
python3 submission/src/runner.py \
  --case /input/case.json --task /input/task.md \
  --spec spec.json --work /app/work --out /app/output

# 3. 本地测试（约 4 分钟，按批次运行见 REPORT.md）
python3 tests/run_tests.py

# 4. 自检
python3 submission/src/runner.py --selfcheck
```

## 核心设计

- **结构化中间表示**：部件（含端口方向/数量/属性）＋连接（端口到端口、物料/能量/
  信号/机械流）／阶段＋步骤＋连接（先后/并行/分支/汇合/反馈），先建模再绘图；另
  支持生物机制图与区室（膜/胞质/核）。
- **布局与布线**：有向分层布局；装置图用 **A\* 正交布线**（端口锚定、避开节点、
  转弯惩罚），技术路线用阶段带＋分支/汇合/反馈路由；边标签自动选择远离节点的线段。
- **图结构一致性自检**：端口不匹配/方向错误、悬空连接、孤立节点、来源缺失、文字
  溢出、画布溢出、汇合缺失、自环、双向冲突等自动标出，不臆造缺失信息。
- **可编辑与可核验**：分层 SVG、稳定对象 ID、`data-*` 溯源属性、`<metadata>` 内嵌
  完整模型；另输出 `element_map.json`（svg-id→对象）、`provenance.json`、
  `evidence_report.json`（逐字回查）、`gain_report.json` + `comparison.png`（同运行
  基线对照）；PNG/PDF 多级渲染回退并记录所用渲染器。
- **诚实状态机**：`status` 由契约覆盖、关键校验与交付物有效性决定；咨询性警告只进
  `warnings`，不再把状态压成 partial。
