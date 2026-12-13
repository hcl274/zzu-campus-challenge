# SUBMISSION — 科研数据图表生成与编辑 Skill

## 好任务

科研图表的真正难点不是「画出来」，而是「画得准、可溯源、可改、能投稿」。现有通用
Agent/绘图工具常产出「看起来像图、却不敢用」的结果：柱高与源表对不上、图例与系列错配、
单位或量级写错、误差线含义不明、基因/蛋白/物种名拼错、导出的是转曲位图、改样式时数值被
悄悄改动、改他人图时误伤无关元素。本作品把**数据表到图元的映射显式、可复核、可反向验证**，
让交付物可编辑、可复现，并让「编辑已有图」同样有据可查。

## 好作品

一个离线、确定性的 `source-value-chart` Skill（绘制 + 编辑双模式）：

- **怎么用**：`python3 -m figskill.run --input /input --work /app/work --out /app/output`，
  一条命令完成「读数据→审计→推断图型→渲染→绑定来源→校验→写结果」。自动推断不当时，
  写一个 `spec.json` 覆盖后重跑即可。素材含 SVG 且任务要求改动时，自动进入编辑模式。
- **输入**：CSV/TSV/XLSX/JSON 数据表、注记文本、**PDF 中的表格**（pypdf/pdftotext 布局
  模式自动复原，列间 ≥2 空格间隙聚类成块）或一张待修改的 SVG。
- **输出**：`result.json`（镜像全部 `output_contract` 字段）+ `mapping.csv/json`
  （图元→行/列）+ `checks.json` + `caption.txt` + `report.md` + 可编辑 SVG/PNG/PDF；
  编辑模式输出 `edited.svg/png/pdf` + `edit_record.json`（逐元素字节级未触碰证明）。
- **适用条件**：表格驱动或「报告值 + 误差 + 注记」驱动的科研数据图，以及「改标签/改颜色」
  式图件编辑；不负责统计方法本身是否成立，也不负责实验方案设计。

## 好效果

- **20 项自动审计，六类全覆盖**：每项检查标注六大考点之一
  （科学实体/空间关系/数据编码/图例标注/可编辑源文件/导出格式）与严重级
  （hard/soft），`result.json` 内 `checkpoint_audit` 按类汇总；hard 失败才降级
  `status=partial`，局部缺陷不拖垮可用成品。
- **数据编码**（核心）：数值↔源格、分类标签↔源行、误差线↔源列逐格比对
  （`rel_tol=1e-9`）；更关键的是**不信任渲染器**——从交付 SVG 自身刻度反推标定
  （最小二乘；线性与 `10^n` 对数刻度）后反解每根柱高、每个散点/折线点圆心恢复数值
  （几何层 `rel_tol=1e-3, abs_tol=0.5 pt / 2.5 pt`）。折线/散点/热图单元格保证以
  矢量 `<circle>/<rect>` 存在并挂 `data-*` 来源绑定（matplotlib 默认把整条折线坍缩为
  单路径，本 Skill 逐个补回图元）。
- **可编辑源文件**：标签为真 `<text>`（svg.fonttype=none），SVG 无内嵌 `<image>` 位图；
  编辑模式保证仅目标元素字节变化且 `untouched_verified=true`。
- **导出格式**：SVG/PNG/PDF 齐全（缺件判 fail）、PDF 字体内嵌、PNG dpi≥目标且非空白。
- **诚实统计**：素材含原始重复值（长表、≥2 组）时图注自动附 Welch t / Mann–Whitney U
  对照检验句与 Cohen's d（纯标准库精确 p 值，附 `statistics.json`）；仅有均值±误差时
  **不造假检验**，显著性只按来源注记逐字引用（`statistics_reported` 保证）。
- **真实材料压测**：3 轮共 13 组互不重复的真实科研数据模式（含 PDF 表格、双指标多系列
  显著性、对数横轴剂量曲线、95%CI 上下限误差、长中文标签旋转、箱线图、同名样品重复、
  原始数据统计、另存期刊模板、中文编辑指令）全部 `complete` 且 0 fail；暴露并修复了
  数值 x 轴错当分类、截尾列误判混合列、渲染前 transData 失效致图元坐标漂移（draw 后
  重投影）、x 轴刻度标签混入 y 标定（transform/rotate 锚点解析）等缺陷。
- **期刊模板**：Nature/Science/Cell/PLOS/IEEE/GB/T 中文期刊六套预设，任务文本提到期刊
  名即自动匹配（`detect_style_from_task`）。
- **机器计算的增益证据**：`tools/baseline_naive.py` 做「基础 Agent 一次性 matplotlib
  默认出口」基线，`tools/compare_gain.py` 同输入同导出集实测对比（可编辑文本 0→1、
  来源绑定 0→15-33、自动检查 0→20、补齐差距所需手工改动 0→1），存档于 `evidence/`。
- **可复现**：SVG `hashsalt` 固定使 id 稳定；`reproduce.json` 记录库版本与每个导出
  的 sha256；编辑模式对 PDF 元数据归零保证确定性。
- **并排验证**：用同一份合成数据对可运行的公开同题参考做并排测试（记录见
  `COMPARISON.md`）。
- 本地 17 项合成数据回归测试全部通过（含 PDF 表格复原、六类审计、图元绑定、编辑往返、
  原始数据统计 5 项新增用例）。

## 好运行

- **单进程、数秒级**：一次 Python 调用产出全套交付物，无需逐项手工排版；预算友好的
  1–2 次调用完成。
- **失败隔离**：截尾/缺失单元格显式记录为 `role=skipped`（含原因），完整性分母
  为「已绘制 + 已显式隔离」，从不静默丢弃、从不把缺失值当 0；同名类别保留 1:1 对应，
  不做无指令聚合。
- **降级运行**：pypdf 缺失时回退 `pdftotext -layout`；cairosvg 缺失时编辑预览回退
  pdftocairo→rsvg→inkscape→soffice→pdftoppm 六层渲染级联；无 CJK 字体时告警并仍输出
  拉丁文本。
- **诚实的不确定**：注记含 p 值但解析失败（如中文注记 vs 英文类别）时留存
  `unverified` 请人工把关，不瞎猜显著性括号。