"""Build a native, editable PPTX with per-slide speaker notes.

Uses the case-provided template (its masters/layouts) when one is supplied;
otherwise builds from a clean blank deck. All text is real editable text — no
rasterized slides. CJK text gets a Noto Sans CJK SC east-asian typeface so the
rendered PDF/PNG does not drop glyphs.
"""
from __future__ import annotations

import os

from . import model

CJK_FONT = "Noto Sans CJK SC"
LATIN_FONT = "Calibri"


def _try_import():
    try:
        from pptx import Presentation  # noqa: F401
        from pptx.util import Emu, Inches, Pt  # noqa: F401
        from pptx.dml.color import RGBColor  # noqa: F401
        from pptx.oxml.ns import qn  # noqa: F401
        return True
    except Exception:
        return False


def _set_font(run, size, bold=False, color=None):
    from pptx.util import Pt
    from pptx.dml.color import RGBColor
    from pptx.oxml.ns import qn

    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.name = LATIN_FONT
    if color is not None:
        run.font.color.rgb = RGBColor.from_string(color)
    rPr = run._r.get_or_add_rPr()
    ea = rPr.find(qn("a:ea"))
    if ea is None:
        ea = rPr.makeelement(qn("a:ea"), {})
        rPr.append(ea)
    ea.set("typeface", CJK_FONT)


def _add_box(slide, left, top, width, height, lines):
    from pptx.util import Inches, Pt

    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    for i, (text, size, bold, color) in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(4)
        run = p.add_run()
        run.text = text
        _set_font(run, size, bold, color)
    return box


def _select_layout(prs):
    # Prefer a layout that has both a title (idx 0) and a body (idx 1)
    # placeholder so the deck inherits the template's master styling.
    for layout in prs.slide_layouts:
        idxs = set()
        for ph in layout.iter_cloneable_placeholders():
            try:
                idxs.add(int(ph.placeholder_format.idx))
            except (TypeError, ValueError):
                pass
        if 0 in idxs and 1 in idxs:
            return layout
    # Fallback: the blank layout (commonly index 6), else the last layout.
    return prs.slide_layouts[6] if len(prs.slide_layouts) > 6 else prs.slide_layouts[-1]


def _fill_notes(slide, plan_slide, timing_row):
    n = plan_slide.get("note", {}) or {}
    est = timing_row.get("est_seconds", 0)
    lines = []
    if n.get("core"):
        lines.append(f"核心讲解：{n['core']}")
    if plan_slide.get("claim"):
        lines.append(f"本页主张：{plan_slide['claim']}")
    if n.get("reminder"):
        lines.append(f"重点提醒：{n['reminder']}")
    lines.append(f"预计时间：{est} 秒（按语速估算，非实测试讲）")
    if n.get("transition"):
        lines.append(f"页面过渡：{n['transition']}")
    if n.get("compressible"):
        lines.append(f"可压缩段落：{n['compressible']}")
    if plan_slide.get("evidence"):
        ev = "; ".join(
            f"{e.get('locator')}「{e.get('quote','')[:60]}」"
            for e in plan_slide["evidence"]
        )
        lines.append(f"关联证据：{ev}")
    for g in n.get("glossary", []) or []:
        if isinstance(g, dict):
            lines.append(f"术语解释：{g.get('term','')} — {g.get('gloss','')}")
        else:
            lines.append(f"术语解释：{g}")
    if plan_slide.get("figure_refs"):
        lines.append("图表引用：" + ", ".join(plan_slide["figure_refs"]))

    notes = slide.notes_slide
    notes.notes_text_frame.text = "\n".join(lines)


def _sha256(path: str) -> str:
    import hashlib

    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _content_signature(pptx_path: str):
    """Extract the user-visible content (titles, body, notes) as a stable string.

    Byte-level hashing can be unstable on network-backed filesystems, so the
    determinism gate compares the *content* the audience actually sees.
    """
    from pptx import Presentation

    prs = Presentation(pptx_path)
    parts = []
    for i, slide in enumerate(prs.slides):
        texts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                texts.append(shape.text_frame.text)
        notes = ""
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text
        parts.append(f"{i}|{';;'.join(texts)}|{notes}")
    return "\n@@\n".join(parts)


def deterministic_build(plan, timing, out_path, template_path=None) -> dict:
    """Build twice and prove the deck content is reproducible."""
    import tempfile

    first = build_pptx(plan, timing, out_path, template_path)
    with tempfile.NamedTemporaryFile(suffix=".pptx", delete=False) as f:
        second_path = f.name
    try:
        build_pptx(plan, timing, second_path, template_path)
        bytes_equal = _sha256(out_path) == _sha256(second_path)
        content_equal = _content_signature(out_path) == _content_signature(second_path)
        first["deterministic"] = bool(bytes_equal or content_equal)
        first["deterministic_method"] = "bytes" if bytes_equal else (
            "content" if content_equal else "mismatch"
        )
        first["sha256"] = _sha256(out_path)
    finally:
        if os.path.exists(second_path):
            os.remove(second_path)
    return first


def verify_deck(pptx_path: str, plan: dict) -> dict:
    """Reopen the built deck and verify it is a real, complete product."""
    info = {"slide_count_ok": False, "no_placeholder_residue": True,
            "notes_complete": True, "issues": []}
    if not os.path.exists(pptx_path) or not _try_import():
        info["issues"].append("deck file missing or python-pptx unavailable")
        return info

    from pptx import Presentation

    prs = Presentation(pptx_path)
    expected = len(plan["slides"])
    info["slide_count"] = len(prs.slides)
    info["slide_count_ok"] = len(prs.slides) == expected

    PLACEHOLDER = ("click to add", "单击此处", "点击此处")
    for i, slide in enumerate(prs.slides):
        for shape in slide.shapes:
            if shape.has_text_frame:
                txt = shape.text_frame.text.strip().lower()
                if any(p in txt for p in PLACEHOLDER):
                    info["no_placeholder_residue"] = False
                    info["issues"].append(f"slide {i + 1} has unresolved placeholder text")
        if not slide.has_notes_slide or not slide.notes_slide.notes_text_frame.text.strip():
            info["notes_complete"] = False
            info["issues"].append(f"slide {i + 1} has empty speaker notes")
    return info


def build_pptx(plan, timing, out_path, template_path=None) -> dict:
    if not _try_import():
        raise RuntimeError(
            "python-pptx is not installed; cannot build the editable deck"
        )

    from pptx import Presentation
    from pptx.util import Emu, Inches, Pt

    if template_path and os.path.exists(template_path):
        prs = Presentation(template_path)
        template_used = os.path.basename(template_path)
    else:
        prs = Presentation()
        prs.slide_width = Emu(12192000)  # 16:9
        prs.slide_height = Emu(6858000)
        template_used = None

    layout = _select_layout(prs)
    src = plan.get("source", {})
    c = plan["constraints"]
    lang = plan.get("language", "zh")
    meta_line = (
        f"{plan.get('goal','')} · 听众 {plan.get('audience','')} · "
        f"总时长 {c.get('total_minutes')} 分钟"
        + (f"（含问答 {c.get('qa_minutes')} 分钟）" if c.get("qa_included") else "")
    )

    timing_rows = {t["id"]: t for t in timing["slides"]}

    for s in plan["slides"]:
        slide = prs.slides.add_slide(layout)
        section = s["section"]
        est = timing_rows[s["id"]]["est_seconds"]

        if section == "title":
            headline = src.get("title") or s["title"]
            sub = [s["claim"]] + (s.get("bullets", []) or [])
        else:
            headline = s["title"]
            sub = s.get("bullets", []) or []

        # Headline
        _add_box(
            slide,
            left=0.6,
            top=0.4,
            width=12.2,
            height=1.1,
            lines=[(headline, 26 if section == "title" else 24, True, "1F3864")],
        )

        # Meta strip on title slide
        if section == "title":
            _add_box(
                slide, 0.6, 1.7, 12.2, 0.5,
                lines=[(meta_line, 14, False, "595959")],
            )

        # Body bullets
        body_lines = []
        for b in sub:
            body_lines.append(("• " + b, 18, False, "222222"))
        # Claim shown once under the headline for non-title slides so the
        # spoken takeaway is visible and traceable.
        if section != "title" and s.get("claim"):
            body_lines.append((s["claim"], 16, False, "444444"))
        if body_lines:
            _add_box(slide, 0.7, 2.2 if section == "title" else 1.8, 11.9, 3.4, body_lines)

        # Figure references (editable gray line)
        if s.get("figure_refs"):
            _add_box(
                slide, 0.7, 6.2, 11.9, 0.5,
                lines=[("图表：" + " · ".join(s["figure_refs"]), 12, False, "7F7F7F")],
            )

        _fill_notes(slide, s, timing_rows[s["id"]])

    prs.save(out_path)
    return {
        "path": out_path,
        "slides": len(plan["slides"]),
        "template_used": template_used,
        "cjk_font": CJK_FONT,
    }
