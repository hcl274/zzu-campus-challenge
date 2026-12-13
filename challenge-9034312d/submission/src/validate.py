"""Automated quality checks for apparatus and technical-route diagrams.

Each check returns a flat list of issues with a level, stable code, message
and hint, so a reviewer can reproduce every flag independently.  The runner
folds these into result.json.
"""

import re

from layout import estimate_text_size


def _bbox_overlap(a, b, pad=0):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw + pad <= bx or bx + bw + pad <= ax or
                ay + ah + pad <= by or by + bh + pad <= ay)


def check_diagram(nodes, edges, positions, canvas, style=None, kind="route"):
    style = style or {}
    issues = []
    ids = [n["id"] for n in nodes]
    by_id = {n["id"]: n for n in nodes}

    # 1. node overlap
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            if ids[i] in positions and ids[j] in positions and _bbox_overlap(positions[ids[i]], positions[ids[j]], 2):
                issues.append({"level": "warning", "code": "node_overlap",
                               "msg": f"nodes {ids[i]} and {ids[j]} overlap",
                               "hint": "move one node or increase spacing"})
    # 2. text overflow
    fs = float(style.get("font_size", 12))
    for n in nodes:
        if n["id"] in positions:
            x, y, w, h = positions[n["id"]]
            tw, _ = estimate_text_size(n["label"], fs)
            if tw > w - 4:
                issues.append({"level": "warning", "code": "text_overflow",
                               "msg": f"label of {n['id']} ({n['label']}) overflows its box",
                               "hint": "shorten label or widen node"})
    # 3. canvas bounds
    W, H = canvas.get("width", 0), canvas.get("height", 0)
    for nid, pos in positions.items():
        x, y, w, h = pos
        if x < -1 or y < -1 or x + w > W + 1 or y + h > H + 1:
            issues.append({"level": "warning", "code": "out_of_canvas",
                           "msg": f"node {nid} partially outside canvas"})
    # 4. self-loop
    for e in edges:
        if e["source"] == e["target"]:
            issues.append({"level": "warning", "code": "self_loop",
                           "msg": f"edge {e['id']} is a self-loop on {e['source']}"})
    # 5. source coverage
    for n in nodes:
        if not n.get("sources"):
            issues.append({"level": "warning", "code": "missing_source",
                           "msg": f"node {n['id']} ({n['label']}) has no source locator"})
    for e in edges:
        if not e.get("sources"):
            issues.append({"level": "warning", "code": "missing_source",
                           "msg": f"edge {e['id']} has no source locator"})
    # 6. units on numeric attributes
    for n in nodes:
        for k, v in (n.get("attrs") or {}).items():
            if isinstance(v, dict) and v.get("value") is not None and not v.get("unit"):
                issues.append({"level": "info", "code": "missing_unit",
                               "msg": f"attr '{k}' of {n['id']} has no unit"})
    # 7. dangling endpoints
    for e in edges:
        if e["source"] not in by_id or e["target"] not in by_id:
            issues.append({"level": "error", "code": "dangling_edge",
                           "msg": f"edge {e['id']} references unknown node"})
    # 8. apparatus: port consistency
    if kind == "apparatus":
        for e in edges:
            if e.get("from_port"):
                sn = by_id.get(e["source"])
                if sn and e["from_port"] not in {p["id"] for p in sn.get("ports", [])}:
                    issues.append({"level": "error", "code": "port_mismatch",
                                   "msg": f"edge {e['id']} from_port {e['from_port']} not on {e['source']}"})
            if e.get("to_port"):
                tn = by_id.get(e["target"])
                if tn and e["to_port"] not in {p["id"] for p in tn.get("ports", [])}:
                    issues.append({"level": "error", "code": "port_mismatch",
                                   "msg": f"edge {e['id']} to_port {e['to_port']} not on {e['target']}"})
        # every material/energy/signal connection should ideally be anchored to ports
        for e in edges:
            if e["type"] in ("material", "energy", "signal", "mechanical") and not (e.get("from_port") and e.get("to_port")):
                issues.append({"level": "info", "code": "unportled_connection",
                               "msg": f"connection {e['id']} ({e['source']}->{e['target']}) not anchored to ports"})
        # port direction sanity: an edge must not leave an "in" port or enter an "out" port
        for e in edges:
            sn = by_id.get(e["source"]); tn = by_id.get(e["target"])
            if e.get("from_port") and sn:
                p = next((x for x in sn.get("ports", []) if x["id"] == e["from_port"]), None)
                if p and p.get("direction") == "in":
                    issues.append({"level": "warning", "code": "port_direction",
                                   "msg": f"edge {e['id']} leaves 'in' port {e['from_port']} of {e['source']}"})
            if e.get("to_port") and tn:
                p = next((x for x in tn.get("ports", []) if x["id"] == e["to_port"]), None)
                if p and p.get("direction") == "out":
                    issues.append({"level": "warning", "code": "port_direction",
                                   "msg": f"edge {e['id']} enters 'out' port {e['to_port']} of {e['target']}"})
        # quantities stated but not expanded
        for n in nodes:
            if (n.get("qty") or 1) > 1:
                issues.append({"level": "info", "code": "quantity_noted",
                               "msg": f"node {n['id']} ({n['label']}) qty={n['qty']} drawn as one symbol"})
    # 9. route: branch/merge/feedback sanity
    if kind in ("route", "flow"):
        branch_src = {e["source"] for e in edges if e["type"] == "branch"}
        merge_dst = {e["target"] for e in edges if e["type"] == "merge"}
        for e in edges:
            if e["type"] == "feedback":
                # feedback should go to an earlier node (by layer inference is not available here)
                pass
        for nid in branch_src - merge_dst:
            issues.append({"level": "info", "code": "unmerged_branch",
                           "msg": f"branch from {nid} has no corresponding merge"})
    # 10. isolated nodes
    linked = set()
    for e in edges:
        linked.add(e["source"]); linked.add(e["target"])
    for n in nodes:
        if n["id"] not in linked:
            issues.append({"level": "warning", "code": "isolated_node",
                           "msg": f"node {n['id']} ({n['label']}) is isolated"})
    return issues


def check_svg(path, kind=None):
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
    layers = ("layer-grid", "layer-axes", "layer-series", "layer-labels", "layer-legend") \
        if kind == "chart" else ("layer-nodes", "layer-edges", "layer-legend")
    for layer in layers:
        if f'id="{layer}"' not in text:
            issues.append({"level": "warning", "code": "missing_layer",
                           "msg": f"SVG missing layer '{layer}'"})
    if re.search(r"<image[^>]*href=\"data:", text):
        issues.append({"level": "error", "code": "raster_embedded",
                       "msg": "SVG embeds a base64 raster image instead of vector/text objects"})
    if "data-entity-id" not in text and "data-series-id" not in text:
        issues.append({"level": "warning", "code": "no_provenance_attrs",
                       "msg": "SVG objects lack data-entity-id/data-series-id provenance attributes"})
    return issues


def summarize(issues):
    return {"total": len(issues),
            "errors": sum(1 for i in issues if i["level"] == "error"),
            "warnings": sum(1 for i in issues if i["level"] == "warning"),
            "info": sum(1 for i in issues if i["level"] == "info")}
