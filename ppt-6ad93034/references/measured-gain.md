# 增益度量（measured-gain）：真实输出与诚实边界

## 度量口径（照 `scripts/gain_check.py` 自述，非本文件另立）

- 脚本：`python3 scripts/gain_check.py`（`--json` 可落盘；输出字段 `official_score: null`）。
- fixture：`fixtures/` 的 synthetic caseA（由 `scripts/make_fixtures.py` 生成，**非官方 3 案例**）。
- baseline：`deterministic-proxy`——把 `fixtures/caseA/materials/paper.txt` 每个非空段落整段
  搬成一页（题目点名的失败模式），**不是真实模型对照**。
- 约束：`constraint_slides = [6, 10]`（来自 `fixtures/caseA/task.md`「页数：6-10 页」）。
- 本文件只报告**结构可测指标**与「相对朴素代理的结构性差值」（如 `slides_over_constraint`、
  `fabricated_number`），不把结构性差值包装成质量结论。

## 2026-12-13 本地实测（`python3 scripts/gain_check.py` 真实输出，逐字段照抄）

skill 侧（`deck.py build` + `deck.py verify --source --outline`，v3 分层校验）：

| 字段 | 值 |
|---|---|
| `slides` | 8 |
| `slides_over_constraint` | 0（8 ∈ [6,10]） |
| `numbers_failing_traceability` | 0（v3 分层后 fixture 上 fail 级 `fabricated_number` 为 0） |
| `template_violations` | 0 |
| `overflow_warnings` | 0（`estimate_overflow` 为空） |
| `page_too_dense` | 0（`page_capacity` 为空） |
| `evidence_pages` | 8（8 页 add_slide 均带 evidence） |
| `verify_status` | "pass" |

proxy 侧（按段落整段搬运）：

| 字段 | 值 |
|---|---|
| `slides` | 17 |
| `slides_over_constraint` | 17（超出 10 页上限） |
| `numbers_failing_traceability` | "n/a (代理不产出证据映射)" |
| `template_violations` | "n/a (代理不走模板)" |

## 有区分度的指标

- `slides_over_constraint`：skill **0** vs proxy **17** → 脚本标 `discriminates: true`。
  这是唯一被标记为有区分度的结构指标，含义是「本 skill 按页序/页容量语法取舍内容，把页数压进
  约束」，**不是页面质量结论**。
- `numbers_failing_traceability`：skill 0，proxy 为 "n/a"（代理没有证据映射产物，无法比较），
  脚本标 `discriminates: false`。它的价值是**证明本 skill 的数字门在 fixture 上通过**，
  不能当作「相对代理的增益」。

## v3 分层校验的本地记录（防误杀口径）

fixture 合格链 `verify`（2026-12-13 本地，`--source paper.txt --outline reference-outline.json`）：
`status=pass`，`fail_count=0`，`warn_count=32`（全部为 `number_not_bound`——数字在语料中但未绑定
本页 quote）。这说明 v3 的 fail/warn 分层符合设计：真实数字不误杀（fail 0），绑定不完备只提示
（warn 32）不阻断交付。

## 历史版本平台实测（如实记录，不预告）

| 版本 | 记录 | 口径 |
|---|---|---|
| v1 | 75.0 | 平台实测（历史记录，本仓库不含该次评测产物） |
| v2（强纪律版） | **65.67** | **上一版平台实测**：把「未命中语料即 fail」的严格数字门收紧后的官方得分，低于 v1，说明过严的 fail 会误杀正常表述、拉低总分——v3 分层校验的直接动机 |
| v3（本版） | 无官方分数 | **官方分数以平台评测为准，本仓库不预告、不预估** |

v3 相对 v2 的改进（数字门从「全 fail」改为 fail/warn 分层防误杀、prepare/deliver 一条龙省预算、
契约语义映射、预算熔断）**以本地 selftest/gain_check 记录为准**（见下），不构成官方得分证据。

## 未度量 / 不主张（脚本 `not_claimed` 字段 + 本文件口径）

- `页面质量提升`：未度量。质量增益的正式对比由平台「基础 Agent vs 加载 Skill」在 3 个固定案例
  + 白板上裁定，本仓库不自造。
- `返工轮次减少`：未度量。`estimate`/幂等/母版不变量/一条龙编排是降低返工的机制，但未统计真实返工轮次。
- `真实 base-agent 对照`：未做。proxy 是确定性段落搬运，不是平台基础 Agent。
- `官方评分`：`official_score: null`，v3 的官方分数以平台为准，本仓库不写、不预告任何官方分数。

## 旁证（可复跑，非增益数字）

- `python3 scripts/selftest.py`（2026-12-13 本地）：`status: "pass"`，4 阶段全绿——
  `build_good`(ok)、`verify_good`(ok)、`render_good`(ok)、`defect_injection`(ok, "detected 4/4")；
  退出码 0。
- `scripts/deck.py selftest --template fixtures/template.pptx --source fixtures/caseA/materials/paper.txt`
  注入 4 缺陷（`fabricated_number` / `generic_title` / `source_incomplete` / `page_too_dense`）并
  全部检出，证明 verify 门不是橡皮图章。

## 复跑

```bash
cd ppt-6ad93034
python3 scripts/gain_check.py [--fixtures fixtures] [--json gain.json]
python3 scripts/selftest.py  [--fixtures fixtures] [--json selftest-report.json]
```

## 结论口径（PI 审慎）

本度量只证明：在自建 synthetic fixture 上，本 skill 的结构性产出（页数约束、数字可溯源且分层
不误杀、模板未违例、无溢出/超容量告警、证据页齐备、verify 通过）可达标，且相对「按段落整段搬运」的
确定性代理在页数约束上有区分度。v2 的 65.67 是上一版平台实测、如实记录；v3 没有任何官方分数，
官方分数以平台评测为准。本文件**不**是页面质量、效率或官方得分的证据。
