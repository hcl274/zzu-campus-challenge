---
name: weekly-skill
description: 从科研论文/材料生成可编辑学术 PPT，或对已有 PPTX 做精确局部编辑。核心：一页一主张（主张即标题）、数字逐字来自原文、图表三态不造假、母版/版式/主题字节不变、每页证据页脚、prepare→deliver 两条命令一条龙（模型侧核心 ≤10 请求）。Use when 题目要求「生成或编辑学术演示稿 / 组会 / 答辩 / 开题 / 评审汇报」；Do NOT use for 论文精读综述、科研绘图算法本身、文字润色、PPT 软件开发。
---

# 学术 PPT 生成与编辑 Skill

## 铁律（写 outline 时逐页自问）

1. **一页一主张，主张即标题**：标题必须是可证伪的结论句（如「门控检索把 ScienceQA 的 F1 从 74.5 提升到 81.9」），
   拒绝「结果/方法/讨论/背景」这类话题标签。
2. **数字逐字来自原文**：保留原文有效位数，不取整、不换算、不编造；原文没有的数值写 `not reported`，
   不要凭印象补数。
3. **图表三态，不画假图**：有数据表 → `chart` 重绘（`source_note` 必填）；照片/示意图/无数据 →
   `figure: {mode: cite-original}` 占位；读不了 → cite-original + 在 notes/uncertainty 里说明。

## 生成模式工作流（核心 ≤10 次请求，一步一条命令）

**第 1 步 · 读输入（1 次请求）**
```bash
cat /input/case.json /input/task.md
```
记下：case_id、output_contract、听众/时长/页数要求、材料与模板路径。材料在材料目录里，模板是母版 PPTX/POTX。

**第 2 步 · prepare（1 条命令，自动完成材料抽取与骨架）**
```bash
python3 /skills/weekly-skill/scripts/deck.py prepare \
  --case /input/case.json --task /input/task.md \
  --template <模板.pptx> --materials <材料目录> \
  --work /app/work --outputs /app/output
```
产出（全部自动）：
- `/app/work/source.txt`：原文语料（核对数字/证据用，**用 grep 查，不要全文读**）
- `/app/work/evidence-candidates.json`：句子级证据候选（quote + file/page locator）
- `/app/work/template-map.json`：模板尺寸、版式清单、各版式占位符
- `/app/work/auto-outline.json`：**已按 task 页数要求排好页数与角色序的草稿**
- `/app/output/result.json`：partial 骨架（先落盘，失败也有有效交付）

**第 3 步 · 读报告（1 次请求）**：读 prepare 的 JSON 报告；需要时 `grep -n "关键词" /app/work/source.txt`
核对关键数字与结论（≤2 次请求）。

**第 4 步 · 写 outline（1 次请求，唯一智力产出）**：读 `/app/work/auto-outline.json`，**就地逐页填入内容**
后写回 `/app/work/outline.json`。每页填：`claim`、`bullets`、`notes`、`evidence`（quote 从候选里选或从原文抄，
每条带 file + locator）、需要的 `image/table/chart/figure`。schema 见下节。页数与页序沿用草稿（来自 task 要求）。

**第 5 步 · deliver（1 条命令，build + 分层校验 + 渲染 + result.json 组装一条龙）**
```bash
python3 /skills/weekly-skill/scripts/deck.py deliver \
  --case /input/case.json --task /input/task.md \
  --template <模板.pptx> --outline /app/work/outline.json \
  --work /app/work --outputs /app/output
```

**第 6 步 · 读报告（1 次请求）**，按类别处置：
- `structural_fail`（溢出/页过密/缺标题/母版被改/`fabricated_number`）→ 只改 outline 对应页，重跑 deliver **最多一次**。
- `fabricated_number`：先 `grep` source.txt 核对。**PDF 抽取不完整不算「无出处」**；确无出处才改
  （换成原文精确措辞、或删掉该项），**不要动其它正确数字**。
- `warnings`（数字未绑定本页 quote、取整等价、标题偏短、证据页脚缺 locator…）→ 不改也能收尾；
  有把握就顺手给该页 evidence 补一句 quote。

**收尾（1 次请求）**：确认 `/app/output/result.json`、`deck.pptx`、`render/` 存在后结束。
**核心路径共 6–9 次请求。**

## 预算熔断（硬规则）

- 已用 **≥40 次请求** 或 **≥700 秒** → 立即对当前 outline 跑 `deliver` 并结束。partial 是有效交付。
- result.json 骨架在 prepare 已落盘；任何一步失败都保留骨架、在 notes 里说明失败点，不要重头再来。
- 修复循环只允许一次：deliver 的 structural_fail 修一轮即可，修不好就带着 partial + uncertainty 交付。

## outline schema（/app/work/outline.json）

```json
{
  "title": "全局标题(可空, 逐页标题为准)",
  "slides": [
    {
      "role": "results",
      "layout": "Title and Content",
      "claim": "Ours 在 ScienceQA 上 F1 达 81.9，超过 Atlas 3.6 分",
      "bullets": ["DPR 74.5 / FiD 76.8 / Atlas 78.3 / Ours 81.9", "延迟 340 ms，比 Atlas 低 12%"],
      "notes": "读表：F1 与延迟两项都领先。强调数字来自 Table 1，不是估算。",
      "evidence": [
        {"claim": "F1=81.9 来自 Table 1", "quote": "Our model achieves an F1 of 81.9 on ScienceQA.",
         "source": {"file": "paper.pdf", "locator": "Table 1"}}
      ],
      "chart": {"kind": "column", "categories": ["DPR", "FiD", "Atlas", "Ours"],
                "series": [{"name": "F1", "values": [74.5, 76.8, 78.3, 81.9]}],
                "source_note": "ScienceQA test, Table 1"}
    },
    {
      "role": "method",
      "layout": "Title and Content",
      "claim": "两阶段门控：先召回 128 段，再精选 24 段",
      "bullets": ["第一级门控 g1 过滤无关段落", "第二级门控 g2 保留 24 段高质量上下文"],
      "notes": "讲清两级门控的区别与代价。",
      "evidence": [
        {"claim": "128/24 来自 §3.2", "quote": "We first retrieve 128 passages and keep 24.",
         "source": {"file": "paper.pdf", "locator": "§3.2"}}
      ],
      "figure": {"mode": "cite-original", "ref": "Fig. 2", "source": "paper.pdf",
                 "caption": "模型总览(原文图, 无数据不重绘)", "locator": "Fig. 2"}
    }
  ],
  "evidence": []
}
```

`image` / `table` 两种形式（按需替代 chart/figure）：
- `"image": "materials/fig2.png", "x": 0, "y": 1000000, "cx": 6000000, "cy": 3800000`（真实图片文件路径）
- `"table": [["模型","F1"],["Ours","81.9"]], "x": 0, "y": 0, "cx": 6000000, "cy": 2000000`（二维行数组）

字段规则：

- `role`：沿用草稿的角色序（title/background/gap/method/setup/results/ablation/discussion/conclusion），
  页数与页序以 task 要求为准，不要自行增减页。
- `claim`：页标题，≤40 字，结论句。`bullets`：≤5 条，每条 ≤120 字符；正文与标题合计 ≤420 字符/页。
- `notes`：讲稿 2–5 句；第一句是该页主张的口语版；按听众写（答辩委员会→贡献+证据链；组会→方法细节+待办；
  跨组报告→动机+直觉；进度会→增量+风险）。
- `evidence`：每页 ≥1 条（标题页可空）；quote 必须逐字来自原文；locator 用 Fig.N / Table N / §X.Y / p.N。
- 坐标单位 EMU（1 英寸 = 914400）；页面尺寸见 template-map.json；图片/图表不要压住标题与页脚。
- `image` 用**真实存在的图片文件路径**；没有原图就用 `figure: cite-original`，**不要臆造图片**。
- `chart` 的 values/categories 必须来自原文数据；`source_note` 写出处；无数据不做 chart。
- 材料没有的信息：不写、不编；在 notes 里写「原文未给出」，deliver 会收进 uncertainty。

## 编辑模式（已有 PPTX 的局部编辑）

适用：材料给了「起始 PPT」需要精修/增页/换图。两步一条龙：

```bash
DECK="python3 /skills/weekly-skill/scripts/deck.py"
$DECK inspect <起始.pptx> --json /app/work/inspect.json              # 定位 shape_id/占位符(1 次请求)
# 写 /app/work/plan.json(见下), 然后:
$DECK edit <起始.pptx> /app/work/plan.json /app/work/deck.pptx --work /app/work
$DECK deliver --case /input/case.json --task /input/task.md \
      --template <起始.pptx> --outline /app/work/plan.json \
      --materials <材料目录> --work /app/work --outputs /app/output --edited
```

plan 三态与纪律：
- `preserve`：不动页不出现在 edits 里，字节级不变（不写操作即保留）。
- `surgical`：`set_text` 只改有把握的局部（按 shape_id 定位）；`replace_text_global` 的 old 必须段内唯一。
- `generated`：`add_slide` 新增页 + 填充（同生成模式字段）。
- 改数字/图号/表号必须加 `"allow_fact_change": true` 并在 plan 顶层 `evidence` 里给新出处；否则脚本会记
  `protected_token_changed` 警告。
- plan 顶层 `evidence` 与 edits 同构于生成模式的 evidence（claim/quote/source）。

```json
{"edits": [{"op": "set_text", "target": {"page": 4, "selector": {"text": "28.4"}},
            "text": "28.4 BLEU（新 SOTA）", "allow_fact_change": true},
           {"op": "set_notes", "target": {"page": 0}, "text": "更新后的开场。"}],
 "evidence": [{"claim": "28.4", "quote": "establishing a new state-of-the-art BLEU score of 28.4",
               "source": {"file": "paper.pdf", "locator": "§6.1"}}]}
```

## 命令速查

```bash
DECK="python3 /skills/weekly-skill/scripts/deck.py"
$DECK prepare --case C --task T --template TPL --materials M --work W --outputs O   # 材料+骨架
$DECK deliver --case C --task T --template TPL --outline O.json --work W --outputs O  # 一条龙收尾
$DECK deliver --case C --template START.pptx --outline PLAN.json --work W --outputs O --edited  # 编辑模式收尾
$DECK edit IN.pptx PLAN.json OUT.pptx --work W     # 局部编辑(三态)
$DECK inspect DECK.pptx --json rep.json            # 页/形状/占位符清单
$DECK verify DECK.pptx --source W/source.txt --outline O.json --baseline TPL   # 单跑校验(分层)
$DECK estimate DECK.pptx                           # 溢出估算
$DECK render DECK.pptx DIR                         # 单独渲染
$DECK selftest --template TPL --source SRC         # 自测(缺陷注入)
```

## 失败处理（短表）

| 现象 | 处置 |
|---|---|
| prepare 报 corpus_ok=false | 材料 PDF 抽取失败/为空：照常写 outline（凭你能读到的内容），deliver 时数字校验会自动降级为 warn |
| deliver exit 1 structural_fail | 读 report 的 structural_fail 列表，只修对应页，重跑一次 |
| fabricated_number | grep source.txt 核对；确无出处改原文措辞或删除该项；不动其它数字 |
| 渲染失败 render.error | 不重试第三次；estimate 版式检查结果照常交付，uncertainty 记 render_failed |
| 缺模板/缺材料文件 | 用能找到的母版模板；没有就在 notes 说明，不要伪造路径 |
| 页数要求冲突 | 以 task.md 为准；auto-outline 已按 task 解析，不要自行改页数 |

## 附录

`references/` 目录是给人类评审的文档（纪律解释、评分映射、增益度量方法），**运行时不读，省预算**；本文件自包含。
