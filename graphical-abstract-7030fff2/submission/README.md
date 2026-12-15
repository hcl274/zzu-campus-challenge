# Graphical Abstract Skill — 快速上手

把真实科研材料（论文 PDF / 图稿 / 数据表 / 案例描述）变成一页**可编辑的科研图形摘要**：
研究问题 → 方法 → 核心结果 → 结论，附来源映射与导出校验记录。

## 输入

| 文件 | 内容 |
|---|---|
| `/input/case.json` | `case_id`、`output_contract`、材料清单 |
| `/input/task.md` | 任务说明（可能点名某个 Figure、要求编辑某文件、或给定数据表） |
| 材料文件 | 论文 PDF、SVG/PPTX 起始图、CSV/TSV/JSON/XLSX 数据表、文本记录 |

工作目录 `/app/work`（中间产物 + `spec.json`），交付目录 `/app/output`。

## 一条命令

1. 读材料，写 `/app/work/spec.json`（schema 见 `references/spec-schema.md`；四要素、实体、关系、
   数字都要带逐字 `sources[{quote, locator}]`，图表用 `source_file` 表驱动）。
2. 渲染并自检：

```bash
python3 /skills/weekly-skill/src/runner.py \
  --case /input/case.json --task /input/task.md \
  --spec /app/work/spec.json --work /app/work --out /app/output
```

3. 打开 `/app/output/graphical_abstract.png` 目检，把观察写进 `visual_inspection.json`，按需改 spec 重跑。

## 输出

| 文件 | 说明 |
|---|---|
| `graphical_abstract.svg` | 可编辑源：真 `<text>`、分层（`layer-title/mechanism/charts/panels/footer`）、稳定 id、`data-*` 溯源属性、无位图 |
| `graphical_abstract.png` / `.pdf` | 真实渲染（300 dpi；记录实际渲染器） |
| `result.json` | `case_id` + 契约全字段 + 诚实 `status` + `status_reasons` + 来源/数字回证 + `coverage` + `layout_metrics` + `warnings`/`limits` + `uncertainty` |
| `provenance.json` / `source_check.json` / `preflight.json` | 元素→来源映射、逐条回证结果、打包与导出自检 |
| `gain_report.json` + `baseline/` | 同一次运行内的朴素基线对照（自测，非平台分数）+ 并排预览 |
| `graphical_abstract.pptx` + `office_preview.pdf` | 契约要求 Office 时生成（纯标准库 OOXML，原生可编辑） |
| `edited_<原名>` + `edit_report.json` | 编辑案例：对提供图稿的字节级最小改动 |

## 状态语义

`success` = 契约字段齐全 + 无 error + 无 blocking warning + SVG 与至少一个导出件有效；
`partial` = 有上述缺口（原因逐条写在 `limits`）；`failed` = 无实质内容。
咨询性 warning（排版/密度/碰撞等）只记录在 `warnings`，不降级。详见 `references/checks-and-status.md`。

## 依赖与回退

- 核心纯标准库（Python 3.8+）；可选 matplotlib/PIL 仅用于渲染回退。
- SVG→PNG/PDF 回退链：cairosvg → rsvg-convert → inkscape → LibreOffice(+poppler/gs) → matplotlib。
  沙箱没有 pip 也能跑；每个导出件都记录**实际使用的渲染器**。
- PDF 文本提取：`pdftotext -layout` → `pypdf` → 记为不可提取（此时来源标为「agent 解析，机器不可复核」）。
- 中文字体：默认 `Noto Sans CJK SC`；缺失时用 `fc-list :lang=zh` 选一个可用字体写进 `style.font_family`。

## 本地自检

```bash
python3 src/runner.py --selfcheck                       # 包完整性 + frontmatter
python3 src/runner.py --spec examples/spec_flow_signal.json \
        --input examples --work /tmp/w --out /tmp/o     # 自建示例（非官方案例）
```

## 适用边界

只负责图形摘要的科学内容表达、版式、可编辑性与导出质量；不写论文正文、不做统计分析。
只有可提取文本的材料（含 PDF）能做逐字回证；扫描件由 Agent 解析并如实登记。
比例尺长度必须来自材料，材料没有就记缺失，不估算。
