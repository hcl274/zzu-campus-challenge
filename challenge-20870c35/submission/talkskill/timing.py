"""Time budget: estimate per-slide seconds, cumulative time, and overtime plan.

All numbers here are ESTIMATES derived from a documented speech-rate model, not
measured rehearsal. The result must say so explicitly.
"""
from __future__ import annotations

import math

from . import model


def slide_spoken_text(slide: dict) -> str:
    note = slide.get("note", {}) or {}
    parts = [
        slide.get("title", ""),
        slide.get("claim", ""),
        " ".join(slide.get("bullets", []) or []),
        note.get("core", ""),
        note.get("reminder", ""),
        note.get("transition", ""),
    ]
    for g in note.get("glossary", []) or []:
        if isinstance(g, dict):
            parts.append(g.get("term", ""))
            parts.append(g.get("gloss", ""))
        else:
            parts.append(str(g))
    return " ".join(parts)


def estimate_seconds(text: str, language: str) -> float:
    sr = model.speech_rate()
    cjk = model.cjk_count(text)
    words = model.ascii_words(text)
    cps = sr["cjk_chars_per_minute"] / 60.0
    wps = sr["english_words_per_minute"] / 60.0
    spoken = cjk / max(cps, 1e-9) + words / max(wps, 1e-9)
    return sr["per_slide_overhead_seconds"] + spoken


def compute_timing(plan: dict) -> dict:
    """Attach est_seconds to each slide and return the full timing report."""
    language = plan.get("language", "zh")
    c = plan["constraints"]
    total_min = c["total_minutes"]
    qa_min = c.get("qa_minutes", 0.0) if c.get("qa_included") else 0.0
    content_budget = max(0.0, (total_min - qa_min) * 60.0)

    slides = plan["slides"]
    cumulative = 0.0
    per_slide = []
    for s in slides:
        est = estimate_seconds(slide_spoken_text(s), language)
        # Silent reading time: explicit reading_seconds + 4 s per figure/table.
        note = s.get("note", {}) or {}
        reading = float(note.get("reading_seconds", 0.0) or 0.0)
        reading += 4.0 * len(s.get("figure_refs", []) or [])
        raw = est + reading
        if not math.isfinite(raw):
            raise ValueError(
                f"slide {s['id']}: estimated seconds is not finite — "
                "check note text and reading_seconds for non-numeric content"
            )
        est = round(max(1.0, raw), 1)
        s["est_seconds"] = est
        cumulative += est
        per_slide.append(
            {
                "id": s["id"],
                "section": s["section"],
                "title": s["title"],
                "priority": s["priority"],
                "est_seconds": est,
                "cumulative_seconds": round(cumulative, 1),
            }
        )

    over_budget = cumulative > content_budget + 1e-6
    overtime_plan = _overtime_plan(slides, per_slide, content_budget)

    sections = {}
    for p in per_slide:
        sec = sections.setdefault(
            p["section"], {"slides": 0, "est_seconds": 0.0, "cumulative_seconds": 0.0}
        )
        sec["slides"] += 1
        sec["est_seconds"] = round(sec["est_seconds"] + p["est_seconds"], 1)

    report = {
        "total_minutes": total_min,
        "qa_included": bool(c.get("qa_included")),
        "qa_minutes": qa_min,
        "content_budget_seconds": round(content_budget, 1),
        "estimated_content_seconds": round(cumulative, 1),
        "over_budget": over_budget,
        "overtime_plan": overtime_plan,
        "slides": per_slide,
        "sections": sections,
        "speech_rate": model.speech_rate(),
        "is_estimate": True,
    }
    return report


def _overtime_plan(slides: list, per_slide: list, budget: float) -> dict:
    """Decide what to compress/cut without silently deleting evidence."""
    kept, cut = [], []
    cumulative = 0.0
    # Priority order: keep must (1.0) first, then advised (0.7), compressible
    # (0.4), and cut drop (0.0) last. Within the same priority cut the longest
    # slide first so the fewest slides are affected.
    order = sorted(
        per_slide,
        key=lambda p: (-p["priority"], p["est_seconds"]),
    )
    over = cumulative > budget
    for p in order:
        if cumulative + p["est_seconds"] <= budget + 1e-6 or p["priority"] == 1.0:
            kept.append(p["id"])
            cumulative += p["est_seconds"]
        else:
            cut.append(p["id"])

    # A "drop" priority slide is always a candidate for the backup deck.
    drop_ids = [s["id"] for s in slides if s["priority"] == 0.0]
    return {
        "strategy": "keep must slides; cut lowest-priority/longest first; never delete evidence — move cut slides to the backup appendix",
        "kept": kept,
        "cut_to_backup": [i for i in cut if i not in drop_ids],
        "drop": drop_ids,
        "remaining_after_cut_seconds": round(cumulative, 1),
        "still_over_budget": cumulative > budget + 1e-6,
    }
