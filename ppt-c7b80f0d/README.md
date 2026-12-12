# 论文转学术 PPT（ppt-c7b80f0d）

把真实科研论文转化为逻辑清晰、证据可追溯、符合模板、带讲稿备注、可编辑可渲染复核的学术 PPT 的 Agent Skill。

- 题目页：https://play.bohrium.com/challenge/ppt-c7b80f0d
- 题目定位：Harbor Skill 制作题；平台固定 3 案例，比较「无 Skill」与「加载本 Skill」的结果。
- 本仓库只放**文本资源**（Skill 与脚本）；PPTX/PDF/PNG 由 Skill 在运行时生成。

## 目录

```
SKILL.md              Skill 本体（agent 遵循的流程与质量规则）
SUBMISSION.md         好任务 / 好作品 / 好效果
RESEARCH.md           开源调研：可借鉴实现、许可证、优势局限与改进方向
GITHUB_URL.txt        GitHub 公开作品链接（评审 +5 分用）
scripts/
  pdf_extract.py      论文 PDF -> 结构化 paper.json + 图件裁切
  build_pptx.py       deck_spec.json + 模板 -> 可编辑 deck.pptx（含备注）
  render_qa.py        LibreOffice 渲染 PDF/PNG + 结构/越界 QA
  assemble_result.py  产出 result.json + evidence_map.json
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
