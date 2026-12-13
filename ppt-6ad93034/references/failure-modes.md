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

## 状态机的诚实语义

- `success`：全部完成且 verify 通过。
- `partial`：部分完成；`notes`/`uncertainty` 指明边界与缺失项。
- `failed`：无法交付核心产物；写明失败原因，保留已产出的中间物。
- 渲染三态：`ok`（soffice 成功）/ `degraded`（无渲染器，诚实说明未做真实渲染检查）/ `failed`。
  绝不把「未渲染」标记为「已渲染」。

## 与工具的关系

- `build`/`edit` 的 report 已含 `warnings`、`estimate_overflow`、`page_capacity`、`claim_titles`；
  收尾前逐条核销 warnings，无法核销的写进 result.json 的 `uncertainty`。
- `verify` 返回非 0 时，不要直接交 `success`——要么修复重跑，要么如实降为 `partial` 并写明原因。
