# 论文转学术 PPT（ppt-c7b80f0d）

把真实科研论文转化为逻辑清晰、证据可追溯、符合模板、带讲稿备注、可编辑可渲染复核的学术 PPT 的 Agent Skill。

- 题目页：https://play.bohrium.com/challenge/ppt-c7b80f0d
- 题目定位：Harbor Skill 制作题；平台固定 3 案例，比较「无 Skill」与「加载本 Skill」的结果。
- 本仓库只放**文本资源**（Skill 与脚本）；PPTX/PDF/PNG 由 Skill 在运行时生成。

## 目录

```
SKILL.md              Skill 本体（agent 遵循的流程与质量规则）
SUBMISSION.md         好任务 / 好作品 / 好效果
GITHUB_URL.txt        GitHub 公开作品链接（评审 +5 分用）
scripts/
  pdf_extract.py      论文 PDF -> 结构化 paper.json + 图件裁切 + 块锚点
  build_pptx.py       deck_spec.json + 模板 -> 可编辑 deck.pptx（含备注、mode=edit）
  render_qa.py        LibreOffice 渲染 PDF/PNG + 越界/丢字/字体/模板 fit_audit/gate K
  verify_evidence.py  七道证据硬门（引文/数字/悬空引用/无证据/密度/示意/讲稿复制）
  assemble_result.py  产出 result.json + evidence_map.json
  gain_check.py       增益自证 A/B（8 类缺陷基线 0 vs Skill 8/8）
  pptx_minimal.py     无 python-pptx 时的标准库 OOXML 兜底
  common.py           公共工具（CJK 字体、文本估算、JSON、路径）
schema/
  deck_spec.schema.json
  paper_extract.schema.json
  evidence_map.schema.json
templates/fallback_theme.json   无模板时的 16:9 回退主题
examples/deck_spec.example.json 最小示例（标明为示例）
```

## 本地最小复现（示例）

```bash
# 1) 解析论文
python3 scripts/pdf_extract.py --pdf paper.pdf --out work/paper.json --assets-dir work/assets
# 2) 依 paper.json 写 work/deck_spec.json（参考 examples/deck_spec.example.json）
# 3) 生成 PPTX
python3 scripts/build_pptx.py --spec work/deck_spec.json --template template.pptx \
  --assets-dir work/assets --theme templates/fallback_theme.json --out output/deck.pptx
# 4) 渲染 + QA
python3 scripts/render_qa.py --pptx output/deck.pptx --out-dir output --spec work/deck_spec.json
# 5) 组装
python3 scripts/assemble_result.py --case case.json --spec work/deck_spec.json \
  --paper work/paper.json --pptx output/deck.pptx --qa output/qa_report.json --out-dir output
```

依赖：Python 3.9+、`python-pptx`、`PyMuPDF`（可选，缺则退 `pdftotext`）、`Pillow`；渲染需要 LibreOffice（`soffice`）。

详见 `SKILL.md` 的运行时约定、六阶段流程、质量红线与异常处理表。
