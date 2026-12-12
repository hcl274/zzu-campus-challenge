# 学术 PPT 模板与格式适配 Skill — 使用说明

对应赛题：**P2-09 学术 PPT 模板与格式适配**（`ppt-710fbc72`）。

## 一句话说明

把论文/已有演示稿迁移到指定 PPT 模板，真实继承目标母版/版式/主题，保留科学内容与可编辑性，并做 OOXML 校验 + PDF/PNG 渲染复核 + 逐页偏差记录。

**本轮重点能力**：页脚/日期/native 页码（`a:fld type="slidenum"`）恢复、输出数字逐字溯源门禁、主题 latin/ea/cs 三族字体、theme SHA-256 指纹、正文溢出移入备注、确定性（可复跑）输出、output_contract 类型保持与未映射字段诚实占位。

## 目录

```
ppt-710fbc72/
├── SKILL.md                # Skill 本体
├── SKILL_DETAILS.md        # Skill 详细技术说明（架构/核心机制/评分对齐/限制）
├── ITERATIONS.md           # 迭代记录（每轮发现的问题与更新内容）
├── SUBMISSION.md           # 好任务/好作品/好效果
├── RESEARCH.md             # 同赛题开源调研记录（可借鉴思路）
├── README.md               # 本文档
├── checklist.md            # 渲染目检清单
├── GITHUB_URL.txt          # 作品公开链接
├── slidefit/               # 实现包（python3 -m slidefit.run）
│   ├── run.py              # 编排入口 + output_contract 镜像
│   ├── template.py         # 模板解析（母版/版式/主题/占位符/theme 指纹）
│   ├── content.py          # 内容抽取（论文/起始稿，正文按段落拆分）
│   ├── apply.py            # 角色识别、版式匹配、真实继承、页脚/页码恢复
│   ├── verify.py           # OOXML 关系与占位符/媒体/native 页码校验
│   ├── consistency.py      # 图号/数值单位一致性 + 数字逐字门禁
│   ├── render.py           # LibreOffice PDF/PNG
│   └── utils.py            # 单位换算/字体/折行估算/确定性 zip
├── examples/               # 最小调用示例（文本）
└── tests/                  # 本地测试与合成夹具（12 基础 + 11 扩展）
```

## 快速开始

```bash
# 依赖（缺啥装啥）
python3 -m pip install python-pptx lxml Pillow

# 一条命令
python3 -m slidefit.run --input /input --task /input/task.md \
    --work /app/work --out /app/output
```

输入目录需含：目标模板 `.pptx/.potx` + 论文 `.pdf/.md/.txt`（可选起始稿 `.pptx`）+ `case.json`。

## 本地自测

```bash
cd tests && python3 run_tests.py
```

测试用合成夹具覆盖：16:9 目标模板迁移、起始稿 4:3→16:9、长标题、多图页面、宽表格、图片缺失、备注迁移、重复运行。测试会断言 `verification.json.ok == True`、页面尺寸来自目标模板、图号/数值无缺失、降级有记录。
