"""Generate and edit editable biological mechanism / pathway SVGs.

Design rules enforced here:
  * text is real, selectable <text>/<tspan> (never rasterized),
  * gene / rna labels are italic; proteins upright; complexes double-bordered;
    molecules ellipses; processes dashed; phenotypes hexagons — each category
    has a distinct glyph and colour that the auto legend documents,
  * relation *type* maps to a distinct arrow head (activation → filled arrow,
    inhibition ⊣ tee, modification ● circle, translocation ⇢ open arrow,
    conversion ⤳ dashed arrow, binding — undirected line), and the legend lists
    every arrow type actually used,
  * compartments render as labeled dashed panels behind the nodes,
  * every node/edge carries a stable id and data-* provenance attributes,
  * editing records per-op before/after and the diff compares semantic
    attributes, so unchanged objects are provably untouched.
"""

import json
import math
import re
import xml.etree.ElementTree as ET

from layout import estimate_text_size, wrap_label
from model import ENTITY_CATEGORIES, PTM_BADGES, EVIDENCE_STYLES

try:  # optional icon library (bundled with the skill; pure stdlib)
    import icons as _icons
except Exception:
    _icons = None

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)

DEFAULT_EDGE = "#33475b"
GRAY_EDGE = "#9aa0a6"


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _recipe(category):
    return ENTITY_CATEGORIES.get(category, ENTITY_CATEGORIES["other"])


def _cat_style(category):
    r = _recipe(category)
    return r["fill"], r["stroke"]


def _node_center(pos):
    x, y, w, h = pos
    return x + w / 2, y + h / 2


def _trim_to_border(x1, y1, x2, y2, src_pos, dst_pos):
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return x1, y1, x2, y2
    ux, uy = dx / length, dy / length
    sx, sy, sw, sh = src_pos
    scale_s = min((sw / 2) / max(abs(ux), 1e-4), (sh / 2) / max(abs(uy), 1e-4))
    scale_t = min((dst_pos[2] / 2) / max(abs(ux), 1e-4), (dst_pos[3] / 2) / max(abs(uy), 1e-4))
    return (x1 + ux * scale_s, y1 + uy * scale_s,
            x2 - ux * scale_t, y2 - uy * scale_t)


def _marker_defs():
    def mset(prefix, c):
        return (
            f'<marker id="{prefix}arrow" viewBox="0 0 10 10" refX="9" refY="5" '
            f'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
            f'<marker id="{prefix}open" viewBox="0 0 10 10" refX="9" refY="5" '
            f'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="none" stroke="{c}" stroke-width="1.1"/></marker>'
            f'<marker id="{prefix}tee" viewBox="0 0 10 10" refX="9" refY="5" '
            f'markerWidth="8" markerHeight="8" orient="auto-start-reverse">'
            f'<path d="M9,0 L9,10" stroke="{c}" stroke-width="2.2" stroke-linecap="round"/></marker>'
            f'<marker id="{prefix}circle" viewBox="0 0 10 10" refX="6" refY="5" '
            f'markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
            f'<circle cx="4" cy="5" r="3" fill="none" stroke="{c}" stroke-width="1.5"/></marker>'
        )
    return ('<defs>' + mset("", DEFAULT_EDGE) + mset("g_", GRAY_EDGE) + '</defs>')


_ARROW_MARKER = {"arrow": "url(#arrow)", "open": "url(#open)",
                 "tee": "url(#tee)", "circle": "url(#circle)", "none": ""}


def hits_boxes(pts, boxes, pad=1):
    """True if any sampled point falls inside an obstacle box."""
    for px, py in pts:
        for (bx, by, bw, bh) in boxes:
            if bx - pad <= px <= bx + bw + pad and by - pad <= py <= by + bh + pad:
                return True
    return False


def _seg_pts(p0, p1, n=24):
    return [(p0[0] + (p1[0] - p0[0]) * t / n, p0[1] + (p1[1] - p0[1]) * t / n)
            for t in range(n + 1)]


def _bezier_pts(p0, c, p1, n=24):
    pts = []
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c[0] + t ** 2 * p1[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c[1] + t ** 2 * p1[1]
        pts.append((x, y))
    return pts


def route_edge(src_pos, dst_pos, obstacles=None, offset=0):
    """Route an edge between two node boxes, bending around obstacle boxes.

    Returns ``(path_d, sample_pts, label_anchor)``. Straight when clear; a
    quadratic curve bulging perpendicular to the chord otherwise. ``offset``
    shifts both endpoints perpendicular to the chord so parallel relations
    between the same pair fan out instead of overlapping.
    """
    obstacles = obstacles or []
    x1, y1 = _node_center(src_pos)
    x2, y2 = _node_center(dst_pos)
    ax, ay, bx, by = _trim_to_border(x1, y1, x2, y2, src_pos, dst_pos)
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy) or 1.0
    px, py = -dy / length, dx / length
    ax, ay = ax + px * offset, ay + py * offset
    bx, by = bx + px * offset, by + py * offset
    straight = _seg_pts((ax, ay), (bx, by))
    if not hits_boxes(straight, obstacles):
        return (f'M {ax:.1f} {ay:.1f} L {bx:.1f} {by:.1f}',
                straight, ((ax + bx) / 2, (ay + by) / 2))
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length, dx / length
    mx, my = (ax + bx) / 2, (ay + by) / 2
    for sign in (1, -1):
        for k in (0.5, 0.9, 1.4, 2.0, 2.8):
            off = sign * k * max(40, length * 0.3)
            cx, cy = mx + nx * off, my + ny * off
            pts = _bezier_pts((ax, ay), (cx, cy), (bx, by))
            if not hits_boxes(pts, obstacles):
                return (f'M {ax:.1f} {ay:.1f} Q {cx:.1f} {cy:.1f} {bx:.1f} {by:.1f}',
                        pts, (cx, cy))
    return (f'M {ax:.1f} {ay:.1f} L {bx:.1f} {by:.1f}', straight, ((ax + bx) / 2, (ay + by) / 2))


def _edge_path(src_pos, dst_pos, arrow, gray=False, obstacles=None, offset=0):
    d, _, mid = route_edge(src_pos, dst_pos, obstacles, offset=offset)
    prefix = "url(#g_" if gray else "url(#"
    marker = {"arrow": f"{prefix}arrow)", "open": f"{prefix}open)",
              "tee": f"{prefix}tee)", "circle": f"{prefix}circle)", "none": ""}[arrow]
    return (d, marker, mid)


def _node_shape_fragment(e, w, h, fill, stroke):
    cat = e.get("category", "other")
    recipe = _recipe(cat)
    shape = recipe.get("shape", "box")
    dashed = ' stroke-dasharray="6 4"' if recipe.get("dashed") else ""
    if shape == "molecule":
        return (f'<ellipse cx="{w/2:.1f}" cy="{h/2:.1f}" rx="{w/2:.1f}" ry="{h/2:.1f}" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>')
    if shape == "phenotype":
        pts = [(w/2, 0), (w, h/4), (w, 3*h/4), (w/2, h), (0, 3*h/4), (0, h/4)]
        pstr = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
        return f'<polygon points="{pstr}" fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>'
    rx = 8 if shape in ("gene", "rna", "cell", "process", "box") else min(w, h) / 2
    if shape == "complex":
        return (f'<rect x="0" y="0" width="{w:.1f}" height="{h:.1f}" rx="{min(rx,10):.1f}" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>{dashed}'
                f'<rect x="2.5" y="2.5" width="{w-5:.1f}" height="{h-5:.1f}" rx="{min(rx-2,8):.1f}" '
                f'fill="none" stroke="{stroke}" stroke-width="0.8"/>')
    return (f'<rect x="0" y="0" width="{w:.1f}" height="{h:.1f}" rx="{min(rx,10):.1f}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1.3"{dashed}/>')


def _attr_lines(e, w, h, font, th, y_top):
    attrs = e.get("attrs") or {}
    out = []
    for j, (name, av) in enumerate(attrs.items()):
        if isinstance(av, dict):
            value, unit, source = av.get("value"), av.get("unit"), av.get("source")
        else:
            value, unit, source = av, "", ""
        unit = f" {unit}" if unit else ""
        txt = f"{name} {value}{unit}" if name else f"{value}{unit}"
        src_attr = f' data-attr-source="{_esc(str(source))}"' if source else ""
        out.append((y_top + (j + 1) * 11.0, txt, src_attr, name))
    return out


def _render_label(e, w, h, font, fs, max_w, text_color="#111111"):
    lines = wrap_label(e["label"], fs, max_w)
    th = estimate_text_size("Ag", fs)[1]
    attrs = e.get("attrs") or {}
    attr_h = len(attrs) * 11
    total = th * len(lines)
    y0 = (h - attr_h - total) / 2 + th * 0.75
    italic = ' font-style="italic"' if _recipe(e.get("category", "other")).get("italic") else ""
    tspans = "".join(f'<tspan x="{w/2:.1f}" y="{y0 + i*th:.1f}">{_esc(ln)}</tspan>'
                     for i, ln in enumerate(lines))
    for ty, txt, src_attr, name in _attr_lines(e, w, h, font, th, y0 + total / 2 - th * 0.5):
        tspans += (f'<tspan x="{w/2:.1f}" y="{ty:.1f}" font-size="9" fill="#666666" '
                   f'data-attr-name="{_esc(str(name))}"{src_attr}>{_esc(txt)}</tspan>')
    return (f'<text x="{w/2:.1f}" y="{y0:.1f}" text-anchor="middle" '
            f'font-family="{_esc(font)}" font-size="{fs:.1f}"{italic} fill="{text_color}">{tspans}</text>')


def _render_label_side(e, w, h, font, fs, max_w, x0, text_color="#111111"):
    """Label to the right of a leading icon (receptor/channel nodes)."""
    avail = max(w - x0 - 8, 30)
    lines = wrap_label(e["label"], fs, avail)
    th = estimate_text_size("Ag", fs)[1]
    attr_h = len(e.get("attrs") or {}) * 11
    total = th * len(lines)
    y0 = (h - attr_h - total) / 2 + th * 0.75
    italic = ' font-style="italic"' if _recipe(e.get("category", "other")).get("italic") else ""
    tspans = "".join(f'<tspan x="{x0 + 6:.1f}" y="{y0 + i*th:.1f}">{_esc(ln)}</tspan>'
                     for i, ln in enumerate(lines))
    for ty, txt, src_attr, name in _attr_lines(e, w, h, font, th, y0 + total / 2 - th * 0.5):
        tspans += (f'<tspan x="{x0 + 6:.1f}" y="{ty:.1f}" font-size="9" fill="#666666" '
                   f'data-attr-name="{_esc(str(name))}"{src_attr}>{_esc(txt)}</tspan>')
    return (f'<text x="{x0 + 6:.1f}" y="{y0:.1f}" text-anchor="start" '
            f'font-family="{_esc(font)}" font-size="{fs:.1f}"{italic} fill="{text_color}">{tspans}</text>')


def generate_svg(entities, relations, positions, canvas, style=None,
                 compartments=None, comp_boxes=None, legend=True,
                 title=None, conclusion=None, data_encoding=None):
    style = style or {}
    fs = float(style.get("font_size", 12))
    font = style.get("font_family", 'Arial, "Helvetica Neue", "Noto Sans", "Noto Sans CJK SC", sans-serif')
    bg = style.get("background", "#ffffff")
    ewidth = float(style.get("edge_width", 1.5))
    estroke = style.get("edge_stroke", DEFAULT_EDGE)
    max_w = float(style.get("max_node_w", 210))
    title_h = 34 if title else 0
    if title:
        canvas["height"] = canvas["height"] + title_h
    body = [_marker_defs()]

    # compartments behind everything
    if compartments and comp_boxes:
        body.append('<g id="layer-compartments">')
        for c in compartments:
            box = comp_boxes.get(c["id"])
            if not box:
                continue
            x, y, w, h = box
            cst = c.get("style") or {}
            cstroke = cst.get("stroke", "#9aa0a6")
            cfill = cst.get("fill", "#fbfbfb")
            cshape = cst.get("shape", "box")
            inner = ""
            if cshape == "nucleus":
                inner = (f'<rect x="{x+4:.1f}" y="{y+4:.1f}" width="{w-8:.1f}" height="{h-8:.1f}" '
                         f'rx="9" fill="none" stroke="{cstroke}" stroke-width="1" stroke-dasharray="3 4"/>')
            elif cshape == "membrane":
                if _icons is not None:
                    th = min(14, h * 0.30)
                    band_y = c.get("_band_y")
                    by = (band_y - th / 2) if band_y else (y + h / 2 - th / 2)
                    skip = []
                    for e in entities:
                        if e.get("compartment") == c["id"] and \
                                e.get("category") in ("receptor", "ion_channel", "transporter"):
                            pos = positions.get(e["id"])
                            if pos:
                                ex, ey, ew, eh = pos
                                a = max(0.0, (ex - x - 3) / w)
                                b = min(1.0, (ex + ew - x + 3) / w)
                                if b > a:
                                    skip.append((round(a, 3), round(b, 3)))
                    try:
                        inner = _icons.membrane_band(x + 8, by, w - 16, th, skip=tuple(skip))
                    except Exception:
                        inner = ""
                if not inner:
                    my = y + h / 2
                    inner = (f'<line x1="{x+8:.1f}" y1="{my-4:.1f}" x2="{x+w-8:.1f}" y2="{my-4:.1f}" '
                             f'stroke="{cstroke}" stroke-width="2" stroke-linecap="round"/>'
                             f'<line x1="{x+8:.1f}" y1="{my+4:.1f}" x2="{x+w-8:.1f}" y2="{my+4:.1f}" '
                             f'stroke="{cstroke}" stroke-width="2" stroke-linecap="round"/>')
            body.append(
                f'<g id="comp-{_esc(c["id"])}" data-compartment-id="{_esc(c["id"])}" '
                f'data-label="{_esc(c["label"])}">'
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="12" '
                f'fill="{cfill}" stroke="{cstroke}" stroke-width="1.4" stroke-dasharray="8 5"/>'
                f'{inner}'
                f'<text x="{x+12:.1f}" y="{y+16:.1f}" font-family="{_esc(font)}" font-size="12" '
                f'fill="#444444">{_esc(c["label"])}</text>'
                f'</g>')
        body.append('</g>')

    body.append('<g id="layer-edges">')
    pair_count, pair_idx = {}, {}
    for r in relations:
        key = (r["source"], r["target"])
        pair_count[key] = pair_count.get(key, 0) + 1
        pair_idx[r["id"]] = pair_count[key] - 1
    sep = float(style.get("edge_sep", 14))
    for r in relations:
        src = positions.get(r["source"]); dst = positions.get(r["target"])
        if not src or not dst:
            continue
        audit = r.get("audit") or {}
        # F1: only a relation with no quote at all renders grey + '?'; a quote
        # that cannot establish the direction keeps the declared style.
        gray = bool(r.get("uncertainty")) or audit.get("status") == "no_quote"
        obstacles = [pos for eid, pos in positions.items()
                     if eid not in (r["source"], r["target"])]
        n = pair_count[(r["source"], r["target"])]
        offset = (pair_idx[r["id"]] - (n - 1) / 2) * sep
        d, marker, mid = _edge_path(src, dst, r["arrow"], gray=gray,
                                    obstacles=obstacles, offset=offset)
        line = r.get("line", "solid")
        # evidence tier overrides the line style: dashed means weaker evidence
        ev = EVIDENCE_STYLES.get(r.get("confidence"))
        dash = (' stroke-dasharray="8 5"' if line == "dashed" else
                (' stroke-dasharray="3 4"' if line == "dotted" else ""))
        if ev and ev.get("dash"):
            dash = f' stroke-dasharray="{ev["dash"]}"'
        color = GRAY_EDGE if gray else estroke
        w_used = float((r.get("style") or {}).get("width", ewidth))
        audit_attr = f' data-audit="{_esc(audit.get("status", ""))}"' if audit else ""
        body.append(
            f'<g id="edge-{_esc(r["id"])}" data-relation-id="{_esc(r["id"])}" '
            f'data-type="{_esc(r["type"])}" data-direction="{_esc(str(r.get("directed")))}"{audit_attr} '
            f'data-sources="{_esc(json.dumps(r.get("sources", []), ensure_ascii=False))}">'
            f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{w_used}"{dash} marker-end="{marker}"/>')
        label = r.get("mechanism")
        if not label and gray:
            label = "?"
        if label:
            mx, my = mid
            body.append(
                f'<text x="{mx:.1f}" y="{my - 4:.1f}" text-anchor="middle" font-family="{_esc(font)}" '
                f'font-size="10" fill="{color}">{_esc(str(label))}</text>')
        body.append('</g>')
    body.append('</g>')

    # Post-translational modification badges on the modified node.
    ptm_by_target = {}
    for r in relations:
        badge = PTM_BADGES.get(r["type"])
        if badge:
            ptm_by_target.setdefault(r["target"], []).append(badge)

    body.append('<g id="layer-nodes">')
    for e in entities:
        pos = positions.get(e["id"])
        if not pos:
            continue
        x, y, w, h = pos
        fill, stroke = _cat_style(e.get("category"))
        if (e.get("style") or {}).get("fill"):
            fill = e["style"]["fill"]
        if (e.get("style") or {}).get("stroke"):
            stroke = e["style"]["stroke"]
        fs_used = fs
        # WCAG AA: pick the label colour that keeps >= 4.5:1 on the node fill
        text_color = "#111111"
        if _icons is not None:
            text_color = _icons.best_text_color(fill, dark="#111111", light="#ffffff")
        icon_name = {"receptor": "receptor", "ion_channel": "channel",
                     "transporter": "channel"}.get(e.get("category"))
        if icon_name and _icons is not None:
            isize = min(h - 6, 34)
            try:
                icon_frag, _, _ = _icons.render_icon(
                    icon_name, 3, (h - isize) / 2, isize, fill=fill, stroke=stroke)
            except Exception:
                icon_frag = ""
            if icon_frag:
                shape = icon_frag
                label_frag = _render_label_side(e, w, h, font, fs_used,
                                                max_w, x0=h - 2, text_color=text_color)
            else:
                shape = _node_shape_fragment(e, w, h, fill, stroke)
                label_frag = _render_label(e, w, h, font, fs_used, max_w, text_color=text_color)
        else:
            shape = _node_shape_fragment(e, w, h, fill, stroke)
            label_frag = _render_label(e, w, h, font, fs_used, max_w, text_color=text_color)
        badges = ""
        seen_badge = []
        for b in ptm_by_target.get(e["id"], []):
            if b not in seen_badge:
                seen_badge.append(b)
        for i, b in enumerate(seen_badge):
            bx, by = w - 11, 11 + i * 17
            badges += (f'<g id="ptm-{_esc(e["id"])}-{i}" data-ptm="{_esc(b)}">'
                       f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="8" fill="#ffffff" '
                       f'stroke="#7b3fae" stroke-width="1"/>'
                       f'<text x="{bx:.1f}" y="{by+3:.1f}" text-anchor="middle" '
                       f'font-size="8" font-family="{_esc(font)}" fill="#7b3fae">{_esc(b)}</text></g>')
        body.append(
            f'<g id="node-{_esc(e["id"])}" data-entity-id="{_esc(e["id"])}" '
            f'data-category="{_esc(e.get("category", "other"))}" '
            f'data-label="{_esc(e["label"])}" '
            f'data-compartment="{_esc(e.get("compartment") or "")}" '
            f'data-sources="{_esc(json.dumps(e.get("sources", []), ensure_ascii=False))}" '
            f'transform="translate({x:.1f} {y:.1f})">{shape}{label_frag}{badges}</g>')
    body.append('</g>')

    if legend:
        leg_frag, leg_h = _legend_fragment(entities, relations, canvas, font,
                                           data_encoding=data_encoding,
                                           conclusion=conclusion)
        content_bottom = 0
        for pos in positions.values():
            content_bottom = max(content_bottom, pos[1] + pos[3])
        for box in (comp_boxes or {}).values():
            content_bottom = max(content_bottom, box[1] + box[3])
        if int(content_bottom + leg_h + 20) > canvas["height"]:
            canvas["height"] = int(content_bottom + leg_h + 20)
            leg_frag, leg_h = _legend_fragment(entities, relations, canvas, font,
                                               data_encoding=data_encoding,
                                               conclusion=conclusion)
    else:
        leg_frag = ""
    header = ('<?xml version="1.0" encoding="UTF-8"?>\n'
              f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas["width"]}" '
              f'height="{canvas["height"]}" viewBox="0 0 {canvas["width"]} {canvas["height"]}">')
    bg_rect = (f'<rect x="0" y="0" width="{canvas["width"]}" '
               f'height="{canvas["height"]}" fill="{bg}"/>')
    parts = [header, bg_rect]
    if title:
        parts.append(f'<text x="{canvas["width"]/2:.1f}" y="24" text-anchor="middle" '
                     f'font-family="{_esc(font)}" font-size="14" font-weight="bold" '
                     f'fill="#111111" data-role="title">{_esc(title)}</text>')
        body = [f'<g transform="translate(0 {title_h})">'] + body + ['</g>']
    parts += body
    if legend:
        parts.append(leg_frag)
    parts.append('</svg>')
    return "\n".join(parts) + "\n"


def _legend_fragment(entities, relations, canvas, font, data_encoding=None, conclusion=None):
    from model import RELATION_TYPES
    used_cats = []
    seen = set()
    for e in entities:
        c = e.get("category", "other")
        if c not in seen:
            seen.add(c); used_cats.append(c)
    used_types = []
    seen = set()
    for r in relations:
        t = r["type"]
        if t not in seen:
            seen.add(t); used_types.append(t)
    w = canvas["width"]
    items = []
    for c in used_cats:
        recipe = _recipe(c)
        fill, stroke = recipe["fill"], recipe["stroke"]
        swatch = (f'<ellipse cx="6" cy="0" rx="9" ry="7" fill="{fill}" stroke="{stroke}" stroke-width="1"/>'
                  if recipe.get("shape") == "molecule" else
                  f'<rect x="-2" y="-8" width="16" height="16" rx="3" fill="{fill}" stroke="{stroke}" stroke-width="1"/>')
        items.append((f'{swatch}<text x="18" y="4" font-family="{_esc(font)}" font-size="11" fill="#333">{_esc(c)}</text>',
                      24 + max(24, len(c) * 7)))
    for t in used_types:
        directed, arrow, line = RELATION_TYPES[t]
        marker = _ARROW_MARKER[arrow]
        dash = (' stroke-dasharray="8 5"' if line == "dashed" else
                (' stroke-dasharray="3 4"' if line == "dotted" else ""))
        sample = f'<line x1="-2" y1="0" x2="26" y2="0" stroke="{DEFAULT_EDGE}" stroke-width="1.5"{dash} marker-end="{marker}"/>'
        items.append((f'{sample}<text x="34" y="4" font-family="{_esc(font)}" font-size="11" fill="#333">{_esc(t)}</text>',
                      40 + max(30, len(t) * 7)))
    # evidence tier language: dash styles encode confidence
    ev_seen = []
    for r in relations:
        c = r.get("confidence")
        if c and c != "high" and c not in ev_seen:
            ev_seen.append(c)
    for c in ev_seen:
        evd = EVIDENCE_STYLES.get(c, {}).get("dash") or "3 4"
        evgray = GRAY_EDGE if EVIDENCE_STYLES.get(c, {}).get("gray") else DEFAULT_EDGE
        evsample = (f'<line x1="-2" y1="0" x2="26" y2="0" stroke="{evgray}" stroke-width="1.5" '
                    f'stroke-dasharray="{evd}"/>')
        evlbl = f"{c} evidence · 证据 · evidencia · preuve"
        items.append((f'{evsample}<text x="34" y="4" font-family="{_esc(font)}" font-size="11" fill="#333">'
                      f'{_esc(evlbl)}</text>', 40 + max(30, len(evlbl) * 7)))
    # unknown-direction mark (grey + '?')
    if any((r.get("audit") or {}).get("status") == "no_quote" for r in relations):
        unk = (f'<line x1="-2" y1="0" x2="26" y2="0" stroke="{GRAY_EDGE}" stroke-width="1.5" '
               f'stroke-dasharray="3 4"/><text x="30" y="4" font-family="{_esc(font)}" font-size="12" '
               f'fill="{GRAY_EDGE}">?</text>')
        unklbl = "unknown direction · 未知方向 · dir. desconocida · dir. inconnue"
        items.append((f'{unk}<text x="44" y="4" font-family="{_esc(font)}" font-size="11" fill="#333">'
                      f'{_esc(unklbl)}</text>', 52 + len(unklbl) * 7))
    badge_used = []
    for r in relations:
        b = PTM_BADGES.get(r["type"])
        if b and b not in badge_used:
            badge_used.append(b)
    if badge_used:
        badge = (f'<circle cx="0" cy="0" r="8" fill="#ffffff" stroke="#7b3fae" stroke-width="1"/>'
                 f'<text x="0" y="3" text-anchor="middle" font-size="8" font-family="{_esc(font)}" fill="#7b3fae">'
                 f'{_esc(badge_used[0])}</text>')
        blbl = "modification badge · 修饰标记 · marca · badge"
        items.append((f'{badge}<text x="14" y="4" font-family="{_esc(font)}" font-size="11" fill="#333">{_esc(blbl)}</text>',
                      26 + len(blbl) * 7))
    # data encoding channels: swatch + meaning, driven by the same spec
    ch_name = {"fill": "fill · 填充", "stroke": "stroke · 描边", "width": "width · 线宽"}
    for ch in (data_encoding or []):
        if not isinstance(ch, dict):
            continue
        chan = ch.get("channel")
        for it in (ch.get("items") or []):
            if not isinstance(it, dict):
                continue
            val, meaning = it.get("value"), it.get("meaning")
            if not meaning:
                continue
            if chan == "fill":
                sw = (f'<rect x="-8" y="-8" width="16" height="16" rx="3" fill="{_esc(str(val))}" '
                      f'stroke="#999" stroke-width="1"/>')
            elif chan == "width":
                wd = max(1.0, min(6.0, float(val or 1.5)))
                sw = f'<line x1="-10" y1="0" x2="10" y2="0" stroke="#333" stroke-width="{wd}"/>'
            else:
                sw = f'<line x1="-10" y1="0" x2="10" y2="0" stroke="{_esc(str(val))}" stroke-width="2"/>'
            lbl = f"{meaning} [{ch_name.get(chan, chan)}]"
            items.append((f'{sw}<text x="18" y="4" font-family="{_esc(font)}" font-size="10.5" '
                          f'fill="#333" data-encoding-channel="{_esc(str(chan))}" '
                          f'data-encoding-value="{_esc(str(val))}">{_esc(lbl)}</text>',
                          22 + max(24, len(lbl) * 6.5)))
    if conclusion:
        conl = f"Mechanism · 机制: {conclusion}"
        items.append((f'<text x="0" y="0" font-family="{_esc(font)}" font-size="10.5" '
                      f'font-style="italic" fill="#444444" data-role="conclusion">{_esc(conl)}</text>',
                      18 + len(conl) * 5.6))
    # multilingual caption
    cap = "图例 · Legend · Leyenda · Légende"
    items.insert(0, (f'<text x="0" y="0" font-family="{_esc(font)}" font-size="11" '
                     f'font-weight="bold" fill="#555">{_esc(cap)}</text>', 16 + len(cap) * 6.5))
    left, right = 20, w - 16
    cx, cy = left, canvas["height"] - 26
    min_y, max_x = cy, cx
    placed = []
    for frag, fw in items:
        if cx + fw > right and cx > left:
            cx = left; cy -= 20
        placed.append((frag, fw, cx, cy))
        max_x = max(max_x, cx + fw)
        min_y = min(min_y, cy - 12)
        cx += fw
    parts = ['<g id="layer-legend"><g id="legend" data-role="legend">']
    parts.append(f'<rect x="{left-8}" y="{min_y-6}" width="{max_x-left+16}" '
                 f'height="{canvas["height"] - min_y + 2}" fill="#ffffff" fill-opacity="0.92" '
                 f'stroke="#cccccc" rx="6"/>')
    for frag, fw, px, py in placed:
        parts.append(f'<g transform="translate({px} {py})">{frag}</g>')
    parts.append('</g></g>')
    height = canvas["height"] - min_y + 8
    return "".join(parts), int(height)


def save_svg(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


# ---------- editing ----------

def _tag(name):
    return f"{{{SVG_NS}}}{name}"


def parse_svg(text):
    return ET.fromstring(text)


def _find_by_id(root, element_id):
    for el in root.iter():
        if el.get("id") == element_id:
            return el
    return None


def _find_node(root, elid, prefix="node-"):
    """Resolve an edit target by element id, entity id, data-label or text.

    The spec documents id → data-label → text matching; accepting the prefixed
    element id as well keeps both conventions working on a foreign draft.
    """
    if elid is None:
        return None
    el = _find_by_id(root, f"{prefix}{elid}") or _find_by_id(root, elid)
    if el is not None:
        return el
    want = str(elid).strip().lower()
    if not want:
        return None
    for el in root.iter():
        if not (el.get("id") or "").startswith(prefix):
            continue
        if (el.get("data-label") or "").strip().lower() == want:
            return el
        for text in el.iter():
            if text.tag == _tag("tspan") and (text.text or "").strip().lower() == want:
                return el
            if text.tag == _tag("text") and (text.text or "").strip().lower() == want:
                return el
    return None


def apply_edits(svg_text, ops):
    """Apply a list of edit operations. Returns (new_svg, changelog)."""
    root = parse_svg(svg_text)
    changelog = []
    marker_map = {"activates": "url(#arrow)", "stimulates": "url(#arrow)",
                  "produces": "url(#arrow)", "regulates": "url(#open)",
                  "translocates": "url(#open)", "transports": "url(#open)",
                  "recruits": "url(#open)", "secretes": "url(#open)",
                  "inhibits": "url(#tee)", "represses": "url(#tee)",
                  "degrades": "url(#tee)",
                  "modifies": "url(#circle)", "phosphorylates": "url(#circle)",
                  "dephosphorylates": "url(#circle)", "ubiquitinates": "url(#circle)",
                  "polyubiquitinates": "url(#circle)", "acetylates": "url(#circle)",
                  "methylates": "url(#circle)", "sumoylates": "url(#circle)",
                  "hydroxylates": "url(#circle)", "cleaves": "url(#arrow)",
                  "transcriptionally_regulates": "url(#arrow)", "translates": "url(#arrow)",
                  "catalyzes": "url(#arrow)", "converts": "url(#arrow)",
                  "binds": "", "interacts": "", "associates": ""}
    for op in ops:
        kind = op.get("op")
        elid = op.get("id")
        rec = {"op": kind, "id": elid, "before": None, "after": None}
        if kind == "set_label":
            node = _find_node(root, elid)
            if node is None:
                rec["status"] = "not_found"; changelog.append(rec); continue
            text = node.find(_tag("text"))
            rec["before"] = {"label": node.get("data-label")}
            new_label = str(op["label"])
            if text is not None:
                tspans = text.findall(_tag("tspan"))
                if tspans:
                    tspans[0].text = new_label
                    for extra in tspans[1:]:
                        text.remove(extra)
                else:
                    text.text = new_label
            node.set("data-label", new_label)
            rec["after"] = {"label": new_label}
        elif kind == "move":
            node = _find_node(root, elid)
            if node is None:
                rec["status"] = "not_found"; changelog.append(rec); continue
            t = node.get("transform") or "translate(0 0)"
            m = re.search(r"translate\(([-\d.]+)\s+([-\d.]+)\)", t)
            cx, cy = (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)
            dx = float(op.get("dx", 0)); dy = float(op.get("dy", 0))
            rec["before"] = {"transform": t}
            node.set("transform", f"translate({cx+dx:.1f} {cy+dy:.1f})")
            rec["after"] = {"transform": node.get("transform")}
        elif kind == "recolor":
            node = _find_node(root, elid)
            if node is None:
                rec["status"] = "not_found"; changelog.append(rec); continue
            shape = node.find(_tag("rect"))
            if shape is None:
                shape = node.find(_tag("ellipse"))
            if shape is None:
                shape = node.find(_tag("polygon"))
            if shape is None:
                rec["status"] = "no_shape"; changelog.append(rec); continue
            rec["before"] = {"fill": shape.get("fill"), "stroke": shape.get("stroke")}
            if "fill" in op:
                shape.set("fill", op["fill"])
            if "stroke" in op:
                shape.set("stroke", op["stroke"])
            rec["after"] = {"fill": shape.get("fill"), "stroke": shape.get("stroke")}
        elif kind == "set_edge":
            edge = _find_node(root, elid, prefix="edge-")
            if edge is None:
                rec["status"] = "not_found"; changelog.append(rec); continue
            path = edge.find(_tag("path"))
            rec["before"] = {"type": edge.get("data-type"), "marker": path.get("marker-end")}
            new_type = op.get("type", edge.get("data-type"))
            path.set("marker-end", marker_map.get(new_type, ""))
            edge.set("data-type", new_type)
            rec["after"] = {"type": new_type, "marker": path.get("marker-end")}
        elif kind == "remove":
            node = _find_node(root, elid)
            if node is None:
                node = _find_node(root, elid, prefix="edge-")
            if node is None:
                node = _find_by_id(root, elid)
            if node is None:
                rec["status"] = "not_found"; changelog.append(rec); continue
            parent = _parent_of(root, node)
            rec["before"] = {"id": node.get("id")}
            if parent is not None:
                parent.remove(node)
            rec["after"] = None
        else:
            rec["status"] = "unknown_op"
        changelog.append(rec)
    return _serialize(root), changelog


def _parent_of(root, el):
    for p in root.iter():
        for c in list(p):
            if c is el:
                return p
    return None


def _serialize(root):
    body = ET.tostring(root, encoding="unicode")
    body = body.replace("ns0:", "").replace(':ns0="http://www.w3.org/2000/svg"', ' xmlns="http://www.w3.org/2000/svg"')
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + body + "\n"


def diff_svg(before_text, after_text):
    def inventory(text):
        try:
            root = parse_svg(text)
        except Exception:
            return {}
        inv = {}
        for el in root.iter(_tag("g")):
            if el.get("id"):
                entry = {"transform": el.get("transform"), "label": el.get("data-label"),
                         "type": el.get("data-type")}
                rect = el.find(_tag("rect"))
                if rect is None:
                    rect = el.find(_tag("ellipse"))
                if rect is None:
                    rect = el.find(_tag("polygon"))
                if rect is not None:
                    entry["fill"] = rect.get("fill"); entry["stroke"] = rect.get("stroke")
                path = el.find(_tag("path"))
                if path is not None:
                    entry["marker"] = path.get("marker-end")
                inv[el.get("id")] = entry
        return inv
    a, b = inventory(before_text), inventory(after_text)
    changed = [k for k in a if k in b and a[k] != b[k]]
    added = [k for k in b if k not in a]
    removed = [k for k in a if k not in b]
    return {"changed": sorted(changed), "added": sorted(added), "removed": sorted(removed)}
