# REPORT — challenge-98e5a474

## 对照与改动

| 量规 | 差距 | 本轮动作 |
|---|---|---|
| 实际效果 | PDF 被 runner 跳过重锚定；图源箭头易被迫造 quote | 增加 pdftotext/pypdf 提取；`observation` 必须绑定实际 visual_review findings；修复 attrs 定位数字误报 |
| 使用增益 | 原无运行内对照；对手 hua 的零值模拟基线证据偏弱 | 新增同 spec 朴素 SVG/XML 控制，真实计算来源、图层、数据追踪、验证及保源差异，并输出并排 PNG；明确非官方基线 |
| 创新能力 | 三类图法、端口审计、保源编辑原已具备 | 保留并验证；反馈与矛盾分离，增加否定谓词、科学编辑证据、实测 DPI/字体/文本层契约门禁 |
| 可靠体验 | 任意 warning 均 partial；缺/坏 spec 无 result | `status.py` 统一门禁：咨询性 warning 不降级；缺 spec、崩溃均留契约化草稿；matplotlib 回退通过 |
| 生态贡献 | SKILL.md 31.8KB，流程细节挤占注意力 | 压至 7.8KB；细节移至 `resources/workflow.md`；重写 README，新增 SUBMISSION 证据索引及规定 GitHub 路径 |

未迁移 Playwright/Chromium、大表 binding、CMYK：分别因硬依赖、改动面和未验证收益，风险大于本轮收益。

## 验证

- 改前基线：`self_check.py` 三案例均 success。
- 改后：三案例均 success；专项 5 组通过（PDF 文本+图源观察 4/4、反馈保留、孤立实体不降级、否定关系 partial、无渲染器回退、缺 spec 草稿）。
- 干净副本端到端：机制/图表/编辑均 `complete`（内部 success），契约 verdict=ok，PNG 实测 299.9994 DPI，SVG/PDF/gain/证据文件齐全。
- 17 个 Python 文件编译通过；29 个 UTF-8 文件，412455 bytes，无二进制/缓存/符号链接。

## 预期与风险

相对既有 72 分，估计 **+3～+8（约 75～80）**，置信度中等（0.65）：依据是 PDF 误降级路径修复、短 SKILL 和可复核对照，非官测分数。

风险：语义与看图仍依赖 Agent；复杂布局/CSS 可能需局部修；未知契约字段会诚实 partial；对照仅隔离确定性工具层。未运行官方固定案例；GitHub 链接按模板修正，未提交或验证远端。
