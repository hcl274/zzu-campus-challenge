# 最小调用示例（示意，非正式案例结果）

> 本示例只说明接口与流程；示意输入输出**不是**平台正式案例的结果，正式结果由平台用固定案例运行产生。

## 1. 输入目录 `/input`

```
/input/
├── case.json
├── task.md
├── template.pptx      # 目标模板（含母版/版式/主题）
├── paper.pdf          # 论文（或 .md/.txt）
└── start.pptx         # 可选：起始演示稿
```

`case.json` 示例：

```json
{
  "case_id": "example-case",
  "task_instruction": "把论文迁移到 16:9 模板，保留图号与数值",
  "output_contract": {
    "pptx": {"type": "file", "description": "editable pptx with inherited master/layout"},
    "pdf": {"type": "file", "description": "rendered pdf"},
    "deviations": {"type": "file", "description": "per-page deviation record"}
  }
}
```

## 2. 运行

```bash
python3 -m slidefit.run --input /input --task /input/task.md \
    --work /app/work --out /app/output
```

## 3. 输出 `/app/output`

```
presentation.pptx              # 真实继承母版/版式的可编辑文件
presentation.pdf  slide-*.png  # 渲染预览
result.json                    # case_id + output_contract + status/sources/uncertainty
template_catalog.json          # 模板母版/版式/主题/占位符索引
verification.json              # OOXML 继承关系核查
consistency.json               # 图号/数值单位一致性
deviations.json/.md            # 逐页偏差
page_evidence_mapping.json     # 页级证据映射
```

## 4. 结果判读

- `verification.json.ok == true` → 母版/版式/主题继承链真实成立；
- `consistency.json.verdict == "ok"` → 图号与数值单位无缺失；
- `result.json.status` 为 `success/partial/failed`，`partial`/`failed` 时看 `uncertainty` 与 `deviations.md`。
