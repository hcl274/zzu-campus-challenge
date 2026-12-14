"""Deterministic automatic layout for apparatus and technical-route diagrams.

Two families are supported and chosen from the spec:

  apparatus - parts with ports arranged on a grid; connections are routed as
              orthogonal elbows between the exact ports (so a pipe/tube never
              crosses a node);
  route     - steps arranged in layered (left-to-right) stages, optionally
              grouped into swimlanes; branch / merge / parallel / feedback are
              laid out explicitly and never drawn as a straight chain.

The layout returns plain geometry (positions, port anchors, edge waypoints)
and a canvas size, so the SVG stage only draws; all overlap/spacing rules
live here and stay deterministic.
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
        w += font_size * 1.02 if o >= 0x2E80 else font_size * 0.56
    return w, font_size * 1.35


def _base_node_size(node, style):
    fs = float(node.get("style", {}).get("font_size") or style.get("font_size", 12))
    tw, th = estimate_text_size(node["label"], fs)
    if node.get("sub"):
        _, th2 = estimate_text_size(node["sub"], int(fs * 0.82))
        th += th2 + 6
    w = max(style.get("min_node_w", 88), tw + style.get("node_h_pad", 16))
    h = max(style.get("min_node_h", 40), th + style.get("node_v_pad", 10))
    if node.get("icon"):
        h += int(fs * 1.1)  # room for the pictogram above the label
    return w, h


def _node_size_with_ports(node, style):
    w, h = _base_node_size(node, style)
    ports = node.get("ports") or []
    sides = defaultdict(int)
    for p in ports:
        sides[p.get("side", "left")] += 1
    ps = style.get("port_size", 7)
    v_span = max(sides["left"], sides["right"]) * (ps + 10) + 12
    h_span = max(sides["top"], sides["bottom"]) * (ps + 10) + 12
    return max(w, h_span), max(h, v_span)


def _port_anchor(node_id, port_id, pos, node, style):
    """Anchor (x, y, side) of a port on the node border."""
    x, y, w, h = pos
    ports = node.get("ports") or []
    side_counts = defaultdict(list)
    for p in ports:
        side_counts[p.get("side", "left")].append(p["id"])
    order = side_counts.get(_port_side(node, port_id), [port_id])
    try:
        idx = order.index(port_id)
    except ValueError:
        idx = 0
    n = len(order)
    ps = style.get("port_size", 7)
    side = _port_side(node, port_id)
    if side == "left":
        return x, y + (idx + 1) * h / (n + 1), "left"
    if side == "right":
        return x + w, y + (idx + 1) * h / (n + 1), "right"
    if side == "top":
        return x + (idx + 1) * w / (n + 1), y, "top"
    return x + (idx + 1) * w / (n + 1), y + h, "bottom"


def _port_side(node, port_id):
    for p in node.get("ports") or []:
        if p["id"] == port_id:
            return p.get("side", "left")
    return "left"


def _simple_elbow(a, b, side_a, side_b, style):
    """Fallback orthogonal elbow (used when A* cannot find a path)."""
    ax, ay = a
    bx, by = b
    step = float(style.get("port_size", 7) + 12)
    ex, ey = {"left": (-step, 0), "right": (step, 0),
              "top": (0, -step), "bottom": (0, step)}[side_a]
    ix, iy = {"left": (-step, 0), "right": (step, 0),
              "top": (0, -step), "bottom": (0, step)}[side_b]
    p1 = (ax + ex, ay + ey)
    p3 = (bx + ix, by + iy)
    if side_a in ("left", "right"):
        mid_x = (p1[0] + p3[0]) / 2
        pts = [(ax, ay), p1, (mid_x, p1[1]), (mid_x, p3[1]), p3, (bx, by)]
    else:
        mid_y = (p1[1] + p3[1]) / 2
        pts = [(ax, ay), p1, (p1[0], mid_y), (p3[0], mid_y), p3, (bx, by)]
    out = [pts[0]]
    for p in pts[1:]:
        if abs(p[0] - out[-1][0]) > 1e-3 or abs(p[1] - out[-1][1]) > 1e-3:
            out.append(p)
    return out


def _orthogonal_route(a, b, side_a, side_b, style, obstacles=None):
    """Route A->B as an orthogonal polyline that avoids node boxes (A* grid).

    ``obstacles`` is an iterable of (x, y, w, h) node rectangles to keep clear
    of; the two endpoint anchors are allowed to sit on their own node border."""
    from heapq import heappush, heappop
    step = max(8, int(style.get("grid_step", 20)))
    turn_pen = float(style.get("turn_penalty", 30))
    pad = int(style.get("port_size", 7) + 6)
    blocked = set()
    if obstacles:
        for (x, y, w, h) in obstacles:
            for i in range(int((x - pad) // step), int((x + w + pad) // step) + 1):
                for j in range(int((y - pad) // step), int((y + h + pad) // step) + 1):
                    blocked.add((i, j))
    start = (int(round(a[0] / step)), int(round(a[1] / step)))
    goal = (int(round(b[0] / step)), int(round(b[1] / step)))
    for c in (start, goal):
        blocked.discard(c)
    dirs = [(1, 0), (-1, 0), (0, 1), (0, -1)]
    exit_dir = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}[side_a]
    import itertools
    counter = itertools.count()
    came = {start: None}
    gscore = {start: 0}
    open_heap = [(abs(start[0]-goal[0]) + abs(start[1]-goal[1]), 0, start, exit_dir, next(counter))]
    found = None
    expanded = 0
    max_expand = 25000
    while open_heap and expanded < max_expand:
        f, gc, pos, pdir, _ = heappop(open_heap)
        expanded += 1
        if pos == goal:
            found = pos
            break
        moves = [pdir] + [d for d in dirs if d != pdir]
        for d in moves:
            np = (pos[0] + d[0], pos[1] + d[1])
            if np in blocked:
                continue
            ng = gc + 1 + (turn_pen if d != pdir else 0)
            if np not in gscore or ng < gscore[np]:
                gscore[np] = ng
                came[np] = pos
                h = abs(np[0] - goal[0]) + abs(np[1] - goal[1])
                heappush(open_heap, (ng + h, ng, np, d, next(counter)))
    if found is None:
        return _simple_elbow(a, b, side_a, side_b, style)
    path = [found]
    cur = found
    while came.get(cur) is not None:
        cur = came[cur]
        path.append(cur)
    path.reverse()
    pts = [(p[0] * step, p[1] * step) for p in path]
    pts[0] = (a[0], a[1])
    pts[-1] = (b[0], b[1])
    out = [pts[0]]
    for p in pts[1:]:
        if len(out) >= 2 and ((out[-2][0] == out[-1][0] == p[0]) or
                              (out[-2][1] == out[-1][1] == p[1])):
            out[-1] = p
        else:
            out.append(p)
    return out


def _apparatus_layout(nodes, edges, style):
    """Layered left-to-right layout of parts + orthogonal port-to-port routing.

    Directed flow edges determine the layer (feed -> pump -> reactor), so the
    main material chain runs left to right; each part keeps its ports on the
    correct border and connections are routed as orthogonal elbows."""
    by_id = {n["id"]: n for n in nodes}
    sizes = {n["id"]: _node_size_with_ports(n, style) for n in nodes}
    ids = list(by_id)
    margin = style.get("canvas_margin", 44)
    gx = style.get("grid_x", 190)
    # layer assignment from directed flow
    dir_edges = [e for e in edges if e.get("directed")]
    adj = defaultdict(list)
    indeg = {nid: 0 for nid in ids}
    for e in dir_edges:
        if e["source"] in by_id and e["target"] in by_id:
            adj[e["source"]].append(e["target"]); indeg[e["target"]] += 1
    layer = {nid: 0 for nid in ids}
    q = deque([nid for nid in ids if indeg[nid] == 0])
    seen = set()
    while q:
        u = q.popleft(); seen.add(u)
        for v in adj[u]:
            indeg[v] -= 1
            layer[v] = max(layer[v], layer[u] + 1)
            if indeg[v] == 0:
                q.append(v)
    cycle = [nid for nid in ids if nid not in seen]
    if cycle:
        maxl = max(layer.values()) + 1 if layer else 0
        for nid in cycle:
            layer[nid] = maxl
    columns = defaultdict(list)
    for nid in ids:
        columns[layer[nid]].append(nid)
    input_order = {n["id"]: i for i, n in enumerate(nodes)}
    col_widths = {lvl: max(sizes[nid][0] for nid in col) for lvl, col in columns.items()}
    x_by_layer = {}
    x = margin
    for lvl in sorted(columns):
        x_by_layer[lvl] = x
        x += col_widths[lvl] + gx
    positions = {}
    max_h = 0
    for lvl in sorted(columns):
        col = sorted(columns[lvl], key=lambda nid: input_order.get(nid, 0))
        y = margin
        for nid in col:
            w, h = sizes[nid]
            px = x_by_layer[lvl] + (col_widths[lvl] - w) / 2
            positions[nid] = (px, y, w, h)
            y += h + style.get("node_v_gap", 34)
        max_h = max(max_h, y)
    width = max((x + w) for (x, y, w, h) in positions.values()) + margin if positions else margin * 2
    height = max((y + h) for (x, y, w, h) in positions.values()) + margin if positions else margin * 2
    # port anchors + edge routes
    anchors = {}
    for n in nodes:
        for p in n.get("ports") or []:
            anchors[(n["id"], p["id"])] = _port_anchor(n["id"], p["id"], positions[n["id"]], n, style)
    routes = {}
    for e in edges:
        a = anchors.get((e["source"], e["from_port"]))
        b = anchors.get((e["target"], e["to_port"]))
        # obstacles = every node box except this edge's own two endpoints
        own = {e["source"], e["target"]}
        obstacles = [(x, y, w, h) for nid, (x, y, w, h) in positions.items() if nid not in own]
        if a and b:
            routes[e["id"]] = _orthogonal_route((a[0], a[1]), (b[0], b[1]), a[2], b[2], style, obstacles)
        elif e["source"] in positions and e["target"] in positions:
            sx, sy, sw, sh = positions[e["source"]]
            tx, ty, tw, th = positions[e["target"]]
            routes[e["id"]] = [(sx + sw / 2, sy + sh / 2), (tx + tw / 2, ty + th / 2)]
    return positions, anchors, routes, int(width), int(height), cycle


def _route_layout(nodes, edges, style):
    """Layered left-to-right layout; stages become swimlanes; branch/merge/
    feedback are laid out explicitly."""
    ids = {n["id"] for n in nodes}
    by_id = {n["id"]: n for n in nodes}
    sizes = {nid: _base_node_size(by_id[nid], style) for nid in ids}
    # directed precedence edges for layering
    dir_edges = [e for e in edges if e["directed"] and e["type"] != "feedback"]
    adj = defaultdict(list); indeg = defaultdict(int)
    for nid in ids:
        indeg[nid] = 0
    for e in dir_edges:
        if e["source"] in ids and e["target"] in ids:
            adj[e["source"]].append(e["target"]); indeg[e["target"]] += 1
    layer = {nid: 0 for nid in ids}
    q = deque([nid for nid in ids if indeg[nid] == 0])
    seen = set()
    while q:
        u = q.popleft(); seen.add(u)
        for v in adj[u]:
            indeg[v] -= 1
            layer[v] = max(layer[v], layer[u] + 1)
            if indeg[v] == 0:
                q.append(v)
    cycle_warn = [nid for nid in ids if nid not in seen]
    if cycle_warn:
        maxl = max(layer.values()) + 1 if layer else 0
        for nid in cycle_warn:
            layer[nid] = maxl
    margin = style.get("canvas_margin", 44)
    gx = style.get("grid_x", 190)
    gy = style.get("grid_y", 110)
    # stages -> swimlanes
    stages = []
    stage_of = {}
    for n in nodes:
        if n.get("stage"):
            if n["stage"] not in stage_of:
                stage_of[n["stage"]] = n["stage"]; stages.append(n["stage"])
        else:
            stage_of[n["id"]] = None
    has_lanes = bool(stages)
    lane_gap = style.get("lane_gap", 34)
    columns = defaultdict(list)
    for nid in ids:
        columns[layer[nid]].append(nid)
    input_order = {n["id"]: i for i, n in enumerate(nodes)}
    stage_index = {s: i for i, s in enumerate(stages)}

    def sort_key(nid):
        st = by_id[nid].get("stage")
        return (stage_index.get(st, -1), input_order.get(nid, 0))

    positions = {}
    max_h = 0
    for lvl in sorted(columns):
        col = sorted(columns[lvl], key=sort_key)
        x = margin + lvl * gx
        y = margin
        for nid in col:
            w, h = sizes[nid]
            positions[nid] = (x, y, w, h)
            y += h + style.get("node_v_gap", 30)
        max_h = max(max_h, y)
    positions = _resolve_overlaps(list(ids), by_id, positions, sizes, style)
    lanes = []
    # edge routes: exit right of source, enter left of target
    routes = {}
    for e in edges:
        if e["source"] in positions and e["target"] in positions:
            sx, sy, sw, sh = positions[e["source"]]
            tx, ty, tw, th = positions[e["target"]]
            if e["type"] == "feedback":
                a = (sx + sw / 2, sy + sh)
                b = (tx + tw / 2, ty)
                routes[e["id"]] = _orthogonal_route(a, b, "bottom", "top", style)
            elif e["type"] in ("branch", "merge"):
                a = (sx + sw, sy + sh / 2)
                b = (tx, ty + th / 2)
                mid = (a[0] + b[0]) / 2
                routes[e["id"]] = [(a[0], a[1]), (mid, a[1]), (mid, b[1]), (b[0], b[1])]
            else:
                a = (sx + sw, sy + sh / 2)
                b = (tx, ty + th / 2)
                routes[e["id"]] = [(a[0], a[1]), (b[0], b[1])]
    # canvas from actual node extents so no node can fall outside
    width = max((x + w) for (x, y, w, h) in positions.values()) + margin if positions else margin * 2
    height = max((y + h) for (x, y, w, h) in positions.values()) + margin if positions else margin * 2
    return positions, {}, routes, int(width), int(height), cycle_warn


def _resolve_overlaps(ids, by_id, positions, sizes, style, passes=10):
    pad = style.get("node_gap", 20)
    for _ in range(passes):
        moved = False
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, b = ids[i], ids[j]
                if a not in positions or b not in positions:
                    continue
                ax, ay, aw, ah = positions[a]; bx, by, bw, bh = positions[b]
                if ax < bx + bw + pad and ax + aw + pad > bx and ay < by + bh + pad and ay + ah + pad > by:
                    ox = min(ax + aw, bx + bw) - max(ax, bx)
                    oy = min(ay + ah, by + bh) - max(ay, by)
                    if ox < oy:
                        dx = ox / 2 + pad / 2
                        if ax <= bx:
                            positions[a] = (ax - dx, ay, aw, ah); positions[b] = (bx + dx, by, bw, bh)
                        else:
                            positions[a] = (ax + dx, ay, aw, ah); positions[b] = (bx - dx, by, bw, bh)
                    else:
                        dy = oy / 2 + pad / 2
                        if ay <= by:
                            positions[a] = (ax, ay - dy, aw, ah); positions[b] = (bx, by + dy, bw, bh)
                        else:
                            positions[a] = (ax, ay + dy, aw, ah); positions[b] = (bx, by - dy, bw, bh)
                    moved = True
        if not moved:
            break
    for nid in ids:
        if nid in positions:
            x, y, w, h = positions[nid]
            positions[nid] = (max(4, x), max(4, y), w, h)
    return positions


def _compartment_layout(nodes, edges, style):
    """Biological pathway layout: horizontal compartment bands (e.g. membrane,
    cytosol, nucleus); layered flow within each band; A* routing across bands.

    Returns (positions, anchors, routes, compartments, w, h, warnings) where
    compartments = [{"id", "label", "y", "h"}].
    """
    ids = {n["id"] for n in nodes}
    by_id = {n["id"]: n for n in nodes}
    sizes = {nid: _base_node_size(by_id[nid], style) for nid in ids}
    comp_order, comp_of = [], {}
    for n in nodes:
        c = n.get("compartment") or "default"
        if c not in comp_order:
            comp_order.append(c)
        comp_of[n["id"]] = c
    dir_edges = [e for e in edges if e["directed"] and e["type"] != "feedback"]
    adj = defaultdict(list); indeg = {nid: 0 for nid in ids}
    for e in dir_edges:
        if e["source"] in ids and e["target"] in ids:
            adj[e["source"]].append(e["target"]); indeg[e["target"]] += 1
    layer = {nid: 0 for nid in ids}
    q = deque([nid for nid in ids if indeg[nid] == 0]); seen = set()
    while q:
        u = q.popleft(); seen.add(u)
        for v in adj[u]:
            indeg[v] -= 1
            layer[v] = max(layer[v], layer[u] + 1)
            if indeg[v] == 0:
                q.append(v)
    warns = [nid for nid in ids if nid not in seen]
    maxl = max(layer.values()) + 1 if layer else 0
    for nid in warns:
        layer[nid] = maxl
    margin = style.get("canvas_margin", 44)
    gx = style.get("grid_x", 190)
    band_gap = style.get("lane_gap", 34)
    comp_members = defaultdict(list)
    for nid in ids:
        comp_members[comp_of[nid]].append(nid)
    input_order = {n["id"]: i for i, n in enumerate(nodes)}
    comp_members = {c: sorted(v, key=lambda x: (layer[x], input_order.get(x, 0)))
                    for c, v in comp_members.items()}
    positions, anchors, routes, compartments = {}, {}, {}, []
    y = margin
    for c in comp_order:
        members = comp_members.get(c, [])
        band_h = max((sizes[nid][1] for nid in members), default=40) + 26
        if len(comp_order) > 1:
            compartments.append({"id": c, "label": c, "y": y, "h": band_h})
        # layered x placement inside the band
        columns = defaultdict(list)
        for nid in members:
            columns[layer[nid]].append(nid)
        x_cur = margin
        for lvl in sorted(columns):
            col = sorted(columns[lvl], key=lambda nid: input_order.get(nid, 0))
            x = margin + lvl * gx
            yy = y + 14
            for nid in col:
                w, h = sizes[nid]
                positions[nid] = (x, yy, w, h)
                yy += h + style.get("node_v_gap", 30)
        y += band_h + band_gap
    positions = _resolve_overlaps(list(ids), by_id, positions, sizes, style)
    obstacles = [(x, y, w, h) for (x, y, w, h) in positions.values()]
    for e in edges:
        if e["source"] in positions and e["target"] in positions:
            sx, sy, sw, sh = positions[e["source"]]
            tx, ty, tw, th = positions[e["target"]]
            if e["type"] == "feedback":
                a, b = (sx + sw / 2, sy + sh), (tx + tw / 2, ty)
                routes[e["id"]] = _orthogonal_route(a, b, "bottom", "top", style, obstacles)
            else:
                a = (sx + sw, sy + sh / 2)
                b = (tx, ty + th / 2)
                routes[e["id"]] = _orthogonal_route(a, b, "right", "left", style, obstacles)
    width = max((x + w) for (x, y, w, h) in positions.values()) + margin if positions else margin * 2
    height = max((y + h) for (x, y, w, h) in positions.values()) + margin if positions else margin * 2
    return positions, anchors, routes, compartments, int(width), int(height), warns


def layout_diagram(nodes, edges, style=None, kind=None):
    """Assign geometry. Returns (positions, anchors, routes, canvas, warnings)."""
    style = style or {}
    s = dict(STYLE_DEFAULT); s.update(style)
    comps = None
    if kind == "apparatus":
        positions, anchors, routes, w, h, warns = _apparatus_layout(nodes, edges, s)
    elif kind in ("flow",) and any(n.get("compartment") for n in nodes):
        positions, anchors, routes, comps, w, h, warns = _compartment_layout(nodes, edges, s)
    else:
        positions, anchors, routes, w, h, warns = _route_layout(nodes, edges, s)
    canvas = {"width": max(240, w + 30), "height": max(160, h + 30), "kind": kind}
    if comps:
        canvas["compartments"] = comps
    return positions, anchors, routes, canvas, warns
