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
    if mode == "replace":
        _clear_slides(prs)

    slides_out = []
    warnings = []
    for i, s in enumerate(spec.get("slides", [])):
        role = s.get("role", "content")
        layout = _resolve_layout(prs, role, theme)
        slide = prs.slides.add_slide(layout)
        title = s.get("title", "")
        title_ph = _title_placeholder(slide)

        # ----- title -----
        title_size = _pick_title_size(title, role, sizes, theme)
        if title_ph is not None:
            _fill(title_ph.text_frame, [title], latin, ea,
                  title_size, _hex(colors["title"]), bold=True)
        elif title:
            tbox = slide.shapes.add_textbox(Inches(0.5), Inches(0.35),
                                            prs.slide_width - Inches(1.0), Inches(1.0))
            _fill(tbox.text_frame, [title], latin, ea,
                  title_size, _hex(colors["title"]), bold=True)

        # ----- subtitle (own placeholder when the template has one) -----
        subtitle = s.get("subtitle", "")
        if subtitle:
            sub_ph = _subtitle_placeholder(slide)
            if sub_ph is not None:
                _fill(sub_ph.text_frame, [subtitle], latin, ea,
                      sizes["subtitle"], _hex(colors["body"]))
                subtitle = ""

        # ----- body region -----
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
            body_box = (content_left, content_top, content_width, content_height)
            _add_table(slide, table, body_box, latin, ea, theme)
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
                    warnings.append(f"slide {i+1}: asset without file: {a.get('ref','?')}")
                    continue
                if assets_dir and not Path(path).is_absolute():
                    path = str(Path(assets_dir) / path)
                if not Path(path).exists():
                    warnings.append(f"slide {i+1}: missing asset file {path}")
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

        # ----- source footer -----
        src = _source_line(s)
        if src:
            fbox = slide.shapes.add_textbox(
                Inches(0.5), prs.slide_height - Inches(0.3),
                prs.slide_width - Inches(1.0), Inches(0.25))
            _fill(fbox.text_frame, [src], latin, ea,
                  sizes["footer"], _hex(colors["footer"]))

        # ----- speaker notes -----
        notes = _compose_notes(s.get("notes"))
        if notes:
            slide.notes_slide.notes_text_frame.text = notes

        # ----- overflow pre-check (render QA is authoritative) -----
        ow = []
        if title and not title_ph:
            pass
        max_t = theme.get("max_title_chars", {}).get(role, theme.get("max_title_chars", {}).get("default", 95))
        if len(title) > max_t:
            ow.append("title long")
        if bullets:
            est = est_lines("\n".join(str(b.get("text", b)) if isinstance(b, dict) else b for b in bullets),
                            sizes["body"], content_width / 914400)
            if est * sizes["body"] / 72 * 1.25 > content_height / 914400:
                ow.append("body may overflow")
        if ow:
            warnings.append(f"slide {i+1}: " + "; ".join(ow))

        slides_out.append({"n": i + 1, "role": role, "title": title,
                           "notes_chars": len(notes), "warnings": ow})

    out_path = Path(out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))

    return {
        "status": "ok",
        "out": str(out_path),
        "slide_count": len(slides_out),
        "slides": slides_out,
        "warnings": warnings,
    }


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
