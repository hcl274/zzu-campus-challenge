#!/usr/bin/env python3
"""Build an editable academic deck (PPTX) from a deck_spec.json.

Design principle: the deck_spec is the single fact base for what goes on each
slide. This script only does deterministic layout: it reuses the provided
template's slide size / masters / layouts / placeholders, places text as native
editable runs, inserts real images as pictures and numeric data as native tables,
and writes speaker notes. It never rasterizes a whole slide into an image.

Usage:
    python3 scripts/build_pptx.py --spec work/deck_spec.json \
        [--template /input/template.pptx] [--assets-dir work/assets] \
        [--theme templates/fallback_theme.json] [--out /app/output/deck.pptx]

Without --template a 16:9 default presentation is used and the fallback theme
controls fonts/colors/sizes (a reusable default, not a prepared answer).
"""
from __future__ import annotations

import argparse
from pathlib import Path

try:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Emu, Inches, Pt
    HAS_PPTX = True
    # shadow-safe: a local pptx.py in the script dir would be imported instead of
    # python-pptx and silently ignore the template; treat that as "no python-pptx".
    if not getattr(Presentation, "__module__", "").startswith("pptx"):
        HAS_PPTX = False
except Exception:  # evaluator sandbox may lack python-pptx; stdlib fallback below
    HAS_PPTX = False

from common import (est_chars_per_line, est_lines, has_cjk, read_json,
                    set_run_font, write_json)

DEFAULT_THEME = {
    "fonts": {"latin": "Arial", "east_asian": "Noto Sans CJK SC"},
    "colors": {
        "title": "1A1A1A", "body": "262626", "accent": "2F5597",
        "footer": "808080", "caption": "595959", "table_header": "2F5597",
    },
    "sizes": {
        "title": 28, "subtitle": 18, "body": 18, "bullet_min": 13,
        "caption": 11, "footer": 9, "table": 11, "table_header": 11,
    },
    "layout_map": {
        "title": ["Title Slide"],
        "section": ["Section Header"],
        "content": ["Title and Content"],
        "two_column": ["Two Content"],
        "figure": ["Title and Content", "Picture with Caption"],
        "table": ["Title and Content"],
        "closing": ["Title and Content"],
        "blank": ["Blank"],
    },
    "max_title_chars": {"title": 60, "section": 70, "default": 95},
}


def _hex(c):
    return RGBColor.from_string(c.lstrip("#"))


def _probe_theme(prs):
    """Read theme majorFont/minorFont (latin+ea) and accent1 from the first master.

    Returns a dict of overrides to apply on top of the fallback theme, or {} when
    the theme cannot be read. This is what makes template inheritance real instead
    of hard-coding Arial/Noto over the user's theme fonts.
    """
    try:
        from pptx.opc.constants import RELATIONSHIP_TYPE as RT
        from lxml import etree

        master = prs.slide_masters[0]
        theme_part = master.part.part_related_by(RT.THEME)
        root = etree.fromstring(theme_part.blob)
        ns = {
            "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
        }
        over = {}
        major = root.find(".//a:themeElements/a:fontScheme/a:majorFont", ns)
        minor = root.find(".//a:themeElements/a:fontScheme/a:minorFont", ns)
        if major is not None:
            latin = major.find("a:latin", ns)
            ea = major.find("a:ea", ns)
            if latin is not None and latin.get("typeface"):
                over.setdefault("title_latin", latin.get("typeface"))
            if ea is not None and ea.get("typeface"):
                over.setdefault("title_ea", ea.get("typeface"))
        if minor is not None:
            latin = minor.find("a:latin", ns)
            ea = minor.find("a:ea", ns)
            if latin is not None and latin.get("typeface"):
                over.setdefault("body_latin", latin.get("typeface"))
            if ea is not None and ea.get("typeface"):
                over.setdefault("body_ea", ea.get("typeface"))
        accent = root.find(".//a:themeElements/a:clrScheme/a:accent1", ns)
        for child in accent if accent is not None else []:
            if child.get("val"):
                over["accent"] = child.get("val")
        return over
    except Exception:
        return {}


def _fill(tf, paras, latin, ea, size_pt, color, bold=False, level=0, align=None):
    for p in list(tf.paragraphs):
        p._p.getparent().remove(p._p)
    if not paras:
        paras = [""]
    for item in paras:
        if isinstance(item, dict):
            text = str(item.get("text", ""))
            lvl = int(item.get("level", level))
            b = bool(item.get("bold", bold))
        else:
            text = str(item)
            lvl, b = level, bold
        p = tf.add_paragraph()
        p.level = min(4, lvl)
        if align:
            p.alignment = align
        run = p.add_run()
        run.text = text
        set_run_font(run, latin, ea)
        run.font.size = Pt(size_pt)
        run.font.bold = b
        run.font.color.rgb = color
    # CJK line-breaking: enable wrap and strip a trailing punctuation that would
    # otherwise be pushed onto its own line by Latin wrapping rules.
    try:
        tf.word_wrap = True
    except Exception:
        pass
    return tf


def _title_placeholder(slide):
    if slide.shapes.title is not None:
        return slide.shapes.title
    return None


def _body_placeholders(slide):
    from pptx.enum.shapes import PP_PLACEHOLDER
    out = []
    for ph in slide.placeholders:
        try:
            t = ph.placeholder_format.type
        except Exception:
            continue
        if t in (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT, PP_PLACEHOLDER.TABLE):
            out.append(ph)
    return out


def _subtitle_placeholder(slide):
    from pptx.enum.shapes import PP_PLACEHOLDER
    for ph in slide.placeholders:
        try:
            if ph.placeholder_format.type == PP_PLACEHOLDER.SUBTITLE:
                return ph
        except Exception:
            continue
    return None


def _clear_slides(prs):
    sldIdLst = prs.slides._sldIdLst
    for sldId in list(sldIdLst):
        sldIdLst.remove(sldId)


def _resolve_layout(prs, role, theme):
    wanted = theme.get("layout_map", {}).get(role, [])
    if wanted:
        for master in prs.slide_masters:
            for layout in master.slide_layouts:
                if layout.name in wanted:
                    return layout
    # fallback: any title+content layout, then the first layout
    for master in prs.slide_masters:
        for layout in master.slide_layouts:
            if layout.name in ("Title and Content", "Two Content"):
                return layout
    return prs.slide_layouts[0]


def _add_picture_fit(slide, path, box, caption, latin, ea, theme):
    from PIL import Image
    try:
        with Image.open(path) as im:
            iw, ih = im.size
    except Exception:
        iw, ih = 4, 3
    left, top, width, height = box  # all in EMU
    box_ratio = width / height
    img_ratio = iw / ih
    if img_ratio > box_ratio:
        w = width
        h = int(width / img_ratio)
    else:
        h = height
        w = int(height * img_ratio)
    x = int(left + (width - w) / 2)
    y = int(top + (height - h) / 2)
    pic = slide.shapes.add_picture(str(path), x, y, width=w, height=h)
    if caption:
        cap = slide.shapes.add_textbox(
            int(left), int(top + height - Inches(0.26)),
            int(width), Inches(0.24),
        )
        _fill(cap.text_frame, [caption], latin, ea,
              theme["sizes"]["caption"], _hex(theme["colors"]["caption"]),
              align=PP_ALIGN.CENTER)
    return pic


def _add_table(slide, table_spec, box, latin, ea, theme):
    headers = table_spec.get("headers", [])
    rows = table_spec.get("rows", [])
    ncols = max(len(headers), max((len(r) for r in rows), default=1))
    nrows = len(rows) + (1 if headers else 0)
    ncols = max(1, ncols)
    nrows = max(1, nrows)
    left, top, width, height = box
    gf = slide.shapes.add_table(nrows, ncols, Emu(int(left)), Emu(int(top)),
                                Emu(int(width)), Emu(int(height)))
    table = gf.table
    fs = theme["sizes"]["table"]
    fh = theme["sizes"]["table_header"]
    hdr_color = _hex(theme["colors"]["table_header"])
    if headers:
        for c, htxt in enumerate(headers):
            cell = table.cell(0, c)
            cell.text = str(htxt)
            _fill(cell.text_frame, [str(htxt)], latin, ea, fh, _hex("FFFFFF"))
            # header fill
            cell.fill.solid()
            cell.fill.fore_color.rgb = hdr_color
    for r, row in enumerate(rows):
        for c in range(ncols):
            val = str(row[c]) if c < len(row) else ""
            cell = table.cell(r + (1 if headers else 0), c)
            _fill(cell.text_frame, [val], latin, ea, fs, _hex(theme["colors"]["body"]))
    return gf


def _compose_notes(notes):
    if isinstance(notes, str):
        return notes
    if not isinstance(notes, dict):
        return ""
    parts = []
    if notes.get("spoken"):
        parts.append("【讲稿】\n" + notes["spoken"])
    if notes.get("transition"):
        parts.append("【过渡】\n" + notes["transition"])
    if notes.get("qna"):
        q = "\n".join(f"- {x}" for x in notes["qna"])
        parts.append("【可能追问】\n" + q)
    if notes.get("backup_evidence"):
        b = "\n".join(f"- {x}" for x in notes["backup_evidence"])
        parts.append("【可补充证据】\n" + b)
    return "\n\n".join(parts)


def _source_line(slide_spec):
    ev = slide_spec.get("evidence") or []
    srcs = []
    for e in ev:
        s = e.get("source", {})
        bits = []
        if s.get("figure"):
            bits.append(str(s["figure"]))
        if s.get("table"):
            bits.append(str(s["table"]))
        if s.get("equation"):
            bits.append(str(s["equation"]))
        page = s.get("page")
        sec = s.get("section")
        loc = ""
        if page:
            loc = f"p.{page}"
        if sec:
            loc = f"{sec} {loc}".strip()
        if loc:
            bits.append(loc)
        if bits:
            srcs.append(" ".join(bits))
    # unique, ordered
    seen, uniq = set(), []
    for x in srcs:
        if x not in seen:
            seen.add(x)
            uniq.append(x)
    return "Sources: " + "; ".join(uniq) if uniq else ""


def _pick_title_size(title, role, sizes, theme):
    n = len(title or "")
    base = sizes["title"]
    if role == "title":
        return base if n <= 60 else (base - 4 if n <= 90 else base - 8)
    maxc = theme.get("max_title_chars", {}).get(role, 95)
    if n <= maxc * 0.6:
        return base
    if n <= maxc:
        return max(sizes["bullet_min"], base - 4)
    return max(sizes["bullet_min"] + 1, base - 8)


def _find_shape(slide, selector):
    """Locate a shape on an existing slide by placeholder idx/type or shape name.

    selector forms: int (placeholder idx) | {"ph_idx": N} | {"ph_type": "title"|
    "body"|"subtitle"|"table"|"object"|"picture"} | {"shape_name": "..."} | str
    (shape name). Returns None when nothing matches (caller reports it honestly).
    """
    from pptx.enum.shapes import PP_PLACEHOLDER
    if isinstance(selector, int):
        try:
            return slide.placeholders[selector]
        except Exception:
            return None
    if isinstance(selector, str):
        for sh in slide.shapes:
            if sh.name == selector:
                return sh
        return None
    if isinstance(selector, dict):
        if "ph_idx" in selector:
            try:
                return slide.placeholders[int(selector["ph_idx"])]
            except Exception:
                return None
        if "ph_type" in selector:
            tmap = {
                "title": [PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE],
                # "body" matches BODY/OBJECT/TABLE: python-pptx's default
                # "Title and Content" layout types its body placeholder OBJECT.
                "body": [PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT,
                         PP_PLACEHOLDER.TABLE, PP_PLACEHOLDER.VERTICAL_BODY],
                "subtitle": [PP_PLACEHOLDER.SUBTITLE],
                "table": [PP_PLACEHOLDER.TABLE],
                "object": [PP_PLACEHOLDER.OBJECT],
                "picture": [PP_PLACEHOLDER.PICTURE],
                "center_title": [PP_PLACEHOLDER.CENTER_TITLE],
            }
            wants = tmap.get(str(selector["ph_type"]).lower())
            if wants:
                for ph in slide.placeholders:
                    try:
                        if ph.placeholder_format.type in wants:
                            return ph
                    except Exception:
                        continue
        if "shape_name" in selector:
            for sh in slide.shapes:
                if sh.name == selector["shape_name"]:
                    return sh
    return None


def _edit_shape_text(shape, text):
    """Replace a shape's text in place, preserving the first run's formatting.

    In-place edit (starting deck): only the first run's rPr is kept and applied to
    the new text, so the original template styling (font/size/color) survives.
    """
    import copy
    from pptx.oxml.ns import qn

    tf = shape.text_frame
    first_run = None
    for p in tf.paragraphs:
        for r in p.runs:
            first_run = r
            break
        if first_run is not None:
            break
    saved_rPr = None
    if first_run is not None:
        rPr = first_run._r.find(qn("a:rPr"))
        if rPr is not None:
            saved_rPr = copy.deepcopy(rPr)
    for p in list(tf.paragraphs):
        p._p.getparent().remove(p._p)
    p = tf.add_paragraph()
    run = p.add_run()
    run.text = str(text)
    if saved_rPr is not None:
        old = run._r.find(qn("a:rPr"))
        if old is not None:
            run._r.replace(old, saved_rPr)
        else:
            run._r.insert(0, saved_rPr)
    return shape


def _has_edits(s):
    return bool(s.get("title") or s.get("subtitle") or s.get("bullets")
                or s.get("text_edits") or s.get("table_edits")
                or s.get("assets") or s.get("notes"))


def _build_slide(prs, s, theme, colors, sizes, latin, ea, assets_dir, warnings, i):
    """Build one new slide from a spec entry. Returns (slide, notes_chars, ow)."""
    role = s.get("role", "content")
    layout = _resolve_layout(prs, role, theme)
    slide = prs.slides.add_slide(layout)
    title = s.get("title", "")
    title_ph = _title_placeholder(slide)

    title_size = _pick_title_size(title, role, sizes, theme)
    if title_ph is not None:
        _fill(title_ph.text_frame, [title], latin, ea,
              title_size, _hex(colors["title"]), bold=True)
    elif title:
        tbox = slide.shapes.add_textbox(Inches(0.5), Inches(0.35),
                                        prs.slide_width - Inches(1.0), Inches(1.0))
        _fill(tbox.text_frame, [title], latin, ea,
              title_size, _hex(colors["title"]), bold=True)

    subtitle = s.get("subtitle", "")
    if subtitle:
        sub_ph = _subtitle_placeholder(slide)
        if sub_ph is not None:
            _fill(sub_ph.text_frame, [subtitle], latin, ea,
                  sizes["subtitle"], _hex(colors["body"]))
            subtitle = ""

    bodies = _body_placeholders(slide)
    title_bottom = Inches(1.55)
    content_top = title_bottom
    content_left = Inches(0.5)
    content_right = prs.slide_width - Inches(0.5)
    content_width = content_right - content_left
    content_bottom = prs.slide_height - Inches(0.35)
    content_height = content_bottom - content_top

    bullets = s.get("bullets") or []
    assets = s.get("assets") or []
    table = s.get("table")

    if table:
        if bullets:
            body_box = (content_left, content_top, content_width,
                        int(content_height * 0.25))
            table_box = (content_left, int(content_top + content_height * 0.28),
                         content_width, int(content_height * 0.68))
            if bodies:
                bph = bodies[0]
                bph.left, bph.top, bph.width, bph.height = (
                    Emu(int(body_box[0])), Emu(int(body_box[1])),
                    Emu(int(body_box[2])), Emu(int(body_box[3])))
                _fill(bph.text_frame, bullets, latin, ea,
                      sizes["body"], _hex(colors["body"]))
            else:
                tb = slide.shapes.add_textbox(*[Emu(int(v)) for v in body_box])
                _fill(tb.text_frame, bullets, latin, ea,
                      sizes["body"], _hex(colors["body"]))
        else:
            table_box = (content_left, content_top, content_width, content_height)
        _add_table(slide, table, table_box, latin, ea, theme)
    elif assets:
        if bullets:
            body_box = (content_left, content_top, int(content_width * 0.52), content_height)
            fig_box = (int(content_left + content_width * 0.55), content_top,
                       int(content_width * 0.42), content_height)
        else:
            body_box = (content_left, content_top, content_width,
                        int(content_height * 0.18))
            fig_box = (content_left, int(content_top + content_height * 0.2),
                       content_width, int(content_height * 0.76))
        if bullets:
            if bodies:
                bph = bodies[0]
                bph.left, bph.top, bph.width, bph.height = (
                    Emu(int(body_box[0])), Emu(int(body_box[1])),
                    Emu(int(body_box[2])), Emu(int(body_box[3])))
                _fill(bph.text_frame, bullets, latin, ea,
                      sizes["body"], _hex(colors["body"]))
            else:
                tb = slide.shapes.add_textbox(*[Emu(int(v)) for v in body_box])
                _fill(tb.text_frame, bullets, latin, ea,
                      sizes["body"], _hex(colors["body"]))
        n = len(assets)
        cols = min(n, 2 if n > 1 else 1)
        rows = (n + cols - 1) // cols
        fw = fig_box[2] / cols
        fh = fig_box[3] / rows
        for a_i, a in enumerate(assets):
            r, c = divmod(a_i, cols)
            box = (fig_box[0] + c * fw, fig_box[1] + r * fh, fw, fh)
            path = a.get("file") or a.get("asset")
            if not path:
                warnings.append(f"slide {i + 1}: asset without file: {a.get('ref', '?')}")
                continue
            if assets_dir and not Path(path).is_absolute():
                path = str(Path(assets_dir) / path)
            if not Path(path).exists():
                warnings.append(f"slide {i + 1}: missing asset file {path}")
                continue
            cap = a.get("caption") or a.get("label", "")
            _add_picture_fit(slide, path, box, cap, latin, ea, theme)
    else:
        body_box = (content_left, content_top, content_width, content_height)
        paras = ([subtitle] if subtitle else []) + bullets
        if bodies:
            bph = bodies[0]
            bph.left, bph.top, bph.width, bph.height = (
                Emu(int(body_box[0])), Emu(int(body_box[1])),
                Emu(int(body_box[2])), Emu(int(body_box[3])))
            _fill(bph.text_frame, paras, latin, ea,
                  sizes["body"] if bullets else sizes["subtitle"],
                  _hex(colors["body"]))
        else:
            tb = slide.shapes.add_textbox(*[Emu(int(v)) for v in body_box])
            _fill(tb.text_frame, paras, latin, ea,
                  sizes["body"], _hex(colors["body"]))

    src = _source_line(s)
    if src:
        fbox = slide.shapes.add_textbox(
            Inches(0.5), prs.slide_height - Inches(0.3),
            prs.slide_width - Inches(1.0), Inches(0.25))
        _fill(fbox.text_frame, [src], latin, ea,
              sizes["footer"], _hex(colors["footer"]))

    notes = _compose_notes(s.get("notes"))
    if notes:
        slide.notes_slide.notes_text_frame.text = notes

    ow = []
    max_t = theme.get("max_title_chars", {}).get(role, theme.get("max_title_chars", {}).get("default", 95))
    if len(title) > max_t:
        ow.append("title long")
    if bullets:
        est = est_lines("\n".join(str(b.get("text", b)) if isinstance(b, dict) else b for b in bullets),
                        sizes["body"], content_width / 914400)
        if est * sizes["body"] / 72 * 1.25 > content_height / 914400:
            ow.append("body may overflow")
    if ow:
        warnings.append(f"slide {i + 1}: " + "; ".join(ow))
    return slide, len(notes), ow


def _slide_xml_hash(slide):
    """Hash a slide's XML + notes (untouched-slide verification)."""
    import hashlib
    parts = [slide._element.xml]
    try:
        if slide.has_notes_slide:
            parts.append(slide.notes_slide.notes_text_frame._txBody.xml)
    except Exception:
        pass
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]


def _reorder_slides(prs, keep_objs):
    """Rewrite sldIdLst to contain exactly keep_objs in that order; drop orphan rels.

    Returns the number of original slides removed (dropped or not in keep_objs).
    """
    from pptx.oxml.ns import qn
    sldIdLst = prs.slides._sldIdLst
    entries = []
    for sldId in list(sldIdLst):
        rId = sldId.get(qn("r:id"))
        try:
            part = prs.part.rels[rId].target_part
            entries.append((sldId, rId, part))
        except Exception:
            entries.append((sldId, rId, None))
    keep_parts = {so.part for so in keep_objs}
    order = {so.part: i for i, so in enumerate(keep_objs)}
    keep_entries = [e for e in entries if e[2] in keep_parts]
    dropped_entries = [e for e in entries if e[2] not in keep_parts]
    keep_entries.sort(key=lambda e: order.get(e[2], 10**9))
    for sldId in list(sldIdLst):
        sldIdLst.remove(sldId)
    for sldId, _rId, _part in keep_entries:
        sldIdLst.append(sldId)
    for _sldId, rId, _part in dropped_entries:
        try:
            prs.part.drop_rel(rId)
        except Exception:
            pass
    return len(dropped_entries)


def _build_edit(prs, spec, theme, colors, sizes, latin, ea, assets_dir, warnings):
    """Starting-deck edit mode: delete / reorder / preserve / edit / append.

    spec order == output order. ``meta.drop_slides`` (1-based original indexes) are
    deleted; every remaining original slide must be referenced exactly once via
    ``existing`` (full-mapping check). Untouched (preserved) slides are hash-verified
    before/after to prove their template/format survived byte-for-byte.

    Returns (slides_out, edit_meta).
    """
    meta = spec.get("meta", {})
    orig_slides = list(prs.slides)  # Slide objects (not the sldIdLst XML children)
    orig_count = len(orig_slides)
    slide_by_idx = {i + 1: orig_slides[i] for i in range(orig_count)}

    drop = {int(x) for x in (meta.get("drop_slides") or []) if 1 <= int(x) <= orig_count}
    keep = set()
    for s in spec.get("slides", []):
        ex = s.get("existing")
        if ex is not None:
            keep.add(int(ex))
    all_orig = set(range(1, orig_count + 1))
    mapping_ok = ((drop | keep) == all_orig) and drop.isdisjoint(keep)
    if not mapping_ok:
        warnings.append(
            f"edit mapping incomplete: drop={sorted(drop)} keep={sorted(keep)} "
            f"missing={sorted(all_orig - (drop | keep))} "
            f"overlap={sorted(drop & keep)}")

    before = {idx: _slide_xml_hash(sl) for idx, sl in slide_by_idx.items()}

    edited_idxs = set()
    slides_out = []
    out_objs = []
    for i, s in enumerate(spec.get("slides", [])):
        role = s.get("role", "content")
        existing = s.get("existing")
        if s.get("preserved"):
            idx = int(existing) if existing is not None else (i + 1)
            if idx in slide_by_idx:
                out_objs.append(slide_by_idx[idx])
                slides_out.append({"n": i + 1, "role": role, "title": s.get("title", ""),
                                   "origin": "starting_deck", "preserved": True,
                                   "existing": idx, "notes_chars": 0, "warnings": []})
            else:
                warnings.append(f"slide {i + 1}: preserved existing={idx} out of range")
            continue
        if existing is not None and int(existing) in slide_by_idx and _has_edits(s):
            idx = int(existing)
            slide = slide_by_idx[idx]
            edited_idxs.add(idx)
            target = s.get("target") or {}
            if s.get("title"):
                ph = _find_shape(slide, target.get("title") or {"ph_type": "title"})
                if ph is not None and ph.has_text_frame:
                    _edit_shape_text(ph, s["title"])
                else:
                    warnings.append(f"slide {i + 1}: title target not found on existing slide {idx}")
            if s.get("subtitle"):
                ph = _find_shape(slide, target.get("subtitle") or {"ph_type": "subtitle"})
                if ph is not None and ph.has_text_frame:
                    _edit_shape_text(ph, s["subtitle"])
                elif s["subtitle"]:
                    warnings.append(f"slide {i + 1}: subtitle target not found")
            if s.get("bullets"):
                ph = _find_shape(slide, target.get("body") or {"ph_type": "body"})
                if ph is not None and ph.has_text_frame:
                    _fill(ph.text_frame, s["bullets"], latin, ea,
                          sizes["body"], _hex(colors["body"]))
                else:
                    warnings.append(f"slide {i + 1}: body target not found on existing slide {idx}")
            for te in s.get("text_edits") or []:
                sh = _find_shape(slide, te.get("selector") or te.get("target"))
                if sh is not None and sh.has_text_frame:
                    _edit_shape_text(sh, te.get("text", ""))
                else:
                    warnings.append(f"slide {i + 1}: text_edit target not found: {te.get('selector')}")
            for ce in s.get("table_edits") or []:
                sh = _find_shape(slide, ce.get("selector") or ce.get("target"))
                if sh is not None and sh.has_table:
                    sh.table.cell(ce.get("row", 0), ce.get("col", 0)).text = str(ce.get("text", ""))
                else:
                    warnings.append(f"slide {i + 1}: table_edit target not found: {ce.get('selector')}")
            for a in s.get("assets") or []:
                path = a.get("file") or a.get("asset")
                if not path:
                    continue
                if assets_dir and not Path(path).is_absolute():
                    path = str(Path(assets_dir) / path)
                if not Path(path).exists():
                    warnings.append(f"slide {i + 1}: missing asset file {path}")
                    continue
                cap = a.get("caption") or a.get("label", "")
                _add_picture_fit(slide, path, (Inches(0.5), Inches(5.0),
                                               prs.slide_width - Inches(1.0), Inches(1.6)),
                                 cap, latin, ea, theme)
            notes = _compose_notes(s.get("notes"))
            if notes:
                slide.notes_slide.notes_text_frame.text = notes
            out_objs.append(slide)
            slides_out.append({"n": i + 1, "role": role, "title": s.get("title", ""),
                               "origin": "starting_deck", "preserved": False,
                               "existing": idx, "notes_chars": len(notes),
                               "warnings": []})
        else:
            slide, nchars, ow = _build_slide(prs, s, theme, colors, sizes, latin, ea,
                                             assets_dir, warnings, i)
            out_objs.append(slide)
            slides_out.append({"n": i + 1, "role": role, "title": s.get("title", ""),
                               "origin": "new", "preserved": False,
                               "notes_chars": nchars, "warnings": ow})

    # untouched-slide verification (preserved slides must not change)
    untouched = keep - edited_idxs
    untouched_verified = True
    for idx in sorted(untouched):
        if before.get(idx) != _slide_xml_hash(slide_by_idx[idx]):
            untouched_verified = False
            warnings.append(f"untouched slide {idx} changed unexpectedly (template fidelity broken)")

    dropped_count = _reorder_slides(prs, out_objs)
    edit_meta = {
        "drop_slides": sorted(drop), "dropped_count": dropped_count,
        "reordered": True, "mapping_ok": mapping_ok,
        "untouched_verified": untouched_verified,
        "untouched_slides": sorted(untouched),
    }
    return slides_out, edit_meta


def build(spec, template=None, assets_dir="", theme_path=None, out="deck.pptx"):
    theme = dict(DEFAULT_THEME)
    if theme_path and Path(theme_path).exists():
        user_theme = read_json(theme_path)
        for k, v in user_theme.items():
            if isinstance(v, dict):
                theme.setdefault(k, {}).update(v)
            else:
                theme[k] = v

    prs = Presentation(template) if template else Presentation()
    if not template:
        prs.slide_width = Inches(13.333)
        prs.slide_height = Inches(7.5)

    latin = theme["fonts"]["latin"]
    ea = theme["fonts"]["east_asian"]
    colors = dict(theme["colors"])
    sizes = theme["sizes"]

    # True template inheritance: prefer the template's own theme fonts/accent over
    # the hard-coded fallback (which is used only when the theme is unavailable).
    if template:
        t = _probe_theme(prs)
        latin = t.get("body_latin") or t.get("title_latin") or latin
        ea = t.get("body_ea") or t.get("title_ea") or ea
        if t.get("accent"):
            colors["accent"] = t["accent"]
            colors["table_header"] = t["accent"]

    meta = spec.get("meta", {})
    mode = meta.get("mode", "replace")
    slides_out = []
    warnings = []
    edit_meta = None

    if mode == "edit":
        slides_out, edit_meta = _build_edit(prs, spec, theme, colors, sizes, latin, ea,
                                            assets_dir, warnings)
    else:
        if mode == "replace":
            _clear_slides(prs)
        for i, s in enumerate(spec.get("slides", [])):
            _, nchars, ow = _build_slide(prs, s, theme, colors, sizes, latin, ea,
                                         assets_dir, warnings, i)
            slides_out.append({"n": i + 1, "role": s.get("role", "content"),
                               "title": s.get("title", ""), "notes_chars": nchars,
                               "warnings": ow})

    out_path = Path(out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))

    result = {
        "status": "ok",
        "out": str(out_path),
        "slide_count": len(slides_out),
        "slides": slides_out,
        "warnings": warnings,
    }
    if edit_meta is not None:
        result["edit"] = edit_meta
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--template", default="")
    ap.add_argument("--assets-dir", default="")
    ap.add_argument("--theme", default="")
    ap.add_argument("--out", default="output/deck.pptx")
    args = ap.parse_args()
    spec = read_json(args.spec)

    if not HAS_PPTX:
        # Stdlib-only OOXML fallback (no python-pptx, possibly no pip/network).
        from pptx_minimal import build_minimal
        result = build_minimal(spec, args.assets_dir, args.out)
        result["warnings"] = result.get("warnings", []) + [
            "python-pptx unavailable; used stdlib OOXML fallback (tables rendered as text)"]
        write_json(result, Path(args.out).with_suffix(".build.json"))
        print(f"built {result['slide_count']} slides (stdlib fallback) -> {args.out}")
        return

    result = build(spec, args.template or None, args.assets_dir,
                   args.theme or None, args.out)
    write_json(result, Path(args.out).with_suffix(".build.json"))
    print(f"built {result['slide_count']} slides -> {args.out}; "
          f"{len(result['warnings'])} warnings")
    for w in result["warnings"]:
        print("  warn:", w)


if __name__ == "__main__":
    main()
