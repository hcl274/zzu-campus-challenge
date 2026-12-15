# scientific-diagram

把论文、数据表、图像或已有 SVG 转成**可编辑、可追溯、可复核**的科研示意图：原生分层
SVG、真实 PNG/PDF、逐元素来源、编辑保源证明和导出前检查。支持机制/通路/流程/层级/
概念图、数据驱动图表，以及外部 SVG 的局部编辑；不做统计方法选择、海报美学或论文写作。

## 快速上手

运行时输入为 `/input/case.json`、`/input/task.md` 和 `/input` 下的实际材料，工作目录为
`/app/work`，交付目录为 `/app/output`。安装根为 `/skills/weekly-skill`。

1. 读实际工单和材料，运行一次固定命令；即使 spec 尚未写好，也会先留下 partial 结果：
   ```bash
   python3 /skills/weekly-skill/src/runner.py --case /input/case.json --task /input/task.md --input /input --work /app/work --out /app/output
   ```
2. 按案例写 `/app/work/spec.json`，再运行**同一命令**（不加参数）：
   - 机制图：`entities[]` + `relations[]`，可含 `compartments[]`；每项带来源。
   - 图表：`kind:"chart"` + `chart.series[].rows[]`；数据行带逐字引文。
   - 编辑：`kind:"edit"` + `edits[]` + `source_svg`，不要带 entities；保留原对象。
3. PDF/图源首跑后实际查看 `materials.json.rendered_pages` 对应页，把页码/哈希和具体
   观察写回 `visual_review[]`，重跑。最终打开 SVG、PNG/PDF 检查科学语义和版面。
4. 读 `result.json.status`、`checks.issues[]`、`limits` 和 `warnings`；修 spec 后重跑，
   最多 3 轮。不要手改结果 JSON 或编造引文/数值/哈希。

三个**合成接口示例**（非正式案例答案）在 `examples/`：
`example_mechanism_spec.json`、`example_chart_spec.json`、`example_edit_spec.json`。
详细字段见 `resources/workflow.md`，关系词表、编辑 op 和契约别名见
`resources/references.md`。

## 输出与复核

- `figure.svg`：真实 `<text>`、稳定 ID、语义图层、逐元素 data-* 溯源；不是 base64 贴图。
- `figure.png` / `figure.pdf`：默认 300 DPI / 矢量 PDF；记录实际渲染器、魔数、页面、
  非空、DPI、字体与文本层检查。task 指定的 TIFF/EPS/尺寸/色彩参数另做逐项核对。
- `result.json`：保留 `case_id` 和全部原始 `output_contract` 字段，含状态、证据、修改、
  不确定性、逐项 verification 和实际文件路径。
- `provenance.json`、`source_check.json`、`data_map.json`（图表）、`preflight.json`、
  `contract_check.json`、`probe.json`：独立复核来源、数据映射、导出和环境。
- 编辑另有 `original.svg`、`changes.json`、`edit_provenance.json`；未触碰元素必须有
  字节级保源证明，科学内容修改必须带文本引文或实际视觉观察。
- `gain_report.json` + `baseline.svg/png` + `gain_comparison.png`：同一次运行、同一 spec
  的朴素控制实测。指标来自最终文件（活字、图层、来源锚点、数据追踪、verification、
  保源证明）；**不是平台基础 Agent、官方基线或 benchmark 分数**。

`success/complete` 要求契约字段齐全、关键 error/warning 为零、SVG/PNG/PDF 可打开且
请求参数匹配。advisory 和指定咨询性 warning（如 isolated entity、PDF 字体/文本层提示、
额外 runtime proof）不单独降级，保留在 `warnings`/`uncertainty`。证据、方向、布局、
图例、科学编辑或必需导出的实质问题仍降为 partial；缺源 SVG/缺 edits 用 blocked。

## 图形语法与布局

- 流程/因果/上下游自动用 `flow`；包含关系用容器和 `hierarchy`；无向网络用 `concept`。
  `layout_type` 也可显式指定，布局由代码确定性完成。
- 激活/因果/时序画箭头，抑制画 target 端 T-bar，结合画无向线；方向未说明时不猜。
  包含用区室成员，不用普通边；有来源依据的反馈环保留。
- category 驱动配色与图例，关系强度驱动线型；期刊预设含物理宽度和 5 pt 字/0.5 pt 线下限。
  详见 `resources/style-guide.md` 和 `resources/export-presets.md`。

## 依赖与回退

无强制第三方 Python 依赖；优先标准库和现场工具。推荐现场具备 poppler、Pillow、
matplotlib、Noto CJK 字体，以及以下至少一种 SVG 渲染器：CairoSVG、rsvg-convert、
Inkscape、LibreOffice。PDF 文本由 pdftotext 提取，pypdf 仅作可选回退。

渲染链为 CairoSVG → rsvg-convert → Inkscape → LibreOffice(+poppler/ghostscript) →
matplotlib；机制图在所有 SVG 渲染器缺失时仍可生成 matplotlib PNG/PDF。字体缺失时
使用发现到的字体回退到 `sans-serif` 并记录实际结果；缺检查工具记 `unverified`，不冒充
通过。必需导出仍失败时保留 SVG 并如实 partial。

## 包结构与维护

- `src/runner.py`：唯一编排入口；`model/extract/layout/svg/chart`：模型与渲染；
  `ports/readback/chartverify/figeye/validate/review/proof`：独立校验；
  `svg.py`：字节级编辑；`status.py`：统一完成态；`gain.py`：同运行对照。
- `resources/workflow.md`：按需阅读的完整分案例流程；`references.md`：速查表；
  `style-guide.md` / `export-presets.md`：可复用预设与异常说明。
- `self_check.py`：三个合成案例的离线回归；运行 `python3 self_check.py`，应全部 success。
- `LICENSE`：MIT。所有示例均标明 synthetic，只演示接口，不含预写正式答案。

修改代码后同时运行 `python3 -m py_compile src/*.py self_check.py` 和三个合成案例；
若改变状态规则，额外验证咨询性 warning 不降级、否定关系被拦截、反馈环保留、缺 spec
留下草稿，以及无 SVG 渲染器时的 matplotlib 回退。
