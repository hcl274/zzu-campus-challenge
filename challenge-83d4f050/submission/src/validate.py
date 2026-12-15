"""Automated quality checks for a biological mechanism diagram.

Checks return a flat list of issues with level (error/warning/info), a stable
code, a message and a hint. The runner folds them into result.json so a
reviewer can independently reproduce every flag.

Biology-specific checks on top of generic geometry:
  * entity category is in the taxonomy,
  * compartment references resolve and are used consistently,
  * every relation type is a known mechanism verb,
  * undirected relations do not assert a direction,
  * legend (auto-generated) covers every used category and relation type.
"""

import json
import re

from layout import estimate_text_size, wrap_label
from model import ENTITY_CATEGORIES, RELATION_TYPES, ARROW_TYPES
from extract import canonical_number, squash, squash_loose
from svg import route_edge, hits_boxes


def _bbox_overlap(a, b, pad=0):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw + pad <= bx or bx + bw + pad <= ax or
                ay + ah + pad <= by or by + bh + pad <= ay)


def _seg_seg_cross(p1, p2, p3, p4):
    def ccw(a, b, c):
        return (c[1] - a[1]) * (b[0] - a[0]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2 = ccw(p3, p4, p1), ccw(p3, p4, p2)
    d3, d4 = ccw(p1, p2, p3), ccw(p1, p2, p4)
    return ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and \
           ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0))


def check_diagram(entities, relations, positions, canvas, style=None, compartments=None,
                   data_encoding=None):
    style = style or {}
    issues = []
    ids = [e["id"] for e in entities]
    by_id = {e["id"]: e for e in entities}
    comp_ids = {c["id"] for c in (compartments or [])}

    # 1. node overlap
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            if ids[i] in positions and ids[j] in positions and \
                    _bbox_overlap(positions[ids[i]], positions[ids[j]], 2):
                issues.append({"level": "warning", "code": "node_overlap",
                               "msg": f"nodes {ids[i]} and {ids[j]} overlap",
                               "hint": "move one node or increase spacing"})
    # 2. text overflow (compare the wrapped line width to the box)
    fs = float(style.get("font_size", 12))
    max_w = float(style.get("max_node_w", 210))
    for e in entities:
        if e["id"] in positions:
            x, y, w, h = positions[e["id"]]
            lines = wrap_label(e["label"], fs, max_w)
            tw = max((estimate_text_size(ln, fs)[0] for ln in lines), default=0)
            if tw > w - 4:
                issues.append({"level": "warning", "code": "text_overflow",
                               "msg": f"wrapped label of {e['id']} ({e['label']}) overflows its box",
                               "hint": "shorten label or widen node"})
    # 3. self-loop / canvas bounds
    W, H = canvas.get("width", 0), canvas.get("height", 0)
    for r in relations:
        if r["source"] == r["target"]:
            issues.append({"level": "warning", "code": "self_loop",
                           "msg": f"relation {r['id']} is a self-loop on {r['source']}"})
    for eid, pos in positions.items():
        x, y, w, h = pos
        if x < -1 or y < -1 or x + w > W + 1 or y + h > H + 1:
            issues.append({"level": "warning", "code": "out_of_canvas",
                           "msg": f"node {eid} partially outside canvas"})
    # 4. source coverage
    for e in entities:
        if not e.get("sources"):
            issues.append({"level": "warning", "code": "missing_source",
                           "msg": f"entity {e['id']} ({e['label']}) has no source locator"})
    for r in relations:
        if not r.get("sources"):
            issues.append({"level": "warning", "code": "missing_source",
                           "msg": f"relation {r['id']} has no source locator"})
    # 5. units on numeric attributes
    for e in entities:
        for k, v in (e.get("attrs") or {}).items():
            if isinstance(v, dict) and v.get("value") is not None and not v.get("unit"):
                issues.append({"level": "info", "code": "missing_unit",
                               "msg": f"attr '{k}' of {e['id']} has no unit"})
            if isinstance(v, dict) and v.get("value") is not None and not v.get("source"):
                issues.append({"level": "warning", "code": "attr_missing_source",
                               "msg": f"attr '{k}' of {e['id']} has no source locator"})
    # 6. dangling relation endpoints
    for r in relations:
        if r["source"] not in by_id or r["target"] not in by_id:
            issues.append({"level": "error", "code": "dangling_relation",
                           "msg": f"relation {r['id']} references unknown entity"})
    # 7. entity category in taxonomy
    for e in entities:
        if e.get("category", "other") not in ENTITY_CATEGORIES:
            issues.append({"level": "warning", "code": "unknown_category",
                           "msg": f"entity {e['id']} has category '{e.get('category')}' outside the taxonomy",
                           "hint": "use gene/protein/protein_complex/molecule/cell/process/phenotype/compartment/other"})
    # 8. relation type known
    for r in relations:
        if r["type"] not in RELATION_TYPES:
            issues.append({"level": "error", "code": "unknown_relation_type",
                           "msg": f"relation {r['id']} has unknown type '{r['type']}'"})
        if not r.get("directed") and r["type"] not in ("binds", "interacts", "associates"):
            issues.append({"level": "warning", "code": "undirected_unexpected",
                           "msg": f"relation {r['id']} type '{r['type']}' rendered undirected"})
    # 9. compartment references
    for e in entities:
        cid = e.get("compartment")
        if cid and comp_ids and cid not in comp_ids:
            issues.append({"level": "error", "code": "compartment_unknown",
                           "msg": f"entity {e['id']} references undefined compartment '{cid}'"})
    if compartments:
        for c in compartments:
            members = [e["id"] for e in entities if e.get("compartment") == c["id"]]
            if not members:
                issues.append({"level": "warning", "code": "compartment_empty",
                               "msg": f"compartment {c['id']} ({c['label']}) has no entities"})
        unassigned = [e["id"] for e in entities if not e.get("compartment")]
        if unassigned:
            issues.append({"level": "info", "code": "no_compartment",
                           "msg": f"{len(unassigned)} entities have no compartment: {unassigned}"})
    # 10. legend consistency: a custom fill/stroke not matching the category
    # palette must be explained, either by a data_encoding channel in the
    # legend or by a legend_note on the entity.
    def _norm_color(v):
        return str(v).strip().lower()

    def _norm_width(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    enc_fills, enc_strokes, enc_widths = set(), set(), set()
    for ch in (data_encoding or []):
        if not isinstance(ch, dict):
            continue
        vals = [(it.get("value") if isinstance(it, dict) else None) for it in (ch.get("items") or [])]
        if ch.get("channel") == "fill":
            enc_fills |= {_norm_color(v) for v in vals}
        elif ch.get("channel") == "stroke":
            enc_strokes |= {_norm_color(v) for v in vals}
        elif ch.get("channel") == "width":
            enc_widths |= {_norm_width(v) for v in vals}
    for e in entities:
        from model import ENTITY_CATEGORIES as CAT
        cat = e.get("category", "other")
        default_fill, default_stroke = CAT.get(cat, CAT["other"])["fill"], CAT.get(cat, CAT["other"])["stroke"]
        st = e.get("style") or {}
        note = st.get("legend_note")
        if st.get("fill") and _norm_color(st["fill"]) != _norm_color(default_fill) \
                and _norm_color(st["fill"]) not in enc_fills and not note:
            issues.append({"level": "warning", "code": "legend_mismatch",
                           "msg": f"entity {e['id']} has custom fill that the legend does not explain",
                           "hint": "document the custom color in the legend or use the category palette"})
        if st.get("stroke") and _norm_color(st["stroke"]) != _norm_color(default_stroke) \
                and _norm_color(st["stroke"]) not in enc_strokes and not note:
            issues.append({"level": "warning", "code": "legend_mismatch",
                           "msg": f"entity {e['id']} has custom stroke that the legend does not explain",
                           "hint": "document the custom color in the legend or use the category palette"})
        if st.get("stroke_width") and _norm_width(st["stroke_width"]) not in enc_widths and not note:
            issues.append({"level": "warning", "code": "legend_mismatch",
                           "msg": f"entity {e['id']} has custom stroke width that the legend does not explain",
                           "hint": "document the width mapping in the legend or drop the custom width"})
    # 11. arrow shape sanity (each arrow type is a defined marker)
    for r in relations:
        if r.get("arrow") not in ARROW_TYPES:
            issues.append({"level": "error", "code": "bad_arrow",
                           "msg": f"relation {r['id']} has unknown arrow '{r.get('arrow')}'"})
    # 12. edge through a non-endpoint entity (checks the actual routed path)
    centers = {eid: (x + w / 2, y + h / 2) for eid, (x, y, w, h) in positions.items()}
    for r in relations:
        if r["source"] not in positions or r["target"] not in positions:
            continue
        src, dst = positions[r["source"]], positions[r["target"]]
        obstacles = [pos for eid, pos in positions.items()
                     if eid not in (r["source"], r["target"])]
        _, pts, _ = route_edge(src, dst, obstacles)
        for eid, pos in positions.items():
            if eid in (r["source"], r["target"]):
                continue
            if hits_boxes(pts, [pos], pad=1):
                issues.append({"level": "warning", "code": "edge_through_entity",
                               "msg": f"edge {r['id']} passes through entity {eid}",
                               "hint": "route the edge around the box or move the node"})
                break
    # 13. edges crossing each other (excluding shared endpoints)
    rels = [r for r in relations if r["source"] in centers and r["target"] in centers]
    for i in range(len(rels)):
        for j in range(i + 1, len(rels)):
            a, b = rels[i], rels[j]
            if len({a["source"], a["target"], b["source"], b["target"]}) < 4:
                continue
            if _seg_seg_cross(centers[a["source"]], centers[a["target"]],
                              centers[b["source"]], centers[b["target"]]):
                issues.append({"level": "info", "code": "edges_cross",
                               "msg": f"edges {a['id']} and {b['id']} cross"})
    # 14. over-density: node area / canvas area (readability gate)
    canvas_area = float(canvas.get("width", 1)) * float(canvas.get("height", 1))
    if canvas_area > 0 and positions:
        node_area = sum(float(p[2]) * float(p[3]) for p in positions.values())
        density = node_area / canvas_area
        if density > 0.35:
            issues.append({"level": "warning", "code": "over_dense",
                           "msg": f"node area covers {density:.0%} of the canvas",
                           "hint": "enlarge the canvas, shrink nodes, or split the figure"})
        elif density > 0.22:
            issues.append({"level": "info", "code": "density_note",
                           "msg": f"node area covers {density:.0%} of the canvas"})
    return issues


def check_svg(path, relaxed=False):
    """Validate an SVG file: editable text, layers, no raster smuggling.

    relaxed=True validates a GIVEN draft in edit mode: only well-formedness
    and editability basics — a foreign draft is not expected to follow this
    Skill's layer/provenance conventions.
    """
    issues = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        return [{"level": "error", "code": "svg_unreadable", "msg": str(e)}]
    if "<svg" not in text:
        issues.append({"level": "error", "code": "not_svg", "msg": "file has no <svg> element"})
    if "<text" not in text:
        issues.append({"level": "error", "code": "no_text", "msg": "SVG has no <text> (labels not selectable)"})
    if not relaxed:
        for layer in ("layer-nodes", "layer-edges", "layer-legend"):
            if f'id="{layer}"' not in text:
                issues.append({"level": "warning", "code": "missing_layer",
                               "msg": f"SVG missing layer '{layer}'"})
        if "data-entity-id" not in text:
            issues.append({"level": "warning", "code": "no_provenance_attrs",
                           "msg": "SVG nodes lack data-entity-id provenance attributes"})
    if re.search(r"<image[^>]*href=\"data:", text):
        issues.append({"level": "error", "code": "raster_embedded",
                       "msg": "SVG embeds a base64 raster image instead of vector/text objects"})
    # dangling marker references
    defined = set(re.findall(r'id="([a-zA-Z_][\w-]*)"', text))
    used = set()
    for m in re.findall(r'marker-end="url\(#([\w-]+)\)"', text):
        used.add(m)
    for u in used:
        if u not in defined:
            issues.append({"level": "error", "code": "dangling_marker",
                           "msg": f"marker reference '#{u}' has no <marker> definition"})
    return issues


def summarize(issues):
    return {"total": len(issues),
            "errors": sum(1 for i in issues if i["level"] == "error"),
            "warnings": sum(1 for i in issues if i["level"] == "warning"),
            "info": sum(1 for i in issues if i["level"] == "info")}


def _quote_anchored(quote, hay, hay_loose=None):
    """True if the quote (allowing ellipses) occurs verbatim, in order.

    ``...``/``…``/``[…]`` act as separators: each fragment must be a substring
    of the material in sequence.  Greek letters are additionally matched via
    their Latin transliteration (NF-κB == NF-kB) when ``hay_loose`` is given.
    """
    fragments = [f for f in (squash(p) for p in re.split(r"\.\.\.|…|\[…\]|\[\.\.\.\]", quote)) if f]
    if not fragments:
        return True
    loose_fragments = [f for f in (squash_loose(p) for p in re.split(r"\.\.\.|…|\[…\]|\[\.\.\.\]", quote)) if f]
    hays = [hay]
    if hay_loose:
        hays.append(hay_loose)
        fragments = loose_fragments
    for h in hays:
        pos, ok = 0, True
        for f in fragments:
            idx = h.find(f, pos)
            if idx < 0 and len(f) > 120:
                # long fragment: allow head+tail anchoring
                if h.find(f[:60], pos) >= 0 and h.find(f[-60:], pos) >= 0:
                    continue
            if idx < 0:
                ok = False
                break
            pos = idx + len(f)
        if ok:
            return True
    return False


def check_sources(entities, relations, material_index=None):
    """Gate every element on a non-placeholder source, and check verbatim quotes
    actually occur in the material text (when available)."""
    issues = []
    midx = material_index or {}
    hay = midx.get("squashed", "")
    hay_loose = midx.get("squashed_loose", "")
    has_material = midx.get("n_chars", 0) > 0
    for kind, objs in (("entity", entities), ("relation", relations)):
        for o in objs:
            oid = o["id"]
            srcs = o.get("sources") or []
            if not srcs:
                issues.append({"level": "error", "code": "unsourced",
                               "msg": f"{kind} {oid} has no source locator or quote"})
                continue
            for s in srcs:
                if isinstance(s, str):
                    continue  # bare locator string; cannot verify further
                loc = str(s.get("locator") or s.get("loc") or s.get("page") or "").strip()
                quote = str(s.get("quote") or s.get("text") or "").strip()
                if not loc and not quote:
                    issues.append({"level": "error", "code": "unsourced",
                                   "msg": f"{kind} {oid} has an empty source entry"})
                    continue
                if quote and quote.upper() in ("UNSPECIFIED", "NOT IN MATERIALS",
                                               "N/A", "NA", "UNKNOWN"):
                    issues.append({"level": "error", "code": "unsourced",
                                   "msg": f"{kind} {oid} source is a placeholder ('{quote}')"})
                    continue
                if quote and has_material and not _quote_anchored(quote, hay, hay_loose):
                    issues.append({"level": "warning", "code": "quote_not_found",
                                   "msg": f"{kind} {oid} verbatim quote not found in materials",
                                   "hint": "quote the source text exactly (short span) or fix the paraphrase"})
    return issues


# ---------------------------------------------------------------------------
# Biology-specific gates (iteration 4): membrane placement, WCAG contrast,
# legend language coverage.
# ---------------------------------------------------------------------------
def _hex_lum(hex_color):
    """WCAG relative luminance of a '#RRGGBB' color."""
    try:
        h = hex_color.lstrip("#")
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except (ValueError, AttributeError):
        return None
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _contrast(h1, h2):
    l1, l2 = _hex_lum(h1), _hex_lum(h2)
    if l1 is None or l2 is None:
        return None
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def check_biology(entities, relations, compartments=None, style=None):
    """Membrane placement, WCAG contrast and legend-language gates."""
    from model import ENTITY_CATEGORIES, MEMBRANE_CATEGORIES
    issues = []
    comp_by_id = {c["id"]: c for c in (compartments or [])}
    # membrane-role entities must sit on a membrane compartment — but only
    # when the figure actually has one; a material without spatial statements
    # must not be punished (info instead of error).
    has_membrane = any((c.get("style") or {}).get("shape") == "membrane"
                       for c in comp_by_id.values())
    for e in entities:
        if e.get("category") in MEMBRANE_CATEGORIES:
            c = comp_by_id.get(e.get("compartment") or "")
            shape = ((c or {}).get("style") or {}).get("shape")
            if not c or shape != "membrane":
                if has_membrane:
                    issues.append({"level": "error", "code": "receptor_off_membrane",
                                   "msg": f"entity {e['id']} ({e['label']}, category {e['category']}) must sit on the membrane compartment",
                                   "hint": "assign it to the membrane compartment (style.shape='membrane')"})
                else:
                    issues.append({"level": "info", "code": "membrane_not_stated",
                                   "msg": f"entity {e['id']} ({e['label']}) is a membrane-role entity but the source states no membrane compartment",
                                   "hint": "add a membrane compartment if the source locates it there"})
    # WCAG AA: label text on a custom node fill must keep >= 4.5:1 contrast
    text_color = "#111111"
    for e in entities:
        cat = e.get("category", "other")
        recipe = ENTITY_CATEGORIES.get(cat, ENTITY_CATEGORIES["other"])
        fill = (e.get("style") or {}).get("fill") or recipe["fill"]
        ratio = _contrast(fill, text_color)
        if ratio is not None and ratio < 4.5:
            issues.append({"level": "warning", "code": "wcag_low_contrast",
                           "msg": f"entity {e['id']} label contrast on fill {fill} is {ratio:.2f}:1 (< 4.5:1 WCAG AA)",
                           "hint": "use a lighter fill or switch the label to white"})
    # legend language coverage: every used relation confidence tier and every
    # used custom visual channel must appear in the legend (checked by the
    # runner against the derived legend; here we flag un-legendable combos).
    conf_used = {r.get("confidence") for r in relations if r.get("confidence") and r.get("confidence") != "high"}
    for r in relations:
        if r.get("confidence") in ("putative", "unknown"):
            issues.append({"level": "info", "code": "putative_edge",
                           "msg": f"relation {r['id']} marked {r.get('confidence')}; rendered dashed grey in the legend's evidence tier"})
    return issues


def check_numbers(entities, material_index=None):
    """Every numeric attribute must trace to a number present in the material."""
    issues = []
    midx = material_index or {}
    nums = midx.get("numbers") or set()
    if midx.get("n_chars", 0) == 0:
        return issues  # no material text: cannot trace numbers
    for e in entities:
        for k, v in (e.get("attrs") or {}).items():
            if not isinstance(v, dict) or v.get("value") is None:
                continue
            key = canonical_number(v.get("value"))
            if key is not None and key not in nums:
                derived = bool(v.get("derived") or v.get("computed"))
                issues.append({"level": "info" if derived else "error",
                               "code": "number_not_in_materials",
                               "msg": f"attr '{k}' of {e['id']} value {v['value']!r} not found in materials"
                               + (" (derived value recorded for review)" if derived else "")})
    return issues
