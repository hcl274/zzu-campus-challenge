# 开发会话记录（challenge-83d4f050）

> 本文件是真实开发过程记录，位于提交包之外，用于留存轨迹；不含令牌或密钥。

## 时间线（2026-12-12 UTC）

1. **凭据与仓库**：确认 Playground 令牌（`/api/auth/me` → `lhczzu@gs.zzu.edu.cn`，郑州大学）与 GitHub 令牌（`hcl274`）。误建的 `hcl274/bohrium-campus-zzu` 已按要求删除；改用既有公开仓库 `hcl274/zzu-campus-challenge`（含 p2 九题 `problem.md`）。
2. **读题**：`/api/challenges/challenge-83d4f050/content` 与本地 `problem.md` 一致；确认工单 `biological_mechanism_pathway`、Harbor Skill 提交约定、预算（64 请求/900 s/16384 token）、资源上限（50 文件/500 KB/2 MB）、无 `SUBMISSION.md` 必需项、组织方修订（figure03 真实生物来源 + 可编辑 SVG/PNG/PDF + 保源修改）。
3. **GitHub 检索**：Code/Repo Search 发现 5+ 同题公开作品（`Alita-xky` MIT，其余无 LICENSE）；未复制代码，仅记录接口约定与领域惯例。详见 `RESEARCH.md`。
4. **环境**：Python 3.12 + LibreOffice/poppler/ghostscript/ImageMagick/Noto；无 cairosvg/rsvg/inkscape，导出走多级回退链。
5. **实现**：基于本人姊妹题 `challenge-98e5a474` 架构扩展生物领域化：实体分类学（gene/protein/complex/molecule/cell/process/phenotype/compartment）、关系语法（激活/抑制/结合/修饰/转运/转化/未知方向→端型映射）、区室感知布局、多端型 marker、图例自动生成、生物语义校验、反馈环检测、`SKILL.md` + 7 个 Python 模块。
6. **测试（真实执行，结果如实记录）**：
   - `--selfcheck` 通过（SKILL.md/GITHUB_URL.txt 存在、src 可导入、frontmatter 合法）。
   - 6 组合成夹具全部生成 SVG/PNG/PDF；线性/分支反馈/多区室为 `success`（0 问题）；同名异类报 1 info、未知方向/图例颜色报 1 warning、超长标签+自环报 1 warning，均 0 error。
   - 多区室夹具：extracellular→membrane→cytosol→nucleus 顺序正确；cytosol 内 kinase→phos→TF 左→右分层；反馈环 `kinase→phos→tf→gene→kinase` 正确检测。
   - 编辑操作 set_label/move/recolor/set_edge/remove 全部生效；语义 diff 正确标出 changed/removed，未改对象未被改动。
   - 修复 2 处 bug：区室 `order` 的 `setdefault(None)` 不生效、ElementTree 元素真值判断导致自闭合 `<rect/>` 被 `or` 链误判为 None。
7. **预检**：提交包 9 个 UTF-8 文本文件、约 100 KB、0 符号链接，满足 Harbor 上限（`.gitignore` 已排除 `__pycache__`/`*.pyc`）。

## 迭代（2026-12-12，第二轮，用户授权借鉴同名公开仓库 + 多 agent + 多轮测试）

8. **竞品深读**：3 个并行子代理分别研读 `Alita-xky/bohrium-efficiency-skills`（MIT）、`Xiasts/zzu-p2-03`、`ZhiangzhangTH/bohrium-nine-challenges` 的 `Challenge_03`，返回可落地技术摘要；未复制代码，仅提炼领域约定与算法思想。
9. **落地改进**（详见 `RESEARCH.md` §6）：来源锚定门禁 + `quote_not_found`、数字溯源 `number_not_in_materials`、障碍感知边布线（反馈弧）、`edge_through_entity`/`edges_cross` 几何检查、`membrane`/`nucleus` 区室形状、契约多形态解析 + 诚实 status、`spec_sha256`/`svg_sha256` 可复现性、`gain_check.py` A/B 增益实测。
10. **测试扩展**：新增 3 个负例夹具（unsourced / fabricated_number / paraphrased_quote），`run_tests.py` 改为“正例零 error + 负例命中预期检查码”双断言，全部通过（exit 0）。
11. **修复**：ElementTree 元素真值陷阱（`or` 链把自闭合 `<rect/>` 判 None）、直线穿节点漏检（采样仅两端点）、若干 issue 缺 `code` 键。

## 迭代（2026-12-12，第三轮：GitHub 广度 + 真实材料）

12. **GitHub 广度搜索**：搜索 API 翻页命中 30+ 同题仓库（新增 sprw-li/lishenginzzu/laker528/yourhoneypomelo-cell/zahdyre 等，详见 `RESEARCH.md` §7）；子代理另拿到图标库 + 受体跨膜锚定的精确坐标。
13. **真实通路测试**：新增 `tests/real/jakstat`、`tests/real/tgfb`（JAK-STAT、TGF-β/SMAD 真实通路，含希腊字母/上标/名字数字/跨区室易位/负反馈），纳入 `run_tests.py`。
14. **真实材料暴露并修复**（详见 `SKILL_DETAIL.md` §六）：省略号引用误报（分段按序匹配）、同对多边重叠（垂直偏移分离）、PTM 徽标缺失、图例压住末区室（动态画布高度）。
15. 新增 `SKILL_DETAIL.md`（详细说明 + 迭代日志）。

## 提交（2026-12-12，第四轮：官方预检 + 提交）

16. **整理材料**：`--skill submission`（SKILL.md + GITHUB_URL.txt + 7 个 src 模块，9 文件 119502 B）+ `--outputs answer`（GITHUB_URL.txt）；导出真实 conversation-record 轨迹 `log/submission-trace.jsonl`（26 事件，无令牌泄露）。
17. **官方预检**：`playground trace validate` → valid（26/26）；`playground submit --dry-run` → bundle `playground-arm.zip`（154462 B，sha256 通过），skills/manifest.json 记录 skill "submission"（SKILL.md + 9 文件 + 逐文件 sha256）。
18. **正式提交**：`playground submit --challenge-id challenge-83d4f050 ...` 成功。
    - **attempt_id = 158278**，status=submitted，harness=harbor-lbg，author bohrfb7d83。
    - 进入评分队列（queuePosition 253，stage=queued），scoreMax=100；Harbor 外部验证器将运行 3 个固定案例。
    - 评分需等待平台（`playground status --attempt-id 158278` 可查）。

## 状态查询（2026-12-13，第五轮）

19. **attempt 158278 结果**：`status=pending_review`，`scoringState=failed`，`score=0`。
    - changelog：**未进入沙盒评测 · 格式不匹配（不扣次数）**——`outputs/ 缺少顶层 SKILL.md；results/ 缺少顶层 SKILL.md`。
    - 根因：误用 `--skill submission` 把 SKILL.md 打进 `skills/submission/`，而 Harbor 验证器要求 **SKILL.md 位于 outputs/ 顶层**（resources 同层）。
    - 本次未走完整评测，**不扣除提交次数**，可修正后重新提交。
20. **修正方案**（已准备好）：`playground submit --challenge-id challenge-83d4f050 --outputs submission --trace log/submission-trace.jsonl`（去掉 `--skill`；`submission/` 顶层已含 SKILL.md + src/ + GITHUB_URL.txt）。
21. **环境阻塞**：当前沙箱（2026-12-13）已无 `playground` CLI（paper2arm/playground-cli 从 /opt/mamba/bin 移除且不在公共 npm），只剩 compute 版 `bohr`；无法在本沙箱直接重跑 submit。待环境恢复 CLI 或换环境后用上面的命令重新提交。

## 重提（2026-12-13，第六轮：修正格式重提）

22. **重装 CLI**：`playground` CLI 丢失，经 `/llms.txt` 找到官方 `install.sh`，从 `play.bohrium.com/packages/paper2arm-playground-cli-0.1.61.tgz`（SHA256 校验通过）`npm install -g` 恢复；重建 `credentials.env`（PLAYGROUND_TOKEN）+ Git 凭据。
23. **提交前核验**：目录 9 文件 116.7 KB（≤50 文件/500KB/2MB/无 symlink/UTF-8）；SKILL.md frontmatter name/description 有效；selfcheck 通过；tests 11/11（6 正例+3 负例+2 真实通路）；trace validate 29/29；dry-run 确认 `outputs/SKILL.md` 顶层。
24. **正式提交（1 次）**：`playground submit --outputs submission --trace ...`（去掉 `--skill`）成功。
    - **attempt_id = 159404**，status=submitted，queue=queued(pos 198)，changelog=None（无格式不匹配提示，对比 158278 的 rejection changelog）。
    - 同仓库姊妹题 9034312d/98e5a474 以同样修正重提后已得分 70/65.33，佐证格式修复有效。

## 未做/待办

- 官方 3 固定案例由平台运行，attempt 159404 评分待出（`playground status --attempt-id 159404`）。
- 图标库与受体跨膜锚定已提炼坐标但未落地（记录在 `SKILL_DETAIL.md` §七）。
- `GITHUB_URL.txt` 指向 `challenge-83d4f050/submission`，已确认仓库 public 且目录存在。

## 迭代 3（2026-12-13）：四波提升计划落地

- 目标：距榜首（83.0）差 11.67 分，按调研计划实施四波提升；本轮只推送 GitHub，不提交平台。
- 完成：方向审计器（被动/上下游/必需性/LOF/中文句式/最早动词/自环豁免，五档判定，更正+灰? 标记）；receptor/ion_channel/transporter 类别 + 12 图标 + 膜带缺口跨膜；draw.io 双源；editability_proof.json 往返证明；confidence 四级证据线型 + PTM 徽标扩充（+P/-P/Ub(n)/Ac/Me/SUMO/OH/Cut/Deg/Tx/Tl）；WCAG 4.5:1 文字色；layout_fingerprint + 字节一致断言；区室规范排序；图例四语言；新增 MAPK/NF-κB/PI3K 三套真实材料回归 + spec_direction_flip 负例；gain_check 8 类缺陷矩阵。
- 修复的回归：squash 丢空格致词边界失效；EGF⊂EGFR 子串误匹配；被动语态判定逻辑；autophosphorylates 词边界；中文长句 \S{1,30} 回溯；jakstat/pi3k 测试材料引文弱化端点命名。
- 结果：15 用例全通过；真实通路 5 套 success/stable/proven/drawio；打包 11 文件 198KB；dry-run bundle 顶层 outputs/SKILL.md ✓。
- 未提交平台（按用户要求）。

## 迭代 3 提交准备（2026-12-13）

- 重新下载官方题面 task.md：无 SUBMISSION.md 要求；GITHUB_URL.txt 规则（第一行链接、第二行相对文件路径）与现有文件一致；roundEndAt 为空；Harbor 约定 /app/submission/SKILL.md。
- 提交包终检：11 个 UTF-8 文本文件 / 198KB / 无符号链接 / 无二进制 / 无测试用例与预制答案混入；敏感信息扫描 clean；依赖全部标准库（PIL/numpy/matplotlib 为可选回退）；无个人绝对路径。
- GitHub 匿名可访问验证（无凭据 API）：private=False，submission 目录匿名可列。
- trace validate：41 usable events，valid=true。
- playground submit --dry-run 预检通过：outputs/SKILL.md 顶层 + src/ 9 模块 + GITHUB_URL.txt，11 artifacts。
- 正式提交一次（attempt 记录见提交输出）。

## 迭代 3 正式提交（2026-12-13）

- **Attempt ID：160000**（challenge-83d4f050），提交时间 2026-12-13 13:04:18 UTC。
- 提交材料目录：`challenge-83d4f050/submission`（SKILL.md + GITHUB_URL.txt + src/ 9 模块，11 文件 / 199KB）。
- 预检：`playground submit --dry-run` 通过（outputs/SKILL.md 顶层）；`trace validate` valid（41 usable events）。
- 提交后状态：`submitted`，`scoringQueue.queued`（排队位 209），changelog=null（无格式拒绝）。
- 状态查询：`playground status --attempt-id 160000`。

## 2026-12-14 15:11 UTC — 迭代4 正式提交 attempt 162836

- 提交包：迭代4（submission/ 12 文件 235.9KB）：方向审计止血 F1-F3、lexicon_cn 中文词表、SKILL.md v4、--edit-input/--extra-material、数据编码/标题结论入图、coverage 门禁、naive 基线对照、early-partial、异常六分类。
- 预检：`playground trace validate` 41/41 有效；`submit --dry-run` 通过（12 artifacts、无警告）。
- 结果：status=submitted，attempt 162836（harness=harbor-lbg，countsTowardQuota=false，hasAutomatedGrader=true）。
- 测试：run_tests 25 行 + 28 句语料 + 30 特性门禁全绿。

## 2026-12-15 — 迭代5 v4.1 正式提交 attempt 163600

- 提交包：v4.1（61 分回落根因止血：coverage_missing→info+kind别名、--edit-input 崩溃修复、derived/direction_corrected→info、legend 归一化、main() 崩溃兜底、SKILL 七处改写）。
- 预检：trace validate 47/47 有效；selfcheck PASS；打包 12 文件 239.2KB；dry-run 12 artifacts 无警告。
- 结果：status=submitted，attempt 163600（countsTowardQuota=false）。
- 测试：8 正例 + 6 负例 + 9 真实 + 28 句语料 + 34 特性门禁全绿。
