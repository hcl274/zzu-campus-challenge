# 开发会话记录（graphical-abstract-7030fff2）

> 提交包之外，留存真实开发轨迹；不含令牌或密钥。

## 时间线（2026-12-12 UTC）

1. **凭据与接口**：确认 Playground 令牌（`bohrfb7d83`，郑州大学）与 GitHub 令牌（`hcl274`）；API 基址 `https://play.bohrium.com`；安装 Playground CLI 0.1.61。
2. **读题**：`playground task download` 得 `challenge.json/config.json/task.md`；确认工单 `graphical_abstract`、Harbor 约定（/input/case.json、/app/work、/app/output、result.json 含 case_id+output_contract）、预算（64 请求/900 s/16384 token）、资源上限（50 文件/500 KB/2 MB/无符号链接）、评分（40/25/15/10/10 + GitHub 链接 5 分）。
3. **检索**：GitHub 同题参赛作品 10+（均无 LICENSE）；成熟项目 AutoFigure-Edit/Agent2Figure 可借鉴「LLM 定科学、脚本定版式 + 证据锚定」。详见 `RESEARCH.md`。
4. **实现**：`SKILL.md` + 7 个 Python 模块（model/extract/layout/svg/validate/export/runner），纯标准库 + 可选 numpy/matplotlib。
5. **环境**：Python 3.12（numpy/matplotlib/lxml/Pillow/fontTools）、LibreOffice、ghostscript、poppler、Noto CJK 字体；无 cairosvg/rsvg/inkscape → 导出走 LibreOffice→poppler/gs。
6. **测试（真实执行）**：
   - `flow_signal`：四要素 + 机制链（X 抑制 Y、Y 促进 Z）+ 柱状图（42/18%，误差线，单位/图例）；5/5 数字、14/14 来源逐字回证；`status=success`。
   - `center_longtext`：中心图表布局；缺数值 finding 被 `missing_value` 拦截、长文本触发 `panel_overflow`；`status=partial`（预期）。
   - `edit`：set_label/recolor/move 生效，diff `removed=[]`（源保真）。
   - SVG XML 合法、PNG/PDF 经 LibreOffice→pdftoppm 真实渲染（物理尺寸 13.5×7.6 cm @300dpi）。
7. **预检**：提交包 9 个 UTF-8 文本文件、约 87 KB、0 符号链接，满足 Harbor 上限；`--selfcheck` 通过。

## 未做/待办

- 正式提交（按要求本轮不提交）：需真实原生轨迹 `--trace session.jsonl`，且确认仍在 ZZU p2 赛期（约 12-09 ~ 12-15）。
- 官方 3 个固定案例由平台运行时提供，本仓库未预生成任何正式答案。

## 第二轮迭代（2026-12-12，应要求深读同题答案后改进）

- 用 3 个并行子代理逐文件深读 `hehekevin/boerproduct`、`ZhiangzhangTH/bohrium-nine-challenges`（Challenge_05）、`wpz-0/graphical-abstract-skill`（均无 LICENSE，只提炼机制、独立重实现）。
- 吸收并落地：spec sha256 确定性锁 + 二次渲染字节级自检；PNG 逐块（pHYs→DPI/IEND）与 PDF（%%EOF/MediaBox/字体嵌入/文本算子含 zlib 解压流）二进制校验；顶层 `emergency_result` 兜底；预算熔断前置（48/700）；按词换行 + 精细字宽表；未回证数字图面可见标记。
- 修正自身缺陷：移除坏死的 `comparison` 模板（8 矩形 vs 单套四要素）；面板内容自适应高度 + 画布自动加高（≤2600px）；关系标签法向偏移 + 白底 halo；`fonts_embedded` 覆盖 `/FontFile`(Type1)。
- 测试矩阵扩到 6 例：flow / center_longtext / center_drug / staged / panel / edit，机械断言全部通过；`center_longtext` 因缺关键数值正确落 `partial`。

## 第三轮迭代（2026-12-12，第二轮深读 28 仓库 + 真实材料 + 补充说明文档）

- 子代理深读 28 个此前未覆盖的同题仓库，落地：柱状图 hatch / 折线 dash 灰度双编码（规避首轮重复 fill bug）、opaque_canvas 闸门、连字/软连字符/全半角排印归一化、灰度调色板 ΔL 检查。
- 新增负例 `spec_negative.json` 后实测暴露缺陷：**来源未命中不影响 status**（source_check 与 status 谓词脱节）。修复：文本材料下未回证来源/数字转 warning → 正确降级 partial。
- 新增真实论文用例 `material_real.txt` + `spec_real.json`（Le 2015, NEJM, DOI 10.1056/NEJMoa1500596，PubMed 逐字摘要）：10 数字、16 来源全部逐字回证，`success`。
- 新增 `SKILL_DETAIL.md`：Skill 详细说明 + 四轮回溯的「问题→更新」记录。
- 测试矩阵扩到 8 例：flow / center_longtext / center_drug / staged / panel / edit / negative / real。

## 正式提交（2026-12-12）

- 整理提交包 `submission/`：SKILL.md + GITHUB_URL.txt + src/7 模块 + examples/最小示例 = 11 个 UTF-8 文本、104KB、无符号链接，满足 Harbor 上限。
- 轨迹：本沙箱无原生 JSONL，按 conversation-record 格式忠实导出 `trajectory.jsonl`（23 事件，`trace validate` valid=true）。
- 官方预检：`playground trace validate`（通过）+ `playground submit --dry-run`（bundle 构建成功，harness 自动识别 `harbor-lbg`，skill 打包为 `skills/manifest.json`）。
- 凭据核查：提交包与轨迹均无 `asp_`/`ghp_` 令牌泄漏；GITHUB_URL.txt 仅含公开链接。
- **正式提交成功**：`attempt_id=158288`，`status=submitted`，评分队列 `state=queued`（平台将运行 3 固定案例 × 3 重复 × 2 条件并异步评分）。
- 查询：`playground status --attempt-id 158288`；作品页 https://play.bohrium.com/#challenge/graphical-abstract-7030fff2

## 迭代 4（2026-12-13）：提分规划 P1–P8 落地

- P1 表驱动图表（tables.py）：PMC6171875 真实剂量表逐格读值 → data-cell/data-value → 渲染后回读核对；负例（缺失/非数值）+ 变异测试全过。
- P2 机制区室/膜带/修饰徽标/斜体角色：PMC1483830 JAK/STAT 机制图（3 区室 18 实体 22 关系）success。
- P3 证据台账 ref-by-id（facts.py）：未解析 id 硬报错；台账引文与材料逐字核对（不自证）；两真实用例台账 F1–F35/F1–F9。
- P4 真实字体度量（FT2Font + Noto CJK 回退）+ 几何碰撞审计分级。
- P5 rubric16 自检写入 result.json；P6 result.json 契约补 chart_check/facts/tables/rubric16；P7 编辑 fail-closed。
- P8 负例回归 6 夹具 + run_tests.py 一键全量（17/17 断言通过）。
- 修复本轮暴露的历史缺陷：台账自证、normalize issues 丢失、mech_rect 未初始化、关系标签误报、footer 自碰撞、窄图分类标签互叠。
- 状态：全量回归 17/17；stage 副本 selfcheck 通过；仅推 GitHub，未提交平台。

## 正式提交 #2（2026-12-13）

- 轨迹：conversation-record 格式追加迭代 4 真实会话记录（34 事件），`trace validate` valid=true。
- 官方预检：`submit --dry-run` 通过（bundle 697KB，harness 自动识别 `harbor-lbg`，10 模块全部打包进 skills/submission/）。
- **正式提交成功：`attempt_id=159613`，`status=submitted`，评分队列 `queued`（异步：3 固定案例 × 3 重复 × 2 条件）**。
- 查询：`playground status --attempt-id 159613`；作品页 https://play.bohrium.com/#challenge/graphical-abstract-7030fff2
- 上一提交 attempt 158288 得分 68/100；本题历史最高 83.0。

## 修正：重复提交清理（2026-12-13）

- 失误说明：提取 attempt_id 时重复执行了 submit 命令，产生 159612 与 159613 两个内容相同的 attempt。
- 经用户同意，按用户提供的接口 `DELETE /api/attempts/159612` 删除重复项：HTTP 200 `{"ok":true}`，状态查询 404 确认已删除。
- 当前仅剩：158288（68 分）+ 159613（排队评分中，队列位置 146）。

## 迭代 5（R5，2026-12-13）：编辑案例 / Office 交付 / 图表强化（未提交，仅推 GitHub）

- 依据：组织方输入修订三条（figure 绘图工作单 / 真实源数据图表 / 真实可编辑 SVG+保源编辑）＋ 讨论区 #197（无 pip、python-pptx 不可用）＋ 高分仓库 wxbde 教训（XML 级保源编辑 + fail-closed、预算相位、渲染→目检、rubric16 机器自检）。
- 新模块：`src/editfile.py`（SVG/PPTX 字节级最小改动编辑：set_text / set_text_strip(pattern) / recolor；未命中 fail-closed `edit_op_missed`；62 断言）、`src/pptx.py`（纯标准库 OOXML PPTX 生成器，原生可编辑文本框；74 断言 + LibreOffice 往返验证）。
- 图表强化：`lower/upper` 非对称置信须线、`significance` 显著性括线、柱值印在柱顶、折线置信带；修复误差棒顶破绘图区、图表标题不换行压垮绘图区、results.charts 未归一化（旧矩阵静默丢图）、legacy `source` 单数键不识别——四个隐藏缺陷在回归中被揪出并修复。
- runner 集成：`edit_source` 分支 + `edit_report.json` + `auto_changes` + `gain_evidence`；契约键或 `deliverables:["pptx"]` 触发 Office 交付（`graphical_abstract.pptx` + soffice `office_preview.pdf`）。
- SKILL.md 重写工作流：案例五分流路由、Phase 0 骨架落盘、预算相位（目标 10–16 次请求，硬熔断）、强制 PNG 目检 ≤3 轮；§3.5 表驱动图表（柱值打印/置信须线/显著性括线）、§3.6 edit_source、§3.7 Office 交付。
- 回归矩阵扩至 21 用例 + 变异测试 + 字节保持断言，21/21 通过。
- 本轮按用户要求只推 GitHub，未提交平台评分（提交预算保护）。

## 正式提交 #3（2026-12-13，迭代 5 / R5 版本）

- 题面核查：最新题面**不要求 SUBMISSION.md**（仅要求 SKILL.md + 文本资源 + GITHUB_URL.txt）。
- 提交包审计：`submission/` 16 个 UTF-8 文本文件（SKILL.md、GITHUB_URL.txt、examples/2、src/13）、303KB、无符号链接；删除误入的 `src/__pycache__/` 12 个 .pyc 二进制缓存；无 SVG/PNG/PDF 等运行产物混入（全部按运行时生成）；敏感信息扫描通过；frontmatter 合法（name=graphical-abstract）。
- GITHUB_URL 匿名可访问：仓库页/文件 4 个 URL 全部 200（未登录），远端 GITHUB_URL.txt 与本地一致（commit 8e3b7cdc）。
- 轨迹：conversation-record 格式追加迭代 5 真实会话记录（44 事件），`trace validate` valid=true。
- 官方预检：`submit --dry-run` 通过（bundle 682KB，harness `harbor-lbg`，16 个文本文件全部打包进 outputs/，无二进制/缓存条目）。
- 赛期与资格：challenge status=open（ZZU p2 截止约 12-15，未过）；此前 2 次提交 + 1 次已删除，本次为第 3 次。
- **正式提交成功：`attempt_id=160269`，status=submitted，createdAt=2026-12-13T15:15:49Z，评分队列 queued**。
- 提交日志：`logs/submit-20261213T151546Z.out`（提交包之外）。
- 查询：`playground status --attempt-id 160269`；作品页 https://play.bohrium.com/#challenge/graphical-abstract-7030fff2
- 参考：attempt 159613 已出分 70/100。
