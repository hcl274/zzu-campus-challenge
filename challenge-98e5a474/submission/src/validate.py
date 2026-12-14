"""Automated quality checks for the diagram, the SVG, and the exports.

Checks return a flat list of issues, each with a level (error/warning/info),
a stable code, a message and a hint.  The runner folds these into result.json
so a reviewer can independently reproduce every flag.
"""

import json
import re

from layout import estimate_text_size


def _num(v, default):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float(default)


def _bbox_overlap(a, b, pad=0):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw + pad <= bx or bx + bw + pad <= ax or
                ay + ah + pad <= by or by + bh + pad <= ay)


def check_diagram(entities, relations, positions, canvas, style=None):
    style = style or {}
    issues = []
    ids = [e["id"] for e in entities]
    by_id = {e["id"]: e for e in entities}

    # 1. node overlap
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            if ids[i] in positions and ids[j] in positions and _bbox_overlap(positions[ids[i]], positions[ids[j]], 2):
                issues.append({"level": "warning", "code": "node_overlap",
                               "msg": f"nodes {ids[i]} and {ids[j]} overlap",
                               "hint": "move one node or increase spacing"})
    # 2. text overflow
    fs = _num(style.get("font_size", 12), 12)
    for e in entities:
        if e["id"] in positions:
            x, y, w, h = positions[e["id"]]
            tw, _ = estimate_text_size(e["label"], fs)
            if tw > w - 4:
                issues.append({"level": "warning", "code": "text_overflow",
                               "msg": f"label of {e['id']} ({e['label']}) overflows its box",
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
    # 6. dangling relation endpoints
    for r in relations:
        if r["source"] not in by_id or r["target"] not in by_id:
            issues.append({"level": "error", "code": "dangling_relation",
                           "msg": f"relation {r['id']} references unknown entity"})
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
    # raster embedding check: <image ... base64 ...> is the anti-pattern to flag
    if re.search(r"<image[^>]*href=\"data:", text):
        issues.append({"level": "error", "code": "raster_embedded",
                       "msg": "SVG embeds a base64 raster image instead of vector/text objects"})
    if "data-entity-id" not in text:
        issues.append({"level": "warning", "code": "no_provenance_attrs",
                       "msg": "SVG nodes lack data-entity-id provenance attributes"})
    return issues


def summarize(issues):
    return {"total": len(issues),
            "errors": sum(1 for i in issues if i["level"] == "error"),
            "warnings": sum(1 for i in issues if i["level"] == "warning"),
            "advisory": sum(1 for i in issues if i["level"] == "advisory"),
            "info": sum(1 for i in issues if i["level"] == "info")}
