# 与现有方案的边界（prior-art / 划界说明）

> 本文件用于「创新增益 15 分·创新证据 5 分」的自述支撑：把本方案放在现有开源/学术方案旁边，
> 说清楚新增在哪、边界在哪。语气按 PI 审慎原则：只主张有本地证据的东西，不主张的部分显式列清单。

本方案不是新的「文本→幻灯片生成方法」，而是把两类工作做成**确定性工具 + 审计层**：

1. **编辑隔离**：OOXML 部件级白名单写入，母版/版式/主题字节不变，逐部件指纹可证；
2. **审计/可核验层**：fail/warn 分层数字溯源、主张标题校验、证据完整性、无渲染溢出预检、
   可失败的 `verify` 门、可复跑 diff；
3. **编排省预算**：`prepare`（语料+证据候选+auto-outline+result 骨架先落盘）→ 写 outline →
   `deliver`（build+分层校验+渲染+契约语义映射一条龙），模型侧核心 ≤10 次请求，带预算熔断
   （≥40 请求或 ≥700s 立即 deliver）。

生成侧的取舍（页序、每条 bullet 写什么）由上层 Agent 依据 `SKILL.md` 与 `references/` 纪律
产出 `outline.json`/`plan.json`；本仓库工具只负责忠实落盘与分层校验。因此它与「生成方法」类
工作是**正交**关系，不是替代关系。

## 主张的新增价值（每条都有真实机制对应，不夸大）

1. **零依赖部件级 OOXML 编辑**：仅 Python 标准库（`zipfile`/`xml.etree`/`hashlib`/`subprocess`）
   + 系统 `soffice`/`pdftoppm`/`pdftotext`/`pdfinfo`，见 `scripts/decklib.py` 头部与 `read_zip`/`write_zip`。
2. **母版/版式/主题字节不变 + 可证**：写白名单 `PROTECTED_MARKERS`、`assert_no_protected_write`、
   `protected_digest`；`diff` 输出 `protected_unchanged`。
3. **原生可编辑图表 + 数据绑定**：`Deck.add_chart` 生成 `c:chart` + 内嵌 xlsx，数值必须为有限数且
   维度一致；`audit_chart_cache` 用于 chart cache 与 workbook 一致性校验（是否接线见 rubric-mapping 标注）。
4. **可失败的分层 verify 门**：`verify --source/--outline/--baseline`，fail 级（fabricated_number、
   溢出、页过密、缺标题、母版被改、渲染越界）任一不过 exit 1，内容类一律 warn 防误杀；
   `scripts/selftest.py` + `deck.py selftest` 注入 4 类缺陷证明门是真门。
5. **数字级证据绑定（分层防误杀）**：`verify_numbers_layered` 把页上小数/百分数/带单位整数分层
   判定（bound/grounded_elsewhere/rounded/fabricated/unverifiable），只有全语料
   （paper+task.md+case.json）都找不到的才 fail；`guard_protected_tokens` 拦截编辑中数字/图号/表号的
   无依据增删。
6. **契约语义映射**：`assemble_result` 对 output_contract 字段 fold 归一 → 语义注册表填计算值 →
   按契约默认值/JSON-Schema 强转类型；未命中补 null 并披露，模型零手工组 JSON。

## 与现有方案对照

| 方案 | 它做什么 | 本方案的差异 / 边界 |
|---|---|---|
| python-pptx | 通用 PPTX 读写库 | 本方案不用第三方库；部件级白名单 + 受保护部件指纹 + 数字溯源/verify 门是它不提供的审计层；但不重造它的全部 API |
| [PPTAgent: Generating and Evaluating Presentations Beyond Text-to-Slides](https://doi.org/10.48550/arXiv.2501.03936)（EMNLP 2025） | 两阶段「参考稿分析→编辑动作」生成演示稿，配 PPTEval 评分 | 交集在「基于编辑的演示稿生成」；差异：本方案把编辑落到部件级确定性工具，并提供可失败的机器校验门与数字级溯源；不实现其参考稿分析与 PPTEval 评分 |
| PptxGenJS | JS 侧编程式生成 PPTX | 同为编程式产物；本方案专注「既有模板/母版内」编辑与证据/审计，不做前端 API 覆盖 |
| md2pptx / pandoc / marp | Markdown→幻灯片转换 | 关注文本→版式；本方案面向论文材料→可编辑 PPTX，强调数字逐字/图表三态/证据页脚/母版不变，非 Markdown 管道 |
| 各「提示词型」PPT skill | 让 LLM 直接写/改 PPT（常走 python-pptx 或手工 XML） | 差异是「把易塌的部分交给确定性工具，LLM 只做取舍」，以 verify 门/幂等重跑兜底；不声称 LLM 能力本身更强 |

## 无法核实 / 不主张独立性的点

- PPTAgent「显著优于现有方法」是其论文自述结论，本仓库未复现、不评价。
- 本方案未做与 PPTAgent/pandoc 等的定量对照实验；「创新证据」仅为本仓库可复跑的本地机制性
  证据（`SUBMISSION.md`、`scripts/selftest.py`、`scripts/gain_check.py`），不构成独立发表的科学基准。
- 「母版字节不变」在 OOXML 层可证（`protected_unchanged`），但「渲染后版式不塌」依赖 soffice 行为，
  只在本地 fixtures 上验证，未在平台 3 案例/多模板上全覆盖。
- 原生图表仅 `column`/`line` 两类（`build_chart_part` 显式限制），饼图/散点等不覆盖，
  不主张通用图表重绘能力。

## 本地证据可核验入口（对应上面的主张）

- 母版不变：`python3 scripts/deck.py diff BEFORE.pptx AFTER.pptx --json d.json` → `protected_unchanged`。
- 数字门真门：`python3 scripts/selftest.py`（defect_injection "detected 4/4"）；
  `python3 scripts/deck.py selftest --template fixtures/template.pptx --source fixtures/caseA/materials/paper.txt`
  （4 缺陷全部检出）。
- 数字溯源/页数约束：`python3 scripts/gain_check.py`（见 `references/measured-gain.md`）。
- 分层数字语义：`scripts/decklib.py` `verify_numbers_layered`（fail 只留给 fabricated，warn 不阻断）。
- 图表/数据绑定：`scripts/decklib.py` `build_chart_part` / `build_chart_xlsx` / `audit_chart_cache`。

## 结论

窄边界 = 「编辑隔离 + 审计/可核验层」，而非「全新生成方法」。在与 python-pptx / PPTAgent /
PptxGenJS / md2pptx·pandoc·marp / 提示词型 skill 并置时，本方案主张的新增价值集中在：
可证明的母版不变性、数字级证据绑定、可失败校验门、幂等可复跑；其余（生成质量、美学、跨模板
泛化）未在本地度量，交由平台固定案例与白板裁定。
