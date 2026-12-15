# 中文动词词表 (Chinese verb lexicon)

Single source of truth: `src/lexicon_cn.py` (`CN_RELATION_LEXICON`), used by
`extract.normalize_relation_type` and by the direction audit. Use it whenever the
material is Chinese: pick the relation type from the verb, and keep the sentence
as the verbatim quote.

| 中文动词 | relation type | badge | 例句方向 |
|---|---|---|---|
| 促进 / 激活 / 增强 / 诱导 / 上调 / 驱动 / 触发 | `activates` | — | A 促进 B |
| 刺激 | `stimulates` | — | A 刺激 B |
| 抑制 / 阻断 / 下调 / 减弱 / 削弱 / 拮抗 | `inhibits` | — | A 抑制 B |
| 结合 | `binds` | — | A 与 B 结合（无向） |
| 相互作用 / 互作 | `interacts` | — | A 与 B 互作（无向） |
| 关联 | `associates` | — | A 与 B 相关（无向） |
| 磷酸化 | `phosphorylates` | `+P` | A 磷酸化 B |
| 去磷酸化 | `dephosphorylates` | `-P` | A 使 B 去磷酸化 |
| 泛素化 | `ubiquitinates` | `Ub` | A 泛素化 B |
| 多聚泛素化 | `polyubiquitinates` | `Ub(n)` | A 多聚泛素化 B |
| 乙酰化 | `acetylates` | `Ac` | A 乙酰化 B |
| 甲基化 | `methylates` | `Me` | A 甲基化 B |
| 苏木化 / SUMO化 | `sumoylates` | `SUMO` | A 使 B SUMO 化 |
| 羟化 | `hydroxylates` | `OH` | A 羟化 B |
| 修饰 | `modifies` | `M` | A 修饰 B |
| 募集 / 招募 | `recruits` | — | A 募集 B 至细胞膜 |
| 转运 / 易位 | `translocates` | — | A 将 B 转运入核 |
| 运输 | `transports` | — | A 运输 B |
| 分泌 / 释放 | `secretes` | — | A 分泌 B |
| 转化 | `converts` | — | A 将 B 转化为 C |
| 催化 | `catalyzes` | — | A 催化 B 的生成 |
| 切割 / 裂解 | `cleaves` | `Cut` | A 切割 B |
| 降解 | `degrades` | `Deg` | A 降解 B |
| 转录调控 | `transcriptionally_regulates` | `Tx` | A 转录调控 B |
| 翻译 | `translates` | `Tl` | A 翻译生成 B |
| 产生 / 生成 | `produces` | — | A 产生 B |
| 调控 / 调节 / 影响 | `regulates` | — | A 调控 B（方向未说明，勿猜符号） |

## 中文句式的方向判定

| 句式 | 判定 | 例 |
|---|---|---|
| A 被 B 磷酸化 / 激活 / 抑制 | B → A，类型取句中动词 | 「B 被 A 磷酸化」⇒ A `phosphorylates` B |
| B 的激活依赖于 A | A → B | 「B 的激活依赖于 A」⇒ A `activates` B |
| B 位于 A 的下游 | A → B | 「B 位于 A 的下游」⇒ A → B |
| 敲除 A 后 B 升高 / 增加 | A ⊣ B（双否定） | 「敲除 A 后 B 表达明显升高」⇒ A `inhibits` B |
| 敲除 A 后 B 降低 / 下调 | A → B（双否定） | 「敲除 A 后 B 表达明显下调」⇒ A `activates` B |
| A 缺失后 B 升高 | A ⊣ B | 同上，语序为「A 缺失后…」 |
| A 为 B 所必需 | B → A | 「A 为 B 所必需」⇒ B `activates` A |

无空格的中文文本在去空格副本上匹配；CJK 没有词边界，短词优先，避免
「结合」吞掉「磷酸化结合位点」这类短语。

## 图例语言

图例自动生成四语言标题（图例 / Legend / Leyenda / Légende），条目名取自
实体类别与关系类型；`spec.title`、`spec.conclusion` 可用中文，缺字体时
自动回退 sans-serif 并在 `human_confirm` 中记录。
