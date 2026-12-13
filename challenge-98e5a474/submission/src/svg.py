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


_ID_PATTERN = re.compile(
    r'<([a-zA-Z][\w:.-]*)\b[^>]*?(?<![\-\w])id\s*=\s*(?:"([^"]*)"|\'([^\']*)\')[^>]*?>')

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
        eid = m.group(2) if m.group(2) is not None else m.group(3)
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
    # append right before the closing '>' (keep self-closing tags self-closing)
    stripped = open_tag.rstrip()
    if stripped.endswith("/>"):
        return stripped[:-2].rstrip() + f' {attr}="{_esc(val)}"/>'
    return stripped.rsplit(">", 1)[0] + f' {attr}="{_esc(val)}">'


def _tag_spans(text, tag):
    """All element byte spans for <tag> (depth-aware; handles nesting)."""
    spans = []
    open_pat = re.compile(r"<" + re.escape(tag) + r"(?=[\s/>])")
    close_pat = re.compile(r"</" + re.escape(tag) + r"(?=[\s/>])")
    pos = 0
    while True:
        m = open_pat.search(text, pos)
        if m is None:
            break
        start = m.start()
        head = text[start:start + 8192]
        gt = head.find(">")
        if gt < 0:
            break
        if head[:gt].rstrip().endswith("/"):
            end = start + gt + 1
        else:
            depth, p = 1, start + gt + 1
            while depth:
                cm = close_pat.search(text, p)
                if cm is None:
                    end = len(text)
                    break
                om = open_pat.search(text, p)
                while om is not None and om.start() < cm.start():
                    if text[om.end()] == "/":
                        p = om.end() + 1
                    else:
                        depth += 1
                        p = om.end() + 1
                    om = open_pat.search(text, p)
                depth -= 1
                if depth == 0:
                    end = cm.end() + 1
                    break
                p = cm.end() + 1
        spans.append((start, end))
        pos = end
    return spans


def _tag_index_span(text, tag, index):
    """Byte span of the index-th <tag> element (index is 1-based)."""
    spans = _tag_spans(text, tag)
    if 1 <= index <= len(spans):
        return spans[index - 1]
    return None


def _node_span_template(nid, label, x, y, w, h, category):
    """A node <g> span in the same shape as generate_svg output."""
    fill, stroke = _cat_style(category or "concept")
    lbl = _esc(str(label))
    return (f'<g id="node-{nid}" data-entity-id="{nid}" data-label="{lbl}" '
            f'data-category="{category or "concept"}" data-sources="[]" '
            f'transform="translate({x:.1f} {y:.1f})">'
            f'<rect x="0" y="0" width="{w}" height="{h}" rx="6" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="1.3"/>'
            f'<text x="{w/2:.1f}" y="{h/2+4:.1f}" text-anchor="middle" '
            f'font-size="12" fill="#111111">{lbl}</text></g>')


def _snip(s, n=120):
    s = s or ""
    return s[:n] + ("…" if len(s) > n else "")


def _expect_fail(rec, op, current):
    """op-level 'expected' precondition: current value must match."""
    if "expected" not in op:
        return False
    if str(op["expected"]) != str(current):
        rec["status"] = "stale_op"
        rec["msg"] = f"expected {op['expected']!r} but current value is {current!r}"
        return True
    return False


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
            # structural ops are applied byte-level at the end (below)
            continue
        if not elid and not (op.get("tag") and op.get("index")):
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
        if target not in spans and op.get("tag") and op.get("index"):
            try:
                s, e = _tag_index_span(text, str(op["tag"]), int(op["index"]))
                if s is not None:
                    target = f"@tag:{op['tag']}[{op['index']}]"
                    spans = {target: (s, e)}
            except (TypeError, ValueError):
                pass
        if target not in spans and op.get("from") and op.get("to"):
            frm, to = str(op["from"]), str(op["to"])
            for m in re.finditer(r"<g\b[^>]*>", text):
                if (re.search(r'\bdata-from="' + re.escape(frm) + r'"', m.group(0))
                        and re.search(r'\bdata-to="' + re.escape(to) + r'"', m.group(0))):
                    gspans = _tag_spans(text, "g")
                    for (s0, e0) in gspans:
                        if s0 == m.start():
                            target = f"@fromto:{frm}->{to}"
                            spans = {target: (s0, e0)}
                            break
                    break
        if target not in spans:
            rec["status"] = "not_found"; changelog.append(rec); continue
        if target.startswith("@"):
            count = 1
        else:
            count = sum(1 for m in _ID_PATTERN.finditer(text)
                        if (m.group(2) or m.group(3)) == target)
        if count != 1:
            rec["status"] = "ambiguous"; changelog.append(rec); continue
        s, e = spans[target]
        span_before = text[s:e]
        gt = text.find(">", s)
        open_tag = text[s:gt + 1]
        rec["before_sha256"] = _sha(span_before)
        rec["snippet_before"] = _snip(span_before)
        new_span = None
        try:
            if kind in ("set_label", "set_text"):
                new_label = str(op.get("label", op.get("text", elid)))
                tm = re.search(r"<text[^>]*>([^<]*)</text>", span_before)
                old_text = tm.group(1) if tm else None
                lm = re.search(r'data-label="([^"]*)"', open_tag)
                cur = lm.group(1) if lm else (old_text if old_text is not None else "")
                if kind == "set_label" and lm is None and old_text is not None:
                    cur = old_text
                if _expect_fail(rec, op, cur):
                    changelog.append(rec); continue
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
                if _expect_fail(rec, op, tm.group(0) if tm else None):
                    changelog.append(rec); continue
                if "x" in op or "y" in op:
                    nx = float(op.get("x", cx)); ny = float(op.get("y", cy))
                else:
                    nx = cx + float(op.get("dx", 0)); ny = cy + float(op.get("dy", 0))
                new_trans = f"translate({nx:.1f} {ny:.1f})"
                rec["before"] = {"transform": tm.group(0) if tm else None}
                if tm:
                    new_span = span_before.replace(tm.group(0), new_trans, 1)
                else:
                    new_span = span_before.replace(
                        open_tag, _patch_attr(open_tag, "transform", new_trans), 1)
                rec["after"] = {"transform": new_trans}
            elif kind == "recolor":
                rm = re.search(r"<rect[^>]*>", span_before)
                if rm is None:
                    rec["status"] = "not_found"; changelog.append(rec); continue
                rtag = rm.group(0)
                fm = re.search(r'fill="([^"]*)"', rtag)
                sm = re.search(r'stroke="([^"]*)"', rtag)
                cur = fm.group(1) if (fm and "fill" in op) else (
                    sm.group(1) if sm else None)
                if _expect_fail(rec, op, cur):
                    changelog.append(rec); continue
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
                if _expect_fail(rec, op, fm.group(1) if fm else None):
                    changelog.append(rec); continue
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
                if _expect_fail(rec, op, fm.group(1) if fm else None):
                    changelog.append(rec); continue
                rec["before"] = {"style": fm.group(1) if fm else None}
                new_open = _patch_attr(open_tag, "style", str(style))
                new_span = span_before.replace(open_tag, new_open, 1)
                rec["after"] = {"style": str(style)}
            elif kind == "set_edge":
                new_type = str(op.get("type", ""))
                dmt = re.search(r'data-type="([^"]*)"', open_tag)
                cur_type = dmt.group(1) if dmt else None
                if _expect_fail(rec, op, cur_type):
                    changelog.append(rec); continue
                rec["before"] = {"type": cur_type}
                pm = re.search(r"<path[^>]*>", span_before)
                if pm is None:
                    rec["status"] = "not_found"; changelog.append(rec); continue
                ptag = pm.group(0)
                mkm = re.search(r'marker-end="([^"]*)"', ptag)
                rec["before"]["marker"] = mkm.group(1) if mkm else None
                marker = _MARKER_MAP.get(new_type, "")
                # fully updated path tag first (external SVGs may hold the edge
                # as a bare <path> with no data-type attribute)
                npt = ptag
                if mkm:
                    npt = npt.replace(mkm.group(0), f'marker-end="{marker}"', 1)
                elif marker:
                    npt = _patch_attr(npt, "marker-end", marker)
                new_span = span_before
                if ptag == open_tag:
                    # span IS the path tag: update data-type on the same tag
                    if dmt:
                        npt = re.sub(r'data-type="[^"]*"',
                                     'data-type="' + _esc(new_type) + '"', npt, count=1)
                    else:
                        npt = _patch_attr(npt, "data-type", new_type)
                    new_span = npt
                else:
                    new_span = new_span.replace(ptag, npt, 1)
                    if dmt:
                        new_span = re.sub(r'data-type="[^"]*"',
                                          'data-type="' + _esc(new_type) + '"',
                                          new_span, count=1)
                    else:
                        new_span = new_span.replace(
                            open_tag, _patch_attr(open_tag, "data-type", new_type), 1)
                rec["after"] = {"type": new_type, "marker": marker}
            elif kind == "replace_text":
                find = str(op.get("find", ""))
                if not find:
                    rec["status"] = "missing_field"; changelog.append(rec); continue
                texts = re.findall(r"<text[^>]*>([^<]*)</text>", span_before)
                count = sum(t.count(find) for t in texts)
                ec = op.get("expected_counts")
                if ec is not None:
                    allowed = {int(ec)} if isinstance(ec, (int, float)) else {
                        int(x) for x in ec}
                    if count not in allowed:
                        rec["status"] = "stale_op"
                        rec["msg"] = (f"{count} occurrence(s) of {find!r}; "
                                      f"expected one of {sorted(allowed)}")
                        changelog.append(rec); continue
                if count == 0:
                    rec["status"] = "not_found"; changelog.append(rec); continue
                rec["before"] = {"find": find, "count": count}
                replace = str(op.get("replace", ""))
                swap = op.get("swap_with")
                parts = re.split(r"(<text[^>]*>[^<]*</text>)", span_before)
                out = []
                for p in parts:
                    if p.startswith("<text") and p.endswith("</text>"):
                        if swap is not None:
                            sentinel = "\x00swap\x00"
                            while sentinel in p:
                                sentinel += "\x00"
                            p = (p.replace(find, sentinel)
                                 .replace(str(swap), find)
                                 .replace(sentinel, replace))
                        else:
                            p = p.replace(find, replace)
                    out.append(p)
                new_span = "".join(out)
                rec["after"] = {"replace": replace, "swap_with": swap,
                                "count": count}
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
            rec["snippet_after"] = _snip(new_span)
            if not _postcondition_ok(rec, kind, op, new_span):
                rec["status"] = "postcondition_failed"
                rec["msg"] = "set-then-read-back verification failed"
        changelog.append(rec)
    structural = [op for op in ops if op.get("op") in ("group", "add_node")]
    if structural:
        try:
            text, srecs = _apply_structural_bytelevel(text, structural)
            changelog.extend(srecs)
        except Exception as exc:
            # honest fallback: ElementTree re-serialization, flagged as such
            try:
                root = parse_svg(text)
                text = _apply_structural(root, structural, changelog)
                for op in structural:
                    if not any(r.get("op") == op.get("op")
                               and r.get("id") == op.get("id") for r in changelog):
                        changelog.append({
                            "op": op.get("op"), "id": op.get("id"),
                            "before": None, "after": None,
                            "status": "structural_fallback",
                            "msg": "byte-level span cut failed; "
                                   "document re-serialized"})
            except Exception:
                for op in structural:
                    changelog.append({"op": op.get("op"), "id": op.get("id"),
                                      "status": "structural_failed",
                                      "msg": str(exc)[:120]})
    return text, changelog


def _postcondition_ok(rec, kind, op, new_span):
    """Read-back the patched span and verify the intended change is present."""
    if kind in ("set_label", "set_text"):
        label = str(op.get("label", op.get("text", "")))
        return _esc(label) in new_span
    if kind == "move":
        return "transform=" in new_span
    if kind == "recolor":
        ok = True
        if "fill" in op:
            ok = ok and f'fill="{op["fill"]}"' in new_span
        if "stroke" in op:
            ok = ok and f'stroke="{op["stroke"]}"' in new_span
        return ok
    if kind == "set_attribute":
        attr = op.get("attr", op.get("name", ""))
        return f'{attr}="{_esc(str(op.get("value")))}"' in new_span
    if kind == "set_style":
        style = op.get("style", op.get("props", {}))
        if isinstance(style, dict):
            style = ";".join(f"{k}:{v}" for k, v in style.items())
        return f'style="{_esc(str(style))}"' in new_span
    if kind == "set_edge":
        # either the data-type tag or the marker change must be present
        new_type = str(op.get("type", ""))
        marker = _MARKER_MAP.get(new_type, "")
        has_type = f'data-type="{_esc(new_type)}"' in new_span
        has_marker = marker == "" or f'marker-end="{marker}"' in new_span
        return has_type and has_marker
    if kind == "replace_text":
        return str(op.get("replace", "")) in new_span
    if kind == "remove":
        return new_span == ""
    return True


def _apply_structural_bytelevel(text, ops):
    """group/add_node as span-level cut-and-wrap (no re-serialization).

    Untouched elements stay byte-identical. Raises ValueError when the
    required spans cannot be located (caller falls back to ElementTree).
    """
    records = []
    spans = _element_spans(text)
    for op in ops:
        kind = op.get("op")
        rec = {"op": kind, "id": op.get("id"), "before": None, "after": None,
               "status": "ok"}
        if kind == "add_node" and op.get("id"):
            nid = str(op["id"])
            if any(c in spans for c in (f"node-{nid}", nid)):
                rec["status"] = "ambiguous"
                rec["msg"] = f"id {nid} already exists"
                records.append(rec)
                continue
            layer = spans.get("layer-nodes")
            x = _num(op.get("x", 0), 0); y = _num(op.get("y", 0), 0)
            w = _num(op.get("w", 120), 120); h = _num(op.get("h", 40), 40)
            node = _node_span_template(nid, op.get("label", nid), x, y, w, h,
                                       op.get("category", "concept"))
            if layer is None:
                # no layer structure (external SVG): insert before the final
                # </svg> close, preserving everything else byte-identically
                tail = text.rfind("</svg>")
                if tail < 0:
                    raise ValueError("</svg> close tag not found")
                rec["snippet_before"] = _snip(text[tail - 60:tail])
                text = text[:tail] + node + text[tail:]
            else:
                ls, le = layer
                body = text[ls:le]
                tail = body.rfind("</g>")
                if tail < 0:
                    raise ValueError("layer-nodes closing tag not found")
                rec["snippet_before"] = _snip(body[tail - 60:tail])
                text = text[:ls] + body[:tail] + node + body[tail:] + text[le:]
            rec["after"] = {"id": f"node-{nid}"}
            rec["snippet_after"] = _snip(node)
            records.append(rec)
            spans = _element_spans(text)
        elif kind == "group" and op.get("ids"):
            gid = str(op.get("group_id", "g1"))
            layer = spans.get("layer-nodes")
            members = []
            missing = []
            for eid in op["ids"]:
                target = None
                for cand in (str(eid), f"node-{eid}", f"edge-{eid}"):
                    if cand in spans:
                        target = cand
                        break
                if target is None:
                    missing.append(str(eid))
                    continue
                s, e = spans[target]
                if layer is not None and not (layer[0] < s and e < layer[1]):
                    missing.append(f"{str(eid)}(not in layer)")
                    continue
                members.append((target, s, e))
            if missing:
                rec["status"] = "not_found"
                rec["msg"] = "member ids missing/outside layer: " + ", ".join(missing)
                records.append(rec)
                continue
            if len(members) < len(op["ids"]):
                rec["status"] = "not_found"
                rec["msg"] = "some member ids not found"
                records.append(rec)
                continue
            first_pos = min(m[1] for m in members)
            # cut members out (reverse order keeps offsets valid)
            new_text = text
            for target, s, e in sorted(members, key=lambda x: -x[1]):
                new_text = new_text[:s] + new_text[e:]
            group_body = (f'<g id="{gid}" data-role="group">'
                          + "".join(text[s:e] for _, s, e in members) + "</g>")
            if layer is not None:
                spans2 = _element_spans(new_text)
                layer2 = spans2.get("layer-nodes")
                if layer2 is None:
                    raise ValueError("layer-nodes lost after cut")
                ls2, le2 = layer2
                body = new_text[ls2:le2]
                gt = body.find(">")
                text = (new_text[:ls2] + body[:gt + 1] + group_body
                        + body[gt + 1:] + new_text[le2:])
            else:
                # in-place wrap: group takes the first member's original slot
                text = new_text[:first_pos] + group_body + new_text[first_pos:]
            rec["before"] = {"ids": [m[0] for m in members]}
            rec["after"] = {"group_id": gid, "ids": [m[0] for m in members]}
            rec["snippet_before"] = _snip("; ".join(m[0] for m in members))
            rec["snippet_after"] = _snip(group_body)
            records.append(rec)
            spans = _element_spans(text)
        else:
            rec["status"] = "missing_field"
            records.append(rec)
    return text, records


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


def preservation_proof(before_text, after_text, changed_ids, allowed_ids=None):
    """Prove untouched elements are byte-identical after a patch edit.

    ``allowed_ids`` names elements permitted to change beyond ``changed_ids``
    (e.g. the structural containers of grouped members, the new group id).
    """
    before = _element_spans(before_text)
    after = _element_spans(after_text)

    def _bare(eid):
        for p in ("node-", "edge-"):
            if eid.startswith(p):
                return eid[len(p):]
        return eid

    changed_bare = set(changed_ids)
    allowed = set(allowed_ids or [])
    report = {"preserved": [], "violated": [], "missing_after": [],
              "changed": sorted(changed_bare)}
    for eid in sorted(before):
        if eid.startswith("layer-") or eid.startswith("data-"):
            continue  # structural containers: covered by their children
        if eid in allowed or _bare(eid) in allowed:
            continue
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
