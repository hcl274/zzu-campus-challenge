"""Core data model for source-grounded apparatus & technical-route diagrams.

The pipeline turns *real* experimental material into an editable diagram by
keeping three kinds of information explicit and machine-checkable:

1. **apparatus** — parts with ports, plus port-to-port connections that carry a
   material / energy / signal / mechanical flow;
2. **route** — stages and steps with inputs/outputs, plus precedence /
   parallel / branch / merge / feedback links;
3. **provenance** — every part, step, connection and link carries ``sources``
   (locator + quote) so each drawn object can be traced back to the material.

Everything is a plain JSON-serializable dict, so the reasoning agent writes a
``spec.json`` and the deterministic pipeline (layout, SVG, checks, export) only
draws what the spec actually contains.  Nothing is invented here.
"""

import json

# ---- diagram kinds ---------------------------------------------------------
DIAGRAM_KINDS = ("apparatus", "route", "flow")

# ---- node categories (apparatus parts / route elements) ---------------------
NODE_CATEGORIES = {
    "vessel":      "container/reaction vessel",
    "reactor":     "reactor",
    "tank":        "storage tank",
    "pump":        "pump",
    "valve":       "valve",
    "mixer":       "mixer/stirrer",
    "heater":      "heater",
    "cooler":      "cooler",
    "exchanger":   "heat exchanger",
    "separator":   "separator",
    "column":      "column",
    "filter":      "filter",
    "sensor":      "sensor/probe",
    "controller":  "controller",
    "source":      "source/feed",
    "sink":        "sink/waste/outlet",
    "instrument":  "instrument",
    "unit":        "generic unit operation",
    "process":     "process step",
    "stage":       "stage / milestone",
    "decision":    "decision / branch point",
    "start":       "start",
    "end":         "end",
    "concept":     "concept / note",
    "group":       "group",
    "other":       "other",
    # biological mechanism entities (figure03-style sources)
    "protein":          "protein",
    "gene":             "gene",
    "rna":              "RNA",
    "complex":          "complex",
    "small_molecule":   "small molecule / metabolite",
    "metabolite":       "metabolite",
    "receptor":         "receptor",
    "ligand":           "ligand",
    "enzyme":           "enzyme",
    "transcription_factor": "transcription factor",
    "membrane":         "membrane",
    "compartment":      "compartment",
    "organelle":        "organelle",
    "cell":             "cell",
    "tissue":           "tissue",
}

# ---- flow types carried by apparatus connections ----------------------------
FLOW_TYPES = {
    # type -> (directed, line_style, meaning)
    "material":   (True,  "solid",      "material flow (物料流)"),
    "energy":     (True,  "dashed",     "energy flow (能量流)"),
    "signal":     (True,  "dotted",     "signal/information flow (信号流)"),
    "mechanical": (True,  "dashdot",    "mechanical coupling (机械连接)"),
    "unspecified":(False, "solid",      "connection, flow type not stated"),
}

# ---- route link types --------------------------------------------------------
LINK_TYPES = {
    # type -> (directed, arrow, line_style)
    "precedes":  (True,  "arrow", "solid"),
    "follows":   (True,  "arrow", "solid"),
    "parallel":  (False, "none",  "dashed"),
    "branch":    (True,  "arrow", "solid"),
    "merge":     (True,  "arrow", "solid"),
    "feedback":  (True,  "arrow", "dashed"),
    "depends_on":(True,  "arrow", "dotted"),
}

# ---- biological mechanism relation types (figure03-style sources) ------------
BIOREL_TYPES = {
    # type -> (directed, arrow, line_style); arrow is a legacy hint, the SVG
    # head is chosen by glyphs.SEMANTIC
    "activates":    (True,  "arrow", "solid"),
    "inhibits":     (True,  "tee",   "solid"),
    "regulates":    (True,  "arrow", "solid"),
    "translocates": (True,  "arrow", "solid"),
    "binds":        (False, "none",  "solid"),
    "part_of":      (True,  "arrow", "solid"),
    "contains":     (True,  "arrow", "solid"),
    # canonical biological relation names (shared public vocabulary)
    "activate":     (True,  "arrow", "solid"),
    "inhibit":      (True,  "tee",   "solid"),
    "bind":         (False, "none",  "solid"),
    "modify":       (True,  "arrow", "dashed"),
    "transport":    (True,  "arrow", "dashed"),
    "express":      (True,  "arrow", "solid"),
    "catalyze":     (True,  "arrow", "solid"),
    "contain":      (False, "none",  "dotted"),
}

PORT_SIDES = ("left", "right", "top", "bottom")
PORT_DIRECTIONS = ("in", "out", "io", "unknown")

STYLE_DEFAULT = {
    "font_family": 'Arial, "Helvetica Neue", "Noto Sans", "Noto Sans CJK SC", sans-serif',
    "font_size": 12,
    "node_fill": "#eef3f8",
    "node_stroke": "#33475b",
    "node_radius": 6,
    "edge_stroke": "#33475b",
    "edge_width": 1.4,
    "port_size": 7,
    "canvas_margin": 44,
    "min_node_w": 88,
    "min_node_h": 40,
    "node_h_pad": 16,
    "node_v_pad": 10,
    "node_gap": 26,
    "grid_x": 190,
    "grid_y": 110,
    "lane_gap": 34,
    "background": "#ffffff",
}


def new_source(locator, quote, kind="text_span"):
    return {"id": "src", "locator": str(locator), "quote": str(quote)[:400], "kind": kind}


def new_port(port_id, side, label=None, kind=None, sources=None, direction=None):
    side = side if side in PORT_SIDES else "left"
    direction = direction if direction in PORT_DIRECTIONS else "unknown"
    return {
        "id": str(port_id).strip(),
        "side": side,
        "label": (str(label).strip() if label else None),
        "kind": kind or "unspecified",
        "direction": direction,   # in | out | io | unknown
        "sources": sources or [],
    }


def new_node(node_id, label, category=None, ports=None, qty=None, attrs=None,
             stage=None, inputs=None, outputs=None, sources=None, style=None,
             uncertainty=None, milestone=None, compartment=None, sub=None,
             shape=None, icon=None, italic=None, fill=None):
    """Normalized node.  ``ports`` make it an apparatus part; ``stage`` and
    ``inputs``/``outputs`` make it a route step; ``compartment`` places a
    biological entity inside a membrane/cytosol/nucleus band; ``shape``/``icon``
    select the glyph; ``sub`` is the secondary parameter line."""
    st = dict(style or {})
    if fill and not st.get("fill"):
        st["fill"] = fill
    return {
        "id": node_id,
        "label": str(label).strip(),
        "category": category or "unit",
        "ports": ports or [],          # [{id, side, label, kind, sources}]
        "qty": qty if qty is not None else 1,
        "attrs": attrs or {},          # {name: {value, unit, source}}
        "stage": stage or None,
        "compartment": compartment or None,
        "inputs": inputs or [],
        "outputs": outputs or [],
        "milestone": bool(milestone),
        "sources": sources or [],
        "style": st,
        "uncertainty": uncertainty or None,
        "sub": str(sub).strip() if sub else None,
        "shape": shape or None,
        "icon": icon or None,
        "italic": bool(italic),
    }


def new_edge(edge_id, source, target, etype, flow_type=None, from_port=None,
             to_port=None, sources=None, confidence=None, label=None,
             uncertainty=None, style=None, head=None, color=None, note=None):
    """Normalized edge.  ``from_port``/``to_port`` anchor the ends to ports on
    the source/target nodes (apparatus); ``etype`` is a FLOW_TYPES key for
    apparatus connections or a LINK_TYPES key for route links."""
    if etype in FLOW_TYPES:
        directed, line, _ = FLOW_TYPES[etype]
        arrow = "arrow" if directed else "none"
    elif etype in LINK_TYPES:
        directed, arrow, line = LINK_TYPES[etype]
    elif etype in BIOREL_TYPES:
        directed, arrow, line = BIOREL_TYPES[etype]
    else:
        directed, arrow, line = True, "arrow", "solid"
    st = dict(style or {})
    if color:
        st["color"] = color
    return {
        "id": edge_id,
        "source": source,
        "target": target,
        "type": etype,
        "flow_type": flow_type or etype,
        "note": note or None,
        "from_port": from_port or None,
        "to_port": to_port or None,
        "directed": bool(directed),
        "arrow": arrow,
        "line": line,
        "head": head or None,
        "label": (str(label).strip() if label else None),
        "sources": sources or [],
        "confidence": confidence,
        "uncertainty": uncertainty or None,
        "style": st,
    }


def default_style(overrides=None):
    s = dict(STYLE_DEFAULT)
    if overrides:
        s.update(overrides)
    return s


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def dump_json(obj, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return path
