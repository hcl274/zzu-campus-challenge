# 学术 PPT 模板与格式适配 Skill — 使用说明

对应赛题：**P2-09 学术 PPT 模板与格式适配**（`ppt-710fbc72`）。

## 一句话说明

把论文/已有演示稿迁移到指定 PPT 模板，真实继承目标母版/版式/主题，保留科学内容与可编辑性，并做 OOXML 校验 + PDF/PNG 渲染复核 + 逐页偏差记录。

**最近一轮（R4）重点能力**：**回到被验证的 v4 核心运行路径** + **输出卫生硬断言**（`/app/output` 只保留一个 `presentation.pptx`，对照基线稿放 `/app/work`，防评分方取错文件）+ **result.json 骨架先行**（失败也留下可核验记录）+ **输入发现修复**（模板/起始稿归类只看文件名并按优先级，路径中的 template 子串不再造成误判）；保留逐页对账、无模板基线五维量化增益、四态数字门禁、执行预算协议、页脚/native 页码恢复、theme 指纹、确定性输出。

## 目录

```
ppt-710fbc72/
├── SKILL.md                # Skill 本体
├── SKILL_DETAILS.md        # Skill 详细技术说明（架构/核心机制/评分对齐/限制）
├── ITERATIONS.md           # 迭代记录（每轮发现的问题与更新内容）
├── SUBMISSION.md           # 好任务/好作品/好效果（含量化增益表）
├── RESEARCH.md             # 同赛题开源调研记录（可借鉴思路）
├── README.md               # 本文档
├── checklist.md            # 渲染目检清单
├── LICENSE                 # MIT
├── GITHUB_URL.txt          # 作品公开链接（两行：URL + SKILL.md）
├── slidefit/               # 实现包（python3 -m slidefit.run）
│   ├── run.py              # 编排入口 + 预算守卫 + output_contract 镜像
│   ├── template.py         # 模板解析（母版/版式/主题/占位符/theme 指纹）
│   ├── content.py          # 内容抽取（论文/起始稿，正文按段落拆分）
│   ├── apply.py            # 角色识别、版式匹配、真实继承、页脚/页码恢复
│   ├── verify.py           # OOXML 关系与占位符/媒体/native 页码校验
│   ├── consistency.py      # 图号/数值单位一致性 + 四态数字门禁
│   ├── evidence.py         # 逐页对账：format_fit/继承链/effective_level/几何审计
│   ├── baseline.py         # 无模板基线双份构建 + 五维量化增益
│   ├── evidence.py         # 逐页对账：format_fit/继承链/effective_level/几何审计
│   ├── baseline.py         # 无模板基线对照（写 /app/work）+ 五维量化增益
│   ├── render.py           # LibreOffice PDF/PNG 渲染复核
│   └── utils.py            # 单位换算/字体/折行估算/输入发现/确定性 zip
├── examples/               # 最小调用示例（文本）
└── tests/                  # 本地测试与合成夹具（12 基础 + 58 扩展）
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
