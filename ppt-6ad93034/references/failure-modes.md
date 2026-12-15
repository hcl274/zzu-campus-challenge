# 异常与诚实降级（failure modes）

任何异常都要**分开记录**，不合并、不掩盖、不假装完成。result.json 用 `status` + `uncertainty` +
`exceptions` 表达，`partial` 必须写明「哪些页完成、哪些未完成、为什么」。

| 情况 | 处置 |
|---|---|
| 论文缺图 / 图是不可取数的位图 | `figure` 占位 `cite-original` + `uncertainty` 条目；绝不重绘、绝不猜 |
| 表格值不清 / 两处矛盾 | 抄写可辨认部分，无法辨认的格写 `?`，在 `uncertainty` 标注；不插值 |
| 模板槽位/版式装不下内容 | 用最空的版式，保母版与尺寸，notes 说明偏差；绝不改母版 |
| 页数超限 | 移到 Backup、压缩动机/方法；v5 起 build 自动按字号阶梯（标题/正文 28/18→12/10pt）收缩，缩到底仍溢出只 warn「建议删内容」，不再硬塞 |
| 字体缺失 | deck 引用 Calibri + 微软雅黑(CJK)；替换是渲染器行为，记录到 verify/notes；`fc-list :lang=zh` 查可用 |
| 起始稿无 notes/证据 | 用 set_notes / 证据页脚补上，log 记为「新增」，不假装原就有 |
| soffice 缺失 / 导出失败 | render.json 记 `renderer: missing` 或 `error`，result status `partial`，写明限制 |
| 编辑指令有歧义 | 拒绝/标记，把解释写进 op reason；`replace_text` 不唯一匹配即拒绝 |
| 某步失败 | 先写已完成的产物 + `status: partial` 的 result.json（注明边界），再尝试补救 |
| 扫描版 PDF 无文本层 | 有 OCR 则 OCR；否则 `partial` 并列出不可读的页；不凭标签重构内容 |

## v5 交付路径的失败语义（非阻断，与 SKILL.md 失败处理短表一致）

- **deliver 永远 exit 0（非阻断交付）**：有 structural fail 也照交合法 result.json
  （`status=partial`），fail 列表进 `deliver_report.json` 的 `structural_fail` 与 result.json 的
  `checks`。**v5 删除了「exit 1 → 修对应页重跑」的模型修复循环**——修复循环吃预算且易误伤内容；
  `structural_fail` 只作为下一轮迭代的提示。独立 `verify` 子命令仍 exit 1，供开发期自检。
- **`fabricated_number`（fail 级）**：先 `grep` `work/source.txt` 核对。PDF 抽取不完整不算「无出处」；
  确无出处才在下一轮改（换成原文精确措辞、或删掉该项），**不要动其它正确数字**。
- **数字类 warn（`rounded_number`/`number_not_bound`/`number_unverifiable`）**：不要求修复、不删数字；
  有把握就顺手给该页 evidence 补一句 quote。
- **渲染失败 `render.error`**：不重试第三次；`estimate` 版式检查结果照常交付，uncertainty 记
  `render_failed`（`fallback: estimate-only`），result 里 pdf/png 为 null 并在 exceptions 披露。
- **`prepare` 报 `corpus_ok=false`（材料 PDF 抽取失败/为空）**：照常写 outline（凭你能读到的内容），
  deliver 时数字校验自动降级为 warn（`number_unverifiable`），不会产生 `fabricated` fail。
- **预算熔断**：已用 ≥48 次请求或 ≥700 秒 → 立即对当前 outline 跑 deliver 并结束；partial 是有效交付。

## 状态机的诚实语义

- `complete`：交付齐备且 deliver 分层检查 fail 0、渲染 ok。
- `partial`：有 fail 级检查未清零或渲染失败；`notes`/`uncertainty` 指明边界与缺失项——v5 起这是
  deliver 在 structural fail 下的正常出口，不是异常。
- `failed`：无法交付核心产物；写明失败原因，保留已产出的中间物。
- 渲染三态（result.json `render.status`）：`ok`（PDF+PNG 齐）/ `pdf_only_no_png` / `no_renderer`。
  绝不把「未渲染」标记为「已渲染」。

## 与工具的关系

- `build`/`edit` 的 report 已含 `warnings`、`estimate_overflow`、`page_capacity`、`claim_titles`；
  收尾前逐条核销 warnings，无法核销的写进 result.json 的 `uncertainty`。
- `deliver` 返回 0 不代表「全绿」——先读 `deliver_report.json` 的 `structural_fail` 再决定要不要
  修一轮；修或不修，result.json 都是合法交付。独立 `verify` 非 0 时不要直接标 `complete`，
  要么修对应页重跑，要么如实标 `partial` 并写明原因。
