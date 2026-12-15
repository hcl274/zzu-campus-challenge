# 增益度量（measured-gain）：v5 口径与诚实边界

## 度量口径（照 `scripts/gain_check.py` 自述 + result.json 评分面，非本文件另立）

- 脚本：`python3 scripts/gain_check.py`（`--json` 可落盘；输出字段 `official_score: null`）。
- fixture：`fixtures/` 的 synthetic caseA（由 `scripts/make_fixtures.py` 生成，**非官方 3 案例**）。
- baseline：`deterministic-proxy`——把 `fixtures/caseA/materials/paper.txt` 每个非空段落整段
  搬成一页（题目点名的失败模式），**不是真实模型对照**。
- 约束：`constraint_slides = [6, 10]`（来自 `fixtures/caseA/task.md`「页数：6-10 页」）。
- v4 起沿用可测口径（对应 `scripts/gain_check.py` 的 skill 侧输出字段）：
  `slides_over_constraint`、`fabricated_numbers`、`result_contract_preserved`、
  `render_error`、`structural_fails`、`evidence_pages`、`verify_status`；编辑路径另核
  `edit_log`（versions/diffs/preserved_slides/edited_slides）与 `render.status` 三态。
- v5 新增可测口径（对应 `scripts/selftest.py` 新阶段，均为**结构/协议可测指标**）：
  `workorder_detect`（工单 mode + edited_slides 落盘）、`nonblocking_deliver`（deliver exit 0 +
  result.json 合法 + 契约字段双写一致）。
- 本文件只报告**结构可测指标**与「相对朴素代理的结构性差值」，不把结构性差值包装成质量结论。

## v5 度量口径（fixtures 上的目标指标，selftest 7 阶段 + gain_check 可复跑）

| 指标 | v5 口径 | 含义 |
|---|---|---|
| `slides_over_constraint` | **0**（skill 8 页 ∈ [6,10]） | 页序/页容量语法把页数压进约束；proxy 为 17（超上限） |
| `fabricated_numbers` | **0** | result.json checks 里 fail 级 `fabricated_number` 为 0（含 §3.2/[Table 1] 上下文排除后的口径） |
| `result_contract 字段全保留 + 双写` | **true** | result.json 含 case_id + output_contract 原字段名全保留（`result_contract_preserved`），且顶层字段镜像到 `output_contract` 子键 |
| `edit_log 完整` | versions + diffs + preserved/edited 全声明 | 编辑路径 deliver --edited 产出 versions.jsonl 行、diff.json、preserved_slides/edited_slides |
| `render.status` 三态 | ok / pdf_only_no_png / no_renderer | 渲染状态如实；无渲染器诚实降级，不编造渲染证据 |
| `workorder_detect`（v5 新） | mode=edit、edited_slides 非空 | prepare 扫描 `artifacts/slide-workorder.json` → `work/workorder.json` + auto-outline 种子 |
| `nonblocking_deliver`（v5 新） | deliver exit 0、result.json 合法、镜像一致 | 有 structural fail 也照交 `status=partial` 的合法 result.json，契约字段双写成立 |

## 2026-12-15 本地实测（v5 口径复跑，`python3 scripts/gain_check.py` 真实输出，逐字段照抄）

skill 侧（`deck.py prepare → 填充 outline → deliver`，分层校验）：

| 字段 | 值 |
|---|---|
| `slides` | 8 |
| `slides_over_constraint` | 0（8 ∈ [6,10]） |
| `fabricated_numbers` | 0（fail 级 `fabricated_number` 为 0） |
| `result_contract_preserved` | true（case_id + output_contract 字段保留） |
| `render_error` | null |
| `structural_fails` | 0 |
| `evidence_pages` | 8（8 页均带 evidence） |
| `verify_status` | "ok"（deliver_report.status） |

proxy 侧（按段落整段搬运）：

| 字段 | 值 |
|---|---|
| `slides` | 17 |
| `slides_over_constraint` | 17（超出 10 页上限） |
| `fabricated_numbers` | "n/a (代理不产出证据映射)" |
| `render_error` | "n/a" |

## 有区分度的指标

- `slides_over_constraint`：skill **0** vs proxy **17** → 脚本标 `discriminates: true`。
  这是唯一被标记为有区分度的结构指标，含义是「本 skill 按页序/页容量语法取舍内容，把页数压进
  约束」，**不是页面质量结论**。
- `fabricated_numbers`：skill 0，proxy 为 "n/a"（代理没有证据映射产物，无法比较），
  脚本标 `discriminates: false`。它的价值是**证明本 skill 的数字门在 fixture 上通过**，
  不能当作「相对代理的增益」。

## 分层校验与上下文排除的本地记录（防误杀口径）

fixture 合格链 `verify`（`--source paper.txt --outline reference-outline.json`）：
`status=pass`，`fail_count=0`，warn 全部为 `number_not_bound` 类——数字在语料中但未绑定本页
quote。这说明 fail/warn 分层符合设计：真实数字不误杀（fail 0），绑定不完备只提示（warn）
不阻断交付。v4 在此之上加**上下文排除**：`§3.2` 节号与 `[Table 1]` 出处标注是定位符不是
数值主张，不触发 `fabricated_number`，进一步防误杀（详见 `references/claim-evidence-guide.md`）。

## v5 非阻断交付的本地记录（协议可测）

向合格 outline 注入编造数字（"123.45"，全语料无出处）后重跑 deliver（2026-12-15 本地实测）：
deliver **exit 0**，`deliver_report.status="fail"`、`structural_fail=["fabricated_number"]`，
result.json 照常写出且 **`status="partial"`**、`checks` 含 fail 级 `fabricated_number`、
`output_contract` 子键与顶层镜像一致。即：v5 起「fail 级检查」与「交付」解耦——检查结果如实
进报告，交付永不因检查失败而丢失。`scripts/selftest.py` 的 `nonblocking_deliver` 阶段以同样
协议断言该行为。

## 历史版本平台实测（如实记录，不预告）

| 版本 | 记录 | 口径 |
|---|---|---|
| v1 | **75.0** | 平台实测（历史记录，本仓库不含该次评测产物） |
| v2（强纪律版） | **65.6667** | 平台实测：把「未命中语料即 fail」的严格数字门收紧后的官方得分，低于 v1，说明过严的 fail 会误杀正常表述、拉低总分——v3 分层校验的直接动机 |
| v3 | **67.3333** | 平台实测：分层校验 + 一条龙重构后的官方得分，仍低于 v1 |
| v4 | **无官方分数** | 未平台实测：依据公开 83 分作品补齐「评分器主要读 result.json」「执行协议置顶」两项要素（见 SUBMISSION.md） |
| v5（本版） | **无官方分数** | **尚未提交平台**：v5 收益为设计推断（预期），官方分数以平台评测为准，本仓库不写、不预告任何官方分数 |

v4 相对 v3 的改动（result.json 评分面、§0 执行协议置顶、编辑留痕 edit_log、渲染三态、
节号/出处标注上下文排除）依据公开 83 分作品（hehekevin/boerproduct 的 week4-redo worklog 与
SKILL.md）补齐「评分器主要读 result.json」「执行协议置顶」两项关键要素；v5 相对 v4 的改动
（v1 内容哲学回归：去掉 420 字/claim≤40/bullets≤5×40 硬规、恢复通读提炼五维度 + 自写 outline；
工单识别、PDF 图件提取、版面字号阶梯、非阻断交付、契约字段双写）**均为设计推断（预期收益）**，
以本地 selftest/gain_check 记录为准（见下），不构成官方得分证据。

## 未度量 / 不主张（脚本 `not_claimed` 字段 + 本文件口径）

- `页面质量提升`：未度量。质量增益的正式对比由平台「基础 Agent vs 加载 Skill」在 3 个固定案例
  + 白板上裁定，本仓库不自造。
- `返工轮次减少`：未度量。`estimate`/幂等/母版不变量/一条龙编排是降低返工的机制，但未统计真实返工轮次。
- `真实 base-agent 对照`：未做。proxy 是确定性段落搬运，不是平台基础 Agent。
- `官方评分`：`official_score: null`，**v5 尚未提交平台，v5 收益为设计推断（预期），平台实测前
  不宣称任何分数**。

## 旁证（可复跑，非增益数字）

- `python3 scripts/selftest.py`（2026-12-15 本地复跑，exit 0）：**7 阶段**全绿——
  `prepare`(corpus_ok + 骨架落盘)、`write_outline`、`deliver`(build+校验+渲染，structural=0)、
  `result_contract`(case_id + slides[] 内嵌 + deck + evidence_map + render.status 三态 +
  deck.v1.json 快照齐备)、`workorder_detect`(mode=edit + edited_slides 非空)、
  `nonblocking_deliver`(exit 0 + result.json 合法 + 契约双写镜像一致)、
  `defect_injection`("detected 4/4")。
- `scripts/deck.py selftest --template fixtures/template.pptx --source fixtures/caseA/materials/paper.txt`
  注入 4 缺陷（`fabricated_number` / `generic_title` / `source_incomplete` / `page_too_dense`）并
  全部检出，证明 verify 门不是橡皮图章。
- 真实论文双路径实测（非官方案例）：以 [Attention Is All You Need](https://arxiv.org/abs/1706.03762)
  跑生成路径与编辑路径，核对 result.json 评分面（deck/slides[]/evidence_map/render 块）、
  deck.v1.json、evidence_map.json、versions.jsonl、diff.json、edit_log 的 preserved/edited 声明
  与母版哈希不变，均如实产出，不构成官方得分证据。

## 复跑

```bash
cd ppt-6ad93034
python3 scripts/gain_check.py [--fixtures fixtures] [--json gain.json]
python3 scripts/selftest.py  [--fixtures fixtures] [--json selftest-report.json]
```

## 结论口径（PI 审慎）

本度量只证明：在自建 synthetic fixture 上，本 skill 的结构性产出（页数约束、数字可溯源且分层
不误杀、契约字段全保留并双写、模板未违例、无溢出/超容量告警、证据页齐备、verify 通过、
render.status 如实三态、工单识别、非阻断交付）可达标，且相对「按段落整段搬运」的确定性代理
在页数约束上有区分度。v1 75.0 / v2 65.6667 / v3 67.3333 是平台实测、如实记录；v4 与 v5
没有任何官方分数，收益为设计推断（v5 标注为预期），**平台实测前不宣称分数**，
官方分数以平台评测为准。本文件**不**是页面质量、效率或官方得分的证据。
