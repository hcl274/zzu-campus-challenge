# 开发会话记录（challenge-98e5a474）

> 本文件是真实开发过程的记录，位于提交包之外，用于留存轨迹；不含令牌或密钥。

## 时间线（2026-12-12 UTC）

1. **凭据与仓库**：确认 Playground 令牌（`/api/auth/me` 返回 `bohrfb7d83`，郑州大学）与 GitHub 令牌（`hcl274`）。建立公开仓库 `hcl274/zzu-campus-challenge`，拉取 9 道 ZZU p2 题面到 `zzu-campus-challenge/<题目ID>/problem.md` 并推送。
2. **检索**：GitHub 无本题同题公开实现；仅发现通用绘图教程/工具（happy-figure、nature-skills、Paper2Any 等），未复用代码。详见 `RESEARCH.md`。
3. **读题与约定**：`playground task download` 得到 `challenge.json`/`config.json`/`task.md`；确认 Harbor Skill 提交约定、预算（64 请求/900 s/16384 token）、资源上限（50 文件/500 KB/2 MB）、工单 `editable_relationship_schematic`。
4. **环境**：安装 Playground CLI 0.1.61；开发沙箱有 LibreOffice/ghostscript/poppler/Noto 字体，无 cairosvg/inkscape，故导出走多级回退链。
5. **实现**：编写 `SKILL.md` + 7 个 Python 模块（model/extract/layout/svg/validate/export/runner），纯标准库 + 可选 numpy/matplotlib。
6. **测试**（真实执行，结果如实记录）：
   - flow（5 节点信号通路，含激活/抑制箭头）→ SVG/PNG/PDF 均生成，PNG 1240×296。
   - hierarchy（细胞→细胞器→代谢物，中文标签）→ SVG/PNG/PDF 均生成，PNG 755×611，中文正常渲染。
   - concept（4 节点网络，含 B↔C 双向因果 + 反向正负号）→ 正确报 1 个矛盾 + 13 个缺证/缺单位警告，`status=partial`。
   - 编辑操作 set_label/move/recolor/set_edge → 全部生效，diff 正确标出 changed，未改对象未变。
   - `runner.py --selfcheck` → 全部通过（SKILL.md/GITHUB_URL.txt 存在、src 可导入、frontmatter 合法）。
7. **预检**：提交包 9 个 UTF-8 文本文件、约 72 KB、0 符号链接，满足 Harbor 上限。`playground submit --dry-run` 需真实 trajectory（本会话无原生 JSONL），故以本地自检替代；正式提交时补真实轨迹。

## 未做/待办

- 正式提交（按要求暂不提交）：需先提供/导出本会话的真实模型轨迹（`--trace` 或 `--raw-messages`），并确认仍在截止时间（ZZU p2 窗口 2026-12-09 ~ 12-15）内。
- 官方固定 3 案例与白板由平台在评测时提供，未预生成任何正式答案。
