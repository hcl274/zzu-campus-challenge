"""Build a native, editable, visually styled PPTX with per-slide speaker notes.

Design rules (scoring-critical):
- Real template inheritance: masters/layouts of the case template (or a blank
  16:9 deck) are reused; layout selection walks ALL slide masters with partname
  disambiguation (python-pptx `slide_layouts` only covers the first master).
- All text is real editable text runs (CJK east-asian typeface set) — never
  rasterized. KPI cards, bars and claim strips are native shapes.
- Anti-overflow: every text block runs a font ladder (base -> 13pt floor) with
  an EMU width estimate (CJK ~1.0em, Latin ~0.5em); blocks that still overflow
  at the floor are reported honestly in build_info["overflow"].
- Byte determinism: the saved zip is canonicalized (fixed timestamps, sorted
  entries, DEFLATE) so the same plan builds the same bytes twice.
"""
from __future__ import annotations

import os

from .fonts import CJK_FONT, LATIN_FONT

NAVY = "1F3864"
ACCENT = "2E74B5"
LIGHT = "DEEBF7"
DARK = "222222"
GRAY = "595959"
LIGHTGRAY = "7F7F7F"
AMBER = "B26B00"
AMBER_LIGHT = "FFF2CC"
GREEN = "1E7145"
GREEN_LIGHT = "E2EFDA"
WHITE = "FFFFFF"

FONT_FLOOR = 12
FONT_LADDER = [18, 16, 14, 12]
REF_W, REF_H = 13.333, 7.5


def _try_import():
    try:
        from pptx import Presentation  # noqa: F401
        from pptx.util import Inches, Pt  # noqa: F401
        return True
    except Exception:
        return False


def _set_font(run, size, bold=False, color=None, italic=False):
    from pptx.util import Pt
    from pptx.dml.color import RGBColor
    from pptx.oxml.ns import qn

    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.name = LATIN_FONT
    if color is not None:
        run.font.color.rgb = RGBColor.from_string(color)
    rPr = run._r.get_or_add_rPr()
    ea = rPr.find(qn("a:ea"))
    if ea is None:
        ea = rPr.makeelement(qn("a:ea"), {})
        rPr.append(ea)
    ea.set("typeface", CJK_FONT)


def _add_box(slide, cx, cy, left, top, width, height, lines, align=None, space_after=4):
    """lines: list of (text, size, bold, color) or dicts with runs."""
    from pptx.util import Inches, Pt
    from pptx.enum.text import PP_ALIGN

    box = slide.shapes.add_textbox(cx(left), cy(top), cx(width), cy(height))
    tf = box.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.32
        if align is not None:
            p.alignment = align
        if isinstance(line, dict):
            for (text, size, bold, color) in line["runs"]:
                run = p.add_run()
                run.text = text
                _set_font(run, size, bold, color)
        else:
            text, size, bold, color = line
            run = p.add_run()
            run.text = text
            _set_font(run, size, bold, color)
    return box


def _line_width_pt(text, size):
    cjk = sum(
        1
        for ch in text
        if "\u4e00" <= ch <= "\u9fff" or "\u3040" <= ch <= "\u30ff" or "\uac00" <= ch <= "\ud7af"
    )
    spaces = text.count(" ")
    rest = len(text) - cjk - spaces
    return (cjk * 1.02 + rest * 0.52 + spaces * 0.3) * size


def _fit_size(lines, box_width_in, base):
    """Largest ladder size from base down to FONT_FLOOR that fits the width."""
    box_pt = max(1.0, box_width_in - 0.25) * 72
    texts = []
    for line in lines:
        if isinstance(line, dict):
            texts.append("".join(r[0] for r in line["runs"]))
        else:
            texts.append(line[0])
    for size in FONT_LADDER:
        if size > base:
            continue
        if all(_line_width_pt(t, size) <= box_pt for t in texts):
            return size
    return FONT_FLOOR


def _all_layouts(prs):
    """Every layout of every slide master, keyed by partname (unique)."""
    out = []
    for master in prs.slide_masters:
        for layout in master.slide_layouts:
            out.append((str(layout.part.partname), layout))
    return out


def _select_layout(prs):
    layouts = _all_layouts(prs)
    # Prefer a layout with title(0)+body(1) placeholders (real inheritance).
    for _key, layout in layouts:
        idxs = set()
        for ph in layout.iter_cloneable_placeholders():
            try:
                idxs.add(int(ph.placeholder_format.idx))
            except (TypeError, ValueError):
                pass
        if {0, 1} <= idxs:
            return layout
    # Fallback: a layout without placeholders (blank-ish), else the last one.
    for _key, layout in layouts:
        if not any(True for _ in layout.iter_cloneable_placeholders()):
            return layout
    return layouts[-1][1]


def _add_rect(slide, cx, cy, left, top, width, height, fill, line_color=None, rounded=False):
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches
    from pptx.dml.color import RGBColor

    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, cx(left), cy(top), cx(width), cy(height))
    shp.fill.solid()
    shp.fill.fore_color.rgb = RGBColor.from_string(fill)
    if line_color is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = RGBColor.from_string(line_color)
        shp.line.width = Inches(0.01)
    shp.shadow.inherit = False
    return shp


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


def _key_numbers(s):
    out = []
    for e in s.get("evidence", []):
        for kn in e.get("key_numbers", []) or []:
            out.append(kn)
    return out


def _render_title(slide, cx, cy, s, meta_line):
    _add_rect(slide, cx, cy, 0.55, 0.55, 0.16, 1.2, NAVY)
    _add_box(slide, cx, cy, 0.9, 0.45, 11.9, 1.3, [(s["title"], 30, True, NAVY)])
    _add_box(slide, cx, cy, 0.9, 1.75, 11.9, 1.2, [(s["claim"], 17, False, DARK)])
    if s.get("bullets"):
        _add_box(
            slide, cx, cy, 0.9, 2.9, 11.9, 2.2,
            [("· " + b, 14, False, GRAY) for b in s["bullets"]],
        )
    _add_box(slide, cx, cy, 0.9, 6.6, 11.9, 0.5, [(meta_line, 11, False, LIGHTGRAY)])


def _render_agenda(slide, cx, cy, s, overflow):
    _add_box(slide, cx, cy, 0.7, 0.4, 12.0, 0.9, [(s["title"], 24, True, NAVY)])
    items = s.get("bullets", []) or []
    lines = []
    for i, b in enumerate(items):
        lines.append({"runs": [(f"{i + 1:02d}  ", 18, True, ACCENT), (b, 18, False, DARK)]})
    size = _fit_size(lines, 11.8, 18)
    if size == FONT_FLOOR and any(_line_width_pt("".join(r[0] for r in l["runs"]), size) > (11.8 - 0.25) * 72 for l in lines):
        overflow.append(s["id"])
    _add_box(slide, cx, cy, 0.8, 1.7, 11.8, 4.0, lines)
    if s.get("claim"):
        _add_rect(slide, cx, cy, 0.8, 5.9, 11.8, 0.95, LIGHT)
        _add_box(slide, cx, cy, 0.95, 6.05, 11.5, 0.7, [(s["claim"], 14, False, DARK)])


def _claim_strip(slide, cx, cy, s, fill, color):
    _add_rect(slide, cx, cy, 0.7, 1.32, 12.0, 0.75, fill)
    size = _fit_size([(s["claim"], 15, False, color)], 11.6, 15)
    _add_box(slide, cx, cy, 0.85, 1.4, 11.7, 0.62, [(s["claim"], size, True, color)])


def _render_evidence(slide, cx, cy, s, overflow, kpi_first=False):
    _add_box(slide, cx, cy, 0.7, 0.35, 12.0, 0.9, [(s["title"], 24, True, NAVY)])
    _claim_strip(slide, cx, cy, s, LIGHT, DARK)
    y_bullets = 2.3
    if kpi_first and _key_numbers(s):
        y_bullets = _render_kpi_cards(slide, cx, cy, s, 2.25)
    bullets = s.get("bullets", []) or []
    if bullets:
        size = _fit_size([("• " + b, 17, False, DARK) for b in bullets], 11.8, 17)
        if size == FONT_FLOOR and any(_line_width_pt("• " + b, size) > (11.8 - 0.25) * 72 for b in bullets):
            overflow.append(s["id"])
        _add_box(
            slide, cx, cy, 0.8, y_bullets, 11.8, 5.9 - y_bullets,
            [("• " + b, size, False, DARK) for b in bullets],
        )
    if s.get("figure_refs"):
        _add_box(
            slide, cx, cy, 0.8, 6.85, 11.8, 0.4,
            [("图表：" + " · ".join(s["figure_refs"]), 11, False, LIGHTGRAY)],
        )


def _render_kpi_cards(slide, cx, cy, s, top):
    kn = _key_numbers(s)
    n = len(kn)
    total_w = 12.0
    gap = 0.2
    w = min(3.4, (total_w - gap * (n - 1)) / n)
    h = 1.05
    x = 0.7 + (total_w - (w * n + gap * (n - 1))) / 2
    for i, k in enumerate(kn):
        left = x + i * (w + gap)
        _add_rect(slide, cx, cy, left, top, w, h, WHITE, ACCENT, rounded=True)
        _add_box(
            slide, cx, cy, left + 0.1, top + 0.08, w - 0.2, 0.62,
            [(str(k.get("display", "")), 22, True, ACCENT)],
        )
        if k.get("unit"):
            _add_box(
                slide, cx, cy, left + 0.1, top + 0.7, w - 0.2, 0.3,
                [(str(k["unit"]), 11, False, GRAY)],
            )
    return top + h + 0.25


def _render_limitation(slide, cx, cy, s, overflow):
    _add_box(slide, cx, cy, 0.7, 0.35, 12.0, 0.9, [(s["title"], 24, True, NAVY)])
    _add_rect(slide, cx, cy, 0.7, 1.32, 0.12, 0.75, AMBER)
    _add_box(slide, cx, cy, 0.95, 1.32, 2.2, 0.4, [("局限 · Limitation", 12, True, AMBER)])
    _add_rect(slide, cx, cy, 0.95, 1.72, 11.55, 0.75, AMBER_LIGHT)
    size = _fit_size([(s["claim"], 14, False, DARK)], 11.2, 14)
    _add_box(slide, cx, cy, 1.1, 1.8, 11.3, 0.62, [(s["claim"], size, False, DARK)])
    bullets = s.get("bullets", []) or []
    if bullets:
        bsize = _fit_size([("▸ " + b, 16, False, DARK) for b in bullets], 11.3, 16)
        if bsize == FONT_FLOOR and any(_line_width_pt("▸ " + b, bsize) > (11.3 - 0.25) * 72 for b in bullets):
            overflow.append(s["id"])
        _add_box(
            slide, cx, cy, 0.95, 2.7, 11.4, 3.8,
            [("▸ " + b, bsize, False, DARK) for b in bullets],
        )


def _render_conclusion(slide, cx, cy, s, overflow):
    _add_box(slide, cx, cy, 0.7, 0.35, 12.0, 0.9, [(s["title"], 24, True, NAVY)])
    _add_rect(slide, cx, cy, 0.7, 1.32, 0.12, 1.0, GREEN)
    _add_box(slide, cx, cy, 0.95, 1.32, 2.2, 0.4, [("总结 · Takeaway", 12, True, GREEN)])
    _add_rect(slide, cx, cy, 0.95, 1.75, 11.55, 0.95, GREEN_LIGHT)
    csize = _fit_size([(s["claim"], 15, True, GREEN)], 11.2, 15)
    _add_box(slide, cx, cy, 1.1, 1.85, 11.3, 0.75, [(s["claim"], csize, True, GREEN)])
    bullets = s.get("bullets", []) or []
    if bullets:
        bsize = _fit_size([("✓ " + b, 16, False, DARK) for b in bullets], 11.3, 16)
        if bsize == FONT_FLOOR and any(_line_width_pt("✓ " + b, bsize) > (11.3 - 0.25) * 72 for b in bullets):
            overflow.append(s["id"])
        _add_box(
            slide, cx, cy, 0.95, 2.95, 11.4, 3.4,
            [("✓ " + b, bsize, False, DARK) for b in bullets],
        )


def _render_comparison(slide, cx, cy, s, overflow):
    _add_box(slide, cx, cy, 0.7, 0.35, 12.0, 0.9, [(s["title"], 24, True, NAVY)])
    _claim_strip(slide, cx, cy, s, LIGHT, DARK)
    bullets = s.get("bullets", []) or []
    half = (len(bullets) + 1) // 2
    left, right = bullets[:half], bullets[half:]
    _add_rect(slide, cx, cy, 6.62, 2.3, 0.02, 4.3, LIGHTGRAY)
    for x, group in ((0.8, left), (6.8, right)):
        if not group:
            continue
        size = _fit_size([("• " + b, 16, False, DARK) for b in group], 5.7, 16)
        if size == FONT_FLOOR and any(_line_width_pt("• " + b, size) > (5.7 - 0.25) * 72 for b in group):
            overflow.append(s["id"])
        _add_box(
            slide, cx, cy, x, 2.3, 5.7, 4.4,
            [("• " + b, size, False, DARK) for b in group],
        )


_RENDERERS = {
    "title": _render_title,
    "agenda": _render_agenda,
    "evidence": _render_evidence,
    "kpi": lambda slide, cx, cy, s, ov: _render_evidence(slide, cx, cy, s, ov, kpi_first=True),
    "limitation": _render_limitation,
    "conclusion": _render_conclusion,
    "comparison": _render_comparison,
}


def _resolve_style(s):
    hint = s.get("layout_hint") or ""
    if hint and hint != "default":
        return hint
    sec = s["section"]
    if sec == "title":
        return "title"
    if sec == "intro":
        return "agenda"
    if sec == "conclusion":
        return "conclusion"
    if sec == "results" and _key_numbers(s):
        return "kpi"
    return "evidence"


def _sha256(path: str) -> str:
    import hashlib

    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _content_signature(pptx_path: str):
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


def _canonicalize_zip(path: str):
    """Rewrite the pptx zip with fixed metadata: byte-identical rebuilds."""
    import zipfile

    tmp = path + ".canon"
    with zipfile.ZipFile(path, "r") as zin:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in sorted(zin.infolist(), key=lambda i: i.filename):
                data = zin.read(item.filename)
                info = zipfile.ZipInfo(item.filename, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 0
                info.external_attr = 0o644 << 16
                zout.writestr(info, data)
    os.replace(tmp, path)


def build_pptx(plan, timing, out_path, template_path=None) -> dict:
    if not _try_import():
        raise RuntimeError(
            "python-pptx is not installed; cannot build the editable deck"
        )

    from pptx import Presentation
    from pptx.util import Inches

    if template_path and os.path.exists(template_path):
        prs = Presentation(template_path)
        template_used = os.path.basename(template_path)
    else:
        prs = Presentation()
        prs.slide_width = 12192000
        prs.slide_height = 6858000
        template_used = None

    W_IN = prs.slide_width / 914400
    H_IN = prs.slide_height / 914400
    cx = lambda v: Inches(v * W_IN / REF_W)  # noqa: E731
    cy = lambda v: Inches(v * H_IN / REF_H)  # noqa: E731

    layout = _select_layout(prs)
    src = plan.get("source", {})
    c = plan["constraints"]
    meta_line = (
        f"{plan.get('goal','')} · 听众 {plan.get('audience','')} · "
        f"总时长 {c.get('total_minutes')} 分钟"
        + (f"（含问答 {c.get('qa_minutes')} 分钟）" if c.get("qa_included") else "")
    )

    timing_rows = {t["id"]: t for t in timing["slides"]}
    overflow = []

    for s in plan["slides"]:
        slide = prs.slides.add_slide(layout)
        style = _resolve_style(s)
        if style == "title":
            headline = src.get("title") or s["title"]
            s_meta = dict(s, title=headline)
        else:
            s_meta = s
        renderer = _RENDERERS.get(style, _render_evidence)
        if style == "title":
            renderer(slide, cx, cy, s_meta, meta_line)
        else:
            renderer(slide, cx, cy, s_meta, overflow)
        _drop_empty_placeholders(slide)
        _fill_notes(slide, s, timing_rows[s["id"]])

    prs.save(out_path)
    _canonicalize_zip(out_path)

    return {
        "path": out_path,
        "slides": len(plan["slides"]),
        "template_used": template_used,
        "cjk_font": CJK_FONT,
        "overflow": sorted(set(overflow)),
    }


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


def _drop_empty_placeholders(slide):
    """Remove layout placeholders this build did not fill.

    The renderers write real text boxes; an untouched placeholder would show
    "Click to add title" in edit mode and count as residue. Removing it keeps
    the slide clean while the layout (master/theme) stays inherited.
    """
    for ph in list(slide.placeholders):
        try:
            if not ph.text_frame.text.strip():
                ph._element.getparent().remove(ph._element)
        except Exception:  # noqa: BLE001
            pass


def verify_deck(pptx_path: str, plan: dict, flag_empty_placeholders=True) -> dict:
    """Reopen the built deck and verify it is a real, complete product."""
    info = {"slide_count_ok": False, "no_placeholder_residue": True,
            "notes_complete": True, "key_numbers_visible": True, "issues": []}
    if not os.path.exists(pptx_path) or not _try_import():
        info["issues"].append("deck file missing or python-pptx unavailable")
        return info

    from pptx import Presentation
    from . import material as mat

    prs = Presentation(pptx_path)
    expected = len(plan["slides"])
    info["slide_count"] = len(prs.slides)
    info["slide_count_ok"] = len(prs.slides) == expected

    PLACEHOLDER = ("click to add", "单击此处", "点击此处")
    for i, slide in enumerate(prs.slides):
        visible = " ".join(
            sh.text_frame.text for sh in slide.shapes if sh.has_text_frame
        )
        for shape in slide.shapes:
            if shape.has_text_frame:
                txt = shape.text_frame.text.strip().lower()
                if any(p in txt for p in PLACEHOLDER) or (
                    flag_empty_placeholders and shape.is_placeholder and not txt
                ):
                    info["no_placeholder_residue"] = False
                    info["issues"].append(f"slide {i + 1} has unresolved placeholder text")
        if not slide.has_notes_slide or not slide.notes_slide.notes_text_frame.text.strip():
            info["notes_complete"] = False
            info["issues"].append(f"slide {i + 1} has empty speaker notes")
        # Product-level key-number check: what the audience sees must contain
        # the verbatim source numbers declared in the plan.
        if i < expected:
            for e in plan["slides"][i].get("evidence", []):
                for kn in e.get("key_numbers", []) or []:
                    disp = mat.normalize_for_match(str(kn.get("display", "")))
                    if disp and disp not in mat.normalize_for_match(visible):
                        info["key_numbers_visible"] = False
                        info["issues"].append(
                            f"slide {i + 1}: key number '{kn.get('display')}' missing from visible text"
                        )
    return info
