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
