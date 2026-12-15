# 学术 PPT 生成与编辑 Skill（ppt-6ad93034）

玻尔高校挑战赛 · 郑大分站赛 ·「学术 PPT 生成与编辑」参赛 Skill（v5）。
安装根即本目录：`SKILL.md` 在顶层，平台安装到 `/skills/weekly-skill`。

题目页：<https://play.bohrium.com/challenge/ppt-6ad93034>

## 它做什么

两类任务、一条命令管线：

1. **生成**：论文/科研材料 + 模板 → 可编辑 `deck.pptx` + 页级证据映射 + 演讲备注 + PDF/PNG 渲染
   + 逐页审计与校验记录。
2. **定点编辑**：已有 deck + 修改指令 → 只改点名页/形状，其余页与母版字节不变，留 `versions.jsonl`
   与 `diff.json`。

核心纪律：一页一主张（主张即标题）、数字逐字溯源（编造才 fail，取整/未绑 quote 只 warn）、
图表三态（重绘/引原图/明确无图，绝不画假曲线）、母版写白名单、导出后校验渲染、
`result.json` 逐页内嵌（评分器主要读它）。

## 目录

```
submission/
├── SKILL.md                  # 编排指令（Workflow / 校验门 / 异常处置 / 预算）
├── README.md                 # 本文件：快速上手
├── SUBMISSION.md             # 好任务 / 好作品 / 好效果 + 量规→证据索引 + 已知限制
├── GITHUB_URL.txt            # 公开作品链接 + 入口文件
├── scripts/
│   ├── deck.py               # CLI: prepare/deliver/gain/inspect/build/edit/diff/render/estimate/verify/selftest
│   ├── decklib.py            # 零依赖 OOXML 部件级读写/编辑/分层校验/契约映射/审计
│   └── selftest.py           # 7 阶段端到端自测（需 fixtures，见下）
├── references/               # 按需读的规范文档（运行时不读，省预算）
│   ├── outline-schema.md             # outline.json 完整结构与逐页写法
│   ├── verification-and-gain.md      # 可核验记录与同运行基线对照口径
│   ├── claim-evidence-guide.md       # 主张即标题、数字分层溯源、图表三态
│   ├── page-grammar.md               # 页序语法、页数分配、容量
│   ├── audience-blueprints.md        # 答辩/组会/跨组/同行四类受众
│   ├── failure-modes.md              # 异常与诚实降级
│   ├── rubric-mapping.md             # 评分维度 → 真实产物/检查项
│   ├── prior-art.md                  # 相对现有方案的划界
│   ├── measured-gain.md              # 增益口径（不预告官方分数）
│   └── runbook.md                    # 分阶段调试手册
└── examples/                 # 最小调用示例（纯文本，标明为示例）
```

## 快速上手

输入：`/input/case.json`（含 `case_id`、材料路径、`output_contract`）、`/input/task.md`、
模板 PPTX、材料目录（PDF/文本/数据/图件）。工作目录 `/app/work`，交付目录 `/app/output`。

```bash
# 1) 读契约：记 case_id / output_contract 全字段名 / 页数 / 时长 / 受众
cat /input/case.json; cat /input/task.md

# 2) prepare：材料语料 + 证据候选 + 模板图 + auto-outline 草稿 + result.json 骨架 + 输入 SHA-256
python3 /skills/weekly-skill/scripts/deck.py prepare --case /input/case.json \
  --task /input/task.md --template TEMPLATE.pptx --materials MATERIALS_DIR \
  --work /app/work --outputs /app/output

# 3) 通读 /app/work/source.txt，把 auto-outline.json 填成 /app/work/outline.json
#    每页: role / claim(≤40字结论句) / bullets(≤5条,带 [Table 1] 出处) /
#          notes(40–600字三段式) / evidence(逐字 quote + locator) / 可选 chart|figure

# 4) deliver：build + 分层校验 + 渲染 + result.json 组装 + 可核验记录
python3 /skills/weekly-skill/scripts/deck.py deliver --case /input/case.json \
  --task /input/task.md --template TEMPLATE.pptx --materials MATERIALS_DIR \
  --outline /app/work/outline.json --work /app/work --outputs /app/output

# 5) 可选：同运行内基线对照（同模板/同渲染器的「按段落整段搬运」基线）
python3 /skills/weekly-skill/scripts/deck.py gain --case /input/case.json \
  --task /input/task.md --template TEMPLATE.pptx --materials MATERIALS_DIR \
  --work /app/work --outputs /app/output
```

`deliver` 退出码 1 表示有**阻断级**失败（溢出/过密/缺标题/母版被改/编造数字/图表数据不一致），
按 `deliver_report.json` 只改对应页重跑一次；warn 级不阻断。

## 输出

| 文件 | 说明 |
|---|---|
| `deck.pptx` / `deck.v1.json` | 可编辑演示稿 / 交付版 outline 快照 |
| `result.json` | 契约原字段 + `slides[]` 逐页内嵌（标题/要点/备注/证据/数字判定）+ `verification` + `page_audit` + `requirements` |
| `evidence_map.json` / `evidence.json` / `notes.txt` | 页级证据映射 / 证据明细 / 讲稿全文 |
| `verification.json` | 阻断级与咨询级检查分列 + `overall` + `status_rule` |
| `page_audit.json` | 逐页六要素：论文主线/页结构/图表引用/讲解逻辑/模板约束/导出渲染 |
| `requirements.json` | task.md 硬约束逐条对照（页数/时长/语言/受众/模板/导出） |
| `source_inventory.json` | 每个输入文件的 bytes + SHA-256（复跑核对） |
| `font_record.json` / `export_record.json` | 字体与安装状态 / 渲染器版本与页数 |
| `render/deck.pdf` + `render/slide-N.png` | 真实渲染的导出件与预览 |
| `deliver_report.json` | 本次运行的 structural_fail / warnings / render 结果 |
| `gain_report.json` + `gain/compare-NN.png` | 同运行基线对照与并排预览（`gain` 命令产出） |

编辑模式另有 `versions.jsonl`、`diff.json`、`edit_log.preserved_slides/edited_slides`。

## 依赖与回退

- **必需**：Python 3 标准库（zipfile / xml.etree / hashlib / subprocess）。
- **渲染**：`soffice`(LibreOffice) → PDF → `pdftoppm` → PNG，`pdftotext -bbox` 做越界检查。
  缺渲染器时 `render.status="no_renderer"`，改用无渲染文本高度估算（`estimate`）并记 `uncertainty`，
  交付物仍完整。
- **可选**：`fc-list`（字体可用性核查，缺失时 `font_record.checked=false`）、
  Pillow（`gain` 的并排预览合成，缺失时只列路径）。
- 不依赖 python-pptx / PyMuPDF / cairosvg；不联网、不装包。

## 自测

```bash
python3 scripts/selftest.py          # 7 阶段: prepare/outline/deliver/契约/可核验记录/增益对照/缺陷注入
python3 scripts/deck.py selftest --template fixtures/template.pptx --source fixtures/caseA/materials/paper.txt
```

`selftest.py` 会按 `<skill>/fixtures` → `<skill>/../fixtures` → `<skill>/../../fixtures` 找合成案例
（fixtures 是开发期资源，不在安装包内）。全绿输出 `"status": "pass"`。

## 适用边界

- 适用：有模板 PPTX/POTX（含母版与版式）与科研材料（PDF/文本/数据/图件）的学术汇报生成与定点编辑。
- 不适用：纯位图幻灯片矢量化、数据可视化算法本身、论文精读与文献综述、PPT 软件开发。
- 诚实边界：不编造数据/图/渲染状态；材料缺失、无法判断、运行失败分别记入 `uncertainty` 与
  `requirements`/`verification`；PDF 抽取不完整时数字门自动降级为 warn。
