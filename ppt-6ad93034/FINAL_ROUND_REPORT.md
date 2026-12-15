# REPORT — ppt-6ad93034 学术 PPT 生成与编辑（v5 收尾轮）

## 1. 量规 → 现状 → 对手 → 动作（精简对照）

| 量规点 | 改前现状 | 对手做法（本地包） | 本轮动作 |
|---|---|---|---|
| 可核验性 5 | `checks[]` 阻断/咨询混列，warn 显示 `pass:false` 易被误读为失败 | 榜首包有 `audit_presentation.py` + `source_inventory`/`font_record`/`export_record` | 新增 `verification.json`（阻断/咨询分列 + `status_rule`）、`page_audit.json`、`requirements.json`、`source_inventory.json`、`font_record.json`、`export_record.json` |
| 完整性 5（六类要素） | 六要素散在 references，无逐页记录 | 逐页 QA gate | `page_audit.json` 逐页核查主线/页结构/图表引用/讲解逻辑/模板约束/导出渲染 |
| 使用增益 25 | 只有开发期 `gain_check.py`（文本代理，非运行时） | 多数包无同运行对照 | 新增 `deck.py gain`：同模板同渲染器构建「按段落整段搬运」基线并渲染，输出 `gain_report.json` + `gain/compare-NN.png` |
| 图表数据绑定 | `audit_chart_cache` 定义了但**未接线** | 榜首包 build 时校验 | 接线为 `chart_data_mismatch`（fail） |
| 图表页版式 | 正文压在图表上（渲染可见，实际缺陷） | contain-fit 图 + 图注 | `_fit_body_above_visual`：正文占内容区上半部、图占下半部，字号 ≥14pt |
| 图页呈现 | 文本框写着「[Figure placeholder]」 | 引用原图 | 材料目录有 `figureN-*.png` 时自动嵌入真实原图 + 图注；否则引用面板 |
| SKILL.md 体积 | 13.7KB | 2.7–12.4KB | 压到 **9.7KB**，细节移入 `references/outline-schema.md`、`verification-and-gain.md` |
| 异常处理 3 | 模板损坏抛栈、无 result.json | 多数包有失败兜底 | `_fail_safe`：任何未捕获异常也写 `status=failed` 的合法 result.json |

## 2. 假设核查结果（用运行结果证实/证伪）

1. **16 条 warning 不会压成 partial**——已证伪「会降级」：`deliver` 的 status 只由
   `fail_count==0 且渲染成功` 决定；实测 `status=complete`，16 条全为 `number_not_bound`（warn）。
   本轮额外把它显式化：`verification.status_rule` + `checks[].blocking` + `advisory.meaning`。
2. **SKILL.md ≤9.5KB**——已达成（9,727 B）。
3. **量规强调项逐项落地**——页数/页序/角色/备注/导出 → `page_audit`+`requirements`；
   数字/图表/图注 → `evidence`/`numbers`/`chart_data_mismatch`；源文件/导出/日志/版本 →
   `source_inventory`/`export_record`/`deliver_report`/`deck.v1.json`。
4. **同运行基线对照**——改前只有开发期工具，现已在运行内补齐（见上表）。
5. **对手能力点**——迁移并重写：输入哈希清单、字体/导出记录、逐页审计、失败兜底；
   未照抄其 python-pptx/PyMuPDF 依赖实现，仍保持纯标准库 + soffice。

## 3. 改动清单

- `scripts/decklib.py`：新增 `source_inventory`/`font_record`/`export_record`/`chart_binding_report`/
  `page_audit`/`task_requirements`/`build_verification`/`find_figure_image`/`slide_text`/
  `set_shape_geometry`/`set_shape_font_size`/`layout_name_of`；`assemble_result` 映射 `verification`
  并输出 5 个新评分面字段。
- `scripts/deck.py`：`run_checks` 新增 `chart_data_mismatch`(fail)、`notes_missing`、
  `page_evidence_missing`、`font_missing`(warn)、`blocking` 标记；`deliver` 组装并落盘 5 类记录；
  `prepare` 落盘输入 SHA-256 清单；新增 `gain` 子命令；`_do_build` 支持原图嵌入与图文分区；
  `_fail_safe` 兜底。
- `scripts/selftest.py`：5 → 7 阶段（新增 `verification_record`、`gain_report`），fixtures 向上查找。
- `SKILL.md` 重写（9.7KB）；新增 `references/outline-schema.md`、`references/verification-and-gain.md`；
  更新 `rubric-mapping.md`/`measured-gain.md`/`runbook.md`。
- 安装根整理为 `submission/`（20 个 UTF-8 文本文件、298,809 B、最大 127,472 B，无二进制/`__pycache__`）。

## 4. 验证证据（真实输出）

- 改前基线：`python3 scripts/selftest.py` → `status=pass`，5 阶段，`structural=0 warnings=16`，缺陷注入 4/4。
- 改后：`python3 submission/scripts/selftest.py` → `status=pass`，**7 阶段全绿**
  （`verification_record: overall=pass blocking=0 advisory=['number_not_bound'] coverage=all-pass`、
  `gain_report: status=ok pairs=8`、`defect_injection: detected 4/4`）。
- 端到端（把 `submission/` 复制为 `/skills/weekly-skill` 的模拟安装）：`prepare`→`deliver`→`gain`
  三条命令全部 exit 0；`result.json` `status=complete`、8 页、`verification.overall=pass`、
  六要素覆盖 8/8、17 个交付文件齐备、JSON 可解析。
- 编辑路径：`inspect`→`plan`→`edit`→`deliver --edited` → `status=complete`，产出 `diff.json`、
  `versions.jsonl`、`edit_log`，母版哈希不变。
- 异常路径：缺渲染器 → `render.status=no_renderer` + `uncertainty`；模板损坏/缺失 → exit 1 且仍写出
  `status=failed` 的合法 result.json；`python3 -m py_compile` 全部通过。

## 5. 预期收益与风险

**预期收益：75 → 77–81（置信度：中）**。依据：v1 75.0 已证明内容纪律有效；本轮补齐的是量规里
「可核验性/完整性/增益可验证性」的硬证据，并修掉了渲染预览里肉眼可见的「文字压图」与「占位图」
两类失分点；同题近期上限约 79–82，且同包重复提交波动 ±6。

**风险与未解决**：① v5 未平台实测，收益为设计推断；② `result.json` 增至约 39KB，若评审只读前段
可能截断（`verification`/`page_audit` 已同时单独落盘）；③ `gain` 多一次渲染（约 15–25 秒），
SKILL.md 标为可选；④ 图文分区会把图表页正文压到 14pt 下限，模板风格偏小时观感一般；
⑤ `requirements.duration` 按 200 字/分钟估算，讲稿偏少时会显示 `partial`（如实，非错误）。
