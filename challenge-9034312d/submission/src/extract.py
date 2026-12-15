"""Normalize the agent's semantic extraction into the diagram model.

The reasoning agent is responsible for *reading the source material* and
identifying parts/steps/connections/links that the material actually supports.
This module does the machine-checkable part: stable IDs, reference resolution,
duplicate detection, port validation, and contradiction flagging.  Anything the
source does not state is recorded as uncertainty, never silently invented.
"""

import json
import re

from model import new_node, new_edge, new_port, FLOW_TYPES, LINK_TYPES, BIOREL_TYPES, DIAGRAM_KINDS


def parse_json_block(text):
    """Pull a JSON object/array out of agent prose (handles ```json fences)."""
    if isinstance(text, (dict, list)):
        return text
    s = str(text).strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", s, re.S)
    if m:
        s = m.group(1)
    else:
        m = re.search(r"(\{.*\}|\[.*\])", s, re.S)
        if m:
            s = m.group(1)
    try:
        return json.loads(s)
    except Exception:
        try:
            return json.loads(s[: s.rfind("}") + 1])
        except Exception:
            return None


def _safe_id(raw, used, prefix):
    if raw and str(raw).strip():
        raw = re.sub(r"[^0-9A-Za-z_.-]+", "_", str(raw).strip())
    if not raw:
        raw = prefix
    if raw not in used:
        return raw
    i = 2
    while f"{raw}_{i}" in used:
        i += 1
    return f"{raw}_{i}"


def normalize_nodes(raw_nodes, kind):
    """Return (nodes, issues). Accepts a list or a {id: {...}} keyed dict."""
    if raw_nodes is None:
        return [], [{"level": "error", "msg": "no nodes supplied"}]
    if isinstance(raw_nodes, dict):
        items = []
        for k, v in raw_nodes.items():
            if isinstance(v, dict):
                v = dict(v)
                if "label" not in v:
                    v["label"] = k
            items.append(v)
        raw_nodes = items
    nodes, issues, used = [], [], set()
    for i, n in enumerate(raw_nodes):
        if isinstance(n, str):
            n = {"label": n}
        if not isinstance(n, dict):
            issues.append({"level": "error", "msg": f"node #{i} not an object"})
            continue
        label = (n.get("label") or n.get("name") or "").strip()
        if not label:
            issues.append({"level": "error", "msg": f"node #{i} missing label"})
            continue
        nid = _safe_id(n.get("id"), used, f"n{i+1}")
        used.add(nid)
        # normalize ports
        ports = []
        port_used = set()
        for pi, p in enumerate(n.get("ports") or []):
            if isinstance(p, str):
                p = {"label": p}
            pid = _safe_id(p.get("id"), port_used, f"{nid}.p{pi+1}")
            port_used.add(pid)
            side = p.get("side", "left")
            ports.append(new_port(pid, side, p.get("label"), p.get("kind"),
                                  p.get("sources") or p.get("evidence") or [],
                                  p.get("direction")))
        cat = n.get("category") or ("stage" if kind == "route" else "unit")
        nodes.append(new_node(
            nid, label, cat,
            ports=ports,
            qty=n.get("qty"),
            attrs=n.get("attrs") or n.get("attributes") or {},
            stage=n.get("stage"),
            inputs=n.get("inputs"),
            outputs=n.get("outputs"),
            sources=n.get("sources") or n.get("evidence") or [],
            style=n.get("style") or {},
            uncertainty=n.get("uncertainty") or n.get("note"),
            milestone=n.get("milestone"),
            compartment=n.get("compartment"),
            sub=n.get("sub") or n.get("subtitle") or n.get("params"),
            shape=n.get("shape"),
            icon=n.get("icon"),
            italic=n.get("italic"),
            fill=n.get("fill"),
        ))
    if not nodes:
        issues.append({"level": "error", "msg": "no valid nodes"})
    return nodes, issues


def _resolve_node(target, nodes):
    if target is None:
        return None
    if isinstance(target, dict):
        target = target.get("id") or target.get("label") or target.get("name")
    target = str(target).strip()
    ids = {n["id"] for n in nodes}
    if target in ids:
        return target
    for n in nodes:
        if n["label"].strip() == target or target.strip() == n["label"].strip():
            return n["id"]
    return None


def _find_port(node, ref):
    """Resolve a port reference to a port id on the node; None if unmatched."""
    if not ref or not node:
        return None
    if isinstance(ref, dict):
        ref = ref.get("id") or ref.get("label")
    ref = str(ref).strip()
    for p in node.get("ports", []):
        if p["id"] == ref or p["label"] == ref or ref in p["id"]:
            return p["id"]
    return None


def normalize_edges(raw_edges, nodes, kind):
    """Return (edges, issues)."""
    if raw_edges is None:
        return [], []
    if isinstance(raw_edges, dict):
        items = []
        for k, v in raw_edges.items():
            if isinstance(v, dict):
                v = dict(v)
                v.setdefault("type", "precedes" if kind == "route" else "material")
                v.setdefault("source", k)
            items.append(v)
        raw_edges = items
    edges, issues, used = [], [], set()
    by_id = {n["id"]: n for n in nodes}
    for i, e in enumerate(raw_edges):
        if not isinstance(e, dict):
            continue
        src = _resolve_node(e.get("source") or e.get("from"), nodes)
        dst = _resolve_node(e.get("target") or e.get("to"), nodes)
        if src is None or dst is None:
            issues.append({"level": "error",
                           "msg": f"edge #{i} unresolved endpoint {e.get('source')!r}->{e.get('target')!r}"})
            continue
        etype = e.get("type") or e.get("relation") or ("material" if kind == "apparatus" else "precedes")
        if etype not in FLOW_TYPES and etype not in LINK_TYPES and etype not in BIOREL_TYPES:
            issues.append({"level": "warning",
                           "msg": f"edge #{i} unknown type '{etype}', using 'unspecified'"})
            etype = "unspecified"
        # port anchoring (apparatus)
        from_port = to_port = None
        if kind == "apparatus":
            from_port = _find_port(by_id[src], e.get("from_port") or e.get("fromPort"))
            to_port = _find_port(by_id[dst], e.get("to_port") or e.get("toPort"))
            if (e.get("from_port") and not from_port) or (e.get("to_port") and not to_port):
                issues.append({"level": "warning", "code": "port_mismatch",
                               "msg": f"edge #{i} references an unknown port on {src}->{dst}"})
        eid = _safe_id(e.get("id"), used, f"e{i+1}")
        used.add(eid)
        srcs = e.get("sources") or e.get("evidence") or []
        if not srcs:
            issues.append({"level": "warning",
                           "msg": f"edge {eid} ({src}->{dst}) has no source evidence"})
        edges.append(new_edge(
            eid, src, dst, etype,
            flow_type=e.get("flow_type"),
            from_port=from_port, to_port=to_port,
            sources=srcs, confidence=e.get("confidence"),
            label=e.get("label"), uncertainty=e.get("uncertainty") or e.get("note"),
            note=e.get("note"),
            style=e.get("style") or {},
            head=e.get("head"),
            color=e.get("color"),
        ))
    # isolated nodes
    linked = set()
    for e in edges:
        linked.add(e["source"]); linked.add(e["target"])
    for n in nodes:
        if n["id"] not in linked:
            issues.append({"level": "warning",
                           "msg": f"node {n['id']} ({n['label']}) is isolated (no connections)"})
    return edges, issues


def detect_contradictions(edges):
    """Find contradictory or cyclic directed links.

    - same pair with opposite flow directions and both directed = conflict;
    - A->B and B->A of a directed causal/precedence type = cycle warning.
    """
    contradictions = []
    for e in edges:
        if not e["directed"]:
            continue
        rev = [o for o in edges
               if o["source"] == e["target"] and o["target"] == e["source"]
               and o["directed"] and o["id"] != e["id"]]
        if rev and e["id"] < rev[0]["id"]:
            contradictions.append({
                "pair": (e["source"], e["target"]),
                "kind": "bidirectional",
                "msg": f"directed edges both ways between {e['source']} and {e['target']} "
                       f"({e['id']}, {rev[0]['id']})",
            })
    return contradictions


def detect_kind(nodes, edges, explicit=None):
    if explicit in DIAGRAM_KINDS:
        return explicit
    if explicit is not None:
        return "apparatus"
    has_ports = any(n.get("ports") for n in nodes)
    has_stages = any(n.get("stage") for n in nodes)
    flow_types = {e["type"] for e in edges}
    if has_ports or flow_types & set(FLOW_TYPES) or any(n.get("qty", 1) != 1 for n in nodes):
        return "apparatus"
    if has_stages or flow_types & set(LINK_TYPES):
        return "route"
    if flow_types & set(BIOREL_TYPES):
        return "flow"   # biological mechanism / pathway
    return "route" if flow_types & {"precedes", "branch", "merge", "feedback", "parallel"} else "flow"
