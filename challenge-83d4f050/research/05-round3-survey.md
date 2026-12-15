# 05 · 第三轮公开仓库调研（2026-12-15，赛期最后一天，仅 12-14 15:10Z 之后增量）

> 方法同第二轮：GitHub search API（未认证，部分查询被共享 IP 限流，7/8+3/4 成功）+ codeload 下载 8 个仓库 + 平台 API。许可纪律同第二轮：只取事实、公开分数、通用工程惯例与概念级做法，不复制代码；多数引述仓库无 LICENSE。
> 抓取时间基准：2026-12-15 ~02:30–02:55 UTC。

## 关键事件（超时点后发生的最大变化）

1. **收集者仓库被重写**：`2109163122s-svg/zzu-p2-03-biological-pathway` 于 2026-12-14T17:11Z 推送 orphan 根提交「最终版本」（parents=[]，历史全部清空）。原 12 份收录作品与根目录 `_本题说明.md`（含 79.00/72.67 分数标注和我方 `--hcl274` 条目）**已从 GitHub 删除，无法恢复**（本 session 无旧克隆）。现内容仅为收集者自己的提交包（`03/`：SKILL.md + SUBMISSION.md + 5 个脚本：probe_env_and_case / pathway_ir_to_svg / svg_source_edit / render_and_audit_pathway / build_result_json）。同时新建 8 个姊妹仓库 p2-01/02/04…09（16:50–16:51Z）。
2. **实时榜单已可公开抓取**：`https://play.bohrium.com/api/leaderboard?challenge_id=challenge-83d4f050` 无需登录返回 200，192 行全量榜单（第二轮该口径不可得）。榜首 **83.0 ×2（殇 24 次提交 / 小猫钓鱼 17 次）**；第 3–4 名 79.0（bohrd425b9 4 次 / 范柏轩 21 次）；第 5 张正明 78.67；师宇航 72.67 排第 62（8 次提交）。**收集者标注的 79.00 确证为时点值，非榜首**。
3. asdggjskd（姊妹题 77 分基线作者）公开了**本题官方分数**：基线 attempt 153285 = **69.3333**；v15 source-edit 版 attempt 161826 = **55/100**；v16（PDF contract）尚未出分。这是本轮唯一新增的官方分数实证（除榜单外）。
4. 截止时间：challenge API `roundStartAt/roundEndAt` 均为 null、`status:"open"`（02:53Z 抓取）；官方题面文本无日期；第二轮引用的 myanb7001 README「12-09 至 12-15」行已被其新版 README 删除。无硬截止变化信号，按此前口径今天是最后一天。

## a) 新增/更新仓库表（12-14 15:10Z 之后有 push）

| 仓库 | 更新时间 | 新做法一句话 | 公开分数 |
|---|---|---|---|
| asdggjskd/bohrium-pathway-evidence-final | 12-14T15:39Z | v16「PDF contract controls」：`pdf_preview` 契约字段回真实 `figure.pdf`（非 PNG），缺失则结构化 `missing_information` 不造假预览；冻结 A/B 33/33、回归 24/24；86 文件公开载荷 | 基线 69.3333；v15=55；v16 未出 |
| lishenginzzu/zzu-p2-q1-editable-relationship-schematic | 12-14T16:09Z | 姊妹题 Q1 新仓库；提交「add GITHUB_URL.txt for the bonus item」 | 无 |
| hdciabichb/zzu-p2-q3-bio-mechanism-pathway-skill | 12-14T16:43Z（新建） | 重写 v4.0：Post-Render Geometry Eye 把缺陷翻译成精确像素（"文字撑出框右 18px"、"曲边穿文字"）；仓库根=提交包根+GITHUB_URL.txt | 无 |
| lishenginzzu/bio-mechanism-pathway-skill | 12-14T17:05Z | v3.0：1400×900 七层有机 SVG 骨架+符号库；真 Bezier/折线路径采样做碰撞检测（防曲线误报）；preserved_geometry_ratio 保源 diff；WCAG AA 对比度检查 | 无 |
| 2109163122s-svg/zzu-p2-03-biological-pathway | 12-14T17:11Z（orphan 重写） | 收集集删除→自有提交：双层磷脂膜物理拓扑、基因斜体强制、受体跨膜锚定检查、11 类交互语义、外侧 Bezier 反馈通道、geometry_sha256 保真编辑 | 未披露 |
| Lbwstudy/zzu-bohrium-p2-skills | 12-14T18:07Z | 「Rebuild all 9 in lean 3-tool V6」；先「Restore Q1/5/7/9 to lean high-scoring V1/V2 baseline」（暗示早期版本曾得高分，无数值）；q03=intake→build_or_edit→verify_and_package | 无（明言不编造成绩） |
| chalkA22y/zzu-bohrium-skills | 12-14T23:04Z | 「S0 fallback + contract fields top-level」：第 0 步先跑全管线立即落 result.json+SVG（绝不 0 交付）；reproduce.py 负样本自测（伪造数字/标签被 validator 抓住）、CJK 走 reportlab | 无 |
| 2384770830-ui/zzu-playground | 12-15T01:21Z（新建） | 9 题一次性上传；其 83d4f050 目录是 chalkA22y 旧 sci_fig.py 版（matplotlib spec→SVG/PNG/PDF+verify）的裁剪拷贝 | 无 |

复查（**无新 commit**，确认 15:10Z 后未动）：yuhangshi888/zzu-bohrium-period2-science-skills、hdciabichb/zzu-q3-bio-mechanism-pathway、Zrescent/zzu-p2-03-pathway-3、jiachaodong1/zzu-playground-skills、myanb7001-dot/zzu-p2-q03-biological-mechanism-pathway。

## b) 相比第二轮的新增技术点

1. pdf_preview 契约陷阱：预览字段要真实 PDF（有则回 .pdf、无则 structured missing_information），PNG 顶替扣分——asdggjskd v16（仅改 run.py 2 行）。
2. 渲染几何眼输出"精确像素级缺陷"供纯文本模型迭代修图（撑框 18px / 曲边穿文字 / viewBox 裁切）——hdciabichb v4.0、lishenginzzu v3.0。
3. 真 Bezier/折线子路径采样（M/L/H/V/C/Q/S/T）判定边-边/边-文字碰撞，避免曲线绕行误报——lishenginzzu v3.0。
4. 8 级渲染降级链 rsvg→inkscape→resvg→cairosvg→playwright→chromium→libreoffice+pdftoppm→pymupdf + PyMuPDF 真实 PDF 字块重叠 + PIL PNG 四边截字/空白检测——lishenginzzu、hdciabichb。
5. 保源编辑 diff 增加 preserved_geometry_ratio 量化几何不变性——lishenginzzu。
6. S0 兜底步骤：开局即跑全管线落最小可用 result.json+SVG，后续失败也非 0 交付——chalkA22y。
7. 负样本自测（伪造数字/标签/实体类型被 validator 拒）+ 退出码恒 0——chalkA22y。
8. 「lean 3-tool」架构范式与回滚到高分 V1/V2 基线的版本策略——Lbwstudy。
9. GITHUB_URL.txt（首行仓库链接）成为加分项通行做法：收集者、hdciabichb、lishenginzzu、myanb7001、Lbwstudy 均有。
10. 双分子层膜物理拓扑 + 基因斜体强制 + 受体跨膜锚定 + T-bar 端点四类专用几何审计——收集者新包。
11. 分数披露伦理模板："synthetic controls 不证明生物学正确、不预测官方分"——asdggjskd。

## c) 我方（hcl274）被收集者标注的分数

第二轮时收集者标 `--hcl274`（47 文件 415KB，未核到分数）。**该标注已随 12-14T17:11Z orphan 提交被删除，无任何新标注**。实时榜单 192 行中无含 "hcl" 字样的显示名，需按我方平台显示名/attempts 数自行核对（榜单字段：rank/name/score/attempts/userId，存于 `research/r3/leaderboard.json`）。

## d) 实时榜单/截止时间

- 榜单接口（未认证 200）：`/api/leaderboard?challenge_id=challenge-83d4f050`。抓取 02:50Z：192 行；top5=殇 83.0(24)、小猫钓鱼 83.0(17)、bohrd425b9 79.0(4)、范柏轩 79.0(21)、张正明 78.67(12)；师宇航 72.67 第 62 名(8)。相对第二轮观察：榜首口径不变（83.0），收集者 79.00=时点值实锤。
- 前端 JS（index-CAyaHDZa.js）中 `bohr-product/periods/{id}/challenges/{id}/leaderboard` 与 `challenges/{id}/dpa-leaderboard` 等均 404（需登录）；`bohr-product/periods/2/leaderboard` 可匿名访问但只含 product-arena 10 轨，不含本题。
- 截止：challenge API 无 roundEndAt（null），status=open；无变化信号；按 myanb7001 第二轮口径（赛期至 12-15）今天是最后一天。
