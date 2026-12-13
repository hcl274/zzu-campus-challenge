"""Consistency checks: evidence binding, Q&A coherence, timing sanity.

These are *quality gates*, not scientific truth. They catch the mechanical
failure modes the scoring rubric names: claims without a source, slides too
dense for their time, Q&A that drifts from the slide evidence, and slides that
exceed a fixed page budget.
"""
from __future__ import annotations

import os
import re

from . import model

REQUIRED_SECTIONS = ["problem", "method", "results", "conclusion"]
DENSE_SLIDE_SECONDS = 180.0


def numbers_in(text: str):
    s = str(text)
    # Unicode math folding: superscripts and ×10^n collapse into one token,
    # ±/– fold to a plain sign, so a claim quoting "2.4×10⁻¹⁹" still matches
    # the source's "2.4 × 10−19".
    s = s.translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-"))
    s = re.sub(r"[\u2212\u2013\u2014]", "-", s)
    s = re.sub(r"(?<=\d)\s*[×xX*]\s*10\s*\^?\s*([+-]?\d+)", r"e\1", s)
    s = re.sub(r"±", r"+/-", s)
    # Negative lookbehind drops chemical-formula subscripts ("N4", "Fe3O4")
    # and fraction denominators ("E1/2"), which are not measured values.
    return set(
        re.findall(
            r"(?<![A-Za-z0-9_/])\d+(?:\.\d+)?(?:[eE][+-]?\d+)?%?",
            s,
        )
    )


def _norm(text: str) -> str:
    from . import material as mat

    return mat.normalize_for_match(text)


def _slide_visible_text(s: dict) -> str:
    return " ".join([s["title"], s["claim"]] + (s.get("bullets", []) or []))


def _char_grams(text: str, n: int = 4):
    t = _norm(text)
    if len(t) < n:
        return {t}
    return {t[i : i + n] for i in range(len(t) - n + 1)}


NOT_ANSWERABLE_MARKER = re.compile(
    r"缺少|未报告|未给出|数据缺失|尚无|not reported|no evidence|not available|unknown",
    re.IGNORECASE,
)


def run_checks(plan: dict, timing: dict) -> list:
    issues = []

    # 1. Narrative coverage
    present = {s["section"] for s in plan["slides"]}
    for sec in REQUIRED_SECTIONS:
        if sec not in present:
            issues.append(
                {
                    "level": "warning",
                    "code": "missing_section",
                    "message": f"no slide in required section '{sec}' — check the narrative covers problem/method/results/conclusion",
                }
            )

    # 2. Per-slide evidence binding + numeric traceability.
    # The title slide is a summary; its numbers are covered by the body slides,
    # so it is exempt from the per-quote numeric check (evidence still required).
    GENERIC_TITLES = {
        "背景", "background", "方法", "methods", "结果", "results",
        "结论", "conclusion", "讨论", "discussion", "实验", "experiments",
    }
    for s in plan["slides"]:
        if str(s.get("title", "")).strip().lower() in GENERIC_TITLES:
            issues.append(
                {
                    "level": "warning",
                    "code": "generic_slide_title",
                    "message": (
                        f"slide {s['id']}: title '{s['title']}' is a generic paper-section "
                        "name — write an action title that states this page's claim"
                    ),
                }
            )
        if s["section"] == "title":
            continue
        claim_nums = numbers_in(s["claim"])
        quote_text = " ".join(e.get("quote", "") for e in s["evidence"])
        for num in claim_nums:
            if num not in numbers_in(quote_text):
                issues.append(
                    {
                        "level": "warning",
                        "code": "claim_number_not_in_quote",
                        "message": f"slide {s['id']}: number '{num}' in claim not found in any evidence quote — add the exact locator/quote",
                    }
                )
        if s["est_seconds"] > DENSE_SLIDE_SECONDS:
            issues.append(
                {
                    "level": "warning",
                    "code": "slide_too_dense",
                    "message": f"slide {s['id']}: estimated {s['est_seconds']} s exceeds {DENSE_SLIDE_SECONDS} s — split the slide",
                }
            )

        # Key numbers: the numbers the audience SEES must match the material.
        visible = _slide_visible_text(s)
        nvis = _norm(visible)
        declared = 0
        for e in s.get("evidence", []):
            for kn in e.get("key_numbers", []) or []:
                declared += 1
                disp = _norm(kn.get("display", ""))
                if disp and disp not in nvis:
                    issues.append(
                        {
                            "level": "warning",
                            "code": "key_number_not_visible",
                            "message": (
                                f"slide {s['id']}: key number '{kn.get('display')}' is not "
                                "verbatim on the visible slide text — the audience must see "
                                "the exact source number"
                            ),
                        }
                    )
        if numbers_in(visible) and declared == 0:
            issues.append(
                {
                    "level": "info",
                    "code": "suggest_key_numbers",
                    "message": (
                        f"slide {s['id']}: visible numbers have no key_numbers declared — "
                        "add key_numbers (display=verbatim source string) for the KPI highlights"
                    ),
                }
            )

        # Speaker notes must ADD value, not restate the slide. Containment of
        # the notes' 4-grams inside the visible text flags notes that just
        # repeat the slide (Jaccard would dilute the signal with the bullets).
        core = s.get("note", {}).get("core", "")
        if len(_norm(core)) >= 20 and len(nvis) >= 20:
            core_grams = _char_grams(core)
            visible_grams = _char_grams(visible)
            overlap = len(core_grams & visible_grams) / max(1, len(core_grams))
            if overlap >= 0.8:
                issues.append(
                    {
                        "level": "warning",
                        "code": "notes_duplicate_visible",
                        "message": (
                            f"slide {s['id']}: speaker notes (4-gram containment {overlap:.2f}) "
                            "just restate the visible slide text — rewrite the notes as spoken "
                            "elaboration, transition, emphasis and backup"
                        ),
                    }
                )

        # One-slide-one-claim discipline: a claim longer than a spoken sentence
        # usually smuggles two claims onto one page.
        if len(s["claim"]) > 45:
            issues.append(
                {
                    "level": "warning",
                    "code": "claim_too_long",
                    "message": (
                        f"slide {s['id']}: claim is {len(s['claim'])} chars — split into "
                        "one claim + supporting bullets"
                    ),
                }
            )

        # Weak evidence must not carry absolute language.
        if s.get("evidence"):
            weakest = min(
                (e.get("strength", "moderate") for e in s["evidence"]),
                key=lambda x: {"strong": 0, "moderate": 1, "weak": 2}.get(x, 1),
            )
            if weakest == "weak" and re.search(
                r"证明|首次|第一个|显著优于|唯一|first|prove|proved|only|significantly",
                s["claim"], re.IGNORECASE,
            ):
                issues.append(
                    {
                        "level": "warning",
                        "code": "weak_evidence_strong_claim",
                        "message": (
                            f"slide {s['id']}: claim uses absolute language "
                            "(证明/首次/显著优于/prove/first) but its weakest evidence is 'weak' — "
                            "match the wording to the evidence strength"
                        ),
                    }
                )

    # 2b. Number discipline: a key figure should appear once, as a claim, not
    #     scattered across several slides.
    claim_numbers = {}
    for s in plan["slides"]:
        for num in numbers_in(s["claim"]):
            claim_numbers.setdefault(num, []).append(s["id"])
    for num, ids in claim_numbers.items():
        if len(ids) > 1:
            issues.append(
                {
                    "level": "info",
                    "code": "number_repeated_across_claims",
                    "message": f"number '{num}' appears in {len(ids)} claims ({', '.join(ids)}) — keep each key figure on exactly one slide",
                }
            )

    # 3. Fixed page budget
    max_slides = plan["constraints"].get("max_slides")
    if max_slides and len(plan["slides"]) > max_slides:
        issues.append(
            {
                "level": "error",
                "code": "slide_count_over_limit",
                "message": f"plan has {len(plan['slides'])} slides but the case fixes max_slides={max_slides}",
            }
        )

    # 4. Overtime honesty + fill ratio (the estimate is a floor)
    if timing["overtime_plan"]["still_over_budget"]:
        issues.append(
            {
                "level": "error",
                "code": "still_over_budget",
                "message": "talk is still over budget after cutting all non-must slides — do not silently delete evidence; shorten the kept slides or flag it in result.uncertainty",
            }
        )
    elif timing["over_budget"]:
        issues.append(
            {
                "level": "warning",
                "code": "over_budget_resolved",
                "message": "talk was over budget; low-priority slides were moved to backup (see overtime_plan)",
            }
        )

    # The estimate is a FLOOR (minimum time for the written text). If the
    # written notes fill far less than the content budget, tell the agent so it
    # can expand the notes for a real talk instead of leaving the slot empty.
    budget = timing.get("content_budget_seconds", 0)
    est = timing.get("estimated_content_seconds", 0)
    if budget > 0 and not timing.get("over_budget") and est < 0.5 * budget:
        issues.append(
            {
                "level": "info",
                "code": "talk_under_budget",
                "message": (
                    f"written notes fill {est:.0f}s of the {budget:.0f}s content budget "
                    "— the estimate is a floor, so expand the notes if this is a full talk"
                ),
            }
        )

    # 5. Q&A coherence
    slide_evidence = {s["id"]: s["evidence"] for s in plan["slides"]}
    slide_text = {
        s["id"]: " ".join(
            [s["title"], s["claim"]] + (s.get("bullets", []) or [])
            + [e.get("quote", "") for e in s["evidence"]]
        )
        for s in plan["slides"]
    }
    for q in plan["qa"]:
        if not q["evidence"]:
            issues.append(
                {
                    "level": "warning",
                    "code": "qa_without_evidence",
                    "message": f"qa {q['id']}: answer has no evidence locator",
                }
            )
        ans_nums = numbers_in(q["answer"])
        # Answer numbers must sit inside the QA's own evidence quotes.
        qa_quote = " ".join(e.get("quote", "") for e in q.get("evidence", []))
        not_in_quote = ans_nums - numbers_in(qa_quote)
        if not_in_quote:
            issues.append(
                {
                    "level": "warning",
                    "code": "qa_answer_number_not_in_quote",
                    "message": (
                        f"qa {q['id']}: numbers {sorted(not_in_quote)} in the answer are not "
                        "in its evidence quotes — confirm they come from the source"
                    ),
                }
            )
        # The referenced pages support the answer as a UNION: a number is
        # suspicious only if it appears on NONE of them.
        union_text = " ".join(slide_text.get(sid, "") for sid in q.get("slides", []))
        if q.get("slides"):
            overlap = ans_nums - numbers_in(union_text)
            if overlap:
                issues.append(
                    {
                        "level": "info",
                        "code": "qa_new_number",
                        "message": f"qa {q['id']}: numbers {sorted(overlap)} do not appear on any referenced slide — confirm they are in the source, not invented",
                    }
                )
        # Three-state answerability: 'not_answerable' must say WHAT evidence is
        # missing, so the speaker can honestly decline instead of inventing.
        if q.get("answerability") == "not_answerable" and not NOT_ANSWERABLE_MARKER.search(
            q["answer"]
        ):
            issues.append(
                {
                    "level": "warning",
                    "code": "qa_not_answerable_no_reason",
                    "message": (
                        f"qa {q['id']}: marked not_answerable but the answer does not state "
                        "what evidence is missing (需要写明缺少什么证据/未报告什么)"
                    ),
                }
            )

    # Adversarial probes: a rigorous talk preps the two hardest questions —
    # confounding/baseline fairness and out-of-distribution generalization.
    if plan["qa"]:
        kinds = {q.get("kind") for q in plan["qa"]}
        adv = {"adversarial_confounding", "adversarial_generalization"}
        if not (adv & kinds):
            issues.append(
                {
                    "level": "warning",
                    "code": "qa_missing_adversarial",
                    "message": (
                        "qa has no adversarial probes — add at least one confounding/"
                        "baseline-fairness question and one generalization question"
                    ),
                }
            )
        elif not adv <= kinds:
            issues.append(
                {
                    "level": "info",
                    "code": "qa_adversarial_partial",
                    "message": f"qa covers only {sorted(adv & kinds)} of the two adversarial probe kinds",
                }
            )
        # Keyword double-check: the probe must actually ASK about the axis.
        FAIRNESS_WORDS = ("baseline", "fair", "confound", "对照", "公平", "混杂", "基线")
        GENERAL_WORDS = ("generaliz", "泛化", "分布外", "迁移", "out-of-distribution", "transfer", "其它", "其他")
        for q in plan["qa"]:
            text = f"{q.get('question','')} {q.get('answer','')}".lower()
            if q.get("kind") == "adversarial_confounding" and not any(
                w in text for w in FAIRNESS_WORDS
            ):
                issues.append({
                    "level": "warning",
                    "code": "qa_adversarial_confounding_weak",
                    "message": f"qa {q['id']}: labeled adversarial_confounding but question/answer never mentions baseline/fairness/对照/公平 — ask the real fairness question",
                })
            if q.get("kind") == "adversarial_generalization" and not any(
                w in text for w in GENERAL_WORDS
            ):
                issues.append({
                    "level": "warning",
                    "code": "qa_adversarial_generalization_weak",
                    "message": f"qa {q['id']}: labeled adversarial_generalization but question/answer never mentions generalization/泛化/分布外 — ask the real scope question",
                })

    # Evidence matrix closure: every extracted source item should be USED
    # somewhere (slide, QA or recorded omission); orphans signal dropped facts.
    matrix = build_evidence_matrix(plan)
    for item in matrix["unused_source_items"]:
        issues.append(
            {
                "level": "info",
                "code": "source_item_unused",
                "message": (
                    f"source.{item['group']} item '{item.get('id') or item['quote'][:30]}' "
                    "is not cited by any slide or QA — cite it or record it in omissions"
                ),
            }
        )

    return issues


def _locator_file(locator: str) -> str:
    """Best-effort split of 'file · page/section' into its file part."""
    s = str(locator)
    for sep in (" · ", " : ", " | ", " / "):
        if sep in s:
            return s.split(sep)[0].strip()
    # 'file.pdf p3' style
    m = re.match(r"^(\S+\.(?:pdf|md|txt|json|html|tex))\s", s)
    if m:
        return m.group(1)
    return s.strip().split()[0] if s.strip().split() else ""


def build_evidence_matrix(plan: dict) -> dict:
    """Bidirectional evidence ledger: page→sources and source→uses.

    The source inventory (source.problem/motivation/methods/results/
    contributions/limitations) is matched to slide/QA evidence by normalized
    quote text. Closure rule: an extracted source item that no slide or QA
    cites is reported so the agent either cites it or records the omission.
    """
    src = plan.get("source", {}) or {}
    ledger = {}
    for group in ("problem", "motivation", "methods", "results", "contributions", "limitations"):
        items = src.get(group, [])
        if isinstance(items, dict):
            items = [items]
        for it in items or []:
            if not isinstance(it, dict):
                continue
            q = _norm(str(it.get("quote", "")))
            if q:
                ledger.setdefault(q, {"group": group, "id": it.get("id")})

    def _find_entry(q):
        """Exact match first; else substring containment either way (a slide
        quote that extends the source quote still uses that source item).
        Containment only applies to quotes long enough to be unambiguous."""
        if q in ledger:
            return ledger[q]
        if len(q) >= 16:
            for lq, entry in ledger.items():
                if q in lq or lq in q:
                    return entry
        return None

    page_to_sources = {}
    source_to_uses = {}
    for s in plan["slides"]:
        quotes = []
        for e in s.get("evidence", []):
            q = _norm(str(e.get("quote", "")))
            if not q:
                continue
            quotes.append(q)
            entry = _find_entry(q)
            if entry:
                key = entry.get("id") or f"{entry['group']}"
                use = source_to_uses.setdefault(key, {
                    "group": entry["group"],
                    "quote": e.get("quote", "")[:80],
                    "used_by": [],
                })
                use["used_by"].append({
                    "slide": s["id"],
                    "backup": s.get("priority") in (0.0, 0.4),
                })
        page_to_sources[s["id"]] = quotes
    for q in plan["qa"]:
        for e in q.get("evidence", []):
            qq = _norm(str(e.get("quote", "")))
            entry = _find_entry(qq)
            if entry:
                key = entry.get("id") or f"{entry['group']}"
                use = source_to_uses.setdefault(key, {
                    "group": entry["group"],
                    "quote": e.get("quote", "")[:80],
                    "used_by": [],
                })
                use["used_by"].append({"qa": q["id"]})

    used_keys = set(source_to_uses)
    unused = []
    for q, entry in ledger.items():
        key = entry.get("id") or f"{entry['group']}"
        if key not in used_keys:
            unused.append({"group": entry["group"], "id": entry.get("id"), "quote": q[:80]})

    return {
        "page_to_sources": page_to_sources,
        "source_to_uses": source_to_uses,
        "unused_source_items": unused,
    }


def run_material_checks(plan: dict, material_texts: dict) -> list:
    """Verbatim quote + locator verification against the actual material files.

    This is the anti-fabrication gate: a claim's evidence must be found in the
    real source, word for word (modulo whitespace and full-width punctuation).
    """
    from . import material as mat

    issues = []
    files = {str(k): v for k, v in (material_texts or {}).items()}
    normalized_files = {
        k: mat.normalize_for_match(v.get("text", "")) for k, v in files.items()
    }

    def _find_quote(quote: str):
        q = mat.normalize_for_match(quote)
        for fname, ftext in normalized_files.items():
            if q and q in ftext:
                return fname
        return None

    seen_locators = {}
    for s in plan["slides"]:
        for e in s.get("evidence", []):
            loc = str(e.get("locator", ""))
            quote = str(e.get("quote", ""))
            if not loc or not quote:
                continue
            # Locator file must reference a known material file (soft).
            lf = _locator_file(loc)
            base = os.path.basename(lf)
            known = any(base in f or f.endswith(base) or lf in f for f in files)
            if files and not known:
                issues.append({
                    "level": "warning",
                    "code": "locator_file_unknown",
                    "message": f"slide {s['id']}: locator '{loc}' does not reference a known material file",
                })
            # Verbatim check.
            found = _find_quote(quote)
            if found:
                seen_locators.setdefault(loc, found)
            else:
                # Decide severity: PDF extraction can mangle, text files must match.
                matched_file = next(
                    (f for f in files if os.path.basename(_locator_file(loc)) in f or _locator_file(loc) in f),
                    None,
                )
                kind = files.get(matched_file, {}).get("kind") if matched_file else None
                level = "warning" if kind == "pdf" else "error"
                issues.append({
                    "level": level,
                    "code": "quote_not_verbatim" if kind != "pdf" else "quote_not_verbatim_pdf",
                    "message": (
                        f"slide {s['id']}: evidence quote '{quote[:40]}…' not found verbatim "
                        f"in material (locator {loc}); re-read the source and fix the quote"
                    ),
                })

    return issues
