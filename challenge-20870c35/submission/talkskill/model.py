"""Data model: load assets, validate/normalize plan.json.

The plan is the *single source of truth* the agent writes. Everything below it
(slides, timing, deck, notes, QA) is derived deterministically from it.
"""
from __future__ import annotations

import copy
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(os.path.dirname(HERE), "assets")

SECTIONS = [
    "title", "intro", "background", "problem", "method",
    "results", "conclusion", "qa_ready",
]
EVIDENCE_STRENGTHS = {"strong", "moderate", "weak"}
PRIORITY_LEVELS = {1.0: "must", 0.7: "advised", 0.4: "compressible", 0.0: "drop"}
VALID_PRIORITY = (0.0, 0.4, 0.7, 1.0)
QA_CONFIDENCE = {"high", "medium", "low"}


def _load_json(name: str) -> dict:
    with open(os.path.join(ASSETS, name), encoding="utf-8") as f:
        return json.load(f)


def audience_profiles() -> dict:
    return _load_json("audience_profiles.json")


def section_templates() -> dict:
    return _load_json("section_templates.json")


def speech_rate() -> dict:
    return section_templates()["speech_rate"]


def _as_str(v):
    if v is None:
        return ""
    return str(v)


def normalize_plan(raw: dict) -> dict:
    """Validate and fill defaults. Raises ValueError with a precise message."""
    if not isinstance(raw, dict):
        raise ValueError("plan.json must be a JSON object")

    plan = copy.deepcopy(raw)
    profiles = audience_profiles()

    plan.setdefault("case_id", "")
    plan.setdefault("goal", "explain_to_cross_field")
    plan.setdefault("language", "zh")
    if plan.get("language") not in ("zh", "en"):
        raise ValueError("plan.language must be 'zh' or 'en'")
    plan.setdefault("assumptions", [])

    audience = plan.setdefault("audience", "interdisciplinary")
    if audience not in profiles:
        raise ValueError(
            f"plan.audience '{audience}' unknown; use one of {sorted(profiles)}"
        )

    # --- constraints (fixed by the case; must not be invented) ---
    c = plan.setdefault("constraints", {})
    if not isinstance(c, dict):
        raise ValueError("plan.constraints must be an object")
    if "total_minutes" not in c or not isinstance(c.get("total_minutes"), (int, float)):
        raise ValueError("plan.constraints.total_minutes (number) is required")
    c["total_minutes"] = float(c["total_minutes"])
    c.setdefault("qa_included", False)
    c.setdefault("qa_minutes", 0.0)
    if c.get("qa_included") and float(c.get("qa_minutes", 0)) <= 0:
        raise ValueError("qa_included=true requires a positive qa_minutes")
    c["qa_minutes"] = float(c.get("qa_minutes", 0))
    if "max_slides" in c and c["max_slides"] is not None:
        c["max_slides"] = int(c["max_slides"])
    if "template" in c and c["template"]:
        c["template"] = _as_str(c["template"])

    # --- source ---
    src = plan.setdefault("source", {})
    src.setdefault("title", "")
    src.setdefault("authors", "")
    src.setdefault("material_files", [])

    # --- audience_analysis ---
    aa = plan.setdefault("audience_analysis", {})
    aa.setdefault("profile", audience)
    aa.setdefault("known_concepts", [])
    aa.setdefault("unknown_concepts", [])
    aa.setdefault("focus_questions", [])

    # --- slides ---
    slides = plan.get("slides")
    if not isinstance(slides, list) or not slides:
        raise ValueError("plan.slides must be a non-empty list")
    norm_slides = []
    seen_ids = set()
    for i, s in enumerate(slides):
        if not isinstance(s, dict):
            raise ValueError(f"slide {i} is not an object")
        s.setdefault("id", f"s{i + 1}")
        if s["id"] in seen_ids:
            raise ValueError(f"duplicate slide id '{s['id']}'")
        seen_ids.add(s["id"])
        if not s.get("section") or s["section"] not in SECTIONS:
            raise ValueError(f"slide {s['id']}: section must be one of {SECTIONS}")
        if not _as_str(s.get("title")).strip():
            raise ValueError(f"slide {s['id']}: title is required")
        if not _as_str(s.get("claim")).strip():
            raise ValueError(f"slide {s['id']}: claim is required")
        s.setdefault("bullets", [])
        s.setdefault("figure_refs", [])
        ev = s.setdefault("evidence", [])
        if not ev:
            raise ValueError(f"slide {s['id']}: at least one evidence item is required")
        for e in ev:
            if not _as_str(e.get("locator")).strip():
                raise ValueError(f"slide {s['id']}: evidence.locator is required")
            if not _as_str(e.get("quote")).strip():
                raise ValueError(f"slide {s['id']}: evidence.quote is required")
            e.setdefault("strength", "moderate")
            if e["strength"] not in EVIDENCE_STRENGTHS:
                raise ValueError(
                    f"slide {s['id']}: evidence.strength must be {sorted(EVIDENCE_STRENGTHS)}"
                )
            e.setdefault("kind", None)  # number|figure|table|section|quote
            # key_numbers: the numbers the audience will SEE on this slide.
            # display must be a verbatim substring of the material; value must
            # be a finite number (never NaN/Inf/bool/string).
            kn = e.setdefault("key_numbers", [])
            if not isinstance(kn, list):
                raise ValueError(f"slide {s['id']}: evidence.key_numbers must be a list")
            for k in kn:
                if not isinstance(k, dict):
                    raise ValueError(f"slide {s['id']}: key_numbers items must be objects")
                if not _as_str(k.get("display")).strip():
                    raise ValueError(
                        f"slide {s['id']}: key_numbers[].display (verbatim string) is required"
                    )
                if "value" in k:
                    v = k["value"]
                    if not isinstance(v, (int, float)) or isinstance(v, bool):
                        raise ValueError(
                            f"slide {s['id']}: key_numbers[].value must be a number"
                        )
                    if v != v or v in (float("inf"), float("-inf")):
                        raise ValueError(
                            f"slide {s['id']}: key_numbers[].value must be finite"
                        )
        p = s.setdefault("priority", 1.0)
        if p not in VALID_PRIORITY:
            raise ValueError(
                f"slide {s['id']}: priority must be one of {VALID_PRIORITY}"
            )
        s.setdefault("tradeoff_reason", "")
        lh = s.setdefault("layout_hint", "")
        if lh not in ("", "default", "title", "agenda", "kpi", "comparison", "limitation", "conclusion"):
            raise ValueError(
                f"slide {s['id']}: layout_hint must be one of "
                "title|agenda|kpi|comparison|limitation|conclusion|default"
            )
        note = s.setdefault("note", {})
        note.setdefault("core", "")
        note.setdefault("reminder", "")
        note.setdefault("transition", "")
        note.setdefault("compressible", "")
        note.setdefault("glossary", [])
        if note.get("reading_seconds") is None:
            note["reading_seconds"] = 0.0  # silent time for figures/formulas
        note["reading_seconds"] = float(note["reading_seconds"])
        s["note"] = note
        norm_slides.append(s)
    plan["slides"] = norm_slides

    # --- qa ---
    qa = plan.setdefault("qa", [])
    norm_qa = []
    for i, q in enumerate(qa):
        if not isinstance(q, dict):
            raise ValueError(f"qa {i} is not an object")
        q.setdefault("id", f"q{i + 1}")
        if not _as_str(q.get("question")).strip():
            raise ValueError(f"qa {q['id']}: question is required")
        if not _as_str(q.get("answer")).strip():
            raise ValueError(f"qa {q['id']}: answer is required")
        ev = q.setdefault("evidence", [])
        for e in ev:
            if not _as_str(e.get("locator")).strip():
                raise ValueError(f"qa {q['id']}: evidence.locator is required")
            e.setdefault("strength", "moderate")
        q.setdefault("slides", [])
        for sid in q.get("slides", []):
            if sid not in seen_ids:
                raise ValueError(f"qa {q['id']}: references unknown slide '{sid}'")
        q.setdefault("confidence", "medium")
        if q["confidence"] not in QA_CONFIDENCE:
            raise ValueError(f"qa {q['id']}: confidence must be {sorted(QA_CONFIDENCE)}")
        q.setdefault("answerability", "answerable")
        if q["answerability"] not in ("answerable", "partially_answerable", "not_answerable"):
            raise ValueError(
                f"qa {q['id']}: answerability must be answerable|partially_answerable|not_answerable"
            )
        q.setdefault("kind", "other")  # mechanism|data|control|limitation|adversarial_confounding|adversarial_generalization|other
        norm_qa.append(q)
    plan["qa"] = norm_qa

    # --- edit_map: starting-deck preservative editing (optional) ---
    em = plan.setdefault("edit_map", None)
    if em is not None:
        if not isinstance(em, list):
            raise ValueError("plan.edit_map must be a list of {source, plan_slide}")
        for i, m in enumerate(em):
            if not isinstance(m, dict) or not isinstance(m.get("source"), int) \
                    or not _as_str(m.get("plan_slide")).strip():
                raise ValueError(
                    f"edit_map {i}: each entry needs source (int slide number) and plan_slide (slide id)"
                )

    # --- omissions / out-of-scope ledger ---
    omissions = plan.setdefault("omissions", [])
    norm_om = []
    for i, o in enumerate(omissions):
        if not isinstance(o, dict):
            raise ValueError(f"omissions {i} is not an object")
        o.setdefault("item", "")
        o.setdefault("why", "")
        o.setdefault("disposition", "dropped")  # dropped|moved_to_backup|merged
        if o["disposition"] not in ("dropped", "moved_to_backup", "merged"):
            raise ValueError(f"omissions {i}: disposition must be dropped|moved_to_backup|merged")
        norm_om.append(o)
    plan["omissions"] = norm_om

    return plan


def cjk_count(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", text))


def ascii_words(text: str) -> int:
    # ASCII runs that contain at least one letter or digit; split on non-word boundaries.
    runs = re.findall(r"[A-Za-z0-9]+(?:[._%+-][A-Za-z0-9]+)*", text)
    return len(runs)


def rescue_plan(raw, max_drops=8):
    """Keep the model's work when normalize_plan fails: greedily drop the
    slides that fail validation so the rest of the plan survives. Returns
    {'plan', 'kept', 'dropped'} or None when the failure is not slide-level."""
    if not isinstance(raw, dict) or not isinstance(raw.get("slides"), list) or not raw["slides"]:
        return None
    current = copy.deepcopy(raw)
    dropped = []
    for _ in range(min(max_drops, len(raw["slides"]))):
        try:
            plan = normalize_plan(current)
            if plan.get("slides"):
                return {"plan": plan, "kept": len(plan["slides"]), "dropped": dropped}
            return None
        except ValueError:
            pass
        found = None
        for i in range(len(current["slides"])):
            trial = copy.deepcopy(current)
            removed = trial["slides"].pop(i)
            try:
                normalize_plan(trial)
            except ValueError:
                continue
            found = (removed.get("id") or f"#{i + 1}", trial)
            break
        if found is None:
            return None
        dropped.append(found[0])
        current = found[1]
    return None
