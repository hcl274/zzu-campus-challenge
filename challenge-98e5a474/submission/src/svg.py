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


_ID_PATTERN = re.compile(r'<([a-zA-Z][\w:.-]*)\b[^>]*?(?<![\-\w])id\s*=\s*"([^"]*)"[^>]*?>')

_ATTR_WHITELIST = {"x", "y", "width", "height", "rx", "ry", "fill", "stroke",
                   "stroke-width", "font-size", "font-family", "opacity",
                   "text-anchor", "transform"}

_MARKER_MAP = {"activates": "url(#arrowhead)", "causes": "url(#arrowhead)",
               "precedes": "url(#arrowhead)", "regulates": "url(#arrowhead)",
               "inhibits": "url(#teehead)", "interacts": "", "parallel": "",
               "spatial": ""}


def _element_spans(svg_text):
    """Map every element id -> (start, end) byte span of the whole element."""
    spans = {}
    for m in _ID_PATTERN.finditer(svg_text):
        eid = m.group(2)
        if eid in spans:
            continue
        tag = m.group(1)
        if m.group(0).rstrip().endswith("/>"):
            spans[eid] = (m.start(), m.end())
            continue
        open_pat = re.compile(r"<" + re.escape(tag) + r"(?=[\s/>])")
        close_pat = re.compile(r"</" + re.escape(tag) + r"(?=[\s/>])")
        depth, pos = 1, m.end()
        while depth:
            cm = close_pat.search(svg_text, pos)
            if cm is None:                       # unbalanced: take to EOF (honest, not a crash)
                spans[eid] = (m.start(), len(svg_text))
                break
            om = open_pat.search(svg_text, pos)
            while om is not None and om.start() < cm.start():
                if svg_text[om.end()] == "/":    # self-closing <tag/>
                    pos = om.end() + 1
                else:
                    depth += 1
                    pos = om.end() + 1
                om = open_pat.search(svg_text, pos)
            depth -= 1
            if depth == 0:
                spans[eid] = (m.start(), cm.end() + 1)
                break
            pos = cm.end() + 1
    return spans


def _sha(s):
    import hashlib
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _patch_attr(open_tag, attr, value):
    """Replace attr='...' or attr="..." in an opening tag; append if missing."""
    val = str(value)
    if re.search(r"\b" + re.escape(attr) + r"\s*=\s*[\"'][^\"']*[\"']", open_tag):
        return re.sub(r"(\b" + re.escape(attr) + r"\s*=\s*)[\"'][^\"']*[\"']",
                      r'\g<1>"' + _esc(val) + '"', open_tag)
    # append right before the closing '>'
    return open_tag.rstrip().rsplit(">", 1)[0] + f' {attr}="{_esc(val)}">'


def apply_edits(svg_text, ops, expected_sha256=None):
    """Byte-level minimal-patch edits. Returns (new_svg, changelog).

    Only the byte spans of targeted elements are replaced; every untouched
    element remains byte-identical (provable via preservation_proof). Structural
    ops (group/add_node) fall back to a re-serializing path and say so honestly.
    """
    if expected_sha256 is not None and _sha(svg_text) != expected_sha256:
        return svg_text, [{"op": "__precondition__", "id": None,
                           "status": "stale_source",
                           "msg": "expected_sha256 mismatch: source SVG changed"}]
    spans = None
    text = svg_text
    changelog = []
    for op in ops:
        kind = op.get("op")
        elid = str(op.get("id", ""))
        rec = {"op": kind, "id": elid, "before": None, "after": None, "status": "ok"}
        if kind in ("group", "add_node"):
            rec["status"] = "structural_fallback"
            changelog.append(rec)
            continue
        if not elid:
            rec["status"] = "missing_field"; changelog.append(rec); continue
        # fresh positions for the CURRENT text (earlier ops may have shifted bytes)
        spans = _element_spans(text)
        # resolve target id: allow bare id or node-/edge- prefixes
        target = elid
        if target not in spans:
            for cand in (f"node-{elid}", f"edge-{elid}"):
                if cand in spans:
                    target = cand
                    break
        if target not in spans:
            rec["status"] = "not_found"; changelog.append(rec); continue
        if sum(1 for m in _ID_PATTERN.finditer(text) if m.group(2) == target) != 1:
            rec["status"] = "ambiguous"; changelog.append(rec); continue
        s, e = spans[target]
        span_before = text[s:e]
        gt = text.find(">", s)
        open_tag = text[s:gt + 1]
        rec["before_sha256"] = _sha(span_before)
        new_span = None
        try:
            if kind in ("set_label", "set_text"):
                new_label = str(op.get("label", op.get("text", elid)))
                tm = re.search(r"<text[^>]*>([^<]*)</text>", span_before)
                old_text = tm.group(1) if tm else None
                lm = re.search(r'data-label="([^"]*)"', open_tag)
                rec["before"] = {"label": lm.group(1) if lm else None,
                                 "text": old_text}
                new_span = span_before
                if kind == "set_label" and "data-label" in open_tag:
                    new_span = re.sub(r'data-label="[^"]*"',
                                      'data-label="' + _esc(new_label) + '"',
                                      new_span, count=1)
                if tm:
                    new_span = re.sub(r"(<text[^>]*>)[^<]*(</text>)",
                                      r"\g<1>" + _esc(new_label) + r"\g<2>",
                                      new_span, count=1)
                rec["after"] = {"label": new_label, "text": new_label}
            elif kind == "move":
                tm = re.search(r"translate\(([-\d.]+)\s+([-\d.]+)\)", open_tag)
                cx, cy = (float(tm.group(1)), float(tm.group(2))) if tm else (0.0, 0.0)
                if "x" in op or "y" in op:
                    nx = float(op.get("x", cx)); ny = float(op.get("y", cy))
                else:
                    nx = cx + float(op.get("dx", 0)); ny = cy + float(op.get("dy", 0))
                new_trans = f"translate({nx:.1f} {ny:.1f})"
                rec["before"] = {"transform": tm.group(0) if tm else None}
                if tm:
                    new_span = span_before.replace(tm.group(0), new_trans, 1)
                else:
                    new_span = span_before.replace(">", f' transform="{new_trans}">', 1)
                rec["after"] = {"transform": new_trans}
            elif kind == "recolor":
                rm = re.search(r"<rect[^>]*>", span_before)
                if rm is None:
                    rec["status"] = "not_found"; changelog.append(rec); continue
                rtag = rm.group(0)
                fm = re.search(r'fill="([^"]*)"', rtag)
                sm = re.search(r'stroke="([^"]*)"', rtag)
                rec["before"] = {"fill": fm.group(1) if fm else None,
                                 "stroke": sm.group(1) if sm else None}
                nrt = rtag
                if "fill" in op: nrt = _patch_attr(nrt, "fill", op["fill"])
                if "stroke" in op: nrt = _patch_attr(nrt, "stroke", op["stroke"])
                new_span = span_before.replace(rtag, nrt, 1)
                rec["after"] = {"fill": op.get("fill", rec["before"]["fill"]),
                                "stroke": op.get("stroke", rec["before"]["stroke"])}
            elif kind == "set_attribute":
                attr = op.get("attr", op.get("name", ""))
                if not attr or attr not in _ATTR_WHITELIST:
                    rec["status"] = "refused"
                    rec["msg"] = f"attribute {attr!r} not in whitelist"
                    changelog.append(rec); continue
                val = op.get("value")
                if val is None:
                    rec["status"] = "missing_field"; changelog.append(rec); continue
                fm = re.search(r"\b" + re.escape(attr) + r'\s*=\s*"([^"]*)"', open_tag)
                rec["before"] = {attr: fm.group(1) if fm else None}
                new_open = _patch_attr(open_tag, attr, val)
                new_span = span_before.replace(open_tag, new_open, 1)
                rec["after"] = {attr: str(val)}
            elif kind == "set_style":
                style = op.get("style", op.get("props", {}))
                if isinstance(style, dict):
                    style = ";".join(f"{k}:{v}" for k, v in style.items())
                if not style:
                    rec["status"] = "missing_field"; changelog.append(rec); continue
                fm = re.search(r'style="([^"]*)"', open_tag)
                rec["before"] = {"style": fm.group(1) if fm else None}
                new_open = _patch_attr(open_tag, "style", str(style))
                new_span = span_before.replace(open_tag, new_open, 1)
                rec["after"] = {"style": str(style)}
            elif kind == "set_edge":
                new_type = str(op.get("type", ""))
                rec["before"] = {"type": re.search(r'data-type="([^"]*)"', open_tag)}
                rec["before"] = {"type": rec["before"]["type"].group(1)
                                 if rec["before"]["type"] else None}
                pm = re.search(r"<path[^>]*>", span_before)
                if pm is None:
                    rec["status"] = "not_found"; changelog.append(rec); continue
                ptag = pm.group(0)
                mkm = re.search(r'marker-end="([^"]*)"', ptag)
                rec["before"]["marker"] = mkm.group(1) if mkm else None
                marker = _MARKER_MAP.get(new_type, "")
                new_span = span_before
                if "data-type" in open_tag:
                    new_span = re.sub(r'data-type="[^"]*"',
                                      'data-type="' + _esc(new_type) + '"',
                                      new_span, count=1)
                npt = ptag
                if mkm:
                    npt = npt.replace(mkm.group(0), f'marker-end="{marker}"', 1)
                elif marker:
                    npt = npt.replace(">", f' marker-end="{marker}">', 1)
                new_span = new_span.replace(ptag, npt, 1)
                rec["after"] = {"type": new_type, "marker": marker}
            elif kind == "remove":
                rec["before"] = {"id": target}
                rec["after"] = None
                new_span = ""
            else:
                rec["status"] = "unknown_op"; changelog.append(rec); continue
        except (TypeError, ValueError) as exc:
            rec["status"] = "bad_value"
            rec["msg"] = str(exc)[:120]
            changelog.append(rec)
            continue
        if new_span is not None:
            text = text[:s] + new_span + text[e:]
            rec["after_sha256"] = _sha(new_span)
        changelog.append(rec)
    if any(r.get("op") in ("group", "add_node") for r in changelog):
        try:
            structural = [op for op in ops
                          if op.get("op") in ("group", "add_node")]
            root = parse_svg(text)
            text = _apply_structural(root, structural, changelog)
        except Exception:
            for r in changelog:
                if r.get("status") == "structural_fallback":
                    r["status"] = "structural_failed"
                    r["msg"] = "re-serializing fallback failed"
    return text, changelog


def _apply_structural(root, ops, changelog):
    """ElementTree fallback for group/add_node (reformats the document)."""
    for op in ops:
        if op.get("op") == "add_node" and op.get("id"):
            layers = [el for el in root.iter(_tag("g")) if el.get("id") == "layer-nodes"]
            if not layers:
                continue
            x = _num(op.get("x", 0), 0); y = _num(op.get("y", 0), 0)
            w = _num(op.get("w", 120), 120); h = _num(op.get("h", 40), 40)
            fill, stroke = _cat_style(op.get("category", "concept"))
            g = ET.Element(_tag("g"), {"id": f"node-{op['id']}",
                                       "data-entity-id": op["id"],
                                       "data-label": op.get("label", op["id"]),
                                       "transform": f"translate({x:.1f} {y:.1f})"})
            r = ET.SubElement(g, _tag("rect"), {"x": "0", "y": "0", "width": f"{w}",
                                                "height": f"{h}", "rx": "6", "fill": fill,
                                                "stroke": stroke, "stroke-width": "1.3"})
            t = ET.SubElement(g, _tag("text"), {"x": f"{w/2}", "y": f"{h/2+4}",
                                                "text-anchor": "middle", "font-size": "12",
                                                "fill": "#111111"})
            t.text = op.get("label", op["id"])
            layers[0].append(g)
        elif op.get("op") == "group" and op.get("ids"):
            gid = op.get("group_id", "g1")
            g = ET.Element(_tag("g"), {"id": gid, "data-role": "group"})
            for eid in op["ids"]:
                node = _find_by_id(root, f"node-{eid}")
                if node is None:
                    continue
                parent = _parent_of(root, node)
                if parent is not None:
                    parent.remove(node)
                g.append(node)
            layers = [el for el in root.iter(_tag("g")) if el.get("id") == "layer-nodes"]
            (layers[0] if layers else root).append(g)
    return _serialize(root)


def preservation_proof(before_text, after_text, changed_ids):
    """Prove untouched elements are byte-identical after a patch edit."""
    before = _element_spans(before_text)
    after = _element_spans(after_text)

    def _bare(eid):
        for p in ("node-", "edge-"):
            if eid.startswith(p):
                return eid[len(p):]
        return eid

    changed_bare = set(changed_ids)
    report = {"preserved": [], "violated": [], "missing_after": [],
              "changed": sorted(changed_bare)}
    for eid in sorted(before):
        if eid.startswith("layer-") or eid.startswith("data-"):
            continue  # structural containers: covered by their children
        if _bare(eid) in changed_bare:
            continue
        if eid not in after:
            report["missing_after"].append(eid)
            continue
        bs, be = before[eid]
        as_, ae = after[eid]
        if before_text[bs:be] == after_text[as_:ae]:
            report["preserved"].append(eid)
        else:
            report["violated"].append(eid)
    report["ok"] = not report["violated"]
    return report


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
