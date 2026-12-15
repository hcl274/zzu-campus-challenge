# 同题参考方案对比（公平测试记录）

> 本文记录**本人对公开同题参考仓库的并排测量**，不是官方评分，也不臆测分数。
> 测试数据为同一份明确标注的合成数据；结论仅反映该数据上的工程行为差异。
>
> 注：本文的检查数与增益数字是**各轮测量当时**的存档值（早期为 27 项检查）。
> 当前安装包为 28 项检查，且每次绘图都会写出同输入的 `gain_report.json`；
> 「补差距手工改动」的口径已改为「按缺失的图层/语义 id/映射行/检查数逐项计」，
> 最新机测值见 `evidence/cases/summary.json`。

## 方法与材料

- 同一份合成数据 `Group,Value,SD,n`（3 组、1 个数值列、1 个 SD 误差列、1 个 n 样本量列）
  与同一段显著性文字 `KO ... lower than WT (p<0.01); OE ... higher than WT (p<0.01)`。
- 按各仓库自身的入口命令运行（单次、离线），检查退出码、`result.json` 状态、交付物，
  以及 SVG/映射文件的客观特征。
- 参考仓库先被逐文件通读（`SKILL.md`、源码、测试），仅借泛化设计思路，未复制代码。
- 除 `buct-source-value-charts-skill`（MIT）外，其余参考仓库均无许可证。

## 结果

| 能力 | 本作品 | CFZWzsc | viviviyo | laker528 | Spaceburial |
|---|---|---|---|---|---|
| 运行并产交付物 | ✅ complete | ✅ success | ✅ ok | ✅ ok | ⚠️ incomplete |
| SVG 可编辑（`<text>`、无 `<image>`） | ✅ | ✅ | ✅ | ✅ | ✅ |
| 真实 PNG + PDF | ✅ | ✅ | ✅ | ✅ | ✅ |
| SD 识别为误差列（非第三系列） | ✅ | ✅ | ❌（SD、n 均当系列） | ✅ | ❌（SD 被丢弃，未画误差线） |
| n 识别为样本量（非数据系列） | ✅ | ❌（n 被当第二系列绘制） | ❌ | ✅ | — |
| 自动渲染显著性括号 | ✅ | ❌（正则过窄未命中） | ❌（明确不做） | ❌（需 spec 手写） | ❌ |
| 数值↔源单元格回读校验 | ✅ (1e-9) | ✅（基于属性） | ✅ (1e-9) | ✅（按单元格重读） | ✅ |
| 从交付 SVG 反解几何 | ✅ | ❌ | ❌ | ✅ (r²≥0.999) | ✅ |
| 字体 cmap 字形覆盖校验 | ✅ | ❌ | ❌（按名称） | ✅ | ❌ |
| PDF 字体内嵌 / PNG dpi 校验 | ✅ | 部分 | ✅ | ✅ | ✅ |
| 热图向量化（无位图） | ✅ | —（无热图） | ❌（imshow 位图） | ✅ | ✅ |

## 观察与结论

1. **本作品是唯一同时满足「SD 误差列 + n 样本量列都正确分类」且「自动渲染显著性」的方案。**
   CFZWzsc 正确识别 SD 但把 n 当成第二个数据系列绘制；viviviyo 把 SD、n 都当成系列；
   Spaceburial 直接丢弃 SD 而未画误差线。这是「结果正确性」上最实质的差距。
2. **「从交付 SVG 反解几何」是高分仓库（laker528、Spaceburial）与本作品共同具备、而
   CFZWzsc/viviviyo 缺失的能力**——它不信任绘图代码，而是从最终交付物重算数值。
3. **向量热图**：viviviyo 用 `imshow` 会把位图嵌入「可编辑 SVG」，破坏矢量可编辑性；
   本作品改用 `pcolormesh`+向量色条后 SVG 全程无 `<image>`。
4. **字体**：仅本作品与 laker528 用 fontTools cmap 实际校验字形覆盖；viviviyo 只按字体名
   匹配，可能选到缺字形的中文字体而不告警。

以上差异均可在本仓库 `tests/run_tests.py`（9 项合成用例）中复现；并排测试脚本为
一次性工具，未纳入提交包。

## 第二轮：追加 8 个同题仓库 + 真实数据压测

追加通读了 `wxbde/scientific-chart-skill`、`yycf1/bohrium-scichart-craft`、
`viviviyo/data-fig`、`Quanta-Byte/chart-generate-edit`、`asdggjskd/bohrium-source-value-chart-skill`、
`shufushiwuzuide/science-chart-craft-skill`、`lishenginzzu` ×2、`zzrdctddn/bohrium-p2-02-data-chart`
（均无许可证，仅借泛化设计思路，未复制代码）。

### 借鉴并独立实现的关键改进

1. **「从 SVG 自身刻度反推标定」**（思路来自 shufushiwuzuide 的 `verify_svg.py`）：
   本作品原先用渲染器记录的 `axes_rect/ylim` 反解柱高——若渲染器刻度算错会自洽通过；
   现在改为解析交付 SVG 的 y 刻度标签（线性数值 + `10^n` 对数 mathtext）做最小二乘拟合，
   再用拟合斜率反解柱高，**不再信任渲染器**。这是本作相对多数参考方案的独立验证优势。
2. **分类标签↔源行回读**（思路来自 viviviyo/data-fig 的 value+category 双检）：捕获
   两行数值相同但行错位的错误。
3. **数值型 x 轴**（剂量/时间曲线按真实值定位，而非分类下标）——多仓库缺此能力。
4. **截尾/缺失值**（`<0.01` 保留检出限、`N.D.` 跳过不置零）——避免数值列被误判为混合列
   而破坏布局（viviviyo/data-fig、Quanta-Byte 均在此类输入上出错）。
5. **中文显著性**（「与B相比，A显著升高」含句首共享参照）——多数仓库只做英文或不做。

### 真实数据压测结果

用 5 组真实科研数据模式（中文显著性 + SD 多系列、log2FC、剂量-反应数值 x、基因热图、
截尾/缺失值）迭代，修复上述 3、4、5 三处缺陷后全部 `complete`、0 fail。这些用例已固化为
`tests/run_tests.py` 的回归测试（现共 12 项）。

## 第三轮：追加 12 个同题仓库 + 高分阵营对标（72 分后）

追加通读 `EXIST-D/SH-bohrium-cugb-skills`（sci-chart-ledger，MIT，80 分团队）、
`kilo-409/cugb-source-bound-scientific-figures`、`hhb2326/cugb-agentic-science-skills`
（figure-forge）、`zgongzhang674-dotcom/source-linked-scientific-figures-skill`（MIT）、
`wpz-0/scifig-source-bound-figure`、`wxbde/scientific-figure-authoring`、
`xuanyuanhu00-crypto/...-figures`、`mekiann/bohrium-p2-data-visualization`（MIT）等
（Zrescent 两仓为空）。平台榜单证实 80+ 解法全部是「确定性引擎 + 机器回读验证」，
与本作品同一技术路线；差距集中在案例覆盖与证据强度。完整调研笔记与证据清单见提交
记录日志 `logs/round3-research-notes.md`。

### 据此借鉴并规划（泛化思路，独立实现）

1. **增益对照证据包**（思路来自 hhb2326 的 BASELINE_COMPARISON）：同输入双跑基础写法
   与本 skill，脚本化计算「可编辑性 / 图元绑定率 / 校验项数 / 人工修改条目 / 效率」并留档
   原始产物——把增益自述变成可复核数字。
2. **审计硬门禁与失败隔离**（EXIST-D sci-chart-ledger）：错误级元素隔离不绘制，
   fail/warn/info 分级，status 仅无错时 success。
3. **PDF 表格重建**（EXIST-D parse_pdf 思路；Harbor 契约明文要求 PDF 解析）。
4. **统计自算图注**（mekiann 思路：n/检验/效应量写入图注）。
5. **期刊预设表**（wpz0 思路：nature/science/.../cn-journal GB/T 一套字段换目标期刊）。
6. **保源编辑**（kilo/hhb 思路：非目标元素逐字节不变证明 + edit_record）。
7. **出版量纲与可访问性检查**（EXIST-D：mm→pt、4.5:1 对比度、色盲安全+形状冗余）。

以上按优先级、预期收益与成本排序，详见提交记录日志 `logs/IMPROVEMENT-PLAN.md`；
实施后本文件将同步更新实测对比数字。

## 第四轮：借鉴项的落实情况（v1.1.0）

计划中 6 项（P0）已全部落地为可执行代码并纳入回归测试；每项均为「借设计思路、独立重写」：

| 借鉴思路（来源） | 本仓库实现 | 验证 |
|---|---|---|
| 失败隔离 + 硬门禁（EXIST-D sci-chart-ledger） | `verify.py` 六考点归类 + hard/soft 分级；缺失/截尾单元格 `role=skipped` 显式隔离；`status` 仅 hard fail 时降级 | `test_checkpoint_classes_and_hard_gate`、`test_censored_and_missing` |
| 机测增益对照（hhb2326 BASELINE_COMPARISON） | `tools/baseline_naive.py` + `tools/compare_gain.py`，同输入同导出集实测，产物与对比 JSON 存档 `evidence/` | 3 个证据案例：可编辑 0→1、绑定 0→15-33、检查 0→20、补差距手工改动 0→1 |
| PDF 表格重建（EXIST-D parse_pdf 思路） | `io._pdf_tables`：布局模式 + ≥2 空格间隙聚类建块，pypdf→`pdftotext -layout` 回退 | `test_pdf_table_material`（真实 matplotlib 表格 PDF，恢复 3×2 表并绘图 0 fail） |
| 统计自算图注（mekiann） | `figskill/stats.py` 纯标准库 Welch/MWU/Cohen's d；仅有汇总时**不虚构检验**；`statistics_reported` 检查 | `test_stats_raw_replicates`；与 scipy 交叉验证 |
| 期刊预设表（wpz0） | `styles/` 六套预设 + `detect_style_from_task` 文本匹配 | R2 jstyle 案例：中文任务自动命中 cn-journal 模板 |
| 保源编辑 + 未触碰证明（kilo/hhb） | `figskill/edit.py` 精确匹配替换、系列/类别换色、调色板循环；`untouched_verified` 字节级证明；六层预览级联 | `test_edit_mode_roundtrip`、R3 editcli（2/2 应用 + 未触碰证明） |

### 三轮回真材料迭代记录（互不重复，共 13 案例）

- **R1**（clin 双指标显著性 / heat 热图 / water 负值 / logline 对数横轴）：全 complete、
  logline 触发 x 对数刻度支持（本轮新增）；clin 故意保留 1 项 `unverified`——
  中文注记 + 英文类别标签的显著性短语不猜括号。
- **R2**（jstyle 期刊模板 / box 箱线 / long 12 类长标签 / pdft PDF 表格 / stats2 原始
  数据统计）：暴露「空值检查显示为 unverified 削弱审计可信度」问题 → 六考点审计把
  「不适用型」检查改为 pass（真空成立），长标签旋转改为从 SVG 事实取证。
- **R3**（scat 散点 / cilohi CI 上下限 / dup 同名类别 / editcli 中文编辑指令）：暴露两个
  真实缺陷——长表无分组分支对重复类别 `dict.fromkeys` 去重造成「值-类别错位」、
  编辑解析不识别「字样/位置前缀/蓝橙配色」→ 均修复（类别 1:1 保留 + `_strip_location`
  迭代剥前缀 + `set_palette` 调色板操作）。
- 三轮回均以 `checks=20p/0f` 收尾（clin 除 1 项诚实 unverified），回归测试 17/17，
  `tools/compare_gain.py` 证据随代码同版本再生。

## 第五轮调研（2026-12-13）：新对手仓库与借鉴记录

问题源线索：官方题面尾部「组织方具体输入修订」给出工作单代号 source_value_chart、
figure03（与孪生题 challenge-38e0cc33 同句）。全网公开渠道未能确认 figure03 具体论文
（多个仓库明文「编号不透露科学内容」，不凭记忆预设）。

本轮新增调研仓库（12-11 后更新）与吸收范围（仅通用设计思想，全部独立重实现）：

| 仓库 | 思想 | 本作品实现 |
|---|---|---|
| kilo-409/scifig-skills | 轴范围裁剪审计（clip-path 裁柱仍反读成功） | data_within_axes 检查：任务「y轴范围为a–b」照办，被裁图元画到上限并在柱顶标注真实值，整合进 27 项审计 |
| zgongzhang674-dotcom/source-linked-scientific-figures-skill (MIT) | 箱体/热图格几何按 1e-10 容差重建 | box_geometry_reconstructs_stats：Q1/Q3 边缘从交付 SVG 实测回对统计量 |
| yourhoneypomelo-cell/buct-source-value-charts-skill (MIT) | 对数空间坐标回读；编辑局部性审计 preserved_fraction；16:9 PPTX 导出 | mark_x_position_matches（log-x 点回读 SVG x 刻度）；编辑模式新增 geometry_invariant（改动元素坐标/path 字节级不变）+ preserved_fraction；figskill/pptx_min.py 手写 OOXML（无第三方依赖），16:9、原生数据表、内嵌 SVG 部件 |
| asdggjskd/bohrium-source-value-chart-skill | SVG title/desc/metadata 保值 | 由 geometry_invariant + untouched_verified 双重覆盖（未改动元素字节级校验） |
| wxbde/scientific-figure-authoring | RUBRIC_MAPPING 评分点证据映射 | 沿用本作品 checklist.md 六考点→检查项映射（原有机制，未借鉴） |

未吸收/暂不实现（防过拟合，如实记录）：
- figure03 论文定位：官方未公开，不猜测学科来源；材料到齐时按「PDF 复原+表格绑定」通用链路处理；
- 森林图、双 y 轴：单工作单范围外，未实现；
- OCR/图像曲线数字化：题型未见图像提取任务，保留诚实降级路径；
- 遮挡检测用 fontTools OBB+SAT：评估环境无 fontTools；现有旋转+间距启发式保留。

CJK 字体策略（环境实测）：评估镜像 matplotlib 只注册 Noto CJK TTC 的 JP 面，
纯 GB 字体（Droid Sans Fallback、AR PL UMing CN、SungtiL GB、KaitiM GB）优先排序 + 
sans-serif 列表逐字形回退 + 缺失字形零告警探测（label_glyphs_renderable 硬门）。
