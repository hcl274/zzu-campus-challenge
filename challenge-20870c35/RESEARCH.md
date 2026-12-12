# 公开检索记录（challenge-20870c35）

检索时间：2026-12-12。以下链接均为检索时实际可访问的 URL；许可证一栏只在仓库页明确显示 LICENSE 时才标注，否则写「未确认」。仅作技术调研参考，本仓库不引用、不复制任何他人代码。

## 一、本题公开参赛作品（GitHub 仓库搜索命中）

GitHub 仓库搜索 `challenge-20870c35` 命中 9 个公开仓库（多为郑大分站赛选手提交）。以下为本调研实际读取过的 4 个：

| 仓库 | 可借鉴技术 | 许可证 |
|---|---|---|
| https://github.com/sprw-li/academic-deck-organizer | LLM 只写 spec.json，脚本包办排版导出；每页数字带 `locator`+逐字 `quote`；10 个 gate 校验 + result.json 契约 | 未确认 |
| https://github.com/lishenginzzu/zzu-p2-q8-academic-presentation-organizer | `audience_profiles.yaml` 6 类听众画像+章节时间比；4 轴问答矩阵+备用页；plan/deck/render 全链路校验 | 未确认 |
| https://github.com/hdciabichb/zzu-q8-talk-plan | `talk_plan.json` 单一事实源；证据 locator/quote/supports；时间自洽检查（备用页=0 分钟） | 未确认 |
| https://github.com/CFZWzsc/bohr-p4-challenge-20870c35 | 听众先验分级；证据强度 4 级；中文 220 字/分 + 单页<0.5 分钟/总偏差>10% 检查；问答绑定页面 | 未确认 |

结论：**本题存在公开参赛作品**，且普遍采用「spec-first + 证据 locator/quote + 时间自检」范式。因此本作品不复制其实现，仅在公开通用范式（spec 驱动、证据可追溯、时间约束）之上做独立实现与差异化。

## 二、相关开源项目（非本题）

| 项目 | 许可证 | 核心做法 | 与本题差距 |
|---|---|---|---|
| https://github.com/hanlulong/econ-slides-skill | MIT | 论文→Beamer；15–90 分钟硬时钟；条件问答预留 | 输出 Beamer 非 PPTX；听众建模粗 |
| https://github.com/Chen-Po/research-slides-skill | MIT | journal-club/进度双架构；数字逐条回源；隐藏备用页 | 无时长/语速预算、无问答 |
| https://github.com/HKUDS/Paper2Slides | MIT | RAG 源链接防漂移；`--length` 参数 | 无听众建模/逐页时间/问答 |
| https://github.com/gabberflast/academic-pptx-skill | MIT | 动作标题 + 幽灵甲板测试 | 无时间预算/问答 |
| https://github.com/aws-samples/sample-spec-driven-presentation-maker | MIT-0 | spec-first，brief 含受众 | 通用企业演示，非科研汇报 |
| https://github.com/archlizheng/presentation-script-coach | 未确认 | 逐页讲稿+时间预算+Q&A；CJK 字/分确定性报 OVERRUN | 不生成 slides，需已有 PPT |
| https://github.com/AI272/speaker | 未确认 | 读 .pptx+OCR+视觉复核；中英语速（英 110 wpm/中 165 字/分）；逐页词数预算 | 无内容取舍、无问答 |

## 三、五个关键能力的成熟度与空白

- 听众建模：多为粗粒度 persona/level；**「听众已知/未知概念清单」与论文概念依赖对齐、自动生成术语释义**几乎缺失。
- 内容取舍/信息压缩：动作标题、每页≤120 词已有；**「取舍理由+证据位置」的显式记录**不普遍。
- 时长约束：逐页预算与超时「检测」已有；**超时后按优先级自动重排内容**几乎无人做。
- 讲稿/备注：逐字稿+提词器较成熟。
- 问答准备：能生成问答，但**问答与页面主张/证据的口径一致性校验**缺失。

## 四、本作品的差异化落点

1. 听众先验知识的显式建模：`unknown_concepts` 逐项带 `gloss` 与 `source_locator`，驱动背景占比与术语解释。
2. 逐页时间预算 + 超时自动重排：按优先级把低优先级/长页移入备用附录，绝不静默删除证据。
3. 页级证据映射：每页 claim 的数值回验到 `locator`+`quote`（`claim_number_not_in_quote` 检查）。
4. 问答口径一致性：Q&A 答案与所引用页面做数值交叉校验。
5. 中英统一语速下限模型，并显式标注「估算、非实测试讲」。
