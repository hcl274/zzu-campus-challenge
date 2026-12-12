# 研究记录与设计说明（challenge-98e5a474）

## 1. GitHub 公开仓库检索结论

按题目要求检索了以下关键词，**未发现本题（challenge-98e5a474 / 科研示意图生成与编辑）的完整公开答案或同题参赛作品**：

- `challenge-98e5a474`（精确）—— 无匹配
- `科研示意图生成与编辑` —— 仅返回通用绘图教程，无同题实现
- `Bohrium scientific illustration` / `Bohrium Playground Skill`
- `editable_relationship_schematic` / `editable relationship schematic` —— 无匹配
- `scientific diagram generation SKILL.md` / `editable scientific SVG` / `scientific figure generation`

命中的相关（但非本题）开源项目，均**未复用其代码**：

| 仓库 | 性质 | 与本作品关系 |
|---|---|---|
| `datawhalechina/happy-figure` | AI 科研绘图教程/手册 | 参考其“图型→结构化工作流”思路，未引用代码 |
| `Yuan1z0825/nature-skills` | Nature 风格绘图 Skill | 仅确认“Skill 化科研绘图”这一形态已存在，未复用 |
| `OpenDCAI/Paper2Any` | 图像编辑研究工具 | 方向相关，实现不同 |
| `dptech-corp/bohr-agent-sdk` | 玻尔官方 Agent SDK | 平台背景资料，未使用 |

本作品代码为**从零实现的原创代码**（Python 标准库 + 可选 numpy/matplotlib），不包含第三方参赛作品或完整答案，符合比赛原创性要求。未直接复制任何第三方代码，因此无许可证冲突。

## 2. 官方题面与提交约定核对

- 题面来源：`/api/challenges/challenge-98e5a474/content` 与 `playground task download` 得到的 `challenge.json`/`task.md`，两者一致。
- 评分：实际效果 40 + 使用增益 25 + 创新增益 15 + 可靠体验 10 + 生态贡献 10 = 100，另 GitHub 公开链接 +5。
- 提交约定（Harbor Runtime contract）：Skill 创作任务，提交 `/app/submission/SKILL.md` 及文本资源；平台安装到 `/skills/weekly-skill`；运行时读 `/input/case.json`、`task.md`，工作目录 `/app/work`，产物 `/app/output`（含 `result.json` 且保留 `output_contract` 字段与 `case_id`）。
- 预算：64 次模型请求、900 s、16384 token/响应；资源 ≤ 50 个 UTF-8 文本文件、≤ 500 KB/文件、≤ 2 MB/总、无符号链接。
- 工单：`editable_relationship_schematic`（真实可编辑 SVG/PNG/PDF + 保留来源的局部修改）。
- 截止：`roundEndAt` 为空；ZZU 分站赛 p2 赛期为 **2026-12-09 ~ 12-15**（据此估计提交窗口截止 12-15 前后，需以站点正式公告为准）。
- 提交次数：未在题面中查到明确限额；提交前会先查 `playground attempt list` 避免重复。

## 3. 环境结论

- 本开发沙箱：Python 3.12（numpy/matplotlib/lxml/Pillow/fonttools）、LibreOffice、ghostscript、poppler（pdftoppm/pdftocairo）、Noto 字体；缺 cairosvg/rsvg-convert/inkscape/playwright。
- 评测环境 `environment/resources.yaml` 由平台在运行时提供（`task download` 不包含该文件），题面 resources 列出 `scientific-python`、`office-renderer`、`pdf-text-tool`、`pdf-render-tool`、`ocr-tool`、`font-discovery` 等。
- 因此导出采用**多级回退链**（cairosvg → rsvg → inkscape → LibreOffice+poppler/ghostscript → matplotlib），并记录实际使用的渲染器与校验结果；不硬编码任何个人绝对路径。

## 4. 设计要点（对应评分维度）

| 维度 | 设计 |
|---|---|
| 实际效果 | 材料→抽取→布局→SVG→PNG/PDF 全链路；实体/关系带 `sources` 定位与原文引用；箭头方向、层级、单位进入自动检查 |
| 使用增益 | 语义抽取由模型完成、几何/渲染由确定性代码完成，减少返工；编辑操作带 before/after diff 证明“未改区域未变” |
| 创新增益 | 关系类型化建模（12 种语义关系→箭头/线型映射）、矛盾检测（反向因果/正负号冲突）、导出前合规检查 |
| 可靠体验 | 回退链渲染、缺证/矛盾/字体缺失/导出失败均显式记录，`--selfcheck` 自检 |
| 生态贡献 | SKILL.md 含方法、示例、限制；`src/` 可复用；公开仓库 + 文档 |

## 5. 关键取舍

- 不依赖 lxml（用标准库 `xml.etree`）以降低评测环境依赖风险；SVG 生成为纯文本模板，编辑用 ElementTree。
- 布局是确定性的（分层拓扑/树/网格），保证同一输入稳定复现；复杂拓扑可再用 `move` 编辑微调。
- 颜色按实体类别固定映射（含色盲友好考虑），图例与类别自动一致。
