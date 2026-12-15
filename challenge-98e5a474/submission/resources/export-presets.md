# Export Presets — 期刊预设、导出矩阵与字体（参考文档）

本文件是 SKILL 的纯参考文档，对应实现为 `src/model.py:JOURNAL_PRESETS`、
`src/export.py`、`src/readback.py`、`src/figeye.py`。

## 1. JOURNAL_PRESETS 全表

`style.preset` 合并进样式的字段（仅当 style 未显式给出时覆盖）：

| preset | canvas_width_mm | min_font_pt | min_stroke_pt | base_font_pt |
|---|---|---|---|---|
| nature_single | 89 | 5 | 0.5 | 7 |
| nature_double | 183 | 5 | 0.5 | 7 |
| science | 88 | 5 | 0.5 | 7 |
| cell | 85 | 5 | 0.5 | 7 |
| elsevier | 90 | 5 | 0.5 | 7 |

用法：`"style": {"preset": "nature_single"}`。未知 preset 名不报错、不合并（用
默认样式）；显式给出的 `font_size`/`min_font_pt`/`min_stroke_pt` 不被覆盖。
readback 检查任何渲染 `<text>` < 5 pt、`<path>/<rect>` 等 < 0.5 pt 的线宽。

## 2. 导出矩阵（格式 × 分辨率 × 字体嵌入 × 色彩空间）

| 格式 | 分辨率 | 字体嵌入 | 色彩空间 | 何时用 |
|---|---|---|---|---|
| SVG | 矢量（任意缩放） | 不嵌入（引用字体栈；文本为活字可改） | RGB | 交付的**可编辑源文件**，始终产出 |
| PNG | 300 DPI（默认，可被 fig-eye 下限检查） | 不适用（栅格） | RGB | 预览/投稿栅格件 |
| PDF | 矢量、单页 | 嵌入（readback 用 pdffonts 检查嵌入率，未嵌入计数进 consultative warning） | RGB | 投稿矢量件；检查可检索文本层（pdftotext）；`pdf_no_text_layer`/`pdf_font_not_embedded` 不单独降级，但须在 warnings/uncertainty 中复核 |
| TIFF（可选） | 300 DPI | 不适用（栅格） | **仅 RGB——必须注明无 CMYK** | 期刊特需（如部分 Nature 系终稿）；印刷色请另行专业转换 |
| EPS（可选） | 矢量 | 嵌入/路径化 | RGB | 需 inkscape 的旧式期刊模板 |

机制：`render_png`/`render_pdf` 走回退链 cairosvg → rsvg-convert → inkscape →
LibreOffice(+poppler/ghostscript) → matplotlib 兜底；`result.json.export_attempts`
记录实际渲染器与成败，`exports.<fmt>.valid` 记录魔数/尺寸/页数校验。
任何导出件缺失都如实记录原因，绝不伪造文件。`task.md` 明确要求的格式、DPI、物理
宽度或色彩空间会进入 `contract_check.json`；实际值不符（包括 PNG 无 DPI 元数据却声称
达标）时状态降为 partial。渲染器缺字/字体未嵌入/PDF 文本层不足是 consultative warning，
不单独降级，但必须保留实际检查结果并目视复核。

印刷密度提示（单栏最严）：版心 ≤89 mm、正文 ≥5 pt、线宽 ≥0.5 pt、栅格 ≥300 DPI、
节点 ≤8 主节点、标签 ≤28 字符；超出时优先精简图面而非压缩字号。

## 3. 字体栈与安装命令

默认字体栈（`src/model.py:STYLE_DEFAULT`）：

```
Arial, "Helvetica Neue", "Noto Sans", "Noto Sans CJK SC", sans-serif
```

安装（Debian/Ubuntu 系；容器无网时用系统已有字体并接受回落）：

```bash
# 拉丁 + 思源黑体（CJK），覆盖中英文科学图
apt-get install -y fonts-noto-cjk fonts-noto-core
# 备选中文字体（部分精简镜像体积更小）
apt-get install -y fonts-wqy-microhei fonts-wqy-zenhei
# matplotlib 兜底渲染的中文字体优先级（已在 export.py 中设置）
# Noto Sans CJK SC > WenQuanYi Micro Hei > WenQuanYi Zen Hei > DejaVu Sans
```

字体缺失时的行为：SVG 引用栈不变（打开方系统补字）；PNG/PDF 渲染回落
generic `sans-serif`，在 `human_confirm` 中注明；readback 的
`pdf_pdffonts_unavailable`/`png_pillow_unavailable` 等缺失依赖检查记为
unverified（诚实，不冒充通过）。中文标签的 PDF 务必在装有 CJK 字体的环境
导出，否则文本层会出现缺字——发现后重跑导出即可。
