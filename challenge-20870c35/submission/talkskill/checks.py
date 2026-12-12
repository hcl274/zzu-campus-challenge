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
    # Normalize scientific notation so "2.4×10^19" is one token, not three.
    s = re.sub(r"(?<=\d)\s*[×xX*]\s*10\s*\^?\s*([+-]?\d+)", r"e\1", s)
    # Negative lookbehind drops chemical-formula subscripts ("N4", "Fe3O4")
    # and fraction denominators ("E1/2"), which are not measured values.
    return set(
        re.findall(
            r"(?<![A-Za-z0-9_/])\d+(?:\.\d+)?(?:[eE][+-]?\d+)?%?",
            s,
        )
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
    for s in plan["slides"]:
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
        for sid in q.get("slides", []):
            overlap = ans_nums - numbers_in(slide_text.get(sid, ""))
            if overlap:
                issues.append(
                    {
                        "level": "info",
                        "code": "qa_new_number",
                        "message": f"qa {q['id']}: numbers {sorted(overlap)} do not appear on referenced slide {sid} — confirm they are in the source, not invented",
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
