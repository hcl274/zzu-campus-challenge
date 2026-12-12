# 科研数据图表生成与编辑 Skill（challenge-1bd90d8a）

玻尔产品周赛·郑州大学分站赛第二期赛题 02 的参赛作品：一个可被 Agent 调用的
**source_value_chart** Skill。它把真实数据表变成出版物级科研图表，且**每一个图元
都能回溯到源数据单元格**，并交付可编辑 SVG、真实 PNG/PDF 与可执行的一致性校验。

> 本仓库为本作品在本赛题下的存档目录；本目录即为该题的公开作品链接。

## 能力

- **数据读取与审计**：CSV/TSV/XLSX/JSON/内联表 + 文本注记；保留源文件，记录缺失值、
  异常值、列类型、单位与分组关系。
- **来源追踪**：每个图元（柱、点、线、误差线、显著性标记）绑定
  `file:row:column`，写入 SVG 的 `data-*` 属性与 `mapping.csv/json`。
- **绘图**：柱状图（分组）、折线、散点、箱线、热图；线性/对数刻度；SD/SEM/CI 误差线；
  显著性括号（`* p<0.05`、`** p<0.01`、`*** p<0.001`、`ns`）；样本量 n；图例顺序。
  热图用向量 `pcolormesh` + 向量色条绘制，SVG 全程无内嵌位图。数值型 x 轴（剂量/时间）
  按真实值定位；截尾值（`<0.01`）保留检出限、缺失值（`N.D.`）跳过、不置零。
- **显著性解析**：中英文皆可——`A higher than B (p<0.01)` 与 `与B相比，A显著升高(p<0.01)`
  （含句首共享参照），逐字回引来源句。
- **可编辑导出**：SVG 标签为真实 `<text>`（非转曲），中文由 Noto CJK 渲染并经 fontTools
  cmap 校验字形覆盖；PNG 300 dpi（校验 dpi 与非空白）；PDF 内嵌字体（fonttype 42，校验
  `/FontFile*` 且无 `/Type3`）。
- **自动一致性校验（18 项）**：数值↔源数据、分类标签↔源行、误差线↔源误差列、
  **从交付 SVG 自身刻度反推标定**（最小二乘，线性 + `10^n` 对数刻度）**反解柱高恢复数值**、
  坐标轴单位、图例-系列、分类顺序、显著性来源、标签遮挡、导出完整性、完整性分母、SVG 无位图、
  PDF 字体内嵌、PNG dpi/非空白、字形覆盖。
- **确定性输出**：SVG `hashsalt` 固定使 id 稳定；`reproduce.json` 记录库版本与每个导出的
  sha256，便于复核与复现。
- **保数据改样式**：换样式预设或覆盖参数后重渲染，并对比前后 `mapping.json` 证明数据未动。

## 目录

```
SKILL.md             Skill 本体（合法 YAML frontmatter）
figskill/            可执行流水线（纯标准库 + numpy/pandas/matplotlib，离线）
styles/              样式预设（nature / compact）
checklist.md         可复用的图表审计清单
tests/run_tests.py   自建合成数据的端到端测试（12 项）
tests/fixtures/      明确标注的合成夹具（非官方案例）
examples/            一次真实运行产生的示例交付物（仅供复核，不进入提交包）
SUBMISSION.md        好任务 / 好作品 / 好效果
```

## 使用方法

```bash
# 1. 运行流水线（读 /input/case.json，产物写 /app/output）
python3 -m figskill.run --input /input --task /input/task.md \
    --work /app/work --out /app/output

# 2. 自动推断有误时，用 spec.json 覆盖后重跑
python3 -m figskill.run --input /input --work /app/work --out /app/output --spec spec.json

# 3. 换样式且证明数据未变
python3 -m figskill.restyle --input /input --work /app/work \
    --out /app/output --style compact --prev /app/output

# 4. 本地测试
python3 tests/run_tests.py
```

依赖：Python 3.10+，`numpy`、`pandas`、`matplotlib`（评测镜像预装）；SVG 后处理需要
`lxml`（评测镜像的资源列表含其生态工具）。无需网络。

## 方法要点

1. **数据层与样式层分离**：`spec`（数据→视觉编码）与 `style`（字体/配色/线宽/导出参数）
   独立；改样式只重渲染数据层，再跑审计证明数值不变。
2. **图元回源**：渲染时为每个 artist 设置 `gid`，matplotlib SVG 后端将其落为
   `<g id>`，再经 `figskill/svg.py` 写入 `data-*` 与 `<title>`；几何校验直接解析交付 SVG。
3. **几何反解**：记录 `axes_rect` 与 `xlim/ylim` 作为标定，从 SVG 路径恢复柱高
   （对数轴按 log10 比例），与源值比对。
4. **容错**：空值/非数值显式跳过并报告；误差语义不可辨时按「报告的散布」处理并写入
   `uncertainty`；禁止对非正数用对数轴。

浮点容差依据（见 `checklist.md`）：数据层 `rel_tol=1e-9, abs_tol=1e-12`；SVG 几何
`rel_tol=1e-3, abs_tol=0.5 pt`。

## 相关项目与独立性声明

赛前对 GitHub 做了同题与同类实现的检索，结论如下：

- **未找到可复用的「同题官方答案」**；找到的是若干其他参赛者的同题存档（如
  `viviviyo/source-value-chart`、`laker528/source-value-chart-skill`、
  `Spaceburial/sourcebound-chart-challenge-1bd90d8a`、`CFZWzsc/bohr-p4-challenge-1bd90d8a`
  等，多数无许可证，仅 `yourhoneypomelo-cell/buct-source-value-charts-skill` 为 MIT）。
  这些仓库只用于确认**平台统一的 `case.json` / `result.json` 契约**（该契约对所有选手
  相同），未复制其 `SKILL.md` 或代码。
- **可借鉴的成熟开源实现**（MIT）：`lgwrightlab/schematic-figure`（★239，出版级示意图，
  偏机制图而非数据图）、`296711867/figcraft-skills`（★33，复刻参考图）、
  `yiyanli123/biorender-mechanism-figures-skill`（★44，BioRender 风格机制图）。它们覆盖
  「示意图/机制图」而非「数据图元到源单元格的绑定与反向校验」，因此本作品在数据溯源、
  几何反解校验与保数据改样式上独立实现。

上述同题存档（及其 `SKILL.md`、源码、测试）已作为公开技术参考逐一通读：仅借用了可泛化的
**设计思路**（如「从交付 SVG 反解几何」「字体 cmap 字形覆盖」「向量热图」「确定性导出」「完整性
分母」），全部在本仓库内独立重写，未复制其代码或文档。除 `buct-source-value-charts-skill`
（MIT）外，其余仓库无许可证，故不对其代码做任何直接或改写性复用。为验证真实差距，用同一份
合成数据对可运行的参考方案与本作品做了并排测试：本作品是其中唯一同时**正确区分 SD 误差列与
n 样本量列、自动渲染显著性括号、并以 15/15 通过一致性校验**的方案（对比记录见提交说明）。

本作品全部代码与文档为本次参赛独立完成；测试数据为明确标注的合成数据，不含实验数据、
第三方数据或任何凭据。
