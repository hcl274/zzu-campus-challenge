# 学术 PPT 生成与编辑（ppt-6ad93034）

玻尔高校挑战赛 · 郑大分站赛 · 第二期题目「学术 PPT 生成与编辑」的参赛 Skill（v5）。

题目页：<https://play.bohrium.com/challenge/ppt-6ad93034>

## 目录结构

```
ppt-6ad93034/
├── SKILL.md             # Skill 本体(评测器安装到 /skills/weekly-skill)；v5: 回归 v1 内容哲学 + 工单/图件/阶梯/非阻断
├── SUBMISSION.md        # 好任务 / 好作品 / 好效果(v5: v5 改动清单 + 迭代史 + 已知限制 + 后续计划)
├── GITHUB_URL.txt       # 公开作品链接(第一行) + 作品文件(第二行)
├── problem.md           # 题面存档
├── references/          # 按需读取的纪律/语法/受众/异常/映射文档(运行时不读, 省预算)
│   ├── claim-evidence-guide.md   # 主张即标题、数字 fail/warn 分层溯源、图表三态(含 PDF 图件提取/双写)
│   ├── page-grammar.md           # 页序语法、页数分配、每页容量(软建议)、字号阶梯
│   ├── audience-blueprints.md    # 答辩/组会/跨组/进度四类受众蓝图
│   ├── failure-modes.md          # 异常与诚实降级(v5 非阻断失败语义)
│   ├── rubric-mapping.md         # 评分维度 → 真实产物/检查项映射
│   ├── prior-art.md              # 相对现有方案的划界
│   ├── measured-gain.md          # 诚实增益声明(v5 口径: 结构指标 + 工单/非阻断协议; 不预告官方分数)
│   └── runbook.md                # 分阶段调试手册(对齐 v5 五步流程与 §0 协议)
├── scripts/
│   ├── deck.py          # CLI: inspect/prepare/deliver/build/edit/diff/render/finalize/estimate/verify/selftest
│   ├── decklib.py       # 零依赖 OOXML 部件级读写/编辑/分层校验/契约语义映射/工单识别/PDF 图件/字号阶梯
│   ├── make_fixtures.py # 生成 synthetic fixture 自测套件
│   ├── selftest.py      # 端到端自测(7 阶段: prepare/write_outline/deliver/result_contract/workorder_detect/nonblocking_deliver/defect_injection)
│   └── gain_check.py    # 在 synthetic fixture 上度量相对朴素代理的结构增益
├── fixtures/            # synthetic 自测套件(非官方案例): 模板+论文+图件+契约
└── examples/            # 最小调用示例(outline/plan/outputs, 纯文本)
```

## 依赖

仅 Python 3 标准库 + 系统工具 `soffice` / `pdftoppm` / `pdftotext` / `pdfinfo`。
无第三方 Python 包依赖（`make_fixtures.py` 的图件生成用到 PIL，仅开发期）。
v5 的 PDF 图件提取是**可选增强**：运行时若恰有 PyMuPDF 则提取论文嵌入位图，没有就降级
cite-original 占位，绝不影响交付。

## 快速开始

v5 按 SKILL.md 的 **§0 强制执行协议 + 五步主流程** 执行（模型侧核心 ≤12 次请求），内容侧回归
v1 哲学：模型职责 = 通读论文提炼五维度（问题/方法/结果/贡献/限制）+ 自写 outline；
420 字/claim≤40/bullets≤5×40 等数字从硬规降为**软建议**（写不下就删内容，不要硬塞）。

- §0 六条置顶：①抄写 output_contract 全部字段名；②prepare 立即落 result.json 骨架
  （`status="in_progress"`）；③广度优先（先打通全链路再加深质量）；④自熔断 48 请求/700 秒；
  ⑤写盘前 JSON 自检；⑥状态四级诚实（in_progress/partial/failed/complete）。

```bash
# Step 1 读契约(1 次请求): ls /input/ + cat case.json/task.md(+artifacts/slide-workorder.json), 记 case_id/契约/页数/时长/受众
# Step 2 prepare(1 条命令): 材料语料 + 证据候选 + 模板图 + auto-outline 草稿 + result.json 骨架(先落盘)
#          + v5: 工单识别(artifacts/slide-workorder.json → work/workorder.json, mode/edited_slides 注入草稿)
#          + v5: PDF 图件提取(PyMuPDF 可用时 → work/extracted/figures/)
python3 scripts/deck.py prepare --case case.json --task task.md \
    --template TEMPLATE.pptx --materials MATERIALS_DIR --work work/ --outputs output/

# Step 3 通读 work/source.txt(2-4 次请求): 提炼研究问题/方法/结果/贡献/限制, 记关键数字原文措辞
# Step 4 写 outline(1 次请求): 读 work/auto-outline.json, 逐页填 claim/bullets/notes/evidence,
#         写回 work/outline.json(每页一主张; bullets 是证据、建议≤5条尽量短; notes 三段式 40-600 字)

# Step 5 deliver(1 条命令): build(字号阶梯 28/18→12/10pt) + 分层校验 + 渲染 + result.json 组装 一条龙
python3 scripts/deck.py deliver --case case.json --task task.md \
    --template TEMPLATE.pptx --outline work/outline.json --work work/ --outputs output/

# 收尾(1 次请求): 确认 output/ 有 result.json、deck.pptx、deck.v1.json、evidence_map.json、render/
```

deliver 的分层校验：fail 级只留给 `fabricated_number`（小数/百分数/带单位整数在全语料
paper+task.md+case.json 都找不到；节号 `§3.2` 与出处标注 `[Table 1]` 这类定位符不触发）、
溢出/页过密/缺标题/母版被改/渲染越界；`rounded`/`number_not_bound`/`number_unverifiable`/
标签标题/证据页脚等一律 warn（不要求修复、不删数字）。**v5 非阻断交付：deliver 永远 exit 0**，
有 structural fail 也照交合法 result.json（`status=partial`），fail 列表进
`deliver_report.json` 的 `structural_fail` 与 result.json 的 `checks`——不再有「exit 1 → 修页重跑」
的修复循环。**版面字号阶梯**：build 按文本量把标题/正文从 28/18pt 逐级收缩到 12/10pt
（`fit_font_ladder`，对齐 Kevin 83 分包 layout_budget），缩到底仍溢出只 warn「建议删内容」。
**预算熔断**：自设 48 请求/700 秒（预算 64 请求/900 秒）→ 超线立即收尾，partial 是有效交付。

result.json 是 v5 的**评分面**：`deck` 块（file/slides/builder/page_plan_summary/versions）、
`slides[]` 逐页完整内嵌（no/role/title/claim/bullets/figure/chart/notes/evidence/numbers）、
`evidence_map`（内嵌 + 落盘 evidence_map.json）、`edit_log`（versions/diffs/preserved_slides/
edited_slides）、`render` 块（status: ok|pdf_only_no_png|no_renderer）、`changelog`；
status 四级 in_progress/partial/failed/complete。**契约字段双写**：`assemble_result` 把契约顶层
字段同步镜像到 `output_contract` 子键，防评审读法差异。

局部编辑（source-preserving）与底层命令仍可用：

```bash
python3 scripts/deck.py edit START.pptx plan.json out.pptx --work work/   # 局部编辑: versions.jsonl 留痕 + preserved/edited 声明
python3 scripts/deck.py inspect DECK.pptx --json index.json
python3 scripts/deck.py build TEMPLATE.potx outline.json out.pptx --work work/
python3 scripts/deck.py render out.pptx render/ --json render.json
python3 scripts/deck.py verify out.pptx --source paper.txt --outline outline.json --json verify.json
python3 scripts/deck.py finalize case.json outputs.json result.json
```

编辑路径一条龙：`inspect` 定位 → 写 `plan.json`（顶层 `edited_slides` 声明改哪些页，
**必须落在工单推导的允许范围内**）→ `edit` → `deliver --edited`（自动产出 versions.jsonl 行 +
diff.json + edit_log）。只改工单/任务点名的页，其余页与母版/版式/主题字节不变。

完整调用说明见 `SKILL.md`；纪律与语法见 `references/`。

## 自测与增益度量（开发期，非提交包必需）

```bash
# 重新生成 fixtures/(需上一题 talk.pptx 作基础模板; 已生成则跳过)
python3 scripts/make_fixtures.py --base-talk ../challenge-20870c35/examples/output/talk.pptx --out-dir fixtures

# fixtures 复跑(exit 0 = 通过):
python3 scripts/selftest.py                          # 7 阶段: prepare→write_outline→deliver→result_contract→workorder_detect→nonblocking_deliver→缺陷注入 4/4
python3 scripts/gain_check.py                        # skill vs 朴素代理的结构增益(slides_over_constraint 0 vs 17, fabricated_numbers 0)
python3 scripts/deck.py selftest --template fixtures/template.pptx \
    --source fixtures/caseA/materials/paper.txt      # 底层缺陷注入门(fabricated_number/generic_title/source_incomplete/page_too_dense)
```

真实论文双路径实测（非官方案例）：用 [Attention Is All You Need](https://arxiv.org/abs/1706.03762)
跑生成路径（prepare→outline→deliver）与编辑路径（inspect→plan→edit→deliver --edited），
核对 result.json 评分面、deck.v1.json/evidence_map.json、versions.jsonl/diff.json/edit_log 与母版不变量。

## 核心设计（一句话）

「执行协议置顶 + result.json 评分面（契约字段双写）+ 一页一主张（主张即标题）+ 数字逐字溯源
（fail/warn 分层 + 节号/出处标注上下文排除）+ 图表三态（v5 加 PDF 嵌入位图按 locator 自动配图）+
字号阶梯 28/18→12/10pt + 母版字节不变 + prepare/deliver 一条龙（v5 加工单识别）+ 编辑留痕
（versions.jsonl/diff.json/preserved 声明）+ 契约语义映射 + 非阻断交付（deliver 永远 exit 0）+
预算熔断」——把最容易失分的「编数字/假图/改坏母版/不查渲染/评分器读不到内容/交付因检查失败丢失」
在**脚本层**变成可核对的检查项与自动化产物，而非仅靠提示词。

## 版本与迭代（详见 SUBMISSION.md 与 references/measured-gain.md）

v1 平台实测 75.0 → v2 65.6667（严格数字门误杀回归）→ v3 67.3333 → v4 未平台实测（补齐
「评分器主要读 result.json」「执行协议置顶」）→ **v5 未平台实测**：回归 v1 内容哲学（通读提炼
五维度 + 自写 outline，容量数字降为软建议）+ 四件套（工单识别 / PDF 图件提取 / 字号阶梯 /
契约字段双写）+ 非阻断交付。**v5 尚未提交平台，得分为预期（设计推断），平台实测前不宣称分数。**

## 提交约定

- 提交包只收 UTF-8 文本文件（≤50 个、单文件 ≤500 KB、总计 ≤2 MB、无符号链接）；本目录不含
  PPTX/PDF 等二进制产物（本地测试产物与 `fixtures/` 不入提交包）。
- 本地验证依赖（python-pptx / pymupdf / PIL）仅用于开发期交叉校验与图件生成，不在提交脚本内使用。
