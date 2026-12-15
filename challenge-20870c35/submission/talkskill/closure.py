"""Rubric-loop closure: goal → audience → narrative → per-page → Q&A → conclusion.

The scoring rubric asks whether report goal, audience positioning, narrative
order, per-page key messages and Q&A preparation form a closed loop, and whether
speaker notes match the page conclusion and the conclusion strength matches the
evidence. This module turns each of those questions into a per-item record with
pass / warn / fail and concrete evidence, written into result.json and
deliverable.md so a reviewer can see exactly what was checked.
"""
from __future__ import annotations

from . import material as mat

CATEGORY_WORDS = {
    "mechanism": ("mechanism", "为什么", "机制", "原理", "why", "how"),
    "data": ("data", "数据", "样本", "测量", "dataset", "sample", "n =", "n="),
    "control": ("control", "confound", "对照", "基线", "公平", "baseline", "fair"),
    "limitation": ("limitation", "局限", "限制", "边界", "不足", "failure case"),
}

_STRENGTH_RANK = {"strong": 0, "moderate": 1, "weak": 2}


def _norm(s):
    return mat.normalize_for_match(s)


def _strengths(slide):
    return [
        _STRENGTH_RANK.get(str(e.get("strength", "moderate")).lower(), 1)
        for e in slide.get("evidence", []) or []
        if e.get("strength")
    ]


def _item(key, label, status, detail, evidence=None, fix=""):
    return {
        "id": key,
        "label": label,
        "status": status,  # pass | warn | fail
        "detail": detail,
        "evidence": evidence or [],
        "fix": fix,
    }


def _qa_categories(plan):
    present = set()
    for q in plan.get("qa", []) or []:
        text = _norm(f"{q.get('kind', '')} {q.get('question', '')} {q.get('answer', '')}")
        for cat, words in CATEGORY_WORDS.items():
            if any(_norm(w) in text for w in words):
                present.add(cat)
    return present


def _concerns_uncovered(plan):
    """Focus questions with no lexical overlap with any Q&A entry (advisory)."""
    qa_text = _norm(" ".join(
        f"{q.get('question', '')} {q.get('answer', '')}" for q in plan.get("qa", []) or []
    ))
    out = []
    for fq in (plan.get("audience_analysis") or {}).get("focus_questions") or []:
        n = _norm(fq)
        grams = {n[i:i + 2] for i in range(len(n) - 1)} if len(n) >= 4 else {n}
        if not any(g in qa_text for g in grams):
            out.append(fq)
    return out


def build_closure(plan, timing, issues, deck_info, render_info, files):
    """Return {items, summary} for the ten rubric-loop checks."""
    items = []
    slides = plan.get("slides", []) or []
    sections = [s.get("section") for s in slides]
    issue_codes = {i.get("code") for i in issues or []}

    # 1. Report goal
    goal = str(plan.get("goal", "") or "").strip()
    if goal and "goal_vague" not in issue_codes:
        items.append(_item("goal", "报告目标明确", "pass", f"goal={goal}",
                           [f"plan.goal = {goal}"]))
    elif goal:
        items.append(_item("goal", "报告目标明确", "warn",
                           f"goal={goal} 只说明「介绍论文」，未说明听众应获得什么",
                           [f"plan.goal = {goal}"],
                           "写成听众散场时应能相信/决定/复述的一句话"))
    else:
        items.append(_item("goal", "报告目标明确", "fail", "plan.goal 为空",
                           [], "写出听众散场时应能复述/相信的一句话目标"))

    # 2. Audience positioning
    aa = plan.get("audience_analysis") or {}
    known = aa.get("known_concepts") or []
    unknown = aa.get("unknown_concepts") or []
    focus = aa.get("focus_questions") or []
    if "audience_profile_mismatch" in issue_codes:
        items.append(_item("audience", "听众定位（已知/未知概念与关注点）", "fail",
                           "audience_analysis.profile 与 case 指定听众不一致",
                           [], "改用 case 的听众画像"))
    elif aa.get("profile") and (known or unknown):
        items.append(_item(
            "audience", "听众定位（已知/未知概念与关注点）", "pass",
            f"profile={aa.get('profile')}；已知 {len(known)}、需解释 {len(unknown)}、关注点 {len(focus)}",
            [f"assets/audience_profiles.json → {aa.get('profile')}"],
        ))
    else:
        items.append(_item(
            "audience", "听众定位（已知/未知概念与关注点）", "fail",
            "audience_analysis 缺 profile 或 known/unknown_concepts",
            [], "按 assets/audience_profiles.json 选画像，列已知概念、需解释术语与 2-3 个关注点",
        ))

    # 3. Narrative arc
    def first(sec):
        return sections.index(sec) if sec in sections else None

    idx = {sec: first(sec) for sec in ("title", "problem", "method", "results", "conclusion")}
    arc_problems = []
    if idx["title"] is not None and idx["title"] != 0:
        arc_problems.append("标题页不在第 1 页")
    for a, b in (("problem", "method"), ("method", "results"), ("results", "conclusion")):
        if idx[a] is not None and idx[b] is not None and idx[a] > idx[b]:
            arc_problems.append(f"{a} 在 {b} 之后")
    has_limitation = any(
        s.get("layout_hint") == "limitation"
        or any(w in str(s.get("title", "")) for w in ("局限", "限制", "边界", "不足", "limitation"))
        for s in slides
    )
    if not has_limitation:
        arc_problems.append("没有局限页")
    if arc_problems:
        items.append(_item("narrative", "叙事顺序（问题→方法→结果→结论，含局限页）",
                           "fail", "；".join(arc_problems),
                           [f"sections = {sections}"], "重排 section 顺序并补一页 limitation"))
    else:
        items.append(_item("narrative", "叙事顺序（问题→方法→结果→结论，含局限页）",
                           "pass", "标题页在最前，问题→方法→结果→结论，含局限页",
                           [f"sections = {sections}"]))

    # 4. Per-page claim + evidence
    no_claim = [s["id"] for s in slides if s.get("section") != "title" and not str(s.get("claim", "")).strip()]
    no_evidence = [s["id"] for s in slides
                   if s.get("section") != "title" and not s.get("evidence")]
    bad_locator = [s["id"] for s in slides for e in s.get("evidence", []) or []
                   if not e.get("locator") or not e.get("quote")]
    if no_claim or no_evidence or bad_locator:
        items.append(_item("page_claim", "逐页一条主张 + 证据定位", "fail",
                           f"缺 claim {no_claim or '无'}；缺 evidence {no_evidence or '无'}；"
                           f"locator/quote 不全 {sorted(set(bad_locator)) or '无'}",
                           [], "每页补一条 ≤45 字 claim 与至少一条 {locator, quote} 证据"))
    else:
        items.append(_item("page_claim", "逐页一条主张 + 证据定位", "pass",
                           f"{len(slides)} 页均有 claim 与 locator+quote"))

    # 5. Speaker notes ↔ page conclusion
    empty_notes = [s["id"] for s in slides
                   if s.get("section") != "title" and not str((s.get("note") or {}).get("core", "")).strip()]
    dup_notes = [i for i in issues or [] if i.get("code") == "notes_duplicate_visible"]
    if empty_notes:
        items.append(_item("notes", "讲解备注与页面结论对应", "fail",
                           f"空备注页：{empty_notes}", [], "为每页写 note.core：讲什么、为什么、如何过渡"))
    elif dup_notes:
        items.append(_item("notes", "讲解备注与页面结论对应", "warn",
                           f"{len(dup_notes)} 页备注复读页面文字", [i.get("message", "") for i in dup_notes],
                           "把 note.core 改写成讲出来的补充、提醒与过渡"))
    else:
        items.append(_item("notes", "讲解备注与页面结论对应", "pass",
                           "每页均有非空备注，且未检出复读页面"))

    # 6. Q&A coverage
    qa = plan.get("qa", []) or []
    cats = _qa_categories(plan)
    missing_cats = [c for c in CATEGORY_WORDS if c not in cats]
    kinds = {q.get("kind") for q in qa}
    if not qa:
        items.append(_item("qa", "问答准备（机制/数据/对照/局限 + 敌意探针）", "fail",
                           "没有任何问答", [], "补 5-8 条问答，含两条敌意探针"))
    else:
        has_adv = {"adversarial_confounding", "adversarial_generalization"} <= kinds
        status = "pass" if (has_adv and not missing_cats) else "warn"
        detail = f"{len(qa)} 条问答；覆盖 {sorted(cats) or '无'}"
        if missing_cats:
            detail += f"；缺类别 {missing_cats}"
        if not has_adv:
            detail += "；两条敌意探针不齐"
        items.append(_item("qa", "问答准备（机制/数据/对照/局限 + 敌意探针）", status, detail,
                           [f"qa ids = {[q.get('id') for q in qa]}"],
                           "补齐 mechanism/data/control/limitation 与两条敌意探针"))

    # 7. Conclusion strength vs evidence
    result_slides = [s for s in slides if s.get("section") == "results" and _strengths(s)]
    concl_slides = [s for s in slides if s.get("section") == "conclusion" and _strengths(s)]
    if not concl_slides:
        items.append(_item("conclusion_strength", "结论强度与证据匹配", "fail",
                           "没有结论页或结论页无证据强度", [], "补结论页并为证据标注 strength"))
    elif not result_slides:
        items.append(_item("conclusion_strength", "结论强度与证据匹配", "warn",
                           "没有带强度标注的结果页，无法比较", [], "为结果页证据标注 strength"))
    else:
        weakest_result = max(min(_strengths(s)) for s in result_slides)
        overstated = [s["id"] for s in concl_slides if min(_strengths(s)) < weakest_result]
        if overstated:
            items.append(_item("conclusion_strength", "结论强度与证据匹配", "fail",
                               f"结论页 {overstated} 的证据强度高于最弱结果页；"
                               "结论不得强于它所依据的最弱结果",
                               [], "降低结论措辞或补更强证据"))
        else:
            items.append(_item("conclusion_strength", "结论强度与证据匹配", "pass",
                               "结论页证据强度不高于最弱结果页"))

    # 8. Evidence binding (numbers/quotes traceable)
    binding_codes = {"claim_number_not_in_quote", "quote_not_verbatim", "quote_not_verbatim_pdf",
                     "locator_file_unknown", "key_number_not_visible", "deck_key_number_missing"}
    hit = sorted(issue_codes & binding_codes)
    if hit:
        items.append(_item("evidence_binding", "页级证据绑定（数字/引文可回溯）", "warn",
                           f"存在相关告警：{hit}", [], "回材料逐字核对 quote 与数字"))
    else:
        items.append(_item("evidence_binding", "页级证据绑定（数字/引文可回溯）", "pass",
                           "未检出数字无出处、引文不逐字或 locator 未知"))

    # 9. Render preview
    if render_info.get("pdf"):
        items.append(_item("render", "导出渲染（PDF/PNG 可打开）", "pass",
                           f"pdf={render_info.get('pdf')}；png {len(render_info.get('pngs') or [])} 张"))
    else:
        items.append(_item("render", "导出渲染（PDF/PNG 可打开）", "fail",
                           f"render.status={render_info.get('status')}；{render_info.get('error') or 'no pdf'}",
                           [], "检查 soffice/pdftoppm/中文字体；仍失败则如实 partial"))

    # 10. Timing budget
    if timing.get("overtime_plan", {}).get("still_over_budget"):
        items.append(_item("timing", "时间预算（估算 ≤ 可用时长）", "fail",
                           "削减所有非必须页后仍超预算", [], "压缩必讲页或与听众确认时长"))
    elif timing.get("over_budget"):
        items.append(_item("timing", "时间预算（估算 ≤ 可用时长）", "warn",
                           "原计划超预算，低优先级页已移入备用",
                           [f"kept={timing['overtime_plan'].get('kept')}"]))
    else:
        items.append(_item("timing", "时间预算（估算 ≤ 可用时长）", "pass",
                           f"估算 {timing.get('estimated_content_seconds')}s ≤ "
                           f"预算 {timing.get('content_budget_seconds')}s（语速估算，非实测）"))

    summary = {
        "total": len(items),
        "pass": sum(1 for i in items if i["status"] == "pass"),
        "warn": sum(1 for i in items if i["status"] == "warn"),
        "fail": sum(1 for i in items if i["status"] == "fail"),
    }
    return {"items": items, "summary": summary}
