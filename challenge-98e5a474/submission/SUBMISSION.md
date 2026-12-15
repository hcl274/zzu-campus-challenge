# Submission — scientific-diagram

## 好任务

从**实际科研材料**生成或局部编辑可复用图稿，同时交付可编辑 SVG、真实导出、来源和
修改记录。适用于机制/通路/流程/层级/概念图、数据驱动图表和已有 SVG 的保源编辑；
不适用于统计方法选择、艺术插画、海报封面或论文正文。科学判断由 Agent 对照材料完成，
脚本不把逐字匹配或导出成功当作科学正确的替代品。

## 好作品：量规 → 可核验证据

| 评分维度 | 本包的实现 | 运行后证据（非预写答案） |
|---|---|---|
| 任务完成度 15 | 三种模式共用单命令；契约字段镜像；早期 partial 草稿；SVG/PNG/PDF 与关联记录 | `result.json`、`artifact`、`files`、`output_contract`、`contract_compliance` |
| 结果正确性 15 | 12 类关系与方向规则、T-bar、区室、反馈；数值/单位/标签重锚定；图源实际观察 | `provenance.json`、`source_check.json`、`checks.contradictions/feedback_pairs`、`visual_review[]` |
| 完整性 5 | 面板、区室、图例、数值单位、数据映射、可选 TIFF/EPS；同一模型驱动图面与导出 | `figure.svg`、`data_map.json`、`chart_scales`、`exports`、`contract_check.json` |
| 可核验性 5 | 每个关键元素有定位和逐字引文或明确的视觉观察；文件哈希和机器验证行 | `evidence[]`、`sources`、`source_versions`、`artifact_hashes`、`verification[]` |
| 质量增益 15 | 分层活字 SVG、确定性布局、端口几何回读、图例双向核对、保源字节证明 | `ports_audit`、`checks.readback/chartverify`、`edit_provenance`、`changes.json` |
| 效率增益 5 | 语义抽取后的布局、导出、证据和结果组装由一条命令完成；支持原地增量修改 | 固定命令、`spec.json`、`export_attempts`、`change_log`；不声称未经实测的人工工时 |
| 增益可验证性 5 | 同运行、同 spec 朴素控制；指标从实际文件计算并给出并排预览 | `gain_report.json`、`baseline.svg/png`、`gain_comparison.png`；明确非官方基线/非分数 |
| 新增能力 5 | 图源观察与文本引文分开；科学编辑证据门禁；PNG 实测 DPI 进入契约检查 | `source_check[].method`、`edit_missing_evidence`、`contract_check.parameter_checks` |
| 方法改进 5 | 根坐标箭头端点审计、SVG→数据反向回读、补丁后运行时证明、反馈与矛盾分离 | `ports_audit`、`chartverify`、`runtime_proofs`、`checks.feedback_pairs` |
| 创新证据 5 | 不是模板声明：最终 SVG/PNG/PDF 均真实生成，正反例和异常路径可复跑 | `self_check.py`；开发目录 `tests/final_regression.py` 不进入安装根 |
| 调用与易用性 3 | 短 SKILL + 按需工作流；唯一固定命令；三个合成接口示例 | `SKILL.md`、`README.md`、`resources/`、`examples/` |
| 运行稳定性 4 | 确定性布局；字体/渲染器多级回退；任何缺 spec/崩溃路径保留结果 | `probe.json`、`export_attempts`、`result.json.error/uncertainty` |
| 异常处理 3 | 缺材料、缺证据、矛盾、否定关系、过期编辑、缺字体、导出失败分别处置 | `checks.issues`、`warnings`、`missing_information`、`limits` |
| 文档完整性 3 | 输入/输出、依赖、字体、导出、边界、维护和最小示例齐全 | `README.md`、`resources/`、`LICENSE` |
| 资源可复用 4 | 关系词表、字段速查、配色、图例规范、期刊预设和合成样例可直接复用 | `resources/references.md`、`style-guide.md`、`export-presets.md`、`examples/` |
| 分享推广价值 3 | 独立 MIT 实现，无运行时 API；公开目录链接与版本化证据 | `GITHUB_URL.txt`、`LICENSE`、`probe.code_sha256` |

## 好效果：相对朴素工具的增量

1. **科学语义与图面语义一致**：激活、抑制、时序、无向关系、包含和反馈采用不同图形
   语法；最终 SVG 的箭头端点与 marker 会被重新测量，而非只检查 spec。
2. **证据不止于声明**：文本引文在实际材料中重锚定；纯图源箭头使用实际观察记录，避免
   伪造 caption 引文。数据 mark 可从 SVG 反向回到来源行。
3. **编辑不重画**：外部 SVG 原字节保留为 `original.svg`，局部操作记录前后值与原因，
   未触碰对象逐项哈希；科学内容操作必须有依据。
4. **导出合规可读回**：检查真实文件、页面、非空、DPI、字体和文本层；task 请求参数与
   实际值不符时不得写完成态。
5. **对照可复算**：每次运行都生成朴素控制和差异指标，不只写“质量更高”的结论。

## 状态与诚信

只有契约字段齐全、关键校验通过、必需产物可打开且请求参数匹配时才为
`success/complete`。咨询性 warning 单独保留，不把可用的交付误标为 partial；实质证据、
方向、布局、图例、编辑或导出问题仍降级。`gain_report` 只比较共享语义 spec 后的确定性
工具层，不能冒充平台基础 Agent 对照；没有内置或声称官方案例分数。

## 适用边界与已知限制

- 布局是确定性的；极复杂拓扑、特殊空间比例或复杂 CSS/变换 SVG 可能需要 Agent 用
  `move`/局部 op 或案例专用代码微调，不能宣称全自动处理所有矢量图。
- 扫描 PDF 需要 OCR/实际视觉复核；脚本无法证明 Agent 看图正确。字体和渲染器因环境而异，
  缺失检查会记 `unverified`，不会伪造通过。
- 图表支持 bar/line/scatter/grouped/stacked 与误差线、对数轴、显式刻度；不计算未要求的
  统计量。大表当前由 Agent 转录为 rows，必须保留逐行引文。
- 默认 RGB；CMYK 需要印前转换。EPS 依赖 Inkscape。若官方契约要求未知字段，会留空并
  降为 partial，而不是编造值。
- 本地只运行了合成/回归案例，未访问平台固定案例；对评分收益的估计属于工程判断，不是
  实测官方分数。
