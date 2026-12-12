# Real-material test fixtures（非官方固定案例）

这三组材料是**公开可获取的真实科研文本**，仅用于本地回归测试本 Skill 在真实
复杂度下的表现。它们**不是**平台隐藏的三个固定案例，也**不会**随提交上传为
「预制答案」。

| 材料 | 来源 | 许可 | 覆盖能力 |
|---|---|---|---|
| `material1_apparatus.txt` | Detry et al., IEEE Open J. Eng. Med. Biol. 2025（DOI 10.1109/OJEMB.2025.3555807） | CC BY 4.0 | 装置图：多泵/旋塞阀 manifold/光路/光谱仪/天平（18 部件 17 连接 4 类流） |
| `material2_route.txt` | Ahmed et al., BMC Cancer 2024（DOI 10.1186/s12885-024-13204-7） | CC BY 4.0 | 技术路线：检索/筛选/提取/评价/综合 5 阶段 11 步骤（含并行与反馈） |
| `material3_pathway.txt` | Guo et al., Signal Transduct. Target. Ther. 2024（DOI 10.1038/s41392-024-01757-9） | CC BY 4.0 | 生物机制图：经典 NF-κB 通路（激活/抑制/负反馈） |

对应 `spec1/2/3_*.json` 是从上述材料中**手工抽取**的结构化中间表示（部件/连接，
阶段/步骤，实体/关系），用于驱动确定性绘图管线。文本摘录经 NCBI efetch 获取，
部分内联图形化的单位已还原并注明。
