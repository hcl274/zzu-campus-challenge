"""Deterministic automatic layout for diagram entities.

Three layout families are supported and chosen from the relations present:
  flow      - layered left-to-right layout for directed process/causal graphs
  hierarchy - top-down tree for contains/part_of structural graphs
  concept   - hub-and-spoke / grid for undirected concept maps

The layout returns plain geometry (x, y, width, height) and a canvas size so
the SVG stage only has to *draw*; all overlap/spacing rules live here.
"""

import math
from collections import defaultdict

from model import STYLE_DEFAULT


def estimate_text_size(label, font_size):
    """Approximate rendered text size in px (CJK ~1em wide, Latin ~0.55em)."""
    label = "" if label is None else str(label)
    if not label:
        return 0, font_size
    w = 0.0
    for ch in label:
        o = ord(ch)
        if o >= 0x2E80:          # CJK / full-width
            w += font_size * 1.02
        else:
            w += font_size * 0.56
    return w, font_size * 1.35


def _node_size(entity, style):
    fs = float(entity.get("style", {}).get("font_size") or style.get("font_size", 12))
    tw, th = estimate_text_size(entity["label"], fs)
    w = max(style.get("min_node_w", 72), tw + style.get("node_h_pad", 14))
    h = max(style.get("min_node_h", 34), th + style.get("node_v_pad", 9))
    return w, h


def _layout_edges(relations):
    """Return relations to use for layering (directed, non-spatial)."""
    out = []
    for r in relations:
        if r["type"] in ("precedes", "causes", "activates", "inhibits", "regulates",
                         "follows", "contains", "part_of"):
            out.append(r)
    return out


def _flow_layout(entities, relations, style):
    """Layered left-to-right; cycles broken and reported."""
    ids = {e["id"] for e in entities}
    by_id = {e["id"]: e for e in entities}
    edges = _layout_edges(relations)
    adj = defaultdict(list)
    indeg = defaultdict(int)
    for e in ids:
        indeg[e] = 0
    for r in edges:
        if r["source"] in ids and r["target"] in ids:
            adj[r["source"]].append(r["target"])
            indeg[r["target"]] += 1
    # Kahn topological layers (longest path)
    layer = {e: 0 for e in ids}
    from collections import deque
    q = deque([e for e in ids if indeg[e] == 0])
    seen = set()
    while q:
        u = q.popleft()
        seen.add(u)
        for v in adj[u]:
            indeg[v] -= 1
            layer[v] = max(layer[v], layer[u] + 1)
            if indeg[v] == 0:
                q.append(v)
    cycle_warn = [e for e in ids if e not in seen]
    if cycle_warn:
        # push cyclic nodes into a synthetic last layer, keep deterministic
        maxl = max(layer.values()) + 1 if layer else 0
        for e in cycle_warn:
            layer[e] = maxl
    columns = defaultdict(list)
    for e in ids:
        columns[layer[e]].append(e)
    order = {e: i for i, e in enumerate(e["id"] for e in entities)}  # preserve input order within layer
    positions = {}
    gx = style.get("grid_x", 150)
    gy = style.get("grid_y", 90)
    margin = style.get("canvas_margin", 40)
    max_layer_h = 0
    for lvl in sorted(columns):
        col = sorted(columns[lvl], key=lambda e: order.get(e, 0))
        x = margin + lvl * gx
        y = margin
        for e in col:
            w, h = _node_size(by_id[e], style)
            positions[e] = (x, y, w, h)
            y += h + style.get("node_v_gap", 34)
        max_layer_h = max(max_layer_h, y)
    width = margin * 2 + (max(columns) if columns else 0) * gx + style.get("min_node_w", 72)
    height = max_layer_h + margin
    return positions, width, height, cycle_warn


def _hierarchy_layout(entities, relations, style):
    """Top-down tree from contains / part_of edges."""
    ids = [e["id"] for e in entities]
    by_id = {e["id"]: e for e in entities}
    children = defaultdict(list)
    for r in relations:
        if r["type"] == "contains" and r["source"] in by_id and r["target"] in by_id:
            children[r["source"]].append(r["target"])
        elif r["type"] == "part_of" and r["source"] in by_id and r["target"] in by_id:
            children[r["target"]].append(r["source"])
    child_of = {}
    for p, cs in children.items():
        for c in cs:
            child_of[c] = p
    roots = [e for e in ids if e not in child_of]
    if not roots:
        roots = ids[:1]
    gy = style.get("grid_y", 90)
    margin = style.get("canvas_margin", 40)
    hgap = style.get("node_h_gap", 30)
    positions = {}
    subtree_w = {}

    def measure(e):
        w, _ = _node_size(by_id[e], style)
        cw = sum(measure(c) for c in children[e]) + hgap * max(0, len(children[e]) - 1)
        subtree_w[e] = max(w, cw)
        return subtree_w[e]

    def place(e, x, depth):
        w, h = _node_size(by_id[e], style)
        positions[e] = (x + (subtree_w[e] - w) / 2, margin + depth * gy, w, h)
        cx = x
        for c in children[e]:
            place(c, cx, depth + 1)
            cx += subtree_w[c] + hgap

    total = sum(measure(r) for r in roots) + hgap * max(0, len(roots) - 1)
    cx = margin
    maxdepth = [0]

    def depth_of(e, d=0):
        maxdepth[0] = max(maxdepth[0], d)
        for c in children[e]:
            depth_of(c, d + 1)
    for r in roots:
        depth_of(r)
    for r in roots:
        place(r, cx, 0)
        cx += subtree_w[r] + hgap
    width = max(margin * 2, total + margin * 2)
    height = margin * 2 + (maxdepth[0] + 1) * gy
    # any entity not placed (disconnected) -> append in a row
    unplaced = [e for e in ids if e not in positions]
    if unplaced:
        x = margin
        y = height
        for e in unplaced:
            w, h = _node_size(by_id[e], style)
            positions[e] = (x, y, w, h)
            x += w + hgap
            if x > width - margin:
                x = margin; y += gy
        height = y + gy
    return positions, width, height, []


def _concept_layout(entities, relations, style):
    """Hub-and-spoke when a clear hub exists, else grid."""
    ids = [e["id"] for e in entities]
    by_id = {e["id"]: e for e in entities}
    deg = defaultdict(int)
    for r in relations:
        if r["source"] in by_id: deg[r["source"]] += 1
        if r["target"] in by_id: deg[r["target"]] += 1
    margin = style.get("canvas_margin", 40)
    positions = {}
    hub = None
    if ids:
        hub = max(ids, key=lambda e: deg.get(e, 0)) if deg else None
    if hub and len(ids) > 1 and deg.get(hub, 0) >= 2:
        cx = 340; cy = 300
        w, h = _node_size(by_id[hub], style)
        positions[hub] = (cx - w / 2, cy - h / 2, w, h)
        others = [e for e in ids if e != hub]
        n = len(others)
        radius = 260
        for i, e in enumerate(others):
            ang = 2 * math.pi * i / n - math.pi / 2
            ww, hh = _node_size(by_id[e], style)
            x = cx + radius * math.cos(ang) - ww / 2
            y = cy + radius * math.sin(ang) - hh / 2
            positions[e] = (x, y, ww, hh)
        width = height = 720
    else:
        # grid
        cols = max(1, int(math.ceil(math.sqrt(len(ids))))) if ids else 1
        gx = style.get("grid_x", 150); gy = style.get("grid_y", 90)
        for i, e in enumerate(ids):
            w, h = _node_size(by_id[e], style)
            positions[e] = (margin + (i % cols) * gx, margin + (i // cols) * gy, w, h)
        width = margin * 2 + cols * gx
        height = margin * 2 + math.ceil(len(ids) / cols) * gy
    return positions, width, height, []


def _resolve_overlaps(entities, positions, style, passes=12):
    """Simple repulsion pass to reduce node overlaps (concept/grid cases)."""
    ids = [e["id"] for e in entities]
    by_id = {e["id"]: e for e in entities}
    pad = style.get("node_gap", 18)
    for _ in range(passes):
        moved = False
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, b = ids[i], ids[j]
                ax, ay, aw, ah = positions[a]
                bx, by, bw, bh = positions[b]
                if ax < bx + bw + pad and ax + aw + pad > bx and ay < by + bh + pad and ay + ah + pad > by:
                    # push apart along the axis of least overlap
                    ox = min(ax + aw, bx + bw) - max(ax, bx)
                    oy = min(ay + ah, by + bh) - max(ay, by)
                    if ox < oy:
                        dx = (ox / 2 + pad / 2)
                        if ax <= bx:
                            positions[a] = (ax - dx, ay, aw, ah)
                            positions[b] = (bx + dx, by, bw, bh)
                        else:
                            positions[a] = (ax + dx, ay, aw, ah)
                            positions[b] = (bx - dx, by, bw, bh)
                    else:
                        dy = (oy / 2 + pad / 2)
                        if ay <= by:
                            positions[a] = (ax, ay - dy, aw, ah)
                            positions[b] = (bx, by + dy, bw, bh)
                        else:
                            positions[a] = (ax, ay + dy, aw, ah)
                            positions[b] = (bx, by - dy, bw, bh)
                    moved = True
        if not moved:
            break
    # clamp to non-negative
    for e in ids:
        x, y, w, h = positions[e]
        positions[e] = (max(4, x), max(4, y), w, h)
    return positions


def _compartment_layout(entities, relations, compartments, style):
    """Lay members inside their compartments; compartments side by side.

    This is the containment graphic grammar: a compartment is a visible
    container, and its members sit inside it (never drawn as edges).
    """
    by_id = {e["id"]: e for e in entities}
    margin = style.get("canvas_margin", 40)
    pad = style.get("compartment_pad", 28)
    label_h = 20
    comp_gap = 26
    col_w = 0
    rows = []
    for c in compartments:
        members = [m for m in c["members"] if m in by_id]
        # stack members vertically inside the compartment
        y = margin + label_h + pad
        col = 0
        for eid in members:
            w, h = _node_size(by_id[eid], style)
            rows.append((eid, w, h))
            col = max(col, w)
            y += h + style.get("node_v_gap", 26)
        c["_col_w"] = col
        c["_h"] = y
    positions = {}
    cx = margin
    cy = margin
    for c in compartments:
        cw = c.get("_col_w", 120) + pad * 2
        # place members
        my = cy + label_h + pad
        for eid in c["members"]:
            if eid not in by_id:
                continue
            w, h = _node_size(by_id[eid], style)
            positions[eid] = (cx + pad + (cw - pad * 2 - w) / 2, my, w, h)
            my += h + style.get("node_v_gap", 26)
        # compartment bbox
        c["_bbox"] = (cx, cy, cw, max(c.get("_h", my) - cy + pad, 80))
        cx += cw + comp_gap
    # free entities (no compartment) appended below
    free = [e for e in entities if e["id"] not in positions]
    if free:
        fx = margin; fy = cy + max([c.get("_h", 0) for c in compartments] or [100]) + 40
        for eid in free:
            w, h = _node_size(by_id[eid], style)
            positions[eid] = (fx, fy, w, h)
            fx += w + 24
    # recompute width/height from bboxes
    max_r = 0; max_b = 0
    for p in positions.values():
        max_r = max(max_r, p[0] + p[2]); max_b = max(max_b, p[1] + p[3])
    for c in compartments:
        if c.get("_bbox"):
            max_r = max(max_r, c["_bbox"][0] + c["_bbox"][2])
            max_b = max(max_b, c["_bbox"][1] + c["_bbox"][3])
    return positions, max_r + margin, max_b + margin, []


def layout_diagram(entities, relations, style=None, layout_type=None, compartments=None):
    """Assign geometry. Returns (entities_with_geometry, canvas, warnings).

    ``compartments`` is an optional list of container dicts; when present it
    drives a compartment-aware layout (containment as containers, not edges).
    """
    style = style or {}
    s = dict(STYLE_DEFAULT); s.update(style)
    if compartments:
        positions, width, height, warns = _compartment_layout(entities, relations, compartments, s)
        layout_type = "compartments"
    elif layout_type is None:
        types = {r["type"] for r in relations}
        if types & {"contains", "part_of"} and len(types) <= 3:
            layout_type = "hierarchy"
        elif types & {"precedes", "causes", "activates", "inhibits", "follows"}:
            layout_type = "flow"
        else:
            layout_type = "concept"
    if not compartments:
        if layout_type == "flow":
            positions, width, height, warns = _flow_layout(entities, relations, s)
        elif layout_type == "hierarchy":
            positions, width, height, warns = _hierarchy_layout(entities, relations, s)
        elif layout_type == "grid":
            positions, width, height, warns = _concept_layout(entities, relations, {**s, "grid_x": s.get("grid_x", 150), "grid_y": s.get("grid_y", 90)})
        else:
            positions, width, height, warns = _concept_layout(entities, relations, s)
    positions = _resolve_overlaps(entities, positions, s)
    _mark_feedback(relations, positions)
    canvas = {
        "width": max(220, int(width) + 40),
        "height": max(140, int(height) + 40),
        "layout_type": layout_type,
    }
    return positions, canvas, warns


def _mark_feedback(relations, positions):
    """Flag a directed edge whose source is visually to the right of (or below)
    its target as a feedback edge -> dashed curved loop when drawn."""
    for r in relations:
        r["feedback"] = False
        if r["type"] in ("causes", "precedes", "activates", "inhibits", "regulates", "follows"):
            s, t = positions.get(r["source"]), positions.get(r["target"])
            if s and t:
                sx, sy = s[0] + s[2] / 2, s[1] + s[3] / 2
                tx, ty = t[0] + t[2] / 2, t[1] + t[3] / 2
                if (sx - tx) > 8:   # source clearly to the right of target
                    r["feedback"] = True
