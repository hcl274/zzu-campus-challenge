# 参考方案竞品分析（challenge-98e5a474）

> 依据：对 7 个公开参考仓库的源码实读（SKILL.md、核心脚本、规则、schema、测试），非 README 层面。原始仓库位于 `references/`，不进入提交包。

## 1. 已分析方案与许可证

| 仓库 | 关键组件 | 许可证 | 可否合法复用 |
|---|---|---|---|
| Xiasts/zzu-p2-01-scientific-diagrams-skill | SKILL.md + `scripts/fig_eye.py`(498行) | 无 LICENSE | 否（仅借鉴思路） |
| Alita-xky/bohrium-efficiency-skills（research-schematic） | SKILL.md + 8 脚本（extract/check/render/edit…）+ templates + 29 图标 | **MIT**（LICENSE 真实存在） | **可复用（保留版权声明）** |
| Richard-He-happy/bohr-p3-week3-portfolio（graphics-01/figure-lineage） | SKILL.md + 4 脚本 | frontmatter 标 MIT，**无 LICENSE 文件** | 不可默认复用 |
| ZhiangzhangTH/bohrium-nine-challenges（Challenge_01） | 17 脚本 + 4 自建案例 + official_checklist | 无 LICENSE | 否（仅借鉴思路） |
| yeyuetingyan/bohrium-paper2deck（monthly/schematic） | prep/kit/assemble 三脚本 + V01–V16 核验 | 无 LICENSE | 否（仅借鉴思路） |
| wpz-0/scientific-schematic-builder | sci_figure.py(2863行) + rules + schema + presets | README 一句声明，无 LICENSE | 否（仅借鉴思路） |
| jgwy/research-skills（graphics-01/sci-figure-forge） | figtool/figrender/figexport 三脚本 | 无 LICENSE | 否（仅借鉴思路） |

## 2. 共性架构（已收敛为最佳实践）

所有方案共享同一管线，我方已具备主体：

```
case.json+task.md+材料 → 语义抽取(模型) → 单一中间模型(spec/model)
  → 确定性布局 → 分层可编辑 SVG(<text>活字+稳定ID+data-source)
  → 真实 PNG/PDF 导出 → 自动质量检查 → result.json(case_id+契约字段+诚实状态)
```

共识要点：包含关系用**嵌套容器框**而非边；抑制用 T-bar；反馈用虚线回环；`result.json` 必须脚本生成、逐键透传 `output_contract`、partial 必带 limits；渲染器缺失不造假。

## 3. 各方案可借鉴设计（我方将吸收）

| 来源 | 可借鉴点 |
|---|---|
| Xiasts fig_eye.py | 渲染级几何眼：文字撑框/连线穿字/PDF 文字重叠/PNG 裁边 → 可 grep 的 JSON issue；多渲染器回退+“缺失即不造假” |
| Alita-xky | 证据表事实 ID（`source:"F3"` 免重打 quote）；后台安全草稿（~1min 落 partial）；逐 op 编辑校验；reproduce.sh+复渲哈希 |
| Richard-He-happy | 恒退出 0 + partial-first；stdlib PNG/PDF 兜底；IHDR/%PDF 探针；case.json 语义键容错解析 |
| ZhiangzhangTH | 契约**原样透传**原则；result.json 只能脚本生成；射线-矩形箭头端点裁剪（修箭头被框遮挡） |
| yeyuetingyan | 受控关系词表 cues/opposite/marker/color；否定句判不可画；data-claim/data-source 逐元素；hard/soft 分级；parse_status 与 case_status 分离；--patch→sync_report 证明数据驱动重绘 |
| wpz-0 | compartments 嵌套/不相交容器；bar/line 数据图；8 关系类型；validate_model（重复/未知id/contains 误用为边报错/图例一致/标签数字须在引文） |
| jgwy | 证据单元寻址（`p<页>.<n>`、`:r<n>`）；spec.md 单源；冻结几何 v2 编辑 + 逐元素 diff；像素检查替代 read_image；契约字段语义匹配 |

## 4. 各方案缺陷（= 我方改进空间）

1. **渲染级质检普遍薄弱**：Xiasts 是最强者但依赖 PyMuPDF/Pillow 且启发式（中文 0.98/拉丁 0.56×fs 估算宽度、贝塞尔只取弦、文字中心落框才判溢出）；其余方案仅有模型级检查或事后报告。**渲染后内容级检查（文字重叠/越界/裁边/墨迹）是共性短板。**
2. **科学正确性校验与证据重锚定脱节**：多数方案“引文逐字比对”只在部分方案实现（yeyuetingyan V03、Alita quote 比对），且不把“图上标签/数字必须在材料中”强制到每个元素。
3. **包含/反馈/箭头裁剪**：多数实现了容器与箭头裁剪，但我方当前版本 `contains/part_of` 仍画成层级边、无反馈环、无射线-矩形端点裁剪——这是正确性硬伤。
4. **输出契约兼容**：命名不统一；多数未产出 `provenance.json/preflight.json/source_check.json` 全套；官方 `output_contract` 字段未公开 → 最稳是透传。
5. **依赖完整性**：部分方案依赖 matplotlib/networkx/PyMuPDF，Harbor 容器无网时可能失败；需 stdlib 兜底。
6. **无 LICENSE**：多数公开仓库无许可证，生态贡献/合规存在隐患（我方需自行声明）。

## 5. 改进方向（≥3，已选定方向 1 为主要开发对象）

| # | 方向 | 评分价值 | 状态 |
|---|---|---|---|
| 1 | **渲染级几何质检 fig-eye + 300 DPI**：导出后程序化检测文字溢出/节点框溢出/连线穿字/PDF 文字重叠与边界越界/PNG 空白与边缘裁切，全部输出为 JSON issue；面向 text-only 评测机 | 自动质量检查 + 可靠体验（10 分）+ 使用增益（25 分） | **选定开发** |
| 2 | **科学正确性修正**：`contains/part_of`→嵌套容器框、反馈环虚线回环、射线-矩形箭头端点裁剪、T-bar 抑制 | 实际效果/科学正确性（40 分核心） | 选定同步开发 |
| 3 | **契约兼容与可核验**：输出 `figure.svg/png/pdf` + `provenance.json`（元素→来源映射）+ `preflight.json`（检查汇总）+ `source_check.json`（逐字重锚定）；partial-first 安全草稿 | 可核验性（实际效果 5 分）+ 生态贡献 | 选定同步开发 |
| 4 | 数据表驱动图表（bar/line，图例由数据列生成） | 若正式案例含“actual source data for charts” | 备选（工单主路径为关系示意图，暂缓） |

## 6. 原创性与复用声明

- 我方 `submission/` 代码主体在发现参考仓库前已独立实现；本轮仅按“接口约定/思想”层面吸收上述共识，不复制任何仓库的代码或文案。
- 唯一可合法复用对象是 `Alita-xky/bohrium-efficiency-skills`（MIT）；我方**不搬运其代码**，仅参考其“证据表事实 ID / 安全草稿 / 逐 op 校验”的思想并独立实现。
- 若后续确实引用其 MIT 代码片段，将按要求附带其 LICENSE 与版权声明（本轮暂未发生）。
