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


def _bbox_overlap(a, b, pad=0):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw + pad <= bx or bx + bw + pad <= ax or
                ay + ah + pad <= by or by + bh + pad <= ay)


def check_diagram(entities, relations, positions, canvas, style=None, compartments=None):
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
    # 10. legend consistency: a custom fill/stroke not matching the category palette
    for e in entities:
        from model import ENTITY_CATEGORIES as CAT
        cat = e.get("category", "other")
        default_fill, default_stroke = CAT.get(cat, CAT["other"])["fill"], CAT.get(cat, CAT["other"])["stroke"]
        if (e.get("style") or {}).get("fill") and e["style"]["fill"] != default_fill:
            issues.append({"level": "warning", "code": "legend_mismatch",
                           "msg": f"entity {e['id']} has custom fill that the legend does not explain",
                           "hint": "document the custom color in the legend or use the category palette"})
    # 11. arrow shape sanity (each arrow type is a defined marker)
    for r in relations:
        if r.get("arrow") not in ARROW_TYPES:
            issues.append({"level": "error", "code": "bad_arrow",
                           "msg": f"relation {r['id']} has unknown arrow '{r.get('arrow')}'"})
    return issues


def check_svg(path):
    """Validate an SVG file: editable text, layers, no raster smuggling."""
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
    for layer in ("layer-nodes", "layer-edges", "layer-legend"):
        if f'id="{layer}"' not in text:
            issues.append({"level": "warning", "code": "missing_layer",
                           "msg": f"SVG missing layer '{layer}'"})
    if re.search(r"<image[^>]*href=\"data:", text):
        issues.append({"level": "error", "code": "raster_embedded",
                       "msg": "SVG embeds a base64 raster image instead of vector/text objects"})
    if "data-entity-id" not in text:
        issues.append({"level": "warning", "code": "no_provenance_attrs",
                       "msg": "SVG nodes lack data-entity-id provenance attributes"})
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
