# -*- coding: utf-8 -*-
"""Chinese biology-verb lexicon: single source of truth.

Maps Chinese mechanism verbs to the English relation grammar used by
model.RELATION_TYPES (type -> arrow/line semantics), with the badge a
modification relation draws on its target and a canonical example sentence
with the direction marked (A -> B).

Reusable standalone resource: no imports from the rest of the skill, so other
tools can adopt it directly.  Used by extract.normalize_relation_type,
extract's direction audit and SKILL.md appendix A.
"""

CN_RELATION_LEXICON = {
    # positive regulation
    "促进": ("activates", None, "A 促进 B"),
    "激活": ("activates", None, "A 激活 B"),
    "增强": ("activates", None, "A 增强 B 的活性"),
    "诱导": ("activates", None, "A 诱导 B 表达"),
    "上调": ("activates", None, "A 上调 B"),
    "刺激": ("stimulates", None, "A 刺激 B"),
    "驱动": ("activates", None, "A 驱动 B"),
    "触发": ("activates", None, "A 触发 B"),
    # negative regulation
    "抑制": ("inhibits", None, "A 抑制 B"),
    "阻断": ("inhibits", None, "A 阻断 B"),
    "下调": ("inhibits", None, "A 下调 B"),
    "减弱": ("inhibits", None, "A 减弱 B"),
    "削弱": ("inhibits", None, "A 削弱 B"),
    "拮抗": ("inhibits", None, "A 拮抗 B"),
    # binding / association
    "结合": ("binds", None, "A 与 B 结合"),
    "相互作用": ("interacts", None, "A 与 B 相互作用"),
    "互作": ("interacts", None, "A 与 B 互作"),
    "关联": ("associates", None, "A 与 B 相关"),
    # modification
    "磷酸化": ("phosphorylates", "+P", "A 磷酸化 B"),
    "去磷酸化": ("dephosphorylates", "-P", "A 使 B 去磷酸化"),
    "泛素化": ("ubiquitinates", "Ub", "A 泛素化 B"),
    "多聚泛素化": ("polyubiquitinates", "Ub(n)", "A 多聚泛素化 B"),
    "乙酰化": ("acetylates", "Ac", "A 乙酰化 B"),
    "甲基化": ("methylates", "Me", "A 甲基化 B"),
    "苏木化": ("sumoylates", "SUMO", "A 苏木化 B"),
    "SUMO化": ("sumoylates", "SUMO", "A 使 B SUMO 化"),
    "羟化": ("hydroxylates", "OH", "A 羟化 B"),
    "修饰": ("modifies", "M", "A 修饰 B"),
    # movement / transport
    "募集": ("recruits", None, "A 募集 B"),
    "招募": ("recruits", None, "A 招募 B 至细胞膜"),
    "转运": ("translocates", None, "A 将 B 转运入核"),
    "易位": ("translocates", None, "A 易位至核"),
    "运输": ("transports", None, "A 运输 B"),
    "分泌": ("secretes", None, "A 分泌 B"),
    "释放": ("secretes", None, "A 释放 B"),
    # conversion / metabolism
    "转化": ("converts", None, "A 将 B 转化为 C"),
    "催化": ("catalyzes", None, "A 催化 B 的生成"),
    "切割": ("cleaves", None, "A 切割 B"),
    "裂解": ("cleaves", None, "A 裂解 B"),
    "降解": ("degrades", None, "A 降解 B"),
    # gene expression
    "转录调控": ("transcriptionally_regulates", "Tx", "A 转录调控 B"),
    "翻译": ("translates", "Tl", "A 翻译生成 B"),
    "产生": ("produces", None, "A 产生 B"),
    "生成": ("produces", None, "A 生成 B"),
    # generic
    "调控": ("regulates", None, "A 调控 B（方向未说明）"),
    "调节": ("regulates", None, "A 调节 B（方向未说明）"),
    "影响": ("regulates", None, "A 影响 B（方向未说明）"),
}


def cn_type(verb):
    """Return the English relation type for a Chinese verb, or None."""
    if not verb:
        return None
    return CN_RELATION_LEXICON.get(verb.strip(), (None, None, None))[0]


def cn_badge(verb):
    """PTM badge for a Chinese modification verb, or None."""
    if not verb:
        return None
    return CN_RELATION_LEXICON.get(verb.strip(), (None, None, None))[1]
