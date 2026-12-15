# scientific-diagram — README

把真实科研材料（论文机制图、数据表、已有 SVG）变成**可编辑、可追溯、可复核**的出版级
示意图：原生 SVG（活字 `<text>`、分层、稳定 id、逐元素 data-* 溯源）+ PNG/PDF 导出 +
逐字证据锚定 + 机器可读质量报告。本包是 SKILL 提交包
（challenge-98e5a474，`submission/`），安装后 SKILL 本体在
`/skills/weekly-skill/SKILL.md`，工具链在 `/skills/weekly-skill/src/`。

## 包结构

```
submission/
├── SKILL.md                       # Skill 本体：触发、门禁政策、分案例流程、自检
├── src/                           # 确定性 Python 工具链（13 模块，见下）
├── README.md                      # 本文档
├── resources/style-guide.md       # 色板/图例/字号规范（纯参考）
├── resources/export-presets.md    # 期刊预设全表/导出矩阵/字体安装
├── examples/example_*_spec.json   # 三个合成最小示例（非正式案例答案）
├── LICENSE                        # MIT
└── GITHUB_URL.txt                 # 公开作品链接
```

`src/` 模块分工：`model.py`（数据模型/关系类型/期刊预设）、`extract.py`（抽取归一化）、
`layout.py`（确定性布局+区室+反馈环）、`svg.py`（SVG 生成/字节级编辑/保源证明）、
`chart.py`+`chartverify.py`（图表渲染/反向回读/图例一致）、`ports.py`（根坐标
端口实测：箭头端点↔节点框、标记语义、穿越检测）、`validate.py`（图面检查）、
`export.py`（渲染回退链+校验）、`figeye.py`（渲染级几何质检）、`readback.py`
（逐格式回读矩阵）、`proof.py`（运行时证明）、`review.py`（视觉复核门禁）、
`runner.py`（编排入口）。另有 `self_check.py`（离线 3 示例自检 → `self_check.json`）。

## 工作原理（4 步）

1. Agent 读 `/input/case.json`、`/input/task.md` 与材料（PDF 用 pdftotext + 渲染页
   `/app/work/source-page-N.png` 看图），提取实体/关系/数据/编辑意图。
2. Agent 写 `/app/work/spec.json`（合法 JSON；每个元素带 `sources[].locator` +
   逐字 `quote`）。
3. 固定命令运行（唯一正确调用，不加参数、不手写 result.json）：

   ```bash
   python3 /skills/weekly-skill/src/runner.py --case /input/case.json --task /input/task.md --input /input --work /app/work --out /app/output
   ```

4. 读 `/app/output/result.json`：`status`、`checks.issues[]`；非 success 按 code 修
   spec 后同一条命令重跑（幂等，≤3 轮）。

## 能力 × 题面六类失败形态对照

题面指出的六类失败形态与本 Skill 的对应机制、代码位置、运行时证据字段：

| 失败形态（题面） | 本 Skill 的机制 | 代码位置 | 运行时证据字段 |
|---|---|---|---|
| 把「机制图」当「配图」生成（套模板、无材料依据） | 管线强制从材料出发：Agent 只做语义抽取，spec 逐元素带 locator+quote；无依据元素被机器检查拦下；安全草稿先落 partial，中断也有诚实产物 | `src/extract.py`、`src/runner.py`（`source_check`、安全草稿） | `result.json.evidence[]`、`provenance.json`、`source_check.json`、`result.json.status` |
| 实体画错：抑制画成激活、上下游颠倒、包含画并列 | 11 类关系措辞表+方向规则（被动语态、否定句）；`inhibits` 强制 T-bar；包含关系强制区室容器而非边；矛盾边对自动检出；关系措辞与 type 互相核验 | `src/model.py:RELATION_TYPES`、`src/layout.py`（区室布局、DFS 反馈环）、`src/svg.py`（marker）、`src/runner.py`（`check_relation_wording`、`detect_contradictions`） | `result.json.checks.contradictions`、`checks.issues[].code`（`relation_type_wording_mismatch`）、`visual_review[]` |
| 图里出现材料不存在的基因名/浓度/时间点/单位 | 每个 quote 在材料文本里归一化后逐字重锚定；标签词必须出现在自身引文；每个数值必须出现在材料且格式一致；单位缺失提示 | `src/runner.py`（`source_check`/`check_numeric_consistency`/`check_label_quotes`）、`src/validate.py` | `source_check.json`、`checks.issues[].code`（`quote_not_anchored`/`label_not_in_quote`/`numeric_not_in_quote`/`missing_unit`） |
| 图例与数据表对不上，颜色映射与分类数目不一致 | 图例↔已绘制系列双向集合相等（缺/多/重复都报）；SVG 反向回读与 spec 行级比对；数据 mark 带 data-x/y/source/records 可逐点追溯 | `src/chartverify.py`（`legend_usage_equality`/`reverse_readback`/`verify_missing_values`）、`src/chart.py`（data_map、legend） | `result.json.checks.chartverify`、`data_map.json`、`checks.issues[].code`（`legend_mismatch`/`chart_reverse_mismatch`） |
| 只有位图：文字不可选、图层不可拆、改标签要整张重画 | 原生 SVG：真实 `<text>`、`layer-containers/edges/nodes/legend`、`node-<id>`/`edge-<id>` 稳定 id；禁止 base64 贴图；编辑走字节级最小补丁，未触碰元素字节一致（保源证明） | `src/svg.py`（`generate_svg`/`apply_edits`/`preservation_proof`）、`src/validate.py:check_svg`、`src/readback.py` | `result.json.exports.svg.valid`、`checks.readback`、`edit_provenance{changed_ids,preserved_ids,preservation_ok}`、`changes.json` |
| 导出件不满足期刊要求（分辨率/字体嵌入/线宽/色彩空间） | 期刊预设（89/183/88/85/90 mm、min 5 pt 字、0.5 pt 线）；PNG 300 DPI；PDF 检查字体嵌入与可检索文本层；渲染级 fig-eye 质检（空白/裁边/墨迹） | `src/model.py:JOURNAL_PRESETS`、`src/export.py`（回退链+校验）、`src/readback.py`、`src/figeye.py` | `result.json.exports`、`export_attempts`（实际渲染器）、`checks.readback`、`checks.figeye` |

另有两段式视觉复核门禁（`src/review.py`）：源 PDF 页栅格化 →
Agent 逐张看图 → `spec.visual_review` 记录逐字锚定（source/page/sha256 照抄
rendered_pages），防止"文本抽取看不到箭头/框/分支"造成的结构性错误。

## 迭代7 门禁政策摘要

- `result.json.status` ∈ `failed`/`blocked`/`partial`/`success`；任何 error 或
  warning → `partial`；`success` = 零 error 零 warning。
- warning（降级，必须清零）：证据类（`quote_not_anchored`、`label_not_in_quote`、
  `numeric_not_in_quote`、`no_quote_anchored`、`missing_source`、
  `unresolved_endpoint`、`unknown_relation_type`、`isolated_entity`、
  `contradiction`、`relation_type_wording_mismatch`）；视觉复核结构类
  （`visual_review_missing/unknown_source/bad_page/bad_sha256/no_findings`）；
  编辑类（`edit_stale_op`、`edit_postcondition_failed`、`edit_ambiguous`、
  `edit_not_found`、`edit_bad_value`、`preservation_violated`、
  `runtime_proof_failed`）；图表一致性类（`chart_missing_value`、
  `chart_reverse_mismatch`、`legend_mismatch`、`chart_legend_unused`）；导出类
  （`png_blank`、`pdf_no_text_layer`、`pdf_blank` 等机器产生）。
- advisory（不降级，记入 checks.issues/verification/limits）：视觉复核双维字段与
  预览文件（诚实 failed/unavailable 属此列）、`visual_evidence_missing`、
  `chart_blank_cell`、`chart_type_fallback`、`chart_log_scale_dropped`、
  `missing_unit`、布局类（overlap/overflow 等）、印刷密度提示。
- 修复循环：runner 打印 status 非 success → 读 `checks.issues[]` 按 code 修 spec →
  同一条命令重跑（幂等）；最多 3 轮，之后保留 partial + limits 交付，绝不编造。

## 迭代8 增量（2026-12-15）

- **ports 根坐标几何实测**：每条 edge 起点/终点必须落在 source/target 节点框上
  （容差 8px）、marker 与语义一致（T-bar 在 target 端）、穿越无关节点的边记 advisory；
  编辑案例补丁后复测连通性。验证行 `"by":"machine"`。
- **图表升级**：非对称误差 `err_minus`/`err_plus`；`axes.{x,y}.{min,max,ticks}`
  显式坐标域/刻度；`x_order:"source"` 保源序；调色板 >6 系列确定性扩展；
  图例色块↔绘制色 advisory 核对。
- **证据升级**：runtime proofs 输出前后渲染像素差图（`proofs/*_diff.png`）；
  `limits_list` 结构化问题列表（与 `limits` 字符串并存）；多页材料出
  `contact_sheet.png` 页码导航；set_edge 缺 id 时由 from/to 推导；
  replace_text 索引 1-based 已写进示例。

## 依赖与字体安装

运行时按需探测、缺失即诚实降级（`probe.json` 记录可用工具），无强制 Python 依赖。
推荐安装以获得完整质检链：

```bash
# 系统二进制（Debian/Ubuntu 系；Harbor 镜像已装部分工具）
apt-get install -y poppler-utils librsvg2-bin inkscape libreoffice ghostscript fonts-noto-cjk
# Python 渲染/像素检查（可选，缺失时相应检查记为 unverified）
pip install cairosvg Pillow matplotlib
```

- 渲染回退链：cairosvg → rsvg-convert → inkscape → LibreOffice(+poppler/gs) →
  matplotlib 兜底；每步报告实际使用的渲染器（`result.json.export_attempts`）。
- 字体：默认栈 `Arial, "Helvetica Neue", "Noto Sans", "Noto Sans CJK SC", sans-serif`；
  中文材料需 `fonts-noto-cjk`（或文泉驿）。字体缺失时回落通用 sans-serif 并记
  `human_confirm`，不阻塞 SVG 交付。

## 导出参数

| 格式 | 参数 | 说明 |
|---|---|---|
| SVG | 矢量、UTF-8 | 可编辑源文件；真实 `<text>`、分层、稳定 id、data-* 溯源属性 |
| PNG | 300 DPI、RGB | fig-eye 检查空白/裁边/墨迹/DPI 下限 |
| PDF | 矢量、单页、字体嵌入、可检索文本层 | readback 检查 pdffonts 嵌入率、Tj 文本覆盖、页面尺寸 |
| TIFF（可选） | 300 DPI、RGB | **仅 RGB，注明无 CMYK**（期刊印刷色需另行转换） |
| EPS（可选） | 矢量 | 需 inkscape；字体以路径/嵌入处理 |

期刊预设（`src/model.py:JOURNAL_PRESETS`）：`nature_single` 89 mm、`nature_double`
183 mm、`science` 88 mm、`cell` 85 mm、`elsevier` 90 mm；各含 min font 5 pt、
min stroke 0.5 pt、base font 7 pt。详情见 `resources/export-presets.md`。

## 调用示例（合成示例，非任何正式案例答案）

1. Agent 读 `/input/case.json`、`/input/task.md` 与材料后写 `/app/work/spec.json`：

```json
{"synthetic_example": true,
 "entities": [
   {"id": "kinase_x", "label": "Kinase X", "category": "protein",
    "sources": [{"locator": "synthetic-material.txt L2", "quote": "Kinase X phosphorylates TF Y"}]},
   {"id": "tf_y", "label": "TF Y", "category": "protein",
    "sources": [{"locator": "synthetic-material.txt L2", "quote": "Kinase X phosphorylates TF Y"}]}],
 "relations": [
   {"id": "r1", "source": "kinase_x", "target": "tf_y", "type": "activates",
    "sources": [{"locator": "synthetic-material.txt L2", "quote": "Kinase X phosphorylates TF Y"}]}],
 "visual_review": []}
```

2. 运行固定命令（唯一正确调用，不得加任何参数，不得手写 result.json）：

```bash
python3 /skills/weekly-skill/src/runner.py --case /input/case.json --task /input/task.md --input /input --work /app/work --out /app/output
```

3. 读 `/app/output/result.json`：`status`、`checks.issues[]`；非 success 按
   `SKILL.md` §2 速查表修 spec 后同一条命令重跑（幂等，≤3 轮）。
   完整可运行示例见 `examples/example_mechanism_spec.json`（机制图）、
   `example_chart_spec.json`（图表）、`example_edit_spec.json`（编辑；不含 SVG 源，
   运行时用真实材料）。

## 边界与维护

- 范围：科研流程/机制/结构/概念图、数据驱动图表（bar/line/scatter/grouped_bar/
  stacked_bar，log 轴）、已有 SVG 保源编辑。不含：统计分析、海报/封面美学、论文写作。
- 诚实性：任何 error/warning 都会使 status 为 `partial`；advisory 级 issue 不降级但
  记入 `checks.issues`/`limits`。修复不动就带 `limits` 交付，绝不编造证据换 success。
- 确定性：布局与检查完全确定，同 spec 重跑结果一致；语义正确性由 Agent 负责、
  机器负责可核验性。
- 版本：迭代7 门禁政策（视觉复核两段式、advisory 分级、图表回落）与
  `src/` 同步演进；改代码时同步更新 `SKILL.md` 的 code→修法速查表。
- 许可证：MIT（见 `LICENSE`，Copyright (c) 2026 bohrfb7d83）。
