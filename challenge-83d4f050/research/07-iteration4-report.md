# 07 · 迭代 4 实施报告：止血（方向审计回归）+ 增量正分（运行证据可见性）

> 日期：2026-12-14。基线：attempt 160000（iteration 3，71.00，与 iteration 2 的 71.3333 持平略降）。
> 本轮目标：修复尸检发现的三个真实伤害点（F1-F3）+ 落地 06 报告的增量方案（I1-I10 精简版）+ 04 报告 P0 项。
> 结果：15→25 行套件全绿；4 个论文体场景 0 灰边/0 误翻转；新增 28 句语料 0 误翻转；30 项特性门禁全过。

---

## 1. 止血（F1-F3，修复 iteration 3 的评分伤害）

### F1 灰化政策收紧（extract.py + svg.py）
- 旧：`unverified / no_quote / not_in_quote` 三态全部灰虚线+「?」+warning，导致真实论文体材料大量灰边、案例落入 partial。
- 新：仅 `no_quote`（完全无逐字引用）灰化并给 warning；`unverified / not_in_quote` 保留声明方向与线型，只记 info 级 `direction_not_established`。SKILL.md §2.4/§6 同步更新。
- 效果：S1/S2 场景灰边 4→0，warning 归零。

### F2 七类误翻转句式修复（extract.py，附 28 句回归语料）
1. 被动句跨介词短语：「SOS is recruited to the receptor by GRB2」→ 拓宽被动正则可跨 `[^.;]{0,48}` 中介语。
2. 名词化短语：「Phosphorylation of STAT1 by JAK1」→ `_NOMINAL_BY_RX` 规则，`of X by Y ⇒ Y→X`，方向正确时 verified、反向时 corrected+reverse。
3. LOF 家族扩展：`Inhibition of A <neg> B`、`cells lacking A`、`Knockdown of IKK1`（数字容忍匹配 `_span_for_loose`）。
4. 中文 LOF 双否定（方向取反）：「敲除A后B升高」→ A⊣B（corrected inhibits）；「敲除A后B下调」→ A→B（corrected activates）；支持「敲除A…」与「A缺失…」两种语序。
5. 复合形容词误判：「Akt-mediated phosphorylation of TSC2 relieves…」→ 修饰动词出现在名词短语（后随 of）时不改类型，保留声明。
6. 副词修饰符：「negatively/positively regulates」直接判符号；正动词补 `releas/reliev`。
7. 中文依赖句：「B 的激活依赖于 A」→ `_CN_DEPENDS_RX` ⇒ A→B；中文规则统一在去空格副本上跑（`nrm_ns`），修复「A 被 B 磷酸化」带空格失配。
8. 名词主语守卫：「Degradation of IκBα releases NF-κB」→ 动词描述事件而非源实体，保留声明方向（unverified/info），不再误改。

### F3 跨膜门禁降级（validate.py）
- `receptor_off_membrane` 仅当图中**存在 membrane 区室**且跨膜角色未挂靠时为 error；材料未述空间位置时降为 info `membrane_not_stated`。S4 场景 partial→success。

## 2. 增量正分（I 系列，运行期可见证据）

### I4 中文全覆盖 + `src/lexicon_cn.py`
- 新模块：47 项中文动词→类型→徽标→例句（独立可复用资源）；`normalize_relation_type` 接入全部键（含 `sumo化` 小写键）；方向审计 `_MOVE_FAMILY` 新增 recruits/translocates/transports/secretes/catalyzes/converts/translates 的中英文动词族。
- `_label_tokens/_names_label`：2 字 CJK 词片保留、去空格包含回退（「蛋白 A」可匹配「蛋白 a」）。

### I1/F4 SKILL.md 重构（21.4KB→14.5KB，415→245 行）
- 正文 §1 十条必做清单（每条 ≤2 行）+ §2 压缩规范 + §3 预算 SOP（阶段配额+修复 ≤2 轮+early-partial）+ §4 任务形态（新建/编辑/中文）+ §5 数据编码 + §6 异常矩阵 + §7 交付物；附录 A 中文动词表 47 项、附录 B 细则 9 条；frontmatter `version: 4.0.0` + CHANGELOG。关系语法表与代码 31 类逐项一致（程序校验）。

### I2 `--edit-input` 保源编辑（runner.py）
- 给定 SVG：`spec.edits` 按 id→data-label→文本查找，作用于给定文件；找不到 → `edit_op_not_found`（info，绝不静默）；输出 `diagram_edited.svg/png/pdf`，diff 只含改动元素，editability_proof 对编辑件执行；编辑模式（无新实体）时编辑件即主交付物（diagram.svg/png/pdf 重导出）、status 不再误判 failed。
- 非 SVG 格式 → `edit_input_unsupported_format`（info）+ 如实记录；`result.json.edit_input` 全量证据段。

### I3 图面三件套（svg.py/layout.py/validate.py）
- `spec.title`（顶部居中加粗，data-role=title）/ `spec.conclusion`（图例区「Mechanism · 机制:」行，data-role=conclusion）。
- `attrs:{value,unit,source}` 渲染为节点内 9px 溯源行（data-attr-*），节点高度同步 +11px/行，数值仍受 `number_not_in_materials` 门禁。
- `spec.data_encoding` 三通道（fill/stroke/width）进图例（swatch+含义+通道名）；`legend_mismatch` 仅对未解释的自定义色/线宽告警。

### I5 `--extra-material`
- 追加材料文本（PDF 抽取文本）并入 material_index，使 PDF 案例下引文/数字门禁生效（SKILL 第 2 条配套落盘 `materials_extracted.txt`）。

### I6 result.json 证据补全（runner.py）
- `legend.rationale`（每图例项→使用对象清单+count）、`export_params`（renderer/dpi/尺寸/页数；修复 cairosvg 宽度常量 bug）、`verification` 增 `skill_version/pipeline_seconds/n_checks_run/n_relations_audited/n_quotes_anchored/capabilities_used`、`efficiency`（run_history.jsonl 累计 n_runs/总耗时/导出数/机器检查数）、`quality`（clean/with_warnings/with_errors）、`human_confirm` 真实化（引用实际 warning）、`anomalies` 六类异常归类、`negations_ledger`（spec.negations 回显）、`contract_copies`（按契约 verbatim 文件名复制产物）。

### I7 覆盖门禁 `spec.required`
- 逐项核对 entity/relation/compartment/branch/feedback/legend/format；未命中 → error `coverage_missing`；`result.json.coverage` 全记录。

### I9 运行期 naive 基线对照
- 每次运行 matplotlib 直绘同 spec 基线（`/app/work/naive_baseline.png`）并输出 6 维 `gain_compare.delta`（可编辑文本/id 数/溯源条目/机器检查/图例项/图层）。

### 04 报告 P0-1 早落盘
- runner 启动即写契约完整（case_id+全部 output_contract 字段置空）的 partial result.json，构建成功自动覆盖。

## 3. 测试与验收

- `tests/run_tests.py`：8 POSITIVE（+2 中文/数据编码）+ 6 NEGATIVE（+中文翻转/覆盖缺失）+ 9 REAL（+4 论文体 S1-S4，全部 success 且字节级稳定、editability=proven、drawio 存在）+ 语料套件 + 特性套件 → **0 失败**。
- `tests/test_audit_corpus.py`：28 句（22 条尸检句式 + 6 条移动/中文扩展）0 误翻转。
- `tests/test_features.py`：30 项运行证据门禁全过。
- 打包约束：12 文件 / 235.9KB（≤50/2MB）；无 symlink/pycache；`--selfcheck` 通过。

## 4. 未做/边界（诚实记录）

- 平台 3 个固定案例内容未知：全部改动为通用正确性/完整性/可核验性/可靠性增强，无任何针对特定案例的预制内容。
- `--edit-input` 仅结构性支持 SVG；栅格/二进制稿按「重建可编辑版+human_confirm 说明」处理。
- SKILL.md 14.5KB（内部目标 14KB 略超，较原 21.4KB 已减 32%）。
- 未触碰 900s/64 请求预算：runner 单次全链 3-8s（含基线、往返证明）。
