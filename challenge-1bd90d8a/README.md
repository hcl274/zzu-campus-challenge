# 科研数据图表生成与编辑 Skill（challenge-1bd90d8a）

玻尔产品周赛·郑州大学分站赛第二期赛题 02 的参赛作品：一个可被 Agent 调用的
**source-value-chart** Skill。它把真实数据表变成出版物级科研图表，且**每一个图元
都能回溯到源数据单元格**，并交付可编辑 SVG、真实 PNG/PDF 与可执行的一致性校验；
当输入是一张要修改的既有图时，它只做最小化、可证明的编辑。

> 本仓库为本作品在本赛题下的存档目录；本目录即为该题的公开作品链接。

## 能力

- **数据读取与审计**：CSV/TSV/XLSX/JSON/内联表/**PDF 表格复原**（pypdf/pdftotext 布局
  模式，按数值单元格占比对候选块打分排序）+ 文本注记；单元格级测量解析——
  显式 CI 低/高列→非对称界；任务中「y轴范围为x–y」用量程约束执行并以裁剪审计回报；
  `10.42 ± 11.07`、`0.71 (0.25–1.29)`（Median Q1–Q3，非对称误差棒）、`3.42 × 10^5`
  （上标丢失）——保留源文件，记录缺失值、异常值、列类型、单位与分组关系。
- **来源追踪**：每个图元（柱、点、线、热图单元格、误差线、显著性标记）绑定
  `file:row:column`，写入 SVG 的 `data-*` 属性与 `mapping.csv/json`。折线/散点/热图
  单元格显式物化为矢量 `<circle>/<rect>` 图元（不随 matplotlib 默认坍缩为单条路径）。
- **绘图**：柱状图（分组）、折线、散点、箱线、热图；线性/对数刻度（y 与数值型 x）；
  SD/SEM/CI（含 CI lower/upper 成对列）误差线；显著性括号（`* p<0.05`、`** p<0.01`、
  `*** p<0.001`、`ns`）；样本量 n；图例顺序。热图用向量 `pcolormesh` + 向量色条绘制，
  SVG 全程无内嵌位图。数值型 x 轴（剂量/时间）按真实值定位，任务要求且跨数量级时
  自动对数刻度；截尾值（`<0.01`）保留检出限、缺失值（`N.D.`）显式隔离、不置零；同名
  类别保持 1:1 对应、不做无指令聚合。
- **显著性解析**：中英文皆可——`A higher than B (p<0.01)` 与 `与B相比，A显著升高(p<0.01)`
  （含句首共享参照），逐字回引来源句；解析失败时留存 `unverified` 请人工把关，不猜括号。
- **诚实统计**：素材含原始重复值时，图注自动附 Welch t / Mann–Whitney U 对照检验与
  Cohen's d（纯标准库精确 p 值，`statistics.json` 附数）；仅有汇总均值时绝不虚构检验，
  显著性只按来源注记引用（`statistics_reported` 检查保证）。
- **编辑既有图**：任务要求「改标签/改颜色/换配色」且素材为 SVG 时，自动进入编辑模式：
  精确文本匹配替换（找不到就放弃、不猜）、按 `data-series`/`data-category` 换色、调色板
  循环；`edit_record.json` 证明**所有非目标元素逐字节未变**（`untouched_verified`），
  预览经六层渲染级联（cairosvg→pdftocairo→rsvg→inkscape→soffice→pdftoppm）生成。
- **可编辑导出**：SVG 标签为真实 `<text>`（非转曲），中文由 Noto CJK 渲染并经 fontTools
  cmap 校验字形覆盖；PNG 300 dpi（校验 dpi 与非空白）；PDF 内嵌字体（校验 `/FontFile*`
  且无 `/Type3`）。
- **自动一致性校验（27 项，六考点归类）**：每项标注考点（科学实体/空间关系/数据编码/
  图例标注/可编辑源文件/导出格式）与严重级（hard/soft）；`result.json` 的
  `checkpoint_audit` 按类汇总，hard 失败才降级状态。数据编码核心**从交付 SVG 自身刻度
  反推标定**（最小二乘，线性 + `10^n` 对数刻度）**反解柱高与散点/折线点位置恢复数值**，
  不信任渲染器记录。
- **期刊模板**：Nature/Science/Cell/PLOS/IEEE/GB/T 中文期刊六套样式预设，任务文本
  提到期刊名自动匹配。
- **确定性输出**：SVG `hashsalt` 固定使 id 稳定；`reproduce.json` 记录库版本与每个
  导出的 sha256；编辑模式对 PDF 元数据归零。
- **保数据改样式**：换样式预设或覆盖参数后重渲染，并对比前后 `mapping.json` 证明数据未动。
- **机器计算的增益证据**：`tools/baseline_naive.py` 生成「基础 Agent 一次性 matplotlib
  默认出口」基线，`tools/compare_gain.py` 同输入同导出集实测对比，结果存档于 `evidence/`。

## 目录

```
SKILL.md             Skill 本体（合法 YAML frontmatter）
figskill/            可执行流水线（run/spec/render/verify/result/restyle/svg/fonts/
                     io/stats/edit/run_edit），离线，numpy/pandas/matplotlib 之外不依赖
styles/              样式预设（nature / compact / science / cell-press / plos / ieee /
                     cn-journal）
checklist.md         可复用的图表审计清单（20 项检查表 + 容差依据）
tools/               增益证据工具（baseline_naive.py / compare_gain.py）
evidence/            三个证据案例的机测对比与两边产物存档
tests/run_tests.py   自建合成数据的端到端测试（20 项）
tests/fixtures/      明确标注的合成夹具（非官方案例）
examples/            一次真实运行产生的示例交付物（仅供复核，不进入提交包）
SUBMISSION.md        好任务 / 好作品 / 好效果 / 好运行
COMPARISON.md        同题答案调研与并排验证记录
```

## 使用方法

```bash
# 1. 运行流水线（读 /input/case.json，产物写 /app/output；素材含 SVG 且任务要求改动时
#    自动进入编辑模式）
python3 -m figskill.run --input /input --task /input/task.md \
    --work /app/work --out /app/output

# 2. 自动推断有误时，用 spec.json 覆盖后重跑
python3 -m figskill.run --input /input --work /app/work --out /app/output --spec spec.json

# 3. 换样式且证明数据未变
python3 -m figskill.restyle --input /input --work /app/work \
    --out /app/output --style compact --prev /app/output

# 4. 编辑工具（可独立调用）
python3 -m figskill.edit --svg figure.svg --task task.txt --out /app/output

# 5. 本地测试与增益证据
python3 tests/run_tests.py
python3 tools/compare_gain.py --cases evidence/cases
```

依赖：Python 3.10+，`numpy`、`pandas`、`matplotlib`（评测镜像预装）；SVG 后处理需要
`lxml`，PDF 表格复原优先 `pypdf`、缺失时回退系统 `pdftotext -layout`。无需网络。

## 方法要点

1. **数据层与样式层分离**：`spec`（数据→视觉编码）与 `style`（字体/配色/线宽/导出参数）
   独立；改样式只重渲染数据层，再跑审计证明数值不变。
2. **图元回源**：渲染时为每个 artist 设置 `gid`，matplotlib SVG 后端将其落为
   `<g id>`，再经 `figskill/svg.py` 写入 `data-*` 与 `<title>`；matplotlib 不产出的
   图元（折线点、热图单元格）在画布 `draw()` 之后用 `transData` 重新投影坐标并合成
   （渲染前的 transData 是失效状态，此为该类图元坐标漂移的根因），几何校验直接解析
   交付 SVG。
3. **几何反解**：从交付 SVG 的 y 刻度标签（含 mathtext `10^n` 对数刻度；文本经
   `translate/rotate` 定位时解析其有效锚点，避免把 x 轴标签混入 y 标定）最小二乘拟合
   y=f(v)，反解柱高与点位置，与源值比对。
4. **失败隔离**：空值/非数值/截尾单元格显式记录为 `role=skipped` 并带原因；误差语义
   不可辨时按「报告的散布」处理并写入 `uncertainty`；禁止对非正数用对数轴。

浮点容差依据（见 `checklist.md`）：数据层 `rel_tol=1e-9, abs_tol=1e-12`；SVG 几何
`rel_tol=1e-3, abs_tol=0.5 pt`（点图元 `abs_tol=2.5 pt`）。

## 相关项目与独立性声明

赛前对 GitHub 做了同题与同类实现的检索，四轮共读约 20 个公开同题仓库与同类 Skill，
结论如下（完整记录见 `COMPARISON.md`）：

- **未找到可复用的「同题官方答案」**；找到的是其他参赛者的同题存档（如
  `viviviyo/source-value-chart`、`laker528/source-value-chart-skill`、
  `Spaceburial/sourcebound-chart-challenge-1bd90d8a`、`CFZWzsc/bohr-p4-challenge-1bd90d8a`、
  EXIST-D/sci-chart-ledger、hhb2326-cugb/figure-forge 等，多数无许可证，个别为 MIT）。
  这些仓库只用于确认**平台统一的 `case.json` / `result.json` 契约**（该契约对所有选手
  相同）与参考**可泛化的设计思路**（如「失败隔离与硬门控」「基线对比的机测增益」「纯标准库
  统计图注」「来源保持式编辑 + 字节级未触碰证明」「期刊模板集」，均在本仓库内独立重写），
  未复制其 `SKILL.md` 或代码。
- **可借鉴的成熟开源实现**（MIT）：`lgwrightlab/schematic-figure`、`yiyanli123/
  biorender-mechanism-figures-skill` 等覆盖「示意图/机制图」而非「数据图元到源单元格的
  绑定与反向校验」，因此本作品在数据溯源、几何反解校验与保数据改样式上独立实现。

为验证真实差距，用同一份合成数据对可运行的参考方案与本作品做了并排测试：本作品是其中
唯一同时**正确区分 SD 误差列与 n 样本量列、自动渲染显著性括号、并以 15/15 通过一致性
校验**的方案（对比记录见 `COMPARISON.md`）；机测增益（可编辑文本、来源绑定数、自动检查
数、补齐差距所需手工改动数）见 `evidence/`。

本作品全部代码与文档为本次参赛独立完成；测试数据为明确标注的合成数据，不含实验数据、
第三方数据或任何凭据。