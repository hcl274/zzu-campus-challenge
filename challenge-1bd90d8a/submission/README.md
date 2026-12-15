# source-value-chart — 科研数据图表生成与编辑 Skill

把真实数据表变成出版物级科研图表，并**证明每一个图元都能回到源数据单元格**。
输入是一张表（CSV/TSV/XLSX/JSON/PDF 表格）或一张待修改的 SVG，输出是可编辑的
SVG、真实渲染的 PNG/PDF/PPTX、双向映射与一份逐项校验记录。离线运行，只依赖
`numpy`/`pandas`/`matplotlib`。

## 快速上手

```bash
# 1) 一条命令：读素材 → 推断图型 → 渲染 → 绑定来源 → 校验 → 写结果
#    （在安装根目录执行；任意目录可用 python3 /skills/weekly-skill/run.py ...）
python3 -m figskill.run --input /input --task /input/task.md \
    --work /app/work --out /app/output

# 2) 自动推断不合适时，写 spec.json 覆盖后重跑（数据不动）
python3 -m figskill.run --input /input --work /app/work --out /app/output --spec spec.json

# 3) 只改样式并证明数值未变
python3 -m figskill.restyle --input /input --work /app/work \
    --out /app/output --style compact --prev /app/output

# 4) 只写诚实的早期 result.json（渲染前的占位，随后被真实结果覆盖）
python3 -m figskill.run --input /input --out /app/output --init
```

素材含 SVG 且任务要求改标签/配色时，第 1 步自动进入编辑模式（也可直接调用
`python3 -m figskill.edit --svg figure.svg --task task.txt --out /app/output`）。

## 输出

| 文件 | 说明 |
|---|---|
| `result.json` | 镜像全部 `output_contract` 原字段 + `status`/`status_reason`/`deliverables`/`checkpoint_audit`/`verification`/`uncertainty` |
| `figure.svg` | 可编辑矢量源：标签为真 `<text>`，图元带 `data-*` 来源绑定，无内嵌位图 |
| `figure.png` / `figure.pdf` / `figure.pptx` | 300 dpi 预览 / 内嵌字体的矢量 PDF / 可编辑 16:9 幻灯片 |
| `mapping.csv`、`mapping.json` | 图元 → 源文件、行、列、列字母、单元格原文、sha256 |
| `cell_index.json` | 源单元格 → 图元 id（反查方向） |
| `checks.json` | 28 项检查，按六大考点分类、标注 hard/soft 与证据 |
| `spec.json`、`chart_data.csv`、`run_command.txt` | 冻结的绘图输入，可精确重跑同一张图 |
| `gain_report.json`、`baseline/` | 同输入的朴素 matplotlib 基线对照（自测，非官方分数） |
| `caption.txt`、`statistics.json`、`report.md`、`reproduce.json` | 图注 / 统计 / 人读报告 / 版本与哈希清单 |

状态规则：`complete` 需要「hard 检查全过 + 契约字段都有真实值 + 交付物存在且能打开」
三条同时成立；`warn`/`unverified` 只是提示，不降级。运行抛异常时仍会写出
`status=failed` 的 `result.json`，说明已产出与未产出的边界。

## 依赖与回退

Python 3.10+；`numpy`、`pandas`、`matplotlib`（评测镜像预装）。SVG 后处理用 `lxml`；
PDF 表格优先 `pypdf`，缺失时回退系统 `pdftotext -layout`；编辑模式预览按
cairosvg → pdftocairo → rsvg → inkscape → soffice → pdftoppm 级联，全部缺失时如实告警。
中文字体缺失时记录替换并仍输出拉丁文本。无需网络，不安装任何包。

## 目录

```
SKILL.md              Skill 本体（YAML frontmatter + 工作流 + 校验 + 失败模式）
run.py                任意工作目录可用的入口（转发参数给 figskill.run）
references/method.md  按需细读：样式预设、编辑规则、PDF 表格、28 项检查与容差
checklist.md          可复用的图表审计清单（人工项 + 自动项对照）
figskill/             流水线：io/spec/render/svg/verify/result/restyle/edit/
                      run_edit/fonts/stats/pptx_min/naive/gain/skeleton
styles/               nature / compact / science / cell-press / plos / ieee / cn-journal
tools/                baseline_naive.py（基线渲染）、compare_gain.py（对照取证）
```

开发与验证材料（`tests/`、`examples/`、`evidence/`、`COMPARISON.md`）随作品仓库保存，
不进入安装包，因此安装根目录保持精简、无二进制文件。

## 适用边界

- 适用于表格驱动或「报告值 + 误差 + 注记」驱动的科研数据图，以及改标签/配色的图件编辑。
- 不负责统计方法本身是否成立，也不负责实验方案设计；只有原始重复值存在时才计算检验。
- 纯文字值、无法解析的 PDF 表格不会被迫成图：相关单元格被显式隔离并说明。
