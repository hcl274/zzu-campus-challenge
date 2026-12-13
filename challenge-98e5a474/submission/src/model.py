"""Core data model for editable scientific diagrams.

All objects are plain JSON-serializable dicts so they round-trip through
files and can be written by the reasoning agent and consumed by the layout /
SVG / export / validation stages without a Python import of this module.

Stable IDs and explicit provenance are the backbone of the whole pipeline:
every entity and every relation carries ``sources`` (locator + quote), and
uncertain or unsupported claims are recorded instead of being silently
invented.
"""

import json

RELATION_TYPES = {
    # semantic type -> (is_directed, arrow_head, default_line)
    "precedes":      (True,  "arrow",   "solid"),   # A happens before B
    "follows":       (True,  "arrow",   "solid"),   # A happens after B
    "causes":        (True,  "arrow",   "solid"),   # A -> B causal
    "activates":     (True,  "arrow",   "solid"),   # A -> B positive
    "inhibits":      (True,  "tee",     "solid"),   # A -| B negative
    "regulates":     (True,  "arrow",   "solid"),   # A -> B (sign unknown)
    "interacts":     (False, "none",    "solid"),   # undirected interaction
    "part_of":       (True,  "arrow",   "solid"),   # A is contained in B (A -> B)
    "contains":      (True,  "arrow",   "solid"),   # A contains B (A -> B)
    "parallel":      (False, "none",    "dashed"),  # sibling / same level
    "spatial":       (False, "none",    "dotted"),  # physical adjacency
    "corresponds_to":(False, "none",    "dotted"),  # mapping / legend link
}

# Canonical arrow head shapes
ARROW_TYPES = {"arrow", "tee", "none", "circle", "diamond"}

LAYOUT_TYPES = ("flow", "hierarchy", "concept", "grid")

STYLE_DEFAULT = {
    "font_family": 'Arial, "Helvetica Neue", "Noto Sans", "Noto Sans CJK SC", sans-serif',
    "font_size": 12,
    "node_fill": "#eef3f8",
    "node_stroke": "#33475b",
    "node_radius": 6,
    "edge_stroke": "#33475b",
    "edge_width": 1.4,
    "canvas_margin": 40,
    "min_node_w": 72,
    "min_node_h": 34,
    "node_h_pad": 14,
    "node_v_pad": 9,
    "grid_x": 150,
    "grid_y": 90,
    "background": "#ffffff",
}


def new_entity(entity_id, label, category=None, attrs=None, sources=None,
               style=None, uncertainty=None):
    """Create a normalized entity dict."""
    return {
        "id": entity_id,
        "label": str(label).strip(),
        "category": category or "concept",
        "attrs": attrs or {},           # {name: {"value":..., "unit":..., "source":...}}
        "sources": sources or [],       # list of source dicts
        "style": style or {},
        "uncertainty": uncertainty or None,
    }


def new_relation(relation_id, source_id, target_id, rtype, sources=None,
                 confidence=None, uncertainty=None, style=None):
    """Create a normalized relation dict."""
    rtype = rtype if rtype in RELATION_TYPES else "regulates"
    directed, arrow, line = RELATION_TYPES[rtype]
    return {
        "id": relation_id,
        "source": source_id,
        "target": target_id,
        "type": rtype,
        "directed": directed,
        "arrow": arrow,
        "line": line,
        "sources": sources or [],
        "confidence": confidence,        # "high" | "medium" | "low" | None
        "uncertainty": uncertainty or None,
        "style": style or {},
    }


def new_source(locator, quote, kind="text_span"):
    return {"id": "src", "locator": str(locator), "quote": str(quote)[:400], "kind": kind}


def new_compartment(cid, label, members=None, style=None, sources=None):
    """A nested container: groups entities into a visual compartment.

    Compartments are drawn as light rounded containers (NOT as edges), which
    is the required graphic grammar for containment / part_of relations.
    """
    return {
        "id": str(cid),
        "label": str(label).strip(),
        "members": list(members or []),   # entity ids
        "style": style or {},
        "sources": sources or [],
    }


JOURNAL_PRESETS = {
    "nature_single": {"canvas_width_mm": 89, "min_font_pt": 5, "min_stroke_pt": 0.5, "base_font_pt": 7},
    "nature_double": {"canvas_width_mm": 183, "min_font_pt": 5, "min_stroke_pt": 0.5, "base_font_pt": 7},
    "science": {"canvas_width_mm": 88, "min_font_pt": 5, "min_stroke_pt": 0.5, "base_font_pt": 7},
    "cell": {"canvas_width_mm": 85, "min_font_pt": 5, "min_stroke_pt": 0.5, "base_font_pt": 7},
    "elsevier": {"canvas_width_mm": 90, "min_font_pt": 5, "min_stroke_pt": 0.5, "base_font_pt": 7},
}


def apply_preset(style, name):
    """Merge a journal preset's typographic floors into the style."""
    p = JOURNAL_PRESETS.get(str(name or "").lower())
    if not p:
        return dict(style)
    out = dict(style)
    out["preset"] = name
    out["canvas_width_mm"] = p["canvas_width_mm"]
    if not out.get("font_size"):
        out["font_size"] = p["base_font_pt"]
    if not out.get("min_font_pt"):
        out["min_font_pt"] = p["min_font_pt"]
    if not out.get("min_stroke_pt"):
        out["min_stroke_pt"] = p["min_stroke_pt"]
    return out


def default_style(overrides=None):
    s = dict(STYLE_DEFAULT)
    if overrides:
        s.update(overrides)
    if s.get("preset"):
        s = apply_preset(s, s["preset"])
    return s


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def dump_json(obj, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return path
