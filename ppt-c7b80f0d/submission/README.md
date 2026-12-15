# 论文转学术 PPT（ppt-c7b80f0d）

把一篇真实科研论文变成「能讲、能核、能改」的学术 PPT 的 Agent Skill：抽取论文主线 → 规划一页一主张 → 为每页绑定论文页码/章节/图表/逐字引文 → 在给定模板内生成原生可编辑 PPTX 与讲稿备注 → 真实渲染 PDF/PNG 复核版面 → 产出 `result.json` 与页级证据映射。

- 题目：Harbor Skill 创作题 `ppt-c7b80f0d`（平台固定 3 案例，比较「不加载 Skill」与「加载本 Skill」）。
- 本目录（`submission/`）就是**安装根**：平台把它装到 `/skills/weekly-skill`，`SKILL.md` 在顶层。
- 提交包只含 UTF-8 文本资源；PPTX/PDF/PNG 由脚本在运行时生成。

## 快速开始（一条命令链）

```bash
# 0) 解析论文（PyMuPDF 缺则自动退 pdftotext）
python3 /skills/weekly-skill/scripts/pdf_extract.py --pdf /input/paper.pdf \
  --out /app/work/paper.json --assets-dir /app/work/assets
# 1) agent 写 /app/work/deck_spec.json（字段见 references/workflow.md，示例见 examples/）
# 2) 生成可编辑 PPTX
python3 /skills/weekly-skill/scripts/build_pptx.py --spec /app/work/deck_spec.json \
  --template /input/template.pptx --assets-dir /app/work/assets \
  --theme /skills/weekly-skill/templates/fallback_theme.json --out /app/output/deck.pptx
# 3) 渲染 + 版面 QA
python3 /skills/weekly-skill/scripts/render_qa.py --pptx /app/output/deck.pptx \
  --out-dir /app/output --spec /app/work/deck_spec.json --template /input/template.pptx
# 4) 逐页证据核验（含主线角色、题面要求、起始稿 token 保全）
python3 /skills/weekly-skill/scripts/verify_evidence.py --paper /app/work/paper.json \
  --spec /app/work/deck_spec.json --out /app/work/verify_report.json \
  --task /input/task.md --case /input/case.json
# 5) 同输入增益对照（可选但建议）
python3 /skills/weekly-skill/scripts/gain_check.py --out /app/work/gain_report.json \
  --paper /app/work/paper.json --spec /app/work/deck_spec.json
# 6) 组装交付
python3 /skills/weekly-skill/scripts/assemble_result.py --case /input/case.json \
  --spec /app/work/deck_spec.json --paper /app/work/paper.json --pptx /app/output/deck.pptx \
  --qa /app/output/qa_report.json --verify /app/work/verify_report.json \
  --build /app/work/deck.build.json --gain /app/work/gain_report.json --out-dir /app/output
```

## 输入 / 输出

| 项 | 内容 |
|---|---|
| 输入 | `/input/case.json`（`case_id`、论文/模板/起始 deck 路径、听众、时长、页数上限、`output_contract`）、`/input/task.md`、论文 PDF、模板 PPTX（或起始 deck） |
| 输出 | `/app/output/deck.pptx`（原生可编辑）、`deck.pdf`、`preview_p*.png`、`contact_sheet.png`、`evidence_map.json`、`content_map.json`、`qa_report.json`、`render_and_version_log.json`、`result.json` |

## 目录

```
SKILL.md                       Skill 本体（工作流 / 质量约束 / 校验 / 失败模式）
README.md                      本文件：快速上手、输入输出、依赖与回退
SUBMISSION.md                  好任务 / 好作品 / 好效果 + 量规→证据索引
GITHUB_URL.txt                 公开作品链接
references/
  workflow.md                  各阶段细节、deck_spec 字段、编辑模式、时间预算
  quality-gates.md             每个闸门查什么、fail/review 判定、怎么修
  status-and-contract.md       状态判定、枚举映射、契约回填、warnings vs uncertainty
  failures.md                  异常矩阵、依赖回退、预算熔断、已知局限
scripts/
  pdf_extract.py               论文 -> paper.json（逐页文本/章节/图表编号/块锚点/裁图）
  inspect_deck.py              起始 deck 逐页速览（edit 模式前必看）
  build_pptx.py                deck_spec + 模板 -> 可编辑 deck.pptx（含 edit 原位改写）
  pptx_minimal.py              无 python-pptx 时的标准库 OOXML 兜底
  render_qa.py                 WPS/LibreOffice 渲染 + 越界/丢字/字体/模板 fit_audit
  verify_evidence.py           证据与结构闸门（含主线角色、题面要求、起始稿保全）
  gain_check.py                增益自证（8 类缺陷种植 + 同输入 naive 基线 A/B）
  assemble_result.py           组装 result.json / evidence_map / content_map / 渲染记录
  status_policy.py             状态判定与契约枚举映射
  common.py                    公共工具（CJK 字体、断行禁则、文本估算、JSON）
schema/
  deck_spec.schema.json        页级规划 schema（含 narrative_role）
  paper_extract.schema.json    paper.json schema
  evidence_map.schema.json     页级证据映射 schema
templates/fallback_theme.json  无模板时的 16:9 回退主题
examples/deck_spec.example.json 最小示例（明确标注为示例，不是案例答案）
```

## 依赖与回退

| 能力 | 首选 | 回退 |
|---|---|---|
| PDF 文本/图注/块锚点 | PyMuPDF | `pdftotext -layout` + `pdftoppm` |
| PPTX 生成 | python-pptx | 标准库 OOXML（`pptx_minimal.py`） |
| PPTX → PDF | WPS `kwpsconvert` | LibreOffice `soffice --headless` |
| PDF → PNG | PyMuPDF | `pdftoppm` |
| 中文字体 | 模板主题字体 | Noto Sans CJK（`fc-match`） |

不新增运行时硬依赖：缺库只降级（`rendered=false`、`unchecked`、`stdlib-fallback`），不会崩溃，且任何路径都会留下 `result.json`。

## 状态语义

`result.json.status` 取自 case 的 `output_contract` 枚举（脚本自动映射）。只有「契约字段齐全 + 关键校验（fail 级）通过 + PPTX/PDF/PNG 存在且可打开」才是完成态；咨询性发现（`review` 级、字体替换、缺库未检查）只进 `warnings`，不降级。详见 `references/status-and-contract.md`。

## 本地回归（开发用）

```bash
python3 tests/make_synthetic_case.py --out /tmp/syn-case   # 合成论文/模板/case（非官方案例）
python3 tests/run_e2e.py --skill . --case /tmp/syn-case    # 端到端全链路
python3 scripts/gain_check.py --out /tmp/gain.json          # 缺陷种植 + naive A/B 自检
```

`tests/` 不在提交包内。
