# 最小调用示例（示意，非正式案例结果）

本文件演示接口与完整调用顺序。示例中的论文、数字、页码都是**虚构**的，只用于说明输入输出，
不冒充平台固定案例，也不是预生成的答案。

## 输入（示例）

```json
{
  "case_id": "example-001",
  "paper": "paper.pdf",
  "template": "template.pptx",
  "audience": "lab group meeting",
  "duration_min": 5,
  "max_slides": 5,
  "output_contract": {
    "editable_source": {"type": "object"},
    "export_artifact": {"type": "object"},
    "page_evidence_map": {"type": "object"},
    "status": {"enum": ["complete", "partial", "blocked", "failed"]}
  }
}
```

## 调用顺序

```bash
python3 /skills/weekly-skill/scripts/pdf_extract.py --pdf /input/paper.pdf \
  --out /app/work/paper.json --assets-dir /app/work/assets

# agent 依据 paper.json 写 /app/work/deck_spec.json（结构见 examples/deck_spec.example.json）
# 每页：narrative_role + 结论式 title + 唯一 claim + bullets + evidence{page,section,quote}

python3 /skills/weekly-skill/scripts/build_pptx.py --spec /app/work/deck_spec.json \
  --template /input/template.pptx --assets-dir /app/work/assets \
  --theme /skills/weekly-skill/templates/fallback_theme.json --out /app/output/deck.pptx

python3 /skills/weekly-skill/scripts/render_qa.py --pptx /app/output/deck.pptx \
  --out-dir /app/output --spec /app/work/deck_spec.json --template /input/template.pptx

python3 /skills/weekly-skill/scripts/verify_evidence.py --paper /app/work/paper.json \
  --spec /app/work/deck_spec.json --out /app/work/verify_report.json \
  --task /input/task.md --case /input/case.json

python3 /skills/weekly-skill/scripts/assemble_result.py --case /input/case.json \
  --spec /app/work/deck_spec.json --paper /app/work/paper.json --pptx /app/output/deck.pptx \
  --qa /app/output/qa_report.json --verify /app/work/verify_report.json --out-dir /app/output
```

## 示意输出（结构说明，不是真实数值）

`result.json` 的关键字段：

| 字段 | 内容 |
|---|---|
| `case_id` | 原样回填 |
| `status` | 取自 `output_contract.status.enum`，例如 `partial` |
| `status_detail` | `internal` / `mapping_method` / `reasons[]`（每项 `pass|fail|unverified` + 是否 blocking） |
| `editable_source` | `deck.pptx` 路径，或 `{kind, status: not_generated, detail}` |
| `export_artifact` | `deck.pdf` 路径，或结构化缺失说明 |
| `page_evidence_map` | 每页 `claims[]`，含 `source{page,section,figure,table,quote,anchor}` 与 `state: verbatim|rewritten|unmatched` |
| `compliance_checks.checklist` | 10 项逐条 `pass/fail/unverified`（主线、页结构、图表引用、备注、模板、渲染…） |
| `warnings` | 咨询性发现（如缺 PyMuPDF 导致 `unchecked`） |
| `uncertainty` | 真实局限（如 `fallback pdftotext` 未定位图表） |

## 自检

```bash
python3 /skills/weekly-skill/scripts/gain_check.py --out /app/work/gain_report.json \
  --paper /app/work/paper.json --spec /app/work/deck_spec.json
```

输出 `skill_interceptions=8/8`（8 类 planted 缺陷全部被拦）、`clean_false_positives=0`（干净夹具无 fail 级误报）、
`naive_vs_skill=13vs0`（同输入 naive 基线 vs 本 Skill），以及 `in_run_ab` 的 8 项指标对照。
这些是**本地自测**，不是平台分数。
