# 多智能体多轮测试记录（challenge-98e5a474）

对 Skill 做两轮多智能体测试：第一轮 5 个并行子代理分别覆盖健壮性/布局/编辑/契约导出质检/区室反馈确定性；第二轮修复后回归。

## 第一轮发现（已修复）

### 崩溃类（exit=1 + traceback + 残留草稿掩盖）
| 问题 | 根因 | 修复 |
|---|---|---|
| 非字符串 `label`（如 `123`）崩溃 | `extract.py` `.strip()` 未类型化 | `str()` 强转 + 类型校验 |
| 空区室成员 + 游离实体崩溃 | `layout.py` `free` 列表放入 dict 后当 key | 改为放 `e["id"]` |
| 非数字 `style.font_size` 崩溃 | `svg.py`/`validate.py` `float()` | 全部改为安全 `_num()` |
| 编辑 op 缺 `label` 崩溃 | `svg.py` `op["label"]` 直接取键 | 缺字段记 `missing_field` 而非崩溃 |
| `inspect_png` 坏输入崩溃 | 返回 list/tuple 不一致 | 统一返回 `(issues, meta)` |
| 非法 spec.json 未捕获 | `read_json` 无 try | 捕获并友好报错 exit=2 |

### 正确性/可靠性类
| 问题 | 根因 | 修复 |
|---|---|---|
| flow 反馈环不可达 | Kahn 把环上节点塌缩到同一列，`source.x>target.x` 永不成立 | DFS 检测回边→去除回边→最长路径分层，回边列真实分离 |
| 反馈弧穿过中间节点/越出画布 | 旧曲线竖直隆起过大 | 改为向下固定弧度（k=45）+ 画布底部预留 70px |
| 自环画成零长度线段 + 误报双向因果矛盾 | 未特判自环 | 自环画弧形；`detect_contradictions` 跳过自环 |
| 长标签节点越出画布 | flow 宽度用常量 `min_node_w` | 列宽按实际节点宽度自适应累加 |
| 无证引用不影响 status | `source_check` 未接入 issue | 未锚定 quote 记 `quote_not_anchored` warning |
| 契约 `exports` 键撞内部字段/未知键假阳性回填 | `fill_output_contract` 先判 `key in result` | 显式语义映射 + 未知键诚实留空 |
| 草稿掩盖崩溃 | 草稿先写、崩溃后未覆盖 | 顶层 `try/except` 写 `status=failed` + error/traceback |
| 重复实体 id 静默改名 | `_safe_id` 无告警 | 记 `duplicate_id` warning |
| isolated 警告缺 `code` | 漏写 | 补 `code` 字段 |
| matplotlib 回退丢区室/中文 | `_draw_matplotlib` 不画区室、DejaVu 无中文 | 补区室 + CJK 字体栈 |
| LibreOffice 并发锁竞争导致渲染抖动 | 共享 profile | `-env:UserInstallation` 隔离 profile |

## 第二轮回归结果

- 4 个基线场景：flow/hierarchy/compartment 均 `success`（0 问题）；concept 网络正确报缺证+矛盾为 `partial`。
- 7 个第一轮崩溃用例全部转为优雅降级（exit=0、result.json 有 status 与 error 说明、无 traceback）。
- 反馈环：`c→a` 正确标记 `data-feedback=true` 并画成下方虚线弧（T-bar 抑制端）。
- 自环：弧形环、无伪矛盾。
- 确定性：同 spec 两次运行 `figure.svg` md5 一致、PDF 渲染器均为 libreoffice（不再抖动）。

## 测试命令

```bash
cd challenge-98e5a474
python3 submission/src/runner.py --selfcheck
for t in flow_signal_pathway hierarchy_cell concept_network compartment_circadian; do
  python3 submission/src/runner.py --spec tests/spec_$t.json --work /tmp/w_$t --out /tmp/o_$t
done
```
