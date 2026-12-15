"""Generate and edit editable apparatus / technical-route SVGs.

Design rules enforced here:
  * labels are real <text> elements (selectable), never rasterized,
  * every node / edge has a stable id and data-* provenance attributes,
  * layers are explicit (<g id="layer-...">) so a human can hide/show them,
  * apparatus connections are orthogonal polylines between exact ports,
  * flow type drives line style and colour, and is reflected in the legend,
  * editing re-serializes the same XML so unchanged objects stay intact.
"""

import json
import math
import re
import xml.etree.ElementTree as ET

from layout import estimate_text_size

import glyphs

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)

PALETTE = {
    # category -> (fill, stroke)
    "vessel":    ("#e8f0fb", "#3d6db5"),
    "reactor":   ("#e8f0fb", "#3d6db5"),
    "tank":      ("#e8f0fb", "#3d6db5"),
    "pump":      ("#fdf3e3", "#c07c1f"),
    "valve":     ("#fdf3e3", "#c07c1f"),
    "mixer":     ("#fdf3e3", "#c07c1f"),
    "heater":    ("#fbe9e7", "#c0392b"),
    "cooler":    ("#e0f2f7", "#1f6f8b"),
    "exchanger": ("#e0f2f7", "#1f6f8b"),
    "separator": ("#f0ecfb", "#6b4fb5"),
    "column":    ("#f0ecfb", "#6b4fb5"),
    "filter":    ("#f0ecfb", "#6b4fb5"),
    "sensor":    ("#e9f6ea", "#3d8b4f"),
    "controller":("#e9f6ea", "#3d8b4f"),
    "source":    ("#e9f6ea", "#3d8b4f"),
    "sink":      ("#fbe9e7", "#c0392b"),
    "instrument":("#eef3f8", "#33475b"),
    "unit":      ("#eef3f8", "#33475b"),
    "process":   ("#eef3f8", "#33475b"),
    "stage":     ("#f4f0ec", "#8a6d3b"),
    "decision":  ("#fdf6e3", "#b58a1f"),
    "start":     ("#e9f6ea", "#3d8b4f"),
    "end":       ("#fbe9e7", "#c0392b"),
    "concept":   ("#eef3f8", "#33475b"),
    "group":     ("#f4f4f4", "#777777"),
    "other":     ("#eef3f8", "#33475b"),
}
DEFAULT_FILL, DEFAULT_STROKE = "#eef3f8", "#33475b"

FLOW_COLORS = {
    "material":   "#1f6f8b",
    "energy":     "#c0392b",
    "signal":     "#2e7d32",
    "mechanical": "#6c3483",
    "unspecified":"#555555",
}
LINK_COLORS = {
    "precedes": "#33475b", "follows": "#33475b", "parallel": "#777777",
    "branch": "#33475b", "merge": "#33475b", "feedback": "#b58a1f",
    "depends_on": "#777777",
}
BIO_COLORS = {
    "activates": "#2e7d32", "inhibits": "#c0392b", "regulates": "#33475b",
    "translocates": "#33475b", "binds": "#777777", "part_of": "#6b4fb5",
    "contains": "#6b4fb5",
}
DASH = {"solid": "", "dashed": "6 4", "dotted": "2 3", "dashdot": "8 4 2 4"}


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _script_runs(label):
    """Split a label into (text, cjk) runs so CJK and Latin use their own font.

    CJK glyphs need a CJK font; Latin/digits render better in the Latin font.
    Emitting one <tspan> per script run avoids missing-glyph boxes in both
    LibreOffice and PDF rasterizers."""
    label = "" if label is None else str(label)
    runs = []
    cur = []
    cur_cjk = None
    for ch in label:
        is_cjk = ord(ch) >= 0x2E80
        if cur_cjk is None:
            cur_cjk = is_cjk
        if is_cjk != cur_cjk:
            runs.append(("".join(cur), cur_cjk))
            cur = [ch]
            cur_cjk = is_cjk
        else:
            cur.append(ch)
    if cur:
        runs.append(("".join(cur), cur_cjk))
    return runs


def _edge_label_point(pts, positions, canvas=None, label=""):
    """Put an edge label on the route segment with the most free space.

    The naive midpoint of a long orthogonal route often lands on a node box.
    Score every segment midpoint by its clearance from all node rectangles and
    prefer long, clear segments; fall back to the route midpoint.
    """
    if not pts or len(pts) < 2:
        return (0.0, 0.0)
    rects = [tuple(r) for r in (positions or {}).values() if r and len(r) == 4]

    def clearance(x, y):
        best = 1e9
        for rx, ry, rw, rh in rects:
            dx = max(rx - x, 0.0, x - (rx + rw))
            dy = max(ry - y, 0.0, y - (ry + rh))
            best = min(best, (dx * dx + dy * dy) ** 0.5)
        return best

    lw = max(10.0, len(str(label or "")) * 5.6)
    best = None
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        seg = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        if seg < 1e-6:
            continue
        mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        horizontal = abs(y2 - y1) < abs(x2 - x1)
        # clearance of the whole label box, not just its centre
        box_clear = min(clearance(mx - lw / 2, my), clearance(mx + lw / 2, my),
                        clearance(mx, my - 7), clearance(mx, my + 7))
        if box_clear < 4.0:
            continue                      # the label would sit on a node
        score = box_clear * 3.0 + min(seg, 400.0) / 10.0 + (10.0 if horizontal else 0.0)
        if best is None or score > best[0]:
            best = (score, mx, my)
    if best is None:
        return ((pts[0][0] + pts[-1][0]) / 2.0, (pts[0][1] + pts[-1][1]) / 2.0)
    mx, my = best[1], best[2]
    # keep the label box inside the canvas
    if canvas:
        w = float(canvas.get("width", 0) or 0)
        h = float(canvas.get("height", 0) or 0)
        if w:
            mx = min(max(mx, lw / 2 + 4), w - lw / 2 - 4)
        if h:
            my = min(max(my, 14), h - 6)
    return (mx, my)


def _text_spans(label, cjk_font, latin_font, x, y, anchor="middle", fs=12, fill="#111111", extra=""):
    """Return SVG <text> markup with per-script <tspan> children."""
    spans = []
    for run, cjk in _script_runs(label):
        font = cjk_font if cjk else latin_font
        spans.append(f'<tspan font-family="{_esc(font)}">{_esc(run)}</tspan>')
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" '
            f'font-family="{_esc(latin_font)}" font-size="{fs}" fill="{fill}" {extra}>'
            + "".join(spans) + "</text>")


def _cat_style(category):
    return PALETTE.get(category, (DEFAULT_FILL, DEFAULT_STROKE))


def _marker_defs(colors):
    colors = colors or ["#33475b"]
    parts = ['<defs>']
    for c in colors:
        key = c.replace("#", "")
        parts.append(
            f'<marker id="arrowhead-{key}" viewBox="0 0 10 10" refX="9" refY="5" '
            'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
            f'<marker id="teehead-{key}" viewBox="0 0 10 10" refX="9" refY="5" '
            'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M9,0 L9,10" stroke="{c}" stroke-width="2"/></marker>'
            f'<marker id="openhead-{key}" viewBox="0 0 10 10" refX="9" refY="5" '
            'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M1,1 L9,5 L1,9" fill="none" stroke="{c}" stroke-width="1.6"/></marker>'
            f'<marker id="circhead-{key}" viewBox="0 0 10 10" refX="7" refY="5" '
            'markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
            f'<circle cx="5" cy="5" r="4" fill="white" stroke="{c}" stroke-width="1.6"/></marker>'
            f'<marker id="circfillhead-{key}" viewBox="0 0 10 10" refX="7" refY="5" '
            'markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
            f'<circle cx="5" cy="5" r="4" fill="{c}"/></marker>'
        )
    parts.append('</defs>')
    return "".join(parts)


def _polyline(pts):
    d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    return d



def _explode_dash(pts, pattern):
    """Render a dashed polyline as explicit sub-paths.

    Some importers (PyMuPDF among them) drop stroke-dasharray, so dashed
    edges look solid in the PDF preview.  Explicit M/L sub-paths render
    identically in every SVG consumer.  Falls back to "" when degenerate."""
    if not pts or len(pts) < 2:
        return ""
    try:
        on, off = (float(x) for x in str(pattern).split()[:2])
    except Exception:
        return ""
    if on <= 0 or off <= 0:
        return ""
    subs = []
    cur = None
    remaining_on = on
    segs = [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    # walk each segment in small steps so corners stay accurate
    for (x0, y0), (x1, y1) in segs:
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        if length < 1e-6:
            continue
        step = min(on + off, length)
        t = 0.0
        while t < length - 1e-6:
            advance = min(step, length - t)
            cx, cy = x0 + dx * t / length, y0 + dy * t / length
            nx, ny = x0 + dx * (t + advance) / length, y0 + dy * (t + advance) / length
            seg_on = min(remaining_on, advance)
            if cur is None:
                cur = [(cx, cy)]
            if seg_on > 0:
                cur.append((nx, ny))
                remaining_on -= seg_on
            else:
                subs.append(cur)
                cur = None
                remaining_on = on
            t += advance
        if cur:
            subs.append(cur)
    d_parts = []
    for sub in subs:
        if len(sub) < 2:
            continue
        d_parts.append("M %.1f %.1f" % (sub[0][0], sub[0][1]))
        d_parts += ["L %.1f %.1f" % (px, py) for px, py in sub[1:]]
    return " ".join(d_parts)

def _edge_visual(edge):
    """Return (color, dash, marker) for an edge, honouring per-edge overrides."""
    sem = glyphs.edge_semantics(edge["type"])
    st = edge.get("style") or {}
    color = edge.get("color") or st.get("color") or sem["color"]
    dash = DASH.get(edge.get("line") or sem["dash"], "")
    head = edge.get("head") or st.get("head") or sem["head"]
    if head == "none":
        marker = ""
    else:
        key = color.replace("#", "")
        marker = f"url(#{glyphs.HEAD_MARKERS.get(head, 'arrowhead')}-{key})"
    return color, dash, marker


def _type_visual(etype):
    """Visual (color, dash, marker) implied by a bare edge type, for set_edge."""
    sem = glyphs.edge_semantics(etype)
    color, line, head = sem["color"], sem["dash"], sem["head"]
    dash = DASH.get(line, "")
    if head == "none":
        marker = ""
    else:
        key = color.replace("#", "")
        marker = f"url(#{glyphs.HEAD_MARKERS.get(head, 'arrowhead')}-{key})"
    return color, dash, marker


def _ensure_marker_def(root, color):
    key = color.replace("#", "")
    want = {f"{m}-{key}" for m in ("arrowhead", "teehead", "openhead", "circhead", "circfillhead")}
    have = {el.get("id") for el in root.iter(_tag("marker"))}
    if want <= have:
        return
    defs = root.find(_tag("defs"))
    if defs is None:
        defs = ET.Element(_tag("defs"))
        root.insert(0, defs)
    frag = _marker_defs([color]).replace("<defs>", "").replace("</defs>", "")
    try:
        for child in ET.fromstring("<defs xmlns=\"" + SVG_NS + "\">" + frag + "</defs>"):
            defs.append(child)
    except Exception:
        pass


def generate_svg(nodes, edges, positions, anchors, routes, canvas, style=None,
                 lanes=None, kind="route"):
    style = style or {}
    fs = float(style.get("font_size", 12))
    font = style.get("font_family", STYLE_DEFAULT_FONT)
    bg = style.get("background", "#ffffff")
    ewidth = float(style.get("edge_width", 1.4))
    ps = float(style.get("port_size", 7))
    edge_colors = []
    seen_c = set()
    for e in edges:
        color, _, _ = _edge_visual(e)
        if color not in seen_c:
            seen_c.add(color); edge_colors.append(color)
    parts = ['<?xml version="1.0" encoding="UTF-8"?>']
    parts.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas["width"]}" '
                 f'height="{canvas["height"]}" viewBox="0 0 {canvas["width"]} {canvas["height"]}">')
    parts.append(_marker_defs(edge_colors))
    parts.append(f'<rect x="0" y="0" width="{canvas["width"]}" height="{canvas["height"]}" fill="{bg}"/>')
    # embed the full model so the SVG alone can be read back and re-derived
    model_json = json.dumps({"kind": kind, "nodes": nodes, "edges": edges},
                            ensure_ascii=False)
    parts.append(f'<metadata id="model-embed" data-kind="{_esc(kind)}">{_esc(model_json)}</metadata>')

    # compartment bands (horizontal regions for biological pathway diagrams)
    compartments = canvas.get("compartments") if isinstance(canvas, dict) else None
    if compartments:
        parts.append('<g id="layer-lanes">')
        for c in compartments:
            parts.append(
                f'<g id="compartment-{_esc(c["id"])}" data-compartment-id="{_esc(c["id"])}">'
                f'<rect x="10" y="{c["y"]:.1f}" width="{max(0, canvas["width"] - 20):.1f}" '
                f'height="{c["h"]:.1f}" fill="#f7f9fb" stroke="#d0d7df" stroke-dasharray="4 4"/>'
                f'<text x="14" y="{c["y"] + 16:.1f}" '
                f'font-family="{_esc(font)}" font-size="11" fill="#666">{_esc(c["label"])}</text>'
                f'</g>')
        parts.append('</g>')
    # lanes (vertical phase bands for route diagrams)
    elif lanes:
        parts.append('<g id="layer-lanes">')
        for ln in lanes:
            parts.append(
                f'<g id="lane-{_esc(ln["id"])}" data-lane-id="{_esc(ln["id"])}">'
                f'<rect x="{ln["x"]:.1f}" y="10" width="{ln["w"]:.1f}" '
                f'height="{max(0, canvas["height"] - 20):.1f}" '
                f'fill="#fafbfc" stroke="#d0d7df" stroke-dasharray="4 4"/>'
                f'<text x="{ln["x"] + 4:.1f}" y="24" '
                f'font-family="{_esc(font)}" font-size="11" fill="#666">{_esc(ln["label"])}</text>'
                f'</g>')
        parts.append('</g>')

    # edges
    parts.append('<g id="layer-edges">')
    for e in edges:
        pts = routes.get(e["id"])
        if not pts or len(pts) < 2:
            continue
        color, dash, marker = _edge_visual(e)
        d_attr = _polyline(pts)
        dashattr = ""
        if dash:
            exploded = _explode_dash(pts, dash)
            if exploded:
                d_attr = exploded
            else:
                dashattr = f' stroke-dasharray="{dash}"'
        uncertain = e.get("type") in ("unspecified", "unknown")
        if uncertain:
            mx, my = (pts[0][0] + pts[-1][0]) / 2, (pts[0][1] + pts[-1][1]) / 2
            unc = (f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="7" fill="white" stroke="{color}" '
                   f'stroke-width="1"/>'
                   f'<text x="{mx:.1f}" y="{my + 3.4:.1f}" font-family="{_esc(font)}" font-size="10" '
                   f'fill="{color}" text-anchor="middle" font-weight="bold">?</text>')
        else:
            unc = ""
        if e.get("label"):
            mx, my = _edge_label_point(pts, positions, canvas, e.get("label"))
            lw_est = max(10, len(str(e["label"])) * 5.5)
            lab = (f'<rect x="{mx - lw_est/2:.1f}" y="{my - 9:.1f}" width="{lw_est:.1f}" '
                   f'height="12" rx="3" fill="white" opacity="0.92"/>'
                   f'<text x="{mx:.1f}" y="{my:.1f}" font-family="{_esc(font)}" font-size="10" '
                   f'fill="{color}" text-anchor="middle">{_esc(e["label"])}</text>')
        else:
            lab = ""
        parts.append(
            f'<g id="edge-{_esc(e["id"])}" data-edge-id="{_esc(e["id"])}" '
            f'data-type="{_esc(e["type"])}" data-flow-type="{_esc(e.get("flow_type", e["type"]))}" '
            f'data-note="{_esc(str(e.get("note") or ""))}" '
            f'data-sources="{_esc(json.dumps(e.get("sources", []), ensure_ascii=False))}">'
            f'<path d="{d_attr}" fill="none" stroke="{color}" stroke-width="{ewidth}"'
            f'{dashattr} marker-end="{marker}"/>{lab}{unc}'
            f'</g>'
        )
    parts.append('</g>')

    # nodes
    parts.append('<g id="layer-nodes">')
    for n in nodes:
        pos = positions.get(n["id"])
        if not pos:
            continue
        x, y, w, h = pos
        fill, stroke = _cat_style(n.get("category"))
        if n.get("style", {}).get("fill"):
            fill = n["style"]["fill"]
        if n.get("style", {}).get("stroke"):
            stroke = n["style"]["stroke"]
        label = n["label"]
        qty_suffix = f" ×{n['qty']}" if (n.get("qty") or 1) != 1 else ""
        tw, _ = estimate_text_size(label + qty_suffix, fs)
        fs_used = fs if tw <= w - 8 else max(8, int(fs * (w - 8) / tw))
        # visual grammar (category -> glyph shape/fill) is opt-in via
        # style.visual_grammar or an explicit per-node shape; the default is
        # the proven simple-box look.
        grammar = bool(style.get("visual_grammar"))
        if grammar:
            shape = n.get("shape") or glyphs.node_shape(n.get("category"))
            gfill = glyphs.node_fill(n.get("category"))
            if gfill is not None and not n.get("style", {}).get("fill"):
                fill, stroke = gfill[0], n.get("style", {}).get("stroke") or gfill[1]
        else:
            shape = n.get("shape") or (
                "diamond" if n.get("category") == "decision" else (
                    "round" if n.get("category") in ("start", "end") else "rect"))
        body = glyphs.shape_svg(shape, 0, 0, w, h, fill, stroke, 1.3)
        icon = n.get("icon")
        sub = n.get("sub") or ""
        italic = 'font-style="italic"' if n.get("italic") else ""
        # icon sits above the title; title/sub share the lower part of the box.
        # Skip the icon when the box is too small for icon + text headroom.
        icon = n.get("icon") if (icon and w >= 96 and h >= 46) else None
        ic_size = min(w * 0.16, h * 0.16, 11) if icon else 0
        ic_svg = glyphs.icon_svg(icon, w / 2, h * 0.22, ic_size, stroke) if icon else ""
        if sub and icon:
            title_y, sub_y = h * 0.54, h - 5
        elif sub:
            title_y, sub_y = h * 0.40, h - 5
        elif icon:
            title_y = h * 0.64
        else:
            title_y = h / 2 + fs_used * 0.35
        title_el = _text_spans(label + qty_suffix, CJK_FONT, font, w / 2, title_y,
                               "middle", fs_used, "#1A1A1A", italic)
        sub_el = _text_spans(sub, CJK_FONT, font, w / 2, sub_y, "middle",
                             max(8, int(fs * 0.82)), "#555555") if sub else ""
        # numbered step badge (route/flow diagrams: steps in source order 1..n)
        badge = ""
        if kind in ("route", "flow") and n.get("step") and n.get("category") in (
                "process", "stage", "unit", "step"):
            badge = (f'<circle cx="9" cy="9" r="8" fill="#33475b"/>'
                     f'<text x="9" y="12.4" text-anchor="middle" '
                     f'font-family="{_esc(font)}" font-size="9" fill="#ffffff" '
                     f'font-weight="bold">{_esc(str(n["step"]))}</text>')
        parts.append(
            f'<g id="node-{_esc(n["id"])}" data-entity-id="{_esc(n["id"])}" '
            f'data-category="{_esc(n.get("category", "unit"))}" '
            f'data-label="{_esc(label)}" data-qty="{n.get("qty", 1)}" '
            f'data-shape="{_esc(shape)}" data-icon="{_esc(icon or "")}" '
            f'data-step="{_esc(str(n.get("step") or ""))}" '
            f'data-sources="{_esc(json.dumps(n.get("sources", []), ensure_ascii=False))}" '
            f'transform="translate({x:.1f} {y:.1f})">'
            f'{body}{ic_svg}{badge}{title_el}{sub_el}'
            f'</g>'
        )
    parts.append('</g>')

    # ports
    parts.append('<g id="layer-ports">')
    for n in nodes:
        pos = positions.get(n["id"])
        if not pos:
            continue
        for p in n.get("ports") or []:
            key = (n["id"], p["id"])
            if key not in anchors:
                continue
            ax, ay, aside = anchors[key]
            parts.append(
                f'<g id="port-{_esc(n["id"])}-{_esc(p["id"])}" data-port-id="{_esc(p["id"])}" '
                f'data-node="{_esc(n["id"])}" data-side="{aside}">'
                f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="{ps}" fill="#ffffff" stroke="#33475b" stroke-width="1.2"/>'
                f'</g>')
    parts.append('</g>')

    # legend
    parts.append('<g id="layer-legend">')
    cats = []
    seen = set()
    for n in nodes:
        c = n.get("category", "unit")
        if c not in seen:
            seen.add(c); cats.append(c)
    flow_types = []
    seen_f = set()
    for e in edges:
        t = e.get("flow_type", e["type"])
        if t not in seen_f:
            seen_f.add(t); flow_types.append(t)
    lx, ly = 12, canvas["height"] - 14
    max_x = canvas["width"] - 12
    if cats:
        parts.append(f'<text x="{lx}" y="{ly}" font-family="{_esc(font)}" font-size="10" fill="#555">Legend:</text>')
        lx += 44
        for c in cats:
            need = 16 + max(30, len(c) * 6)
            if lx + need > max_x:
                lx, ly = 12, ly - 16
            fill, stroke = _cat_style(c)
            parts.append(f'<rect x="{lx}" y="{ly-9}" width="12" height="12" fill="{fill}" stroke="{stroke}" stroke-width="1"/>')
            parts.append(f'<text x="{lx+16}" y="{ly}" font-family="{_esc(font)}" font-size="10" fill="#333">{_esc(c)}</text>')
            lx += need
    if flow_types:
        if cats:
            lx += 18
        if lx + 40 > max_x:
            lx, ly = 12, ly - 16
        parts.append(f'<text x="{lx}" y="{ly}" font-family="{_esc(font)}" font-size="10" fill="#555">Edges:</text>')
        lx += 40
        for t in flow_types:
            sem = glyphs.edge_semantics(t)
            color = sem["color"]
            dash = DASH.get(sem["dash"], "")
            dashattr = f' stroke-dasharray="{dash}"' if dash else ""
            key = color.replace("#", "")
            mkey = glyphs.HEAD_MARKERS.get(sem["head"], "arrowhead")
            marker = f' marker-end="url(#{mkey}-{key})"' if sem["head"] != "none" else ""
            need = 28 + max(30, len(t) * 6)
            if lx + need > max_x:
                lx, ly = 12, ly - 16
            parts.append(f'<line x1="{lx}" y1="{ly-4}" x2="{lx+20}" y2="{ly-4}" stroke="{color}" stroke-width="1.6"{dashattr}{marker}/>')
            parts.append(f'<text x="{lx+25}" y="{ly}" font-family="{_esc(font)}" font-size="10" fill="#333">{_esc(t)}</text>')
            lx += need
    parts.append('</g>')

    parts.append('</svg>')
    return "\n".join(parts) + "\n"


STYLE_DEFAULT_FONT = 'Arial, "Helvetica Neue", "Noto Sans", "Noto Sans CJK SC", sans-serif'
CJK_FONT = '"Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC", sans-serif'
FLOW_TYPES_DASH = {"material": "solid", "energy": "dashed", "signal": "dotted",
                   "mechanical": "dashdot", "unspecified": "solid"}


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


def _parent_of(root, el):
    for p in root.iter():
        for c in list(p):
            if c is el:
                return p
    return None


def _serialize(root):
    body = ET.tostring(root, encoding="unicode")
    body = body.replace("ns0:", "").replace(':ns0="http://www.w3.org/2000/svg"', ' xmlns="http://www.w3.org/2000/svg"')
    # match the string-builder's self-closing style so untouched objects stay byte-identical
    body = body.replace(" />", "/>")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + body + "\n"


def _read_model(root):
    """Read the {kind, nodes, edges} model embedded in <metadata id="model-embed">."""
    for el in root.iter(_tag("metadata")):
        if el.get("id") == "model-embed" and el.text:
            try:
                m = json.loads(el.text)
                if isinstance(m, dict) and "nodes" in m:
                    return m
            except Exception:
                pass
    return None


def _write_model(root, model):
    for el in root.iter(_tag("metadata")):
        if el.get("id") == "model-embed":
            el.text = json.dumps(model, ensure_ascii=False)
            return


def read_model(svg_text):
    """Public helper: read the embedded {kind, nodes, edges} model from SVG text."""
    try:
        return _read_model(parse_svg(svg_text))
    except Exception:
        return None


def apply_edits(svg_text, ops):
    """Apply edit operations; returns (new_svg, changelog).

    Edits mutate both the SVG DOM and the embedded model so the edited file stays
    self-describing and re-derivable. ``remove`` cascades to edges attached to the
    removed node (recorded as ``remove_dependents`` in the changelog).
    """
    root = parse_svg(svg_text)
    model = _read_model(root) or {"kind": None, "nodes": [], "edges": []}
    nodes, edges = model.setdefault("nodes", []), model.setdefault("edges", [])
    changelog = []
    for op in ops:
        kind = op.get("op"); elid = op.get("id")
        rec = {"op": kind, "id": elid, "before": None, "after": None}
        node = _find_by_id(root, f"node-{elid}") or _find_by_id(root, f"edge-{elid}")
        if kind == "set_label":
            if node is None:
                rec["status"] = "not_found"; changelog.append(rec); continue
            text = node.find(_tag("text"))
            rec["before"] = {"label": node.get("data-label")}
            new_label = str(op["label"])
            if text is not None:
                # rebuild per-script tspans so CJK/Latin keep their own fonts
                for child in list(text):
                    text.remove(child)
                text.text = ""
                latin_font = text.get("font-family") or "sans-serif"
                cjk_font = CJK_FONT
                for run, cjk in _script_runs(new_label):
                    tsp = ET.SubElement(text, _tag("tspan"),
                                        {"font-family": cjk_font if cjk else latin_font})
                    tsp.text = run
            node.set("data-label", new_label)
            for n in nodes:
                if n.get("id") == elid:
                    n["label"] = new_label
            rec["after"] = {"label": new_label}
        elif kind == "move":
            if node is None:
                rec["status"] = "not_found"; changelog.append(rec); continue
            t = node.get("transform") or ""
            m = re.search(r"translate\(([-\d.]+)\s+([-\d.]+)\)", t)
            cx, cy = (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)
            rec["before"] = {"transform": t}
            node.set("transform", f"translate({cx + float(op.get('dx', 0)):.1f} {cy + float(op.get('dy', 0)):.1f})")
            rec["after"] = {"transform": node.get("transform")}
        elif kind == "recolor":
            if node is None:
                rec["status"] = "not_found"; changelog.append(rec); continue
            shape = node.find(_tag("rect"))
            if shape is None:
                shape = node.find(_tag("polygon"))
            rec["before"] = {"fill": shape.get("fill") if shape is not None else None}
            if shape is not None:
                if "fill" in op: shape.set("fill", op["fill"])
                if "stroke" in op: shape.set("stroke", op["stroke"])
                rec["after"] = {"fill": shape.get("fill")}
        elif kind == "set_edge":
            if node is None:
                rec["status"] = "not_found"; changelog.append(rec); continue
            rec["before"] = {"type": node.get("data-type")}
            new_type = str(op.get("type", node.get("data-type")))
            node.set("data-type", new_type)
            node.set("data-flow-type", str(op.get("flow_type", new_type)))
            for e in edges:
                if e.get("id") == elid:
                    e["type"] = new_type
                    e["flow_type"] = op.get("flow_type", new_type)
            # update the visual so the line matches the new type (color/dash/marker)
            color, dash, marker = _type_visual(new_type)
            path = node.find(_tag("path"))
            if path is None:
                path = node.find(_tag("line"))
            if path is not None:
                path.set("stroke", color)
                if dash:
                    path.set("stroke-dasharray", dash)
                elif "stroke-dasharray" in path.attrib:
                    del path.attrib["stroke-dasharray"]
                if marker:
                    _ensure_marker_def(root, color)
                    path.set("marker-end", marker)
                elif "marker-end" in path.attrib:
                    del path.attrib["marker-end"]
            rec["after"] = {"type": new_type, "color": color}
        elif kind == "remove":
            if node is None:
                rec["status"] = "not_found"; changelog.append(rec); continue
            parent = _parent_of(root, node)
            rec["before"] = {"id": node.get("id")}
            if parent is not None:
                parent.remove(node)
            # cascade to attached edges (SVG + model), report them
            dead_edges = [e.get("id") for e in edges
                          if e.get("source") == elid or e.get("target") == elid]
            for dead in dead_edges:
                eel = _find_by_id(root, f"edge-{dead}")
                if eel is not None:
                    ep = _parent_of(root, eel)
                    if ep is not None:
                        ep.remove(eel)
            edges[:] = [e for e in edges if e.get("id") not in dead_edges]
            nodes[:] = [n for n in nodes if n.get("id") != elid]
            rec["after"] = None
            if dead_edges:
                rec["remove_dependents"] = dead_edges
        elif kind == "add_node":
            layers = [el for el in root.iter(_tag("g")) if el.get("id") == "layer-nodes"]
            if layers:
                x = float(op.get("x", 0)); y = float(op.get("y", 0))
                w = float(op.get("w", 120)); h = float(op.get("h", 40))
                fill, stroke = _cat_style(op.get("category", "unit"))
                g = ET.Element(_tag("g"), {"id": f"node-{op['id']}", "data-entity-id": op["id"],
                                           "data-label": op.get("label", op["id"]),
                                           "transform": f"translate({x:.1f} {y:.1f})"})
                ET.SubElement(g, _tag("rect"), {"x": "0", "y": "0", "width": f"{w}", "height": f"{h}",
                                                "rx": "6", "fill": fill, "stroke": stroke, "stroke-width": "1.3"})
                t = ET.SubElement(g, _tag("text"), {"x": f"{w/2}", "y": f"{h/2+4}", "text-anchor": "middle",
                                                    "font-size": "12", "fill": "#111111"})
                t.text = op.get("label", op["id"])
                layers[0].append(g)
                nodes.append({"id": op["id"], "label": op.get("label", op["id"]),
                              "category": op.get("category", "unit"),
                              "sources": op.get("sources", [])})
                rec["after"] = {"id": g.get("id")}
        else:
            rec["status"] = "unknown_op"
        changelog.append(rec)
    _write_model(root, model)
    return _serialize(root), changelog


def diff_svg(before_text, after_text):
    def inventory(text):
        try:
            root = parse_svg(text)
        except Exception:
            return {}
        inv = {}
        for el in root.iter(_tag("g")):
            if el.get("id"):
                shape = el.find(_tag("rect"))
                if shape is None:
                    shape = el.find(_tag("polygon"))
                inv[el.get("id")] = {
                    "transform": el.get("transform"),
                    "label": el.get("data-label"),
                    "type": el.get("data-type"),
                    "flow_type": el.get("data-flow-type"),
                    "fill": shape.get("fill") if shape is not None else None,
                    "stroke": shape.get("stroke") if shape is not None else None,
                }
        return inv
    a, b = inventory(before_text), inventory(after_text)
    return {
        "changed": sorted(k for k in a if k in b and a[k] != b[k]),
        "added": sorted(k for k in b if k not in a),
        "removed": sorted(k for k in a if k not in b),
    }


def edit_diff_svg(before_text, after_text):
    """Per-element edit evidence: one entry per element id (incl. layers).

    changed=false entries are the source-preservation evidence; changed=true
    entries carry before/after values. Embed the whole list in result.json.
    """
    def inventory(text):
        try:
            root = parse_svg(text)
        except Exception:
            return {}
        inv = {}
        for el in root.iter(_tag("g")):
            if el.get("id"):
                shape = el.find(_tag("rect"))
                if shape is None:
                    shape = el.find(_tag("polygon"))
                inv[el.get("id")] = {
                    "transform": el.get("transform"),
                    "label": el.get("data-label"),
                    "type": el.get("data-type"),
                    "flow_type": el.get("data-flow-type"),
                    "fill": shape.get("fill") if shape is not None else None,
                    "stroke": shape.get("stroke") if shape is not None else None,
                }
        return inv
    a, b = inventory(before_text), inventory(after_text)
    entries = []
    for elid in sorted(set(a) | set(b)):
        if elid in a and elid in b:
            changed = a[elid] != b[elid]
            entries.append({"element_id": elid, "changed": changed,
                            "before": a[elid] if changed else None,
                            "after": b[elid] if changed else None})
        elif elid in a:
            entries.append({"element_id": elid, "changed": True, "before": a[elid],
                            "after": None, "removed": True})
        else:
            entries.append({"element_id": elid, "changed": True, "before": None,
                            "after": b[elid], "added": True})
    unchanged = sum(1 for e in entries if not e["changed"])
    return {"entries": entries,
            "unchanged_count": unchanged,
            "changed_count": len(entries) - unchanged}
