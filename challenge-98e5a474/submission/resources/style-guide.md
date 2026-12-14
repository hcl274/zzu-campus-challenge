# Style Guide — 配色、图例与字号规范（参考文档）

本文件是 SKILL 的纯参考文档：给出图面风格约定的权威版本，与
`src/svg.py:PALETTE`、`src/model.py:JOURNAL_PRESETS` 的实现保持一致。

## 1. 节点按 category 的色板（`src/svg.py:PALETTE`）

| category | fill | stroke | 覆盖 |
|---|---|---|---|
| protein | `#e8f0fb` | `#3d6db5` | 蛋白质/酶/受体 |
| gene | `#e9f6ea` | `#3d8b4f` | 基因 |
| rna | `#e9f6ea` | `#3d8b4f` | RNA（与 gene 同色系） |
| metabolite | `#fdf3e3` | `#c07c1f` | 代谢物/小分子 |
| process | `#fdf3e3` | `#c07c1f` | 生物过程（与 metabolite 同色系） |
| condition | `#f8e8f1` | `#a93a7f` | 条件/状态 |
| treatment | `#f8e8f1` | `#a93a7f` | 处理/干预（与 condition 同色系） |
| structure | `#f0ecfb` | `#6b4fb5` | 结构/解剖结构 |
| organelle | `#f0ecfb` | `#6b4fb5` | 细胞器 |
| cell | `#f0ecfb` | `#6b4fb5` | 细胞 |
| tissue | `#f0ecfb` | `#6b4fb5` | 组织 |
| concept | `#eef3f8` | `#33475b` | 概念/默认 |
| group | `#f4f4f4` | `#777777` | 分组容器 |

规则：category 必须忠实于材料；默认 `concept`。同名色系（gene/rna 等）共享
fill+stroke 是设计使然，图例按 category 实际出现顺序生成条目。改色板只能通过
节点 `style`/编辑 `recolor` 并按 style-guide 说明理由（如期刊色盲安全配色），
不允许让"图例颜色"与"绘制颜色"脱节（图例↔符号双向 1:1 检查）。

## 2. 激活绿 / 抑制红约定（补充编码，非主编码）

- 当图面用**颜色**附加表达调控符号时：激活用绿色系（建议 fill `#d9f0e3`、
  stroke `#2e7d4f`），抑制用红色系（建议 fill `#fbdcdc`、stroke `#b3322b`）。
- **主编码永远是箭头几何**：activates → 箭头、inhibits → T-bar；颜色只是冗余。
  色盲/灰度阅读者必须能仅凭几何与线型读图。
- 色盲友好备注：红绿补充编码对 deuteranopia 不可区分——因此几何主编码不可省略；
  需要区分多类别时优先用 Okabe-Ito 系（`#0072B2`、`#D55E00`、`#009E73`、
  `#CC79A7`、`#56B4E9`、`#E69F00`，图表系列默认色即此系）替代纯红绿对比。

## 3. 图例规范

- **双向 1:1**：每个图例项恰对应一个绘制符号（颜色/形状/线型）；每个绘制符号
  必在图例中。缺项/多项/重复都会被 `legend_mismatch`（图表）或视觉复核发现
  （机制图）。
- **线型行**：关系线型（strength：established 实线、proposed 长虚线、
  inferred/uncertain/putative 短虚线、conflicting 点线）自动在图例补说明行；
  机制图的 T-bar、反馈虚线回环、区室虚线框也应有对应图例说明（视觉复核
  findings 中逐项核对）。
- 图表图例 = 已绘制系列的集合（双向相等）；分类色 = category 色板。

## 4. 字号层级

| 元素 | 字号（pt） | 备注 |
|---|---|---|
| 图题 title / figure_title | 15 | 加粗、居中 |
| 节点 label / 图表系列标签 | 13（style.font_size 12 为默认，节点级可用 13） | 读出图面层级 |
| attrs 数值与单位 | 9 | 挂于节点下方/内部，不得大于节点正文 |
| 轴标签 x_label/y_label | 12 | 图表 |
| 刻度数字 | 10 | 图表 |
| 图例条目 | 10-11 | 两类图通用 |

下限：期刊预设 min font 5 pt；低于 5 pt 的 `<text>` 会被 readback 标记。
节点文字过长时不换行而缩字号（`src/svg.py`），标签本身宜 ≤ ~28 字符。

## 5. 期刊预设速查（完整表见 resources/export-presets.md）

| preset | 版心宽 | min font | min stroke | base font |
|---|---|---|---|---|
| nature_single | 89 mm | 5 pt | 0.5 pt | 7 pt |
| nature_double | 183 mm | 5 pt | 0.5 pt | 7 pt |
| science | 88 mm | 5 pt | 0.5 pt | 7 pt |
| cell | 85 mm | 5 pt | 0.5 pt | 7 pt |
| elsevier | 90 mm | 5 pt | 0.5 pt | 7 pt |

单栏图（≤89 mm）是印刷密度最严场景：默认字号 12、线宽 1.4、grid 150×90 在
单栏下会拥挤，此时优先 `preset: nature_single` 并精简节点数（≤8 个主节点），
把细节放进 attrs 与区室。
