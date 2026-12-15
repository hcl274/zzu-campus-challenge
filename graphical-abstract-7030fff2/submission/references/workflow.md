# 案例路由、预算相位与检查-修复循环

## 1. 案例路由（读 case.json + task.md 后立刻判型）

```
提供了可编辑源文件且任务要求修改 ────────────▶ A 保源编辑（edit_source）
任务点名某 Figure（如 figure03）────────────▶ B figure 重绘
材料含数据表/数值 ────────────────────────▶ C 表驱动图表
材料是机制/通路描述 ──────────────────────▶ D 机制图（compartments + relations）
其余 ────────────────────────────────────▶ E 通用四要素
```

一个案例常同时命中两条（例如「编辑提供的 SVG，同时材料里有论文」）：先做 A/B 的主交付，
再用 E 补齐四要素面板；两条分支的产物都要在 `result.json.files` 里出现。

### A 保源编辑

1. 编辑对象是**提供的源文件本身**，不是重画。先读源文件，列出可命中的元素 id / 文本片段。
2. 每条 op 必须带 `reason` + `evidence`（逐字 quote + locator）。匹配 0 次会被 runner 硬报错。
3. `set_text_strip` 用 `pattern` 正则只替换匹配片段，适合按文本内容定位（无 id 时）。
4. 交付 `edited_<原名>` + `edit_report.json` + 真实渲染预览；未修改字节必须逐字节一致。

### B figure 重绘（figure 工作单）

1. 在材料里**定位任务点名的 Figure 及图注**，逐子图（3A/3B/…）核对内容；不得按序号臆测。
2. 逐字记录每个子图的实体/关系/数值；子图字母与阅读顺序保留在图面上。
3. 显微镜/解剖类面板必须写比例尺（`scale_bar`，长度与单位取自材料）；机制通路面板省略比例尺但要有完整区室带。
4. 材料只给图、没给数值时：画定性关系，不要给示意形状赋予定量含义。

### C 表驱动图表

1. 图表数据**直接从真实数据文件读取**，不手抄：`source_file` + `category_column`/`value_column`/`error_column`/`lower_column`/`upper_column`。
2. 数据文件缺失/不可读是 error；非数值单元格渲染「N/A」，绝不杜撰。
3. 渲染后 runner 会回读 SVG 的 `data-cell`/`data-value` 逐格核对。

### D 机制图

1. 声明 `compartments`（自上而下），`receptor/transporter` 放 membrane（双层膜带 + 跨膜）。
2. 关系用 §schema 的受控 kind；相关/关联绝不画实线因果箭头。
3. 未声明 `compartment` 的实体会进「定位未说明」虚线带（显式标注，不静默假定）。

## 2. 预算相位（64 次请求 / 900 秒 / 单次 16384 token）

| 相位 | 请求 | 动作 |
|---|---|---|
| 0 落盘 | ≤1 | 写 `result.json` 骨架（`status:"partial"` + 契约原字段）与空 `spec.json` |
| 1 读材料 | 1–3 | 读 case.json / task.md / 每个材料文件；PDF 用 `pdftotext`/`pdftoppm` |
| 2 写 spec | 2–4 | 四要素 + 实体关系 + 逐字来源（优先 `facts.json` 台账） |
| 3 渲染 | 1 | 跑 runner（单命令，出全部产物） |
| 4 目检 | 1–2 | **打开 PNG 看图**，把观察写进 `visual_inspection.json` |
| 5 修复 | ≤3 轮 | 读 `checks.issues` / `coverage` / `layout_metrics` → 改 spec → 重跑 |
| 6 收尾 | 1 | 核对 `result.json` 与文件清单 |

熔断：模型请求 ≥48 次或运行 ≥700 秒 → 停止新步骤、落盘收尾；剩余 <300 秒不再启动渲染。
「一张完整的简单图胜过一张未完成的复杂图」：先交付完整四要素，再锦上添花。

## 3. 检查-修复循环

退出条件：`blocking` 为 0 且 `status == "success"`；或剩余问题已如实写入 `uncertainty` / `limits`。

| 看到什么（code） | 去改哪里 |
|---|---|
| `unanchored_number` / `unanchored_source` | 该数字/引文在材料里逐字找不到：改 quote 为原文片段，或删掉该主张 |
| `fact_not_verbatim` | 台账引文与材料不一致：重新摘录（PDF 注意断词连字符） |
| `missing_value` / `unclear_baseline` | 补数值或比较基准，或降级为定性表述 |
| `causal_overstatement` | 相关关系改用 `correlates/associates`，标签去掉因果词 |
| `table_file_missing` / `table_unreadable` | 修 `source_file` 路径（相对 `/input`）或列名 |
| `text_collision` / `text_over_entity` | 缩短标签、移动实体槽位、减少同带实体 |
| `canvas_overflow` / `panel_overflow` | 压缩措辞、删辅助细节；不要缩小字号到不可读 |
| `thumbnail_illegible` / `small_font_at_print` | 提高字号或减少上图文字 |
| `word_budget_exceeded` | 删整块而不是每块删几个字 |
| `edit_op_missed` / `edit_not_applied` | 修 id/pattern；绝不改成「静默跳过」 |
| `legend_missing` | 确认图表有系列与图例（runner 自动生成） |
| `scale_bar_missing` | 从材料取比例尺长度/单位写进 `scale_bar`；材料没有就如实记缺失 |
| `unfilled_output_contract` | 把该契约键映射到真实产物（`files` 里已有） |

## 4. 目检（不可跳过）

1. 打开 `graphical_abstract.png`：阅读顺序是否 问题→方法→结果→结论；核心结果是否最醒目。
2. 检查重叠、截断、缺图例、箭头方向、比例尺、单位、数字与材料一致。
3. 把观察写进 `visual_inspection.json`（`status:"performed"` + notes），下次运行会并入 `result.json`。
4. 渲染失败时保留 SVG，如实标注被阻断的导出（`export_failed` → partial），不要用空白预览冒充。

## 5. 异常与回退

| 情况 | 处置 |
|---|---|
| 材料缺失/损坏 | 记 `material_missing`，交付四要素骨架 + `uncertainty`，状态 partial |
| PDF 无法提取文本（扫描件） | runner 记 `readable:false`，来源标「agent 解析，机器不可复核」，状态 partial 并说明 |
| 无 cairosvg/rsvg/inkscape | 自动走 LibreOffice+poppler/gs；仍失败用 matplotlib 回退并记录渲染器 |
| 缺中文字体 | 用 `fc-list :lang=zh` 找可用 CJK 字体写入 `style.font_family`；无则记 `uncertainty` |
| 画布溢出 | 自动加高（≤2600px）+ `canvas_overflow` 警告 |
| 契约键无法映射 | 进 `unfilled_output_contract`（blocking），不静默丢键 |
| 任何异常 | runner 顶层兜底写 `result.json`（`status:"failed"` + error），绝不留空目录 |
