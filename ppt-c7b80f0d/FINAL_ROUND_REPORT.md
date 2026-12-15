# REPORT — ppt-c7b80f0d 论文转学术 PPT

## 一、对照与动作

| 量规点 | 原状 | 对手 | 动作 |
|---|---|---|---|
| 完成态/可核验 | 任一 qa issue 即 partial（含咨询项），verify 不参与 | 先写 partial 骨架 + 逐项 checks | 新增 `status_policy.py`：分级判定 + 契约枚举映射 + 10 项 checklist |
| 主线必需页 | 无检查 | `MISSING_ROLE` / claim_chain | `narrative_coverage` + `missing_role` 闸门 |
| 同输入基线 | 仅合成种植 | 多数无 | `gain_check` 增 in-run A/B + 并排图 |
| SKILL 长度 | 14.6KB | 3–12KB | 压到 8.97KB，细节入 4 个 references |
| 引用核验 | 索引缺失即判悬空 | 页文本复核 | 页文本兜底 `refs_text_verified` |

## 二、改动

1. **状态模型**：`classify()` 只看证据（论文可读 / PPTX 存在且完整 / PDF 渲染 / 契约全映射 / verify 无 fail / qa 无 fail / checklist 无 fail）；`map_status()` 把内部 `complete/partial/blocked/failed` 映射到契约枚举（同义词→分级回退，不夸大），`status_detail` 记录理由。**停在 partial 的全部条件**即上述任一 fail 或 unverified；`review` 级只进 `warnings`。
2. **组装**：两遍契约探测（未映射字段阻断 complete）；产物存在性校验；新增 `pacing_table`/`qa_pack`/`sources`；输出 `warnings`/`uncertainty`/`narrative_coverage`/`checklist`。
3. **核验**：新增主线角色、空页、通用标题、图覆盖闸门；数字门区分「不在引文但在引用页」(review) 与「无据」(fail)；题面要求多关键词、不可判定降 review。
4. **渲染**：issue 标 severity 与 fail/review 计数；soffice 私有 profile 重试。
5. **结构**：`submission/` 为安装根（24 个文本文件，272KB）；schema 增 `narrative_role`；测试留题目录 `tests/`。

## 三、验证（真实输出）

- 基线：e2e rc=0 但 `status=partial`（qa 2 条 unchecked、verify 7 fail 含 4 条误判）；gain 8/8、0 误报、naive 5 vs 0。
- 改后：`PY_COMPILE OK (11)`；e2e `status=complete`、10/10 checklist、`locator_rate=1.0`、7 张预览、`unmapped=[]`，连跑 3 次一致。
- `test_status_policy.py` 23 项断言全 PASS；`run_edit_mode.py` PASS（`mapping_ok`、`untouched_verified`、无 token 丢失、fail=0）。
- gain：8/8 拦截、0 fail 级误报、naive 13 vs 0；in-run A/B 8/8 指标更优（证据覆盖 0→1.0、角色 3→6、fail 16→0）。
- 降级：无渲染器→partial；加密论文→blocked；枚举 `success/…/cannot_determine`→success；未知契约字段→partial。

## 四、预期收益

**+2 ~ +8 分，置信度约 0.6**：状态诚实性对应完成度/可核验性，主线闸门对应量规明列项，同输入基线补增益可验证性，SKILL 瘦身符合高分包共性。主要下行风险是官方环境缺 soffice 时只能到 partial。

## 五、风险

未跑官方 3 案例（区间为方法推断）；主线角色靠正文关键词推导，综述类可能误判（可用 `omitted_sections` 声明）；枚举缺 partial 词时会映射到非成功值；in-run naive 是合成代理，非平台白板；图表裁切/表格结构化/像素级遮挡仍为已知局限。
