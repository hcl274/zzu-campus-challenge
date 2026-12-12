# 实验装置图与技术路线图 Skill · 详细说明

> 对应题：`challenge-9034312d`（实验装置图与技术路线图 / Experimental Setup and
> Research Workflow Diagrams）。本文档面向**评审者与后续维护者**，说明 Skill 的
> 架构、数据模型、算法、输出契约、边界与异常处理；运行时的逐步操作指南见
> `submission/SKILL.md`。

## 1. 定位与设计原则

本 Skill 把真实科研材料转成**可编辑、可溯源、可复核**的装置图/技术路线图/生物机制图，
而不是「看起来像」的示意图。三条贯穿始终的原则：

1. **来源先行**：每个部件、连接、步骤、关系都带 `sources`（定位 + 逐字引文）；
   材料没写的部件名、数量、端口、箭头方向、数值、单位一律不臆造。
2. **先建模、再绘图**：从材料抽取结构化中间表示（spec.json），再由确定性代码
   布图、画 SVG、自检、导出；Agent 只做「语义抽取」，机器做「几何与一致性」。
3. **诚实交付**：缺材料、描述矛盾、端口冲突、字体缺失、导出失败分别记录，`status`
   与 `status_reason` 如实反映，部分结果也落盘。

## 2. 目录与模块

```
submission/
├── SKILL.md           运行时指令（YAML frontmatter + 完整流程）
├── GITHUB_URL.txt     作品链接
└── src/
    ├── model.py       数据模型：节点/端口/边、流向类型、关系类型、样式
    ├── extract.py     抽取规范化：ID 稳定、引用解析、端口解析、冲突检测
    ├── layout.py      布局：有向分层 + 端口锚定 + A* 正交布线 + 阶段带
    ├── svg.py         可编辑 SVG 生成/编辑（分层、稳定 ID、模型内嵌、分脚本文字）
    ├── validate.py    一致性自检（端口/方向/覆盖/几何/来源/冲突）
    ├── export.py      SVG→PNG/PDF 多级渲染回退 + 字节/尺寸/页数校验
    └── runner.py      编排入口：spec+case → 全套交付物 + result.json
```

依赖：**仅 Python 标准库 + 环境已装的 `PIL`/`matplotlib`**（后者仅作渲染回退），
离线可运行，无第三方包。

## 3. 数据模型（spec.json）

### 3.1 节点（nodes）

```json
{"id": "reactor", "label": "反应器", "category": "reactor", "qty": 1,
 "ports": [{"id": "reactor.in", "side": "left", "kind": "material",
            "direction": "in", "label": "进料口"}],
 "stage": null, "inputs": [], "outputs": [], "milestone": false,
 "attrs": {"T": {"value": 300, "unit": "K", "source": {...}}},
 "sources": [{"locator": "fig3.pdf p2", "quote": "反应器..."}],
 "uncertainty": null}
```

- `category` 决定配色与图例：装置类 `vessel/reactor/tank/pump/valve/mixer/heater/
  cooler/exchanger/separator/column/filter/sensor/controller/source/sink/
  instrument/unit`；路线类 `process/stage/decision/start/end/concept`；生物类
  `protein/gene/rna/complex/small_molecule/metabolite/receptor/ligand/enzyme/
  transcription_factor/membrane/compartment/organelle/cell/tissue`。
- `ports` 只写材料明确提到的口：`side`∈left/right/top/bottom，`kind`∈material/
  energy/signal/mechanical/unspecified，`direction`∈in/out/io/unknown。
- `qty`：同型号部件数量；`>1` 时画单个符号并标注 `×N`，同时给出 `quantity_noted`
  提示（不凭空画出材料未定位的多个实体）。

### 3.2 边（edges）

三类边共用同一 `new_edge` 结构，靠 `type` 区分：

| 类别 | type | 语义 | 线型/箭头 |
|---|---|---|---|
| 装置连接 | `material` | 物料流 | 实线 → |
| | `energy` | 能量流（热/光） | 虚线 → |
| | `signal` | 信号/信息流 | 点线 → |
| | `mechanical` | 机械连接 | 点划线 → |
| | `unspecified` | 连接，流向未说明 | 实线，无箭头 |
| 路线连接 | `precedes`/`follows` | 时序 | 实线 → |
| | `parallel` | 并行 | 虚线 — |
| | `branch`/`merge` | 分支/汇合 | 实线 → |
| | `feedback` | 回流/反馈 | 虚线 →（反向布线） |
| | `depends_on` | 依赖 | 点线 → |
| 生物关系 | `activates`/`inhibits` | 激活/抑制 | 实线 → / ⊣ 短杠 |
| | `regulates`/`translocates` | 调控/转位 | 实线 → |
| | `binds` | 结合（无向） | 实线 — |
| | `part_of`/`contains` | 组成/包含 | 实线 → |

装置边额外带 `from_port`/`to_port`（端口级锚定）与 `flow_type`；路线边带
`stage` 分组；生物边用 SBGN 风格箭头/短杠。

## 4. 布局算法（layout.py）

### 4.1 有向分层

- 对 `directed` 边做 Kahn 拓扑分层（最长路径 layer），决定节点列序；
  环上的节点推入合成末层并记入 `layout_warnings`。
- 装置图与路线图都走分层；路线图的 `stage` 形成**纵向阶段带**（垂直色带 + 顶部
  阶段标签），分支/汇合/反馈单独布线。

### 4.2 端口锚定

端口按 `side` 均布在节点边框上，返回绝对坐标 `(x, y, side)`；装置连接**只在
两端端口之间**布线，不取中心点。

### 4.3 A* 正交布线

装置图连接用网格 A* 求正交路径：节点外框（含边距）作障碍，转弯带惩罚，直行优先，
最多展开 2.5 万节点；失败回退 4 段肘形。保证管路不穿过无关设备。

## 5. 可编辑 SVG（svg.py）

- **分层**：`layer-lanes / layer-edges / layer-nodes / layer-ports / layer-legend`。
- **稳定对象 ID**：`node-<id>`、`edge-<id>`、`port-<node>-<port>`、`lane-<id>`。
- **溯源属性**：`data-entity-id / data-label / data-qty / data-sources`、
  `data-edge-id / data-type / data-flow-type / data-sources`、`data-port-id`。
- **模型内嵌**：`<metadata id="model-embed">` 写入完整 nodes/edges JSON，可从 SVG
  反解重建拓扑。
- **分脚本文字**：CJK 与 Latin 分 `<tspan>`，各自用 CJK 字体与西文字体，避免
  LibreOffice/PDF 渲染缺字。
- **流向可视化**：`FLOW_COLORS`/`LINK_COLORS`/`BIO_COLORS` 区分流类型与关系类型；
  箭头用 `marker-end`，抑制用 `teehead` 短杠。
- **本地编辑**：`set_label / move / recolor / set_edge / add_node / remove`，输出
  未改动对象保持原样，`diff_svg` 报 changed/added/removed。

## 6. 一致性自检（validate.py）

| 检查 | code | 级别 |
|---|---|---|
| 节点重叠 / 文字溢出 / 画布越界 / 自环 | node_overlap / text_overflow / out_of_canvas / self_loop | warning |
| 来源缺失（节点/边）/ 数值缺单位 | missing_source / missing_unit | warning/info |
| 悬空端点 | dangling_edge | error |
| 端口不存在 / 端口方向矛盾（从 in 口出、进 out 口） | port_mismatch / port_direction | error/warning |
| 未锚定端口的物料/能量/信号连接 | unportled_connection | info |
| 数量>1 未展开 / 孤立节点 / 未汇合分支 | quantity_noted / isolated_node / unmerged_branch | info/warning |
| 双向因果冲突 | （extract.detect_contradictions） | checks.contradictions |

## 7. 导出与渲染（export.py）

- 回退链：`cairosvg → rsvg-convert → inkscape → LibreOffice(+poppler/ghostscript)
  → matplotlib`；记录实际使用的渲染器（`png_renderer/pdf_renderer`）。
- 校验：PNG 魔数 + 尺寸，PDF 魔数 + 页数（`pdfinfo`），SVG 结构。
- 本沙箱实际路径：无 cairosvg/inkscape，走 `libreoffice → pdftoppm` 出 PNG、
  `libreoffice` 出 PDF，已实测可用。

## 8. 输出契约（result.json）

`/app/output/result.json` 镜像 `case.json.output_contract` 的**全部字段名**（原样
顶层回填，支持 dict / list / JSON-schema 三态），并附加：

```
case_id, status(success|partial|failed), status_reason, diagram_kind,
canvas, nodes, edges, lanes, sources, files{schema, png, pdf, svg_edited,
element_map, provenance, spec}, checks{issues, summary, contradictions,
layout_warnings}, exports, changelog, diff, uncertainty, exceptions,
human_confirm, content_map, output_contract, unfilled_output_contract
```

另落盘 `element_map.json`（svg-id→对象）与 `provenance.json`（节点/边/来源），
供独立复核。

## 9. 异常处理与边界

| 情形 | 处置 |
|---|---|
| 材料缺失/不可读 | 记录 uncertainty，继续用可得材料，status=partial |
| 描述矛盾（反向/双向） | 双方都保留，`checks.contradictions` 标出 |
| 端口未说明 | 不臆造端口，连接降为未锚定并提示 |
| 渲染器全缺 | PNG/PDF 标注缺失原因，SVG 仍交付 |
| 字体缺失 | 回退 sans-serif，`human_confirm` 注明 |
| 无节点可提取 | 不造假，status=failed + 原因 |

**边界**：布局为确定性启发式，复杂回环/密集端口可能需一次 `move` 编辑；不做全局
布线优化；不负责实验方案科学合理性、数值拟合、期刊排版。

## 10. 运行预算与约束

64 次模型请求 / 900 秒 / 单回复 16384 tokens；Skill 资源 ≤50 个 UTF-8 文本文件、
单文件 ≤500KB、总 ≤2MB、无符号链接。确定性管线（布局/SVG/校验/导出）在秒级完成，
把模型预算留给语义抽取与自查。
