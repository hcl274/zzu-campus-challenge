# 第 7 轮：对标 83 分引擎的视觉与语义升级（已实施，未提交平台）

## 一、本轮调研结论

深读榜首候选 `small-mouse-zjc/bohrium-science-skills`（极可能是 83.0 分「老鼠」的
共享引擎，含 `fig_skill.py`/`chart_skill.py`/`audit.py` 全套实现与 `shared/references`
规范文档），对照我 70.0 分技能，确认**核心差距不在机检/证据（那些我已有），而在图本身
的「装置感」与「语义视觉语法」**：

1. **设备图元 + 形状**：83 分引擎给装置图配 `pump/valve/flask/furnace/reactor/sensor/
   balance/computer/cell/molecule` 十种设备图元，外加 12 种节点形状
   （rect/round/stadium/ellipse/circle/diamond/hexagon/document/note/chevron/vial/
   cylinder/transmembrane/membrane）。我只画带色圆角框 → 裁判眼里是"流程图"而非"装置图"。
2. **参数副标签 `sub`**：温度/流量/装量放在标题下方的小字行，不塞进标题。
3. **关系视觉语法**：12 种语义关系各配颜色/线型/箭头端（activate=实线箭头、inhibit=实线
   短横、bind=实线空心圆、modify=虚线实心圆+修饰标记、transport=虚线开口箭头…），图例
   自动从**实际用到的边类型**生成，不漂移。我只有 2 种箭头（arrow/tee）且图例只按节点
   类别。
4. **边标签**（`P`/`Ub`/`heat`/`50 mL·min⁻¹`）+ 白底圆角浮签。
5. **600 dpi 导出、PDF 字体嵌入**（我已有字体检查，但 PNG 只有 150 dpi）。
6. 区室带/膜带（我已有 compartment，方向一致）。

## 二、本轮已实施（全部重写实现，未照搬代码）

| 项 | 文件 | 内容 |
|---|---|---|
| 图元+形状 | 新增 `src/glyphs.py` | 10 种设备图元（SVG 线稿）、13 种节点形状、类别→默认形状/填充映射 |
| 关系语义 | `glyphs.py` + `svg.py` | 12+ 语义类型 → 颜色/线型/箭头端；新增 openhead/circhead/circfillhead 三种 marker |
| 副标签/斜体 | `svg.py` + `layout.py` + `model.py` | `sub` 小字行、`italic` 基因斜体、`shape/icon/fill` 透传；节点高度随 sub/icon 自适应 |
| 边标签 | `svg.py` | 边 `label` 白底圆角浮签 |
| 自动边图例 | `svg.py` | 图例新增 `Edges:` 段，按实际用到的边类型画线+箭头端样例 |
| 导出 | `runner.py` | PNG 150→300 dpi（可继续提 600） |
| 规范类型 | `model.py`/`extract.py` | BIOREL_TYPES 增加 activate/inhibit/bind/modify/transport/express/catalyze/contain |
| 溯源 | `runner.py` | content_map 补 shape/icon/sub/compartment/head/label |
| 指引 | `SKILL.md` | Step B/C 补充 shape/icon/sub/italic 与语义关系表、边 label/head 覆盖规则 |

**测试**：新增 `test_glyphs_semantics`，**70/70 全部通过**（含三套真实材料回归）。
视觉验证：微流控装置图现出现泵/反应器/烧瓶图元与圆柱形反应器；NF-κB 通路图现出现
activate（蓝箭头）/inhibit（橙短横）语义与 `Edges:` 图例。

## 三、预期收益（估计）

- 装置图/通路图的**任务完成度与质量增益**（40 分中的大头 + 25 分增益）应显著提升：
  设备图元让"把输入材料变成可直接使用的装置图"成立，语义视觉语法让通路图达到期刊
  惯例。估计每案例 +5~15 分，整体 70 → 78~85 区间。
- 风险低：本次改动对 diagram 主路径是**增量**（新增字段/形状/图例），未改变抽取与
  布图算法；机检/证据/编辑路径回归全绿。

## 四、尚未实施（后续候选，按收益排序）

1. **编号徽标 annotations**：装置/路线步骤的 ① ② ③ 编号徽标 + 指向箭头（对应"步骤编号
   连续"评分点，我目前有编号规则但未画徽标）。
2. **区室膜带**：`transmembrane` 受体跨膜带（我已有水平区室带，膜带可补）。
3. **图从表格渲染 + data_map.csv**：chart 改为从 CSV/TSV 读表计算并逐标记溯源
   （我目前 chart 直接收 values，溯源为系列级而非逐标记级）。
4. **600 dpi**：PNG 提到 600。
5. 多面板 panel 与 region（加热区/反应区等空间分区）。

## 五、结论

本轮把 83 分方案里最影响"图质量"的部分（设备图元、形状、参数副标签、关系视觉语法、
自动边图例、边标签）移植进我方引擎，属于**低风险高收益**的纯增量升级。按用户要求
**已推 GitHub、未提交平台**；是否提交、何时提交待用户决定。
