# 异常与诚实降级（failure modes）

任何异常都要**分开记录**，不合并、不掩盖、不假装完成。result.json 用 `status` + `uncertainty` +
`exceptions` 表达，`partial` 必须写明「哪些页完成、哪些未完成、为什么」。

| 情况 | 处置 |
|---|---|
| 论文缺图 / 图是不可取数的位图 | `figure` 占位 `cite-original` + `uncertainty` 条目；绝不重绘、绝不猜 |
| 表格值不清 / 两处矛盾 | 抄写可辨认部分，无法辨认的格写 `?`，在 `uncertainty` 标注；不插值 |
| 模板槽位/版式装不下内容 | 用最空的版式，保母版与尺寸，notes 说明偏差；绝不改母版 |
| 页数超限 | 移到 Backup、压缩动机/方法；不把正文字号缩到 14pt 以下 |
| 字体缺失 | deck 引用 Calibri + 微软雅黑(CJK)；替换是渲染器行为，记录到 verify/notes；`fc-list :lang=zh` 查可用 |
| 起始稿无 notes/证据 | 用 set_notes / 证据页脚补上，log 记为「新增」，不假装原就有 |
| soffice 缺失 / 导出失败 | render.json 记 `renderer: missing` 或 `error`，result status `partial`，写明限制 |
| 编辑指令有歧义 | 拒绝/标记，把解释写进 op reason；`replace_text` 不唯一匹配即拒绝 |
| 某步失败 | 先写已完成的产物 + `status: partial` 的 result.json（注明边界），再尝试补救 |
| 扫描版 PDF 无文本层 | 有 OCR 则 OCR；否则 `partial` 并列出不可读的页；不凭标签重构内容 |

## v3 交付路径的失败语义（与 SKILL.md 失败处理短表一致）

- **deliver exit 1（structural_fail）**：读 `deliver_report.json` 的 `structural_fail` 列表，
  **只修对应页，重跑最多一次**；修不好就带 partial + uncertainty 交付，不要重头再来。
- **`fabricated_number`（fail）**：先 `grep` `work/source.txt` 核对。PDF 抽取不完整不算「无出处」；
  确无出处才改（换成原文精确措辞、或删掉该项），**不要动其它正确数字**。
- **数字类 warn（`rounded_number`/`number_not_bound`/`number_unverifiable`）**：不要求修复、不删数字；
  有把握就顺手给该页 evidence 补一句 quote。
- **渲染失败 `render.error`**：不重试第三次；`estimate` 版式检查结果照常交付，uncertainty 记
  `render_failed`（`fallback: estimate-only`），result 里 pdf/png 为 null 并在 exceptions 披露。
- **`prepare` 报 `corpus_ok=false`（材料 PDF 抽取失败/为空）**：照常写 outline（凭你能读到的内容），
  deliver 时数字校验自动降级为 warn（`number_unverifiable`），不会产生 `fabricated` fail。
- **预算熔断**：已用 ≥40 次请求或 ≥700 秒 → 立即对当前 outline 跑 deliver 并结束；partial 是有效交付。

## 状态机的诚实语义

- `success`：全部完成且 deliver 分层校验通过（fail 0）。
- `partial`：有 fail 未清零或渲染失败；`notes`/`uncertainty` 指明边界与缺失项。
- `failed`：无法交付核心产物；写明失败原因，保留已产出的中间物。
- 渲染三态：`ok`（soffice 成功）/ `degraded`（无渲染器，诚实说明未做真实渲染检查）/ `failed`。
  绝不把「未渲染」标记为「已渲染」。

## 与工具的关系

- `build`/`edit` 的 report 已含 `warnings`、`estimate_overflow`、`page_capacity`、`claim_titles`；
  收尾前逐条核销 warnings，无法核销的写进 result.json 的 `uncertainty`。
- `deliver` 返回非 0 时，不要直接交 `success`——要么按失败语义修一轮重跑，要么如实降为
  `partial` 并写明原因。
