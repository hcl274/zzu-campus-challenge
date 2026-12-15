"""Root-coordinate geometry audit of the final SVG figure.

Re-reads the rendered SVG and verifies, in root (viewBox) coordinates:

* every relation edge path starts on its source node and ends on its target
  node (endpoint-to-node-box distance within tolerance);
* the arrowhead marker matches the relation semantics (arrowhead for
  arrow-typed relations, T-bar for ``tee``, absence for ``none``);
* no edge line passes through an unrelated node box.

The runner generates the figure with translate-only transforms, so positions
are computed exactly in Python — no browser engine needed. The same audit
runs on externally edited SVGs (edit case) as a connectivity check.
"""

import re
import xml.etree.ElementTree as ET

_TOL = 8.0          # px: endpoint-to-box tolerance (covers stroke width)
_CROSS_TOL = 3.0    # px: line-through-node tolerance
_MARKER_BY_ARROW = {"arrow": "arrowhead", "tee": "teehead",
                    "circle": "circlehead", "diamond": "arrowhead", "none": None}

_RE_TRANS = re.compile(r"translate\(([-\d.]+)[\s,]+([-\d.]+)\)")
_RE_MATRIX = re.compile(r"matrix\(([-\d.,\s]+)\)")
_RE_NUM = re.compile(r"[-+]?\d+(?:\.\d+)?")


def _tag(name):
    return "{http://www.w3.org/2000/svg}" + name


def _to_root(el, transforms):
    """Return (point, scale) transform for element el given ancestor list."""
    # transforms: list of (sx, sy) translate pairs from ancestors (root-first)
    tx = ty = 0.0
    for t in transforms:
        if t:
            tx += t[0]
            ty += t[1]
    return tx, ty


def _parse_transform(attr):
    """Parse a transform attribute into (dx, dy); None if unsupported."""
    if not attr:
        return (0.0, 0.0)
    m = _RE_TRANS.search(attr)
    if m:
        return (float(m.group(1)), float(m.group(2)))
    m = _RE_MATRIX.search(attr)
    if m:
        vals = [float(v) for v in _RE_NUM.findall(m.group(1))]
        if len(vals) >= 6:
            return (vals[4], vals[5])
    return None


def _ancestor_trans(el, root):
    """Translate offsets accumulated from root to el (exclusive)."""
    out = []
    node = el
    chain = []
    while node is not None and node is not root:
        chain.append(node)
        node = node.getparent() if hasattr(node, "getparent") else None
    for c in reversed(chain):
        t = _parse_transform(c.get("transform"))
        if t is None and c.get("transform"):
            # a non-translate transform makes exact geometry unsafe:
            # mark with None and give up on exactness
            return None
        out.append(t or (0.0, 0.0))
    return out


def _bboxes(root):
    """Collect node/compartment bounding boxes in root coordinates."""
    nodes = {}       # entity_id -> (x, y, w, h) root coords
    compartments = {}  # compartment_id -> (x, y, w, h) root coords
    for g in root.iter():
        tag = g.tag
        if not isinstance(tag, str):
            continue
        local = tag.rsplit("}", 1)[-1]
        if local != "g":
            continue
        eid = g.get("data-entity-id")
        cid = g.get("data-compartment-id")
        if not eid and not cid:
            continue
        tr = _ancestor_trans(g, root)
        if tr is None:
            continue
        dx, dy = sum(t[0] for t in tr), sum(t[1] for t in tr)
        # collect rect children (first rect defines the box)
        rects = []
        for r in g.iter():
            rtag = r.tag
            if isinstance(rtag, str) and rtag.rsplit("}", 1)[-1] == "rect":
                try:
                    rects.append((float(r.get("x", 0)), float(r.get("y", 0)),
                                  float(r.get("width", 0)), float(r.get("height", 0))))
                except (TypeError, ValueError):
                    continue
        if not rects:
            continue
        xs = [r[0] + dx for r in rects]
        ys = [r[1] + dy for r in rects]
        x0, y0 = min(xs), min(ys)
        x1 = max(r[0] + r[2] + dx for r in rects)
        y1 = max(r[1] + r[3] + dy for r in rects)
        box = (x0, y0, x1 - x0, y1 - y0)
        if eid:
            nodes[eid] = box
        if cid:
            compartments[cid] = box
    return nodes, compartments


def _path_points(d):
    """Return (start, end, samples) root points of path d."""
    # tokenize: commands and coordinate pairs
    toks = re.findall(r"[MmLlCcHhVvZz]|[-+]?\d+(?:\.\d+)?", d or "")
    pts = []
    i = 0
    cx = cy = 0.0
    first = None
    last = None
    while i < len(toks):
        t = toks[i]
        if t.isalpha():
            cmd = t
            i += 1
            if cmd in "Mm":
                while i + 1 < len(toks) and re.match(r"[-+]?\d", toks[i]):
                    cx, cy = float(toks[i]), float(toks[i + 1])
                    pts.append((cx, cy))
                    if first is None:
                        first = (cx, cy)
                    last = (cx, cy)
                    i += 2
                    # only first pair for M-multi
                    break
            elif cmd in "Ll":
                while i + 1 < len(toks) and re.match(r"[-+]?\d", toks[i]):
                    cx, cy = float(toks[i]), float(toks[i + 1])
                    pts.append((cx, cy))
                    last = (cx, cy)
                    i += 2
            elif cmd in "Cc":
                # cubic: control1 control2 end
                j = 0
                while i + 5 < len(toks) and all(re.match(r"[-+]?\d", toks[k]) for k in range(i, i + 6)):
                    cx, cy = float(toks[i + 4]), float(toks[i + 5])
                    pts.append((cx, cy))
                    last = (cx, cy)
                    i += 6
                    j += 1
                    if j > 64:
                        break
            elif cmd in "Hh":
                if i < len(toks) and re.match(r"[-+]?\d", toks[i]):
                    cx = float(toks[i]); pts.append((cx, cy)); last = (cx, cy); i += 1
            elif cmd in "Vv":
                if i < len(toks) and re.match(r"[-+]?\d", toks[i]):
                    cy = float(toks[i]); pts.append((cx, cy)); last = (cx, cy); i += 1
            elif cmd in "Zz":
                if first:
                    pts.append(first); last = first
        else:
            i += 1
    if first is None and pts:
        first = pts[0]
    if last is None:
        last = first
    return first, last, pts


def _near(pt, box, tol):
    x, y = pt
    bx, by, bw, bh = box
    dx = max(bx - x, 0.0, x - (bx + bw))
    dy = max(by - y, 0.0, y - (by + bh))
    return (dx * dx + dy * dy) ** 0.5 <= tol


def _seg_crosses_box(p, q, box, tol):
    """True when segment pq passes through box (inflated by tol)."""
    bx, by, bw, bh = box[0] - tol, box[1] - tol, box[2] + 2 * tol, box[3] + 2 * tol
    # Liang–Barsky clip
    dx, dy = q[0] - p[0], q[1] - p[1]
    p1, p2 = -dx, dx
    q1, q2 = p[0] - bx, (bx + bw) - p[0]
    p3, p4 = -dy, dy
    q3, q4 = p[1] - by, (by + bh) - p[1]
    u1, u2 = 0.0, 1.0
    for pk, qk in ((p1, q1), (p2, q2), (p3, q3), (p4, q4)):
        if pk == 0:
            if qk < 0:
                return False
        else:
            r = qk / pk
            if pk < 0:
                u1 = max(u1, r)
            else:
                u2 = min(u2, r)
            if u1 > u2:
                return False
    return True


def audit_edges(svg_text, relations=None):
    """Audit edge geometry. relations: [{id,source,target,type,arrow}] (optional).

    Returns {"rows": [...], "issues": [...], "stats": {...}}.
    Issue codes: edge_endpoint_off / edge_marker_mismatch (warning),
    edge_disconnected (warning, edit case), edge_crosses_node (advisory).
    """
    rows, issues = [], []
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError:
        return {"rows": rows, "issues": [{"level": "error", "code": "svg_unparseable",
                                          "msg": "ports audit: SVG unparseable"}],
                "stats": {}}
    nodes, _compartments = _bboxes(root)
    rel_by_id = {}
    if relations:
        for r in relations:
            if isinstance(r, dict) and r.get("id"):
                rel_by_id[str(r["id"])] = r
    node_by_id = {}
    for g in root.iter():
        tag = g.tag
        if not isinstance(tag, str) or tag.rsplit("}", 1)[-1] != "g":
            continue
        if g.get("data-entity-id"):
            node_by_id[g.get("id", "")] = g.get("data-entity-id")
    edges = []
    for g in root.iter():
        tag = g.tag
        if not isinstance(tag, str) or tag.rsplit("}", 1)[-1] != "g":
            continue
        rid = g.get("data-relation-id")
        if not rid:
            continue
        path = None
        for p in g.iter():
            pt = p.tag
            if isinstance(pt, str) and pt.rsplit("}", 1)[-1] == "path":
                path = p
                break
        if path is None:
            continue
        edges.append((str(rid), g, path))

    n_conn = n_marker = 0
    for rid, g, path in edges:
        d = path.get("d") or ""
        start, end, pts = _path_points(d)
        marker_attr = (path.get("marker-end") or "").strip()
        marker_name = marker_attr.replace("url(#", "").replace(")", "") if marker_attr else None
        rel = rel_by_id.get(rid)
        row = {"relation_id": rid, "marker": marker_name, "has_marker": bool(marker_attr)}
        if start is None or end is None:
            rows.append(dict(row, ok=False, detail="path has no coordinates"))
            issues.append({"level": "warning", "code": "edge_endpoint_off",
                           "msg": f"relation {rid}: edge path has no readable coordinates"})
            continue
        row["start"], row["end"] = list(map(lambda t: [round(t[0], 1), round(t[1], 1)], (start, end)))
        ok = True
        if rel:
            src_box = nodes.get(str(rel.get("source")))
            dst_box = nodes.get(str(rel.get("target")))
            row["source"], row["target"] = rel.get("source"), rel.get("target")
            if src_box is None or dst_box is None:
                issues.append({"level": "warning", "code": "edge_endpoint_off",
                               "msg": f"relation {rid}: node box missing for endpoint "
                                      f"(source={rel.get('source')}, target={rel.get('target')})"})
                ok = False
            else:
                s_ok = _near(start, src_box, _TOL) or _near(start, dst_box, _TOL)
                e_ok = _near(end, dst_box, _TOL) or _near(end, src_box, _TOL)
                row["endpoint_ok"] = bool(s_ok and e_ok)
                if not (s_ok and e_ok):
                    ok = False
                    issues.append({"level": "warning", "code": "edge_endpoint_off",
                                   "msg": f"relation {rid}: edge endpoint does not touch the "
                                          f"declared node box "
                                          f"(start ok={s_ok}, end ok={e_ok}, tol={_TOL}px)"})
            exp_marker = _MARKER_BY_ARROW.get(rel.get("arrow"))
            if rel.get("arrow") is None and rel.get("type"):
                rtype = str(rel.get("type"))
                if rtype in ("activates", "causes", "precedes", "regulates",
                             "upregulates", "promotes", "enhances", "induces",
                             "stimulates", "leads_to"):
                    exp_marker = "arrowhead"
                elif rtype in ("inhibits", "suppresses", "blocks",
                               "downregulates", "represses", "attenuates"):
                    exp_marker = "teehead"
            if exp_marker is None:
                row["marker_ok"] = not bool(marker_attr)
            else:
                row["marker_ok"] = marker_name == exp_marker
            if not row["marker_ok"]:
                issues.append({"level": "warning", "code": "edge_marker_mismatch",
                               "msg": f"relation {rid} ({rel.get('type')}): marker-end "
                                      f"{marker_name or 'absent'} does not match arrow "
                                      f"semantics {rel.get('arrow')} (expected {exp_marker})"})
                ok = False
            n_marker += int(bool(row["marker_ok"]))
            # crossing test vs unrelated nodes
            if src_box and dst_box and len(pts) >= 2:
                for nid, box in nodes.items():
                    if nid in (str(rel.get("source")), str(rel.get("target"))):
                        continue
                    crossed = False
                    for i in range(len(pts) - 1):
                        if _seg_crosses_box(pts[i], pts[i + 1], box, _CROSS_TOL):
                            crossed = True
                            break
                    if crossed:
                        issues.append({"level": "advisory", "code": "edge_crosses_node",
                                       "msg": f"relation {rid}: edge line passes through "
                                              f"node '{nid}' (layout may misread containment)"})
                        break
        else:
            # edit case: generic connectivity — both endpoints near some node
            if not nodes:
                row["endpoint_ok"] = None
                n_conn += 1
            else:
                s_ok = any(_near(start, b, _TOL) for b in nodes.values())
                e_ok = any(_near(end, b, _TOL) for b in nodes.values())
                row["endpoint_ok"] = bool(s_ok and e_ok)
                if s_ok and e_ok:
                    n_conn += 1
                else:
                    issues.append({"level": "warning", "code": "edge_disconnected",
                                   "msg": f"edge {rid}: endpoint(s) not connected to any node "
                                          f"after edit (start ok={s_ok}, end ok={e_ok})"})
        n_conn += int(bool(row.get("endpoint_ok", True) if "endpoint_ok" in row else ok))
        rows.append(row)
    stats = {"edges": len(edges), "connected": n_conn, "marker_ok": n_marker,
             "nodes": len(nodes)}
    return {"rows": rows, "issues": issues, "stats": stats}
