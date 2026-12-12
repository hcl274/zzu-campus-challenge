"""Generate and edit editable scientific-diagram SVGs.

Design rules enforced here:
  * text is real <text> elements (selectable), never rasterized,
  * every node/edge has a stable id and data-* provenance attributes,
  * layers are explicit (<g id="layer-...">) so a human can hide/show them,
  * arrows use marker-end so changing a relation type only swaps the marker,
  * editing re-serializes the same XML so unchanged objects are bit-identical
    (which makes the before/after diff trustworthy).
"""

import json
import re
import xml.etree.ElementTree as ET

from layout import estimate_text_size

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)

PALETTE = {
    # category -> (fill, stroke)
    "protein":   ("#e8f0fb", "#3d6db5"),
    "gene":      ("#e9f6ea", "#3d8b4f"),
    "rna":       ("#e9f6ea", "#3d8b4f"),
    "metabolite":("#fdf3e3", "#c07c1f"),
    "process":   ("#fdf3e3", "#c07c1f"),
    "condition": ("#f8e8f1", "#a93a7f"),
    "treatment": ("#f8e8f1", "#a93a7f"),
    "structure": ("#f0ecfb", "#6b4fb5"),
    "organelle": ("#f0ecfb", "#6b4fb5"),
    "cell":      ("#f0ecfb", "#6b4fb5"),
    "tissue":    ("#f0ecfb", "#6b4fb5"),
    "concept":   ("#eef3f8", "#33475b"),
    "group":     ("#f4f4f4", "#777777"),
}
DEFAULT_FILL, DEFAULT_STROKE = "#eef3f8", "#33475b"


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _cat_style(category):
    fill, stroke = PALETTE.get(category, (DEFAULT_FILL, DEFAULT_STROKE))
    return fill, stroke


def _node_center(pos):
    x, y, w, h = pos
    return x + w / 2, y + h / 2


def _trim_to_border(x1, y1, x2, y2, src_pos, dst_pos):
    """Shorten a center-to-center line so it stops at node borders."""
    import math
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return x1, y1, x2, y2
    ux, uy = dx / length, dy / length
    sx, sy, sw, sh = src_pos
    # scale factor where the line leaves the source box / enters the target box
    scale_s = min((sw / 2) / max(abs(ux), 1e-4), (sh / 2) / max(abs(uy), 1e-4))
    scale_t = min((dst_pos[2] / 2) / max(abs(ux), 1e-4), (dst_pos[3] / 2) / max(abs(uy), 1e-4))
    return (x1 + ux * scale_s, y1 + uy * scale_s,
            x2 - ux * scale_t, y2 - uy * scale_t)


def _marker_defs():
    return (
        '<defs>'
        '<marker id="arrowhead" viewBox="0 0 10 10" refX="9" refY="5" '
        'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        '<path d="M0,0 L10,5 L0,10 z" fill="#33475b"/></marker>'
        '<marker id="teehead" viewBox="0 0 10 10" refX="9" refY="5" '
        'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        '<path d="M9,0 L9,10" stroke="#33475b" stroke-width="2"/></marker>'
        '<marker id="circlehead" viewBox="0 0 10 10" refX="8" refY="5" '
        'markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<circle cx="5" cy="5" r="3" fill="none" stroke="#33475b" stroke-width="1.4"/></marker>'
        '</defs>'
    )


def _edge_path(src_pos, dst_pos, arrow, feedback=False):
    x1, y1 = _node_center(src_pos)
    x2, y2 = _node_center(dst_pos)
    marker = {"arrow": "url(#arrowhead)", "tee": "url(#teehead)",
              "circle": "url(#circlehead)", "diamond": "url(#arrowhead)", "none": ""}[arrow]
    if src_pos is dst_pos:
        # self-loop: a small arc above the node
        cx = x1
        top = src_pos[1]
        w = src_pos[2]
        return (f'M {cx - w * 0.25:.1f} {top:.1f} C {cx - w * 0.25:.1f} {top - 30:.1f}, '
                f'{cx + w * 0.25:.1f} {top - 30:.1f}, {cx + w * 0.25:.1f} {top:.1f}'), marker
    ax, ay, bx, by = _trim_to_border(x1, y1, x2, y2, src_pos, dst_pos)
    if feedback:
        # dashed curved loop arcing *below* the nodes (bulges downward) so it
        # never cuts through intermediate nodes; modest fixed clearance
        k = 45
        d = (f'M {ax:.1f} {ay:.1f} C {ax:.1f} {ay + k:.1f}, '
             f'{bx:.1f} {by + k:.1f}, {bx:.1f} {by:.1f}')
    else:
        d = f'M {ax:.1f} {ay:.1f} L {bx:.1f} {by:.1f}'
    return d, marker


def _num(v, default):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float(default)


def generate_svg(entities, relations, positions, canvas, style=None, legend=True, compartments=None):
    style = style or {}
    compartments = compartments or []
    fs = _num(style.get("font_size", 12), 12)
    font = style.get("font_family", 'Arial, "Noto Sans", "Noto Sans CJK SC", sans-serif')
    bg = style.get("background", "#ffffff")
    ewidth = _num(style.get("edge_width", 1.4), 1.4)
    estroke = style.get("edge_stroke", "#33475b")
    parts = []
    parts.append('<?xml version="1.0" encoding="UTF-8"?>')
    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas["width"]}" '
        f'height="{canvas["height"]}" viewBox="0 0 {canvas["width"]} {canvas["height"]}">'
    )
    parts.append(_marker_defs())
    parts.append(f'<rect x="0" y="0" width="{canvas["width"]}" height="{canvas["height"]}" fill="{bg}"/>')
    # containment containers (drawn behind everything)
    if compartments:
        parts.append('<g id="layer-containers">')
        for c in compartments:
            bb = c.get("_bbox")
            if not bb:
                continue
            x, y, w, h = bb
            parts.append(
                f'<g id="compartment-{_esc(c["id"])}" data-compartment-id="{_esc(c["id"])}" '
                f'data-sources="{_esc(json.dumps(c.get("sources", []), ensure_ascii=False))}">'
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="12" '
                f'fill="#f5f8fb" fill-opacity="0.55" stroke="#9aa8b8" stroke-width="1.2" stroke-dasharray="4 3"/>'
                f'<text x="{x+10:.1f}" y="{y+16:.1f}" font-family="{_esc(font)}" font-size="11" '
                f'font-weight="bold" fill="#44566c">{_esc(c["label"])}</text>'
                f'</g>'
            )
        parts.append('</g>')
    parts.append('<g id="layer-edges">')
    for r in relations:
        src = positions.get(r["source"]); dst = positions.get(r["target"])
        if not src or not dst:
            continue
        d, marker = _edge_path(src, dst, r["arrow"], feedback=r.get("feedback"))
        dash = ' stroke-dasharray="6 4"' if (r.get("line") == "dashed" or r.get("feedback")) else (' stroke-dasharray="2 3"' if r.get("line") == "dotted" else "")
        parts.append(
            f'<g id="edge-{_esc(r["id"])}" data-relation-id="{_esc(r["id"])}" '
            f'data-type="{_esc(r["type"])}" data-feedback="{str(bool(r.get("feedback"))).lower()}" '
            f'data-sources="{_esc(json.dumps(r.get("sources", []), ensure_ascii=False))}">'
            f'<path d="{d}" fill="none" stroke="{estroke}" stroke-width="{ewidth}"{dash} marker-end="{marker}"/>'
            f'</g>'
        )
    parts.append('</g>')
    parts.append('<g id="layer-nodes">')
    for e in entities:
        pos = positions.get(e["id"])
        if not pos:
            continue
        x, y, w, h = pos
        fill, stroke = _cat_style(e.get("category"))
        if e.get("style", {}).get("fill"):
            fill = e["style"]["fill"]
        if e.get("style", {}).get("stroke"):
            stroke = e["style"]["stroke"]
        label = e["label"]
        # if label longer than box, wrap not supported in v1: shrink font
        tw, _ = estimate_text_size(label, fs)
        fs_used = fs if tw <= w - 8 else max(8, int(fs * (w - 8) / tw))
        parts.append(
            f'<g id="node-{_esc(e["id"])}" data-entity-id="{_esc(e["id"])}" '
            f'data-category="{_esc(e.get("category", "concept"))}" '
            f'data-label="{_esc(label)}" '
            f'data-sources="{_esc(json.dumps(e.get("sources", []), ensure_ascii=False))}" '
            f'transform="translate({x:.1f} {y:.1f})">'
            f'<rect x="0" y="0" width="{w:.1f}" height="{h:.1f}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>'
            f'<text x="{w/2:.1f}" y="{h/2 + fs_used*0.35:.1f}" text-anchor="middle" '
            f'font-family="{_esc(font)}" font-size="{fs_used:.1f}" fill="#111111">{_esc(label)}</text>'
            f'</g>'
        )
    parts.append('</g>')
    if legend:
        parts.append('<g id="layer-legend">')
        cats = []
        seen = set()
        for e in entities:
            c = e.get("category", "concept")
            if c not in seen:
                seen.add(c); cats.append(c)
        lx = 10
        ly = canvas["height"] - 12
        parts.append(f'<g id="legend" data-role="legend" transform="translate({lx} {ly - 16})">')
        parts.append(f'<text x="0" y="0" font-family="{_esc(font)}" font-size="10" fill="#555">Legend:</text>')
        lx = 46
        for c in cats:
            fill, stroke = _cat_style(c)
            parts.append(f'<rect x="{lx}" y="-9" width="12" height="12" fill="{fill}" stroke="{stroke}" stroke-width="1"/>')
            parts.append(f'<text x="{lx+16}" y="1" font-family="{_esc(font)}" font-size="10" fill="#333">{_esc(c)}</text>')
            lx += 16 + max(30, len(c) * 6)
        parts.append('</g></g>')
    parts.append('</svg>')
    return "\n".join(parts) + "\n"


def save_svg(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


# ---------- editing ----------

def _tag(name):
    return f"{{{SVG_NS}}}{name}"


def parse_svg(text):
    root = ET.fromstring(text)
    return root


def _find_by_id(root, element_id):
    """Find element whose id attribute equals element_id (exact)."""
    for el in root.iter():
        if el.get("id") == element_id:
            return el
    return None


def _node_children(node):
    rect = node.find(_tag("rect"))
    text = node.find(_tag("text"))
    return rect, text


def apply_edits(svg_text, ops):
    """Apply a list of edit operations. Returns (new_svg, changelog)."""
    root = parse_svg(svg_text)
    changelog = []
    for op in ops:
        kind = op.get("op")
        elid = op.get("id")
        rec = {"op": kind, "id": elid, "before": None, "after": None}
        if kind == "set_label":
            node = _find_by_id(root, f"node-{elid}")
            if node is None:
                rec["status"] = "not_found"; changelog.append(rec); continue
            if "label" not in op and "text" not in op:
                rec["status"] = "missing_field"; changelog.append(rec); continue
            text = node.find(_tag("text"))
            rec["before"] = {"label": node.get("data-label"), "text": text.text}
            new_label = str(op.get("label", op.get("text", elid)))
            text.text = new_label
            node.set("data-label", new_label)
            rec["after"] = {"label": new_label, "text": new_label}
        elif kind == "move":
            node = _find_by_id(root, f"node-{elid}")
            if node is None:
                rec["status"] = "not_found"; changelog.append(rec); continue
            t = node.get("transform") or "translate(0 0)"
            m = re.search(r"translate\(([-\d.]+)\s+([-\d.]+)\)", t)
            cx, cy = (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)
            try:
                if "x" in op or "y" in op:
                    nx = float(op.get("x", cx)); ny = float(op.get("y", cy))
                    node.set("transform", f"translate({nx:.1f} {ny:.1f})")
                else:
                    dx = float(op.get("dx", 0)); dy = float(op.get("dy", 0))
                    node.set("transform", f"translate({cx+dx:.1f} {cy+dy:.1f})")
            except (TypeError, ValueError):
                rec["status"] = "bad_value"; changelog.append(rec); continue
            rec["before"] = {"transform": t}
            rec["after"] = {"transform": node.get("transform")}
        elif kind == "recolor":
            node = _find_by_id(root, f"node-{elid}")
            if node is None:
                rec["status"] = "not_found"; changelog.append(rec); continue
            rect, _ = _node_children(node)
            rec["before"] = {"fill": rect.get("fill"), "stroke": rect.get("stroke")}
            if "fill" in op: rect.set("fill", op["fill"])
            if "stroke" in op: rect.set("stroke", op["stroke"])
            rec["after"] = {"fill": rect.get("fill"), "stroke": rect.get("stroke")}
        elif kind == "group":
            ids = op.get("ids", [])
            gid = op.get("group_id", "g1")
            g = ET.Element(_tag("g"), {"id": gid, "data-role": "group"})
            moved = []
            for eid in ids:
                node = _find_by_id(root, f"node-{eid}")
                if node is None:
                    continue
                parent = _parent_of(root, node)
                if parent is not None:
                    parent.remove(node)
                g.append(node)
                moved.append(eid)
            layers = [el for el in root.iter(_tag("g")) if el.get("id") == "layer-nodes"]
            if layers:
                layers[0].append(g)
            else:
                root.append(g)
            rec["before"] = {"ids": moved}
            rec["after"] = {"group_id": gid, "ids": moved}
        elif kind == "set_edge":
            edge = _find_by_id(root, f"edge-{elid}")
            if edge is None:
                rec["status"] = "not_found"; changelog.append(rec); continue
            path = edge.find(_tag("path"))
            old_marker = path.get("marker-end")
            rec["before"] = {"type": edge.get("data-type"), "marker": old_marker}
            new_type = op.get("type", edge.get("data-type"))
            marker_map = {"activates": "url(#arrowhead)", "causes": "url(#arrowhead)",
                          "precedes": "url(#arrowhead)", "regulates": "url(#arrowhead)",
                          "inhibits": "url(#teehead)", "interacts": "",
                          "parallel": "", "spatial": ""}
            path.set("marker-end", marker_map.get(new_type, ""))
            edge.set("data-type", new_type)
            rec["after"] = {"type": new_type, "marker": path.get("marker-end")}
        elif kind == "remove":
            node = _find_by_id(root, f"node-{elid}") or _find_by_id(root, f"edge-{elid}") or _find_by_id(root, elid)
            if node is None:
                rec["status"] = "not_found"; changelog.append(rec); continue
            parent = _parent_of(root, node)
            rec["before"] = {"id": node.get("id")}
            if parent is not None:
                parent.remove(node)
            rec["after"] = None
        elif kind == "add_node":
            if "id" not in op:
                rec["status"] = "missing_field"; changelog.append(rec); continue
            # append a minimal node at explicit position into layer-nodes
            layers = [el for el in root.iter(_tag("g")) if el.get("id") == "layer-nodes"]
            if layers:
                x = _num(op.get("x", 0), 0); y = _num(op.get("y", 0), 0)
                w = _num(op.get("w", 120), 120); h = _num(op.get("h", 40), 40)
                fill, stroke = _cat_style(op.get("category", "concept"))
                g = ET.Element(_tag("g"), {
                    "id": f"node-{op['id']}", "data-entity-id": op["id"],
                    "data-label": op.get("label", op["id"]),
                    "transform": f"translate({x:.1f} {y:.1f})"})
                r = ET.SubElement(g, _tag("rect"), {"x": "0", "y": "0", "width": f"{w}", "height": f"{h}", "rx": "6", "fill": fill, "stroke": stroke, "stroke-width": "1.3"})
                t = ET.SubElement(g, _tag("text"), {"x": f"{w/2}", "y": f"{h/2+4}", "text-anchor": "middle", "font-size": "12", "fill": "#111111"})
                t.text = op.get("label", op["id"])
                layers[0].append(g)
                rec["before"] = None
                rec["after"] = {"id": g.get("id")}
        else:
            rec["status"] = "unknown_op"
        changelog.append(rec)
    new_svg = _serialize(root)
    return new_svg, changelog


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
    """Compare element ids and a few attrs; report changed/added/removed."""
    def inventory(text):
        try:
            root = parse_svg(text)
        except Exception:
            return {}
        inv = {}
        for el in root.iter(_tag("g")):
            if el.get("id"):
                entry = {
                    "transform": el.get("transform"),
                    "label": el.get("data-label"),
                    "type": el.get("data-type"),
                }
                rect = el.find(_tag("rect"))
                if rect is not None:
                    entry["fill"] = rect.get("fill")
                    entry["stroke"] = rect.get("stroke")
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
