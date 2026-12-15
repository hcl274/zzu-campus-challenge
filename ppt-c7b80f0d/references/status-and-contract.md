# 状态判定与契约回填（`status_policy.py`）

## 1. 内部状态怎么定

`classify()` 只看证据，不看措辞。按顺序判定：

| 内部状态 | 条件 |
|---|---|
| `blocked` | 论文不可读（`encrypted`/`unparseable`/`no_parser`/扫描件无 OCR）且没有产出 deck |
| `failed` | 没有可用的 `deck.pptx`（构建失败/材料缺失但非论文不可读） |
| `complete` | `deck.pptx` 存在且可打开 **且** PDF/PNG 真实渲染 **且** 契约字段全回填 **且** `verify_report.fail_count == 0` **且** `qa_report.fail_count == 0` **且** checklist 无 `fail` |
| `partial` | 其余情况（例如无渲染器、仍有 fail 级问题、核验未跑） |

**咨询性发现不降级**：`severity=review` 的问题、`font_substitutions`、`unchecked`（缺库导致未检查）、`text_to_review`、`layout_fraction_low` 等只进 `warnings`。它们说明「还能更好」，不说明「没完成」。

`result.json` 里同时给出：

- `status`：最终对外值（契约枚举里的值）
- `status_detail`：`internal`（内部判定）、`contract_enum`、`mapping_method`、`mapping_note`、`reasons[]`（每个检查的 `pass|fail|unverified` + 是否 blocking）
- `warnings[]`：咨询性发现
- `uncertainty[]`：真实局限、未核验项、论文解析降级、`review` 级证据问题

## 2. 枚举映射规则

`output_contract` 可能用不同词汇声明 `status`。映射顺序：

1. **同义词匹配**：`complete→{complete, completed, success, succeeded, done, ok, passed, finished, ready, delivered}`、`partial→{partial, incomplete, in_progress, degraded, draft}`、`blocked→{blocked, cannot_determine, undetermined, input_blocked, unavailable, skipped}`、`failed→{failed, failure, error, crashed, invalid, aborted}`。匹配前做归一（小写、去非字母数字），所以 `In Progress`/`in-progress`/`in_progress` 等价。
2. **分级回退**：若枚举里没有对应词，取「不超过真实完成度」的**最高档**值（例如枚举只有 `success/failed`，而内部是 `partial` → 报 `failed`，并在 `mapping_note` 说明；绝不把 partial 报成 success）。
3. **无枚举**：直接用内部状态词（`complete`/`partial`/`blocked`/`failed`）。

契约 `status` 的常见形态都被识别：字段映射 `{"status": {...}}`、JSON-Schema `properties.status.enum`、`fields: [{name: "status", enum: [...]}]`、裸数组。

## 3. 契约字段回填

`contract_field_names()` 支持四种形态：字段映射、`properties`、`fields`（对象或数组）、裸名称数组。随后按语义匹配填充：

| 契约字段名含 | 填入 |
|---|---|
| `case_id` | 原样 `case_id` |
| `status` | 映射后的状态 |
| `render_and_version_log` / `version_log` / `render_record` | 渲染与版本记录（内联） |
| `slide_outline` / `outline` / `deck_plan` | `deck_spec.json` 全文（内联） |
| `page_evidence_map` / `evidence_map` / `evidence` | 页级证据映射（内联） |
| `content_map` | 逐页内容映射 |
| `compliance` / `check` / `qa` | 检查清单 + 闸门 + 哈希 |
| `exception` / `error` / `issue` / `uncertain` / `warning` | 局限与异常（结构化，非空串） |
| `editable` / `source` / `pptx` / `deck` / `presentation` / `slides` | 可编辑源文件记录 |
| `export` / `render` / `pdf` | 导出件记录 |

未匹配字段**不会**被丢弃：填入结构化的 `{"kind": "unknown_field", ...}` 并列进 `output_contract_unmapped`，状态因此不高于 `partial`（避免「看起来齐全、实际漏字段」）。

## 4. `result.json` 还包含什么

- `sources`：论文 `source`（路径/文件名/页数）与模板路径
- `change_log`：`deck_spec.meta.change_log`
- `artifacts`：`deck_pptx`、`deck_pdf`、`evidence_map`、`content_map`、`render_and_version_log`、`deck_spec`、`qa_report`、`previews[]`
- `compliance_checks.hashes`：`deck_spec` / `deck_pptx` / `deck_pdf` / `verify_report` 的 sha256，证明「计划 = 成品 = 导出」
- `compliance_checks.gain_evidence`：`gain_report.json`（若提供），含同输入 naive 基线对照

## 5. 写 `result.json` 的纪律

1. 骨架先行：第一步就写 `case_id` + 全部契约字段 + `status=partial`。
2. 只由 `assemble_result.py` 覆盖最终值；不要手改 `status`。
3. 缺失产物用结构化对象表示（`{"kind": "pptx", "status": "not_generated", "detail": ...}`），**绝不**用 `""` 或 `null` 冒充。
4. `uncertainty` 与 `warnings` 分开：前者是真实限制，后者是可改进项。
5. `partial` 必须能指出「差哪一项」——`status_detail.reasons` 里 `blocking: true` 的就是。
