"""Deterministic automatic layout for biological mechanism diagrams.

Layout families:
  flow         - layered left-to-right for directed regulation/causality
  hierarchy    - top-down tree for contains / part_of structures
  concept      - hub-and-spoke / grid for undirected networks
  compartments - vertical stack of labeled compartment panels; inside each
                 panel entities are layered left-to-right by the directed edges

Positions are plain geometry (x, y, width, height) plus a canvas size; the SVG
stage only draws. Text wrapping is shared with svg.py through wrap_label so the
node box and the rendered <text> always agree.
"""

import math
from collections import defaultdict, deque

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


def wrap_label(label, font_size, max_width):
    """Wrap a label into lines that each fit within max_width px."""
    label = "" if label is None else str(label)
    if not label:
        return [""]
    words = label.split(" ")
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip() if cur else w
        if estimate_text_size(cand, font_size)[0] <= max_width or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    # hard-split any overlong unbroken token
    out = []
    for ln in lines:
        if estimate_text_size(ln, font_size)[0] <= max_width:
            out.append(ln)
        else:
            acc = ""
            for ch in ln:
                if acc and estimate_text_size(acc + ch, font_size)[0] > max_width:
                    out.append(acc); acc = ch
                else:
                    acc += ch
            if acc:
                out.append(acc)
    return out or [""]


def _fs(entity, style):
    return float(entity.get("style", {}).get("font_size") or style.get("font_size", 12))


def _node_size(entity, style):
    fs = _fs(entity, style)
    max_w = float(style.get("max_node_w", 210))
    lines = wrap_label(entity["label"], fs, max_w)
    tw = max((estimate_text_size(ln, fs)[0] for ln in lines), default=0)
    th = estimate_text_size("Ag", fs)[1]
    n_attr = len(entity.get("attrs") or {})
    w = max(style.get("min_node_w", 64), tw + style.get("node_h_pad", 16))
    h = max(style.get("min_node_h", 32),
            th * len(lines) + style.get("node_v_pad", 10) + n_attr * 11)
    return w, h, lines


def _layout_edges(relations):
    return [r for r in relations
            if r["type"] in ("precedes", "activates", "stimulates", "inhibits",
                             "represses", "regulates", "produces", "catalyzes",
                             "converts", "modifies", "phosphorylates",
                             "dephosphorylates", "ubiquitinates", "translocates",
                             "transports", "follows", "contains", "part_of")]


def _kahn_layers(ids, relations, reverse_part_of=False):
    """Assign each id a topological layer (longest-path). Returns (layer, cycle_ids)."""
    adj = defaultdict(list)
    indeg = {e: 0 for e in ids}
    for r in relations:
        if r["source"] in ids and r["target"] in ids:
            adj[r["source"]].append(r["target"])
            indeg[r["target"]] += 1
    layer = {e: 0 for e in ids}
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
    cycle = [e for e in ids if e not in seen]
    if cycle:
        maxl = max(layer.values()) + 1 if layer else 0
        for e in cycle:
            layer[e] = maxl
    return layer, cycle


def _flow_layout(entities, relations, style):
    ids = [e["id"] for e in entities]
    by_id = {e["id"]: e for e in entities}
    edges = _layout_edges(relations)
    layer, cycle = _kahn_layers(ids, edges)
    order = {e: i for i, e in enumerate(e["id"] for e in entities)}
    columns = defaultdict(list)
    for e in ids:
        columns[layer[e]].append(e)
    positions = {}
    gx = style.get("grid_x", 170)
    gy = style.get("grid_y", 110)
    margin = style.get("canvas_margin", 44)
    max_layer_h = 0
    for lvl in sorted(columns):
        col = sorted(columns[lvl], key=lambda e: order.get(e, 0))
        x = margin + lvl * gx
        y = margin
        for e in col:
            w, h, _ = _node_size(by_id[e], style)
            positions[e] = (x, y, w, h)
            y += h + style.get("node_v_gap", 34)
        max_layer_h = max(max_layer_h, y)
    width = margin * 2 + (max(columns) if columns else 0) * gx + style.get("min_node_w", 64)
    height = max_layer_h + margin
    return positions, width, height, cycle


def _hierarchy_layout(entities, relations, style):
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
    roots = [e for e in ids if e not in child_of] or ids[:1]
    gy = style.get("grid_y", 110)
    margin = style.get("canvas_margin", 44)
    hgap = style.get("node_h_gap", 30)
    positions = {}
    subtree_w = {}

    def measure(e):
        w, _, _ = _node_size(by_id[e], style)
        cw = sum(measure(c) for c in children[e]) + hgap * max(0, len(children[e]) - 1)
        subtree_w[e] = max(w, cw)
        return subtree_w[e]

    def place(e, x, depth):
        w, h, _ = _node_size(by_id[e], style)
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
    unplaced = [e for e in ids if e not in positions]
    if unplaced:
        x = margin; y = height
        for e in unplaced:
            w, h, _ = _node_size(by_id[e], style)
            positions[e] = (x, y, w, h)
            x += w + hgap
            if x > width - margin:
                x = margin; y += gy
        height = y + gy
    return positions, width, height, []


def _concept_layout(entities, relations, style):
    ids = [e["id"] for e in entities]
    by_id = {e["id"]: e for e in entities}
    deg = defaultdict(int)
    for r in relations:
        if r["source"] in by_id:
            deg[r["source"]] += 1
        if r["target"] in by_id:
            deg[r["target"]] += 1
    margin = style.get("canvas_margin", 44)
    positions = {}
    hub = max(ids, key=lambda e: deg.get(e, 0)) if ids and deg else None
    if hub and len(ids) > 1 and deg.get(hub, 0) >= 2:
        cx = 340; cy = 300
        w, h, _ = _node_size(by_id[hub], style)
        positions[hub] = (cx - w / 2, cy - h / 2, w, h)
        others = [e for e in ids if e != hub]
        n = len(others)
        radius = 260
        for i, e in enumerate(others):
            ang = 2 * math.pi * i / n - math.pi / 2
            ww, hh, _ = _node_size(by_id[e], style)
            positions[e] = (cx + radius * math.cos(ang) - ww / 2,
                            cy + radius * math.sin(ang) - hh / 2, ww, hh)
        width = height = 720
    else:
        cols = max(1, int(math.ceil(math.sqrt(len(ids))))) if ids else 1
        gx = style.get("grid_x", 170); gy = style.get("grid_y", 110)
        for i, e in enumerate(ids):
            w, h, _ = _node_size(by_id[e], style)
            positions[e] = (margin + (i % cols) * gx, margin + (i // cols) * gy, w, h)
        width = margin * 2 + cols * gx
        height = margin * 2 + math.ceil(len(ids) / cols) * gy
    return positions, width, height, []


def _compartments_layout(entities, relations, compartments, style):
    """Vertical stack of compartment panels; members flow left-to-right inside.

    Membrane compartments use a two-region layout: adaptors/kinases above the
    bilayer band, membrane-role entities (receptor/channel/transporter)
    straddling the band itself, so the figure conveys the transmembrane
    topology directly.
    """
    from model import MEMBRANE_CATEGORIES, compartment_kind, compartment_default_order
    by_id = {e["id"]: e for e in entities}
    comp_by_id = {c["id"]: c for c in compartments}
    for idx, c in enumerate(compartments):
        if c.get("order") is None:
            kind = compartment_kind(c["label"])
            if kind:
                c["order"] = compartment_default_order(kind) * 10
            else:
                c["order"] = 500 + idx
    comps = sorted(compartments, key=lambda c: (c["order"], c["label"]))
    members = defaultdict(list)
    unassigned = []
    for e in entities:
        cid = e.get("compartment")
        if cid in comp_by_id:
            members[cid].append(e["id"])
        else:
            unassigned.append(e["id"])

    margin = style.get("canvas_margin", 44)
    pad = 16
    header_h = style.get("line_height", 15) + 10
    gx = style.get("grid_x", 170)
    gy = style.get("grid_y", 110)
    band_th = 14
    positions = {}
    comp_boxes = {}   # comp_id -> (x, y, w, h)
    y_cursor = margin
    max_width = margin * 2

    for c in comps:
        mids = members[c["id"]]
        cshape = (c.get("style") or {}).get("shape", "box")
        if cshape == "membrane":
            mem_role = [m for m in mids if by_id[m].get("category") in MEMBRANE_CATEGORIES]
            others = [m for m in mids if m not in mem_role]
        else:
            mem_role, others = [], mids
        sub_entities = [by_id[e] for e in mids]
        subrel = [r for r in relations if r["source"] in mids and r["target"] in mids]
        # inner layered flow for the non-membrane members, relative to (0,0)
        inner_layer, _ = _kahn_layers(others, _layout_edges(subrel))
        order = {e: i for i, e in enumerate(others)}
        cols = defaultdict(list)
        for m in others:
            cols[inner_layer.get(m, 0)].append(m)
        inner_pos = {}
        inner_h = 0
        for lvl in sorted(cols):
            col = sorted(cols[lvl], key=lambda m: order.get(m, 0))
            x = pad + lvl * gx
            y = header_h
            for m in col:
                w, h, _ = _node_size(by_id[m], style)
                inner_pos[m] = (x, y, w, h)
                y += h + gy
            inner_h = max(inner_h, y)
        inner_w = pad * 2
        for (x, y, w, h) in inner_pos.values():
            inner_w = max(inner_w, x + w + pad)
        # membrane-role entities in one row straddling the band
        mem_h = 0
        band_local = header_h + max(inner_h - pad, 0) + 24
        for i, m in enumerate(mem_role):
            w, h, _ = _node_size(by_id[m], style)
            mem_h = max(mem_h, h)
            inner_pos[m] = (pad + i * gx, band_local + band_th / 2 - h / 2, w, h)
            inner_w = max(inner_w, pad + i * gx + w + pad)
        comp_x = margin
        comp_y = y_cursor
        for m, (x, y, w, h) in inner_pos.items():
            positions[m] = (comp_x + x, comp_y + y, w, h)
        comp_w = max(inner_w, estimate_text_size(c["label"], style.get("font_size", 12))[0] + pad * 2)
        inner_bottom = 0
        for m2, (x, y, w, h) in inner_pos.items():
            if by_id.get(m2):
                inner_bottom = max(inner_bottom, y + h)
        comp_h = max(header_h + 40, inner_bottom + pad)
        comp_boxes[c["id"]] = (comp_x, comp_y, comp_w, comp_h)
        if cshape == "membrane" and mem_role:
            c["_band_y"] = round(comp_y + band_local + band_th / 2, 1)
        else:
            c["_band_y"] = None
        max_width = max(max_width, comp_x + comp_w + margin)
        y_cursor += comp_h + style.get("comp_gap", 26)

    # unassigned entities in a final band (kept visible, not silently dropped)
    if unassigned:
        x = margin; y = y_cursor
        row_h = 0
        for e in unassigned:
            w, h, _ = _node_size(by_id[e], style)
            if x + w > max_width and x > margin:
                x = margin; y += row_h + gy; row_h = 0
            positions[e] = (x, y, w, h)
            x += w + style.get("node_h_gap", 30)
            row_h = max(row_h, h)
        y_cursor = y + row_h + margin

    width = max(360, int(max_width))
    height = max(200, int(y_cursor))
    return positions, comp_boxes, width, height, []


def _resolve_overlaps(entities, positions, style, passes=12):
    ids = [e["id"] for e in entities]
    pad = style.get("node_gap", 18)
    for _ in range(passes):
        moved = False
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, b = ids[i], ids[j]
                if a not in positions or b not in positions:
                    continue
                ax, ay, aw, ah = positions[a]
                bx, by, bw, bh = positions[b]
                if ax < bx + bw + pad and ax + aw + pad > bx and ay < by + bh + pad and ay + ah + pad > by:
                    ox = min(ax + aw, bx + bw) - max(ax, bx)
                    oy = min(ay + ah, by + bh) - max(ay, by)
                    if ox < oy:
                        dx = ox / 2 + pad / 2
                        if ax <= bx:
                            positions[a] = (ax - dx, ay, aw, ah)
                            positions[b] = (bx + dx, by, bw, bh)
                        else:
                            positions[a] = (ax + dx, ay, aw, ah)
                            positions[b] = (bx - dx, by, bw, bh)
                    else:
                        dy = oy / 2 + pad / 2
                        if ay <= by:
                            positions[a] = (ax, ay - dy, aw, ah)
                            positions[b] = (bx, by + dy, bw, bh)
                        else:
                            positions[a] = (ax, ay + dy, aw, ah)
                            positions[b] = (bx, by - dy, bw, bh)
                    moved = True
        if not moved:
            break
    for e in ids:
        if e in positions:
            x, y, w, h = positions[e]
            positions[e] = (max(4, x), max(4, y), w, h)
    return positions


def layout_diagram(entities, relations, style=None, layout_type=None, compartments=None):
    """Assign geometry. Returns (positions, comp_boxes, canvas, warnings)."""
    style = style or {}
    s = dict(STYLE_DEFAULT); s.update(style)
    comps = compartments or []
    comp_boxes = {}
    warnings = []

    if layout_type is None:
        if comps:
            layout_type = "compartments"
        else:
            types = {r["type"] for r in relations}
            if types & {"contains", "part_of"} and len(types) <= 3:
                layout_type = "hierarchy"
            elif types & {"precedes", "activates", "stimulates", "inhibits", "represses", "follows"}:
                layout_type = "flow"
            else:
                layout_type = "concept"

    if layout_type == "compartments":
        positions, comp_boxes, width, height, warns = _compartments_layout(entities, relations, comps, s)
        warnings += warns
    elif layout_type == "flow":
        positions, width, height, warns = _flow_layout(entities, relations, s)
        warnings += [{"id": e, "msg": "node in a cycle, placed in final layer"} for e in warns]
    elif layout_type == "hierarchy":
        positions, width, height, warns = _hierarchy_layout(entities, relations, s)
    elif layout_type == "grid":
        positions, width, height, warns = _concept_layout(entities, relations, {**s, "grid_x": s["grid_x"], "grid_y": s["grid_y"]})
    else:
        positions, width, height, warns = _concept_layout(entities, relations, s)

    positions = _resolve_overlaps(entities, positions, s)
    canvas = {
        "width": max(240, int(width) + 40),
        "height": max(160, int(height) + 40),
        "layout_type": layout_type,
    }
    return positions, comp_boxes, canvas, warnings
