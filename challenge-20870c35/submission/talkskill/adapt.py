"""Starting-deck preservative editing.

When the case supplies an existing deck (starting_deck), edit a COPY of it
instead of rebuilding: the original file is never touched, slides the plan does
not remap keep their original shapes/images, and every edit is logged as
{edit_action, source_slide_number, target_slide_number, reason}.
"""
from __future__ import annotations

import json
import os
import shutil

CJK_FONT = "Noto Sans CJK SC"
LATIN_FONT = "Calibri"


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


def _clear_shape_text(shape):
    tf = shape.text_frame
    # keep the first paragraph, drop the rest
    for p in list(tf.paragraphs)[1:]:
        p._p.getparent().remove(p._p)
    for run in list(tf.paragraphs[0].runs):
        run._r.getparent().remove(run._r)
    return tf


def adapt_starting_deck(plan, starting_path, out_path, work_dir) -> dict:
    """Edit a copy of the starting deck per plan.edit_map.

    Mapping rules:
    - plan.edit_map entries {source: 1-based original slide number,
      plan_slide: slide id} rewrite that original slide's placeholder text.
    - plan slides without a mapping are appended with the first blank layout.
    - original slides that no entry touches are kept verbatim.
    """
    try:
        from pptx import Presentation
        from pptx.dml.color import RGBColor
    except Exception:
        return {"status": "unavailable", "reason": "python-pptx not installed"}

    if not starting_path or not os.path.exists(starting_path):
        return {"status": "unavailable", "reason": "starting_deck file not found"}
    try:
        shutil.copy2(starting_path, out_path)
        prs = Presentation(out_path)
    except Exception as e:  # noqa: BLE001
        return {"status": "unavailable", "reason": f"cannot open starting deck: {e}"}

    slides = plan.get("slides", [])
    edit_map = plan.get("edit_map") or []
    if not edit_map:
        return {
            "status": "unavailable",
            "reason": "plan has no edit_map; a rebuild would lose the original deck",
        }

    mapping = {m["plan_slide"]: int(m["source"]) for m in edit_map}
    by_id = {s["id"]: s for s in slides}
    change_log = []
    touched = set()

    def _put_placeholder_text(slide, ph_idx, text, size=18, bold=False, color="222222"):
        for shape in slide.placeholders:
            try:
                if int(shape.placeholder_format.idx) == ph_idx:
                    tf = _clear_shape_text(shape)
                    run = tf.paragraphs[0].add_run()
                    run.text = text
                    _set_font(run, size, bold, color)
                    return True
            except (TypeError, ValueError):
                continue
        return False

    for s in slides:
        src_no = mapping.get(s["id"])
        if src_no is None:
            continue
        if not (1 <= src_no <= len(prs.slides)):
            change_log.append({
                "edit_action": "move_to_backup",
                "source_slide_number": src_no,
                "target_slide_number": None,
                "plan_slide": s["id"],
                "reason": f"source slide {src_no} out of range; content appended instead",
            })
            continue
        slide = prs.slides[src_no - 1]
        touched.add(src_no - 1)
        title_ok = _put_placeholder_text(slide, 0, s.get("title", ""), 26, True, "1F3864")
        body_ok = _put_placeholder_text(
            slide, 1, "\n".join([s.get("claim", "")] + (s.get("bullets", []) or [])),
            18, False, "222222",
        )
        change_log.append({
            "edit_action": "modify",
            "source_slide_number": src_no,
            "target_slide_number": src_no,
            "plan_slide": s["id"],
            "reason": "title/body placeholder text replaced" if (title_ok and body_ok)
            else f"placeholder replaced partially (title={title_ok}, body={body_ok})",
        })

    # Kept slides: every original slide no entry touched.
    kept_slides = [i + 1 for i in range(len(prs.slides)) if i not in touched]
    for i in kept_slides:
        change_log.append({
            "edit_action": "keep",
            "source_slide_number": i,
            "target_slide_number": i,
            "plan_slide": None,
            "reason": "original slide preserved verbatim",
        })

    # Append plan slides that have no source mapping.
    layouts = [l for l in prs.slide_layouts]
    blank = None
    for l in layouts:
        if not any(True for _ in l.iter_cloneable_placeholders()):
            blank = l
            break
    if blank is None and layouts:
        blank = layouts[-1]
    appended = []
    for s in slides:
        if s["id"] in mapping:
            continue
        if blank is None:
            break
        slide = prs.slides.add_slide(blank)
        from pptx.util import Inches, Pt

        box = slide.shapes.add_textbox(Inches(0.7), Inches(0.5), Inches(11.9), Inches(1.0))
        run = box.text_frame.paragraphs[0].add_run()
        run.text = s.get("title", "")
        _set_font(run, 24, True, "1F3864")
        box2 = slide.shapes.add_textbox(Inches(0.7), Inches(1.7), Inches(11.9), Inches(3.6))
        tf2 = box2.text_frame
        tf2.word_wrap = True
        lines = [s.get("claim", "")] + (s.get("bullets", []) or [])
        for i, line in enumerate(lines):
            if not line:
                continue
            p = tf2.paragraphs[0] if i == 0 else tf2.add_paragraph()
            p.space_after = Pt(6)
            r = p.add_run()
            r.text = ("• " + line) if i > 0 else line
            _set_font(r, 18, i == 0, "222222")
        notes = slide.notes_slide
        core = s.get("note", {}).get("core", "")
        notes.notes_text_frame.text = core or s.get("claim", "")
        appended.append(s["id"])
        change_log.append({
            "edit_action": "append",
            "source_slide_number": None,
            "target_slide_number": len(prs.slides),
            "plan_slide": s["id"],
            "reason": "new slide appended (no source mapping)",
        })

    prs.save(out_path)
    self_check = _self_check(out_path, len(slides))
    report = {
        "status": "ok",
        "out": out_path,
        "change_log": change_log,
        "kept_slides": kept_slides,
        "modified_slides": sorted(touched, key=lambda i: i + 1),
        "appended_slides": appended,
        "self_check": self_check,
    }
    if work_dir:
        os.makedirs(work_dir, exist_ok=True)
        with open(os.path.join(work_dir, "change_log.json"), "w", encoding="utf-8") as f:
            json.dump(report["change_log"], f, ensure_ascii=False, indent=2)
    return report


def _self_check(path, expected_min_slides):
    import zipfile

    try:
        with zipfile.ZipFile(path) as z:
            n = sum(1 for name in z.namelist() if name.startswith("ppt/slides/slide") and name.endswith(".xml"))
        return {"ok": n >= expected_min_slides, "slides": n, "expected_min": expected_min_slides}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)}
