"""Equipment glyphs, node shapes and edge semantics.

Reimplemented (from the shared public design, not copied) as pure-SVG string
helpers so apparatus figures show recognisable equipment instead of generic
boxes, and biological figures follow the one-visual-grammar conventions
(activate=arrow, inhibit=bar, bind=open circle, modify=labelled dot, …).
Only stdlib.
"""

def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))

# ---------------------------------------------------------------------------
# Edge semantics: type -> colour, dash, arrowhead marker id
# ---------------------------------------------------------------------------
SEMANTIC = {
    # apparatus / process
    "flow":       {"color": "#1a1a1a", "dash": "solid", "head": "arrow"},
    "sequence":   {"color": "#666666", "dash": "solid", "head": "arrow"},
    "signal":     {"color": "#2e7d32", "dash": "dotted", "head": "arrow"},
    "feedback":   {"color": "#b58a1f", "dash": "dashed", "head": "arrow"},
    # apparatus flow channels (kept distinct so material/energy/signal stay readable)
    "material":   {"color": "#1f6f8b", "dash": "solid", "head": "arrow"},
    "energy":     {"color": "#c0392b", "dash": "dashed", "head": "arrow"},
    "mechanical": {"color": "#6c3483", "dash": "dashdot", "head": "arrow"},
    "unspecified":{"color": "#7f8c8d", "dash": "short", "head": "open"},
    "unknown":   {"color": "#7f8c8d", "dash": "short", "head": "open"},
    # biological
    "activate":   {"color": "#0072b2", "dash": "solid", "head": "arrow"},
    "inhibit":    {"color": "#d55e00", "dash": "solid", "head": "tee"},
    "bind":       {"color": "#009e73", "dash": "solid", "head": "circle"},
    "modify":     {"color": "#cc79a7", "dash": "dashed", "head": "circfill"},
    "transport":  {"color": "#56b4e9", "dash": "dashed", "head": "open"},
    "express":    {"color": "#cc79a7", "dash": "solid", "head": "arrow"},
    "catalyze":   {"color": "#009e73", "dash": "solid", "head": "open"},
    "contain":    {"color": "#9a9a9a", "dash": "dotted", "head": "none"},
    # keep the older route/flow vocabulary working
    "precedes":   {"color": "#33475b", "dash": "solid", "head": "arrow"},
    "follows":    {"color": "#33475b", "dash": "solid", "head": "arrow"},
    "parallel":   {"color": "#777777", "dash": "dashed", "head": "none"},
    "branch":     {"color": "#33475b", "dash": "solid", "head": "arrow"},
    "merge":      {"color": "#33475b", "dash": "solid", "head": "arrow"},
    "depends_on": {"color": "#777777", "dash": "dotted", "head": "arrow"},
    "activates":  {"color": "#2e7d32", "dash": "solid", "head": "arrow"},
    "inhibits":   {"color": "#c0392b", "dash": "solid", "head": "tee"},
    "regulates":  {"color": "#33475b", "dash": "solid", "head": "arrow"},
    "translocates": {"color": "#33475b", "dash": "solid", "head": "arrow"},
    "binds":      {"color": "#777777", "dash": "solid", "head": "none"},
    "part_of":    {"color": "#6b4fb5", "dash": "solid", "head": "arrow"},
    "contains":   {"color": "#6b4fb5", "dash": "solid", "head": "arrow"},
}

# fallback marker ids used by svg._marker_defs
HEAD_MARKERS = {
    "arrow": "arrowhead", "tee": "teehead", "open": "openhead",
    "circle": "circhead", "circfill": "circfillhead", "none": "",
}


def edge_semantics(etype):
    return SEMANTIC.get(etype, {"color": "#555555", "dash": "solid", "head": "arrow"})


# ---------------------------------------------------------------------------
# Node category -> default shape + fill
# ---------------------------------------------------------------------------
KIND_SHAPE = {
    "protein": "round", "gene": "rect", "complex": "round", "cell": "ellipse",
    "material": "hexagon", "device": "rect", "sample": "vial", "step": "round",
    "phase": "chevron", "molecule": "hexagon", "ion": "circle", "data": "document",
    "concept": "round", "note": "note", "receptor": "round",
    "transcription_factor": "round", "kinase": "round", "phosphatase": "round",
    "enzyme": "round", "ligand": "circle", "drug": "circle", "rna": "round",
    "process": "stadium", "stage": "chevron", "decision": "diamond",
    "tank": "cylinder", "vessel": "cylinder", "reactor": "cylinder",
    "column": "cylinder", "pump": "rect", "valve": "rect", "filter": "rect",
    "exchanger": "rect", "separator": "cylinder", "heater": "rect", "cooler": "rect",
    "sensor": "rect", "controller": "rect", "instrument": "rect", "source": "round",
    "sink": "round", "unit": "rect", "start": "stadium", "end": "stadium",
    "group": "round", "other": "round",
}

KIND_FILL = {
    # bio
    "protein": ("#dcebf5", "#333333"), "gene": ("#fbebd0", "#333333"),
    "complex": ("#d9f0e8", "#333333"), "cell": ("#d9f0e8", "#333333"),
    "material": ("#fbebd0", "#333333"), "molecule": ("#f4e1ec", "#333333"),
    "ion": ("#f2f2f2", "#333333"), "receptor": ("#dcebf5", "#333333"),
    "transcription_factor": ("#dcebf5", "#333333"), "kinase": ("#dcebf5", "#333333"),
    "phosphatase": ("#dcebf5", "#333333"), "enzyme": ("#dcebf5", "#333333"),
    "ligand": ("#f2f2f2", "#333333"), "drug": ("#f2f2f2", "#333333"),
    "rna": ("#dcebf5", "#333333"), "note": ("#f0e442", "#333333"),
}


def node_shape(category):
    return KIND_SHAPE.get(category, "round")


def node_fill(category):
    return KIND_FILL.get(category)


# ---------------------------------------------------------------------------
# Node shapes (all coordinates are relative to the box x,y,w,h, in px)
# ---------------------------------------------------------------------------
def shape_svg(shape, x, y, w, h, fill, stroke, lw=1.2):
    """Return SVG markup for a node body of the given shape (no label)."""
    f = f'fill="{_esc(fill)}" stroke="{_esc(stroke)}" stroke-width="{lw}"'
    if shape == "rect":
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="2" {f}/>'
    if shape == "stadium":
        r = min(h / 2, w / 2)
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r:.1f}" {f}/>'
    if shape in ("round",):
        r = min(h / 3, 8)
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r:.1f}" {f}/>'
    if shape == "ellipse":
        return (f'<ellipse cx="{x + w / 2:.1f}" cy="{y + h / 2:.1f}" '
                f'rx="{w / 2:.1f}" ry="{h / 2:.1f}" {f}/>')
    if shape == "circle":
        r = min(w, h) / 2
        return (f'<circle cx="{x + w / 2:.1f}" cy="{y + h / 2:.1f}" r="{r:.1f}" {f}/>')
    if shape == "diamond":
        cx, cy = x + w / 2, y + h / 2
        pts = f"{cx:.1f},{y:.1f} {x + w:.1f},{cy:.1f} {cx:.1f},{y + h:.1f} {x:.1f},{cy:.1f}"
        return f'<polygon points="{pts}" {f}/>'
    if shape == "hexagon":
        k = h * 0.28
        cx, cy = x + w / 2, y + h / 2
        pts = (f"{x + k:.1f},{y:.1f} {x + w - k:.1f},{y:.1f} {x + w:.1f},{cy:.1f} "
               f"{x + w - k:.1f},{y + h:.1f} {x + k:.1f},{y + h:.1f} {x:.1f},{cy:.1f}")
        return f'<polygon points="{pts}" {f}/>'
    if shape == "document":
        pts = (f"{x:.1f},{y:.1f} {x + w:.1f},{y:.1f} {x + w:.1f},{y + h - 4:.1f} "
               f"{x + w - 4:.1f},{y + h:.1f} {x:.1f},{y + h:.1f}")
        return f'<polygon points="{pts}" {f}/>'
    if shape == "note":
        pts = (f"{x:.1f},{y:.1f} {x + w - 4:.1f},{y:.1f} {x + w:.1f},{y + 4:.1f} "
               f"{x + w:.1f},{y + h:.1f} {x:.1f},{y + h:.1f}")
        return f'<polygon points="{pts}" {f}/>'
    if shape == "chevron":
        k = min(6, w * 0.14)
        cx, cy = x + w / 2, y + h / 2
        pts = (f"{x:.1f},{y:.1f} {x + k:.1f},{cy:.1f} {x:.1f},{y + h:.1f} "
               f"{x + w - k:.1f},{y + h:.1f} {x + w:.1f},{cy:.1f} {x + w - k:.1f},{y:.1f}")
        return f'<polygon points="{pts}" {f}/>'
    if shape == "vial":
        bx, bw = x + w * 0.25, w * 0.5
        r = min(bw / 2, 3)
        return f'<rect x="{bx:.1f}" y="{y}" width="{bw:.1f}" height="{h}" rx="{r:.1f}" {f}/>'
    if shape == "cylinder":
        r = min(w / 2, 4)
        parts = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r:.1f}" {f}/>']
        parts.append(f'<ellipse cx="{x + w / 2:.1f}" cy="{y + h - 2:.1f}" '
                     f'rx="{w / 2:.1f}" ry="2.4" fill="white" stroke="{_esc(stroke)}" '
                     f'stroke-width="{lw}" opacity="0.5"/>')
        return "".join(parts)
    if shape == "transmembrane":
        r = min(4, w * 0.2)
        parts = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r:.1f}" {f}/>']
        for yy in (y + 1, y + h - 1):
            parts.append(f'<line x1="{x + 2:.1f}" y1="{yy:.1f}" x2="{x + w - 2:.1f}" '
                         f'y2="{yy:.1f}" stroke="{_esc(stroke)}" stroke-width="1.6"/>')
        return "".join(parts)
    if shape == "membrane":
        return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" '
                f'fill="#f6e7c8" stroke="{_esc(stroke)}" stroke-width="{lw}" opacity="0.9"/>')
    # default round
    r = min(h / 3, 8)
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r:.1f}" {f}/>'


# ---------------------------------------------------------------------------
# Equipment icons (line art, drawn inside the node body above the label)
# ---------------------------------------------------------------------------
def icon_svg(icon, cx, cy, s, color):
    """Return SVG markup for a small pictogram; s is the half-size in px."""
    kw = f'fill="white" stroke="{_esc(color)}" stroke-width="1"'
    parts = [f'<g data-icon="{_esc(icon)}">']
    if icon == "pump":
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{s:.1f}" {kw}/>')
        parts.append(f'<polygon points="{cx - s * .45:.1f},{cy + s * .4:.1f} '
                     f'{cx - s * .45:.1f},{cy - s * .4:.1f} {cx + s * .45:.1f},{cy + s * .1:.1f}" '
                     f'fill="{_esc(color)}" stroke="{_esc(color)}"/>')
    elif icon == "valve":
        parts.append(f'<polygon points="{cx - s:.1f},{cy - s * .6:.1f} {cx:.1f},{cy:.1f} '
                     f'{cx - s:.1f},{cy + s * .6:.1f}" {kw}/>')
        parts.append(f'<polygon points="{cx + s:.1f},{cy - s * .6:.1f} {cx:.1f},{cy:.1f} '
                     f'{cx + s:.1f},{cy + s * .6:.1f}" {kw}/>')
    elif icon == "flask":
        parts.append(f'<polygon points="{cx - s * .35:.1f},{cy + s:.1f} {cx + s * .35:.1f},{cy + s:.1f} '
                     f'{cx + s * .35:.1f},{cy:.1f} {cx + s * .8:.1f},{cy - s:.1f} '
                     f'{cx - s * .8:.1f},{cy - s:.1f} {cx - s * .35:.1f},{cy:.1f}" {kw}/>')
    elif icon == "furnace":
        parts.append(f'<rect x="{cx - s:.1f}" y="{cy - s * .8:.1f}" width="{2 * s:.1f}" '
                     f'height="{1.6 * s:.1f}" {kw}/>')
        for i in (-1, 0, 1):
            xx = cx + i * s * .45
            parts.append(f'<line x1="{xx:.1f}" y1="{cy - s * .5:.1f}" x2="{xx:.1f}" '
                         f'y2="{cy + s * .5:.1f}" stroke="{_esc(color)}" stroke-width="1"/>')
    elif icon == "reactor":
        parts.append(f'<rect x="{cx - s * .7:.1f}" y="{cy - s:.1f}" width="{1.4 * s:.1f}" '
                     f'height="{2 * s:.1f}" rx="2" {kw}/>')
    elif icon == "sensor":
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{s * .55:.1f}" {kw}/>')
        parts.append(f'<line x1="{cx:.1f}" y1="{cy + s * .55:.1f}" x2="{cx:.1f}" '
                     f'y2="{cy + s:.1f}" stroke="{_esc(color)}" stroke-width="1"/>')
        parts.append(f'<line x1="{cx - s * .3:.1f}" y1="{cy + s:.1f}" x2="{cx + s * .3:.1f}" '
                     f'y2="{cy + s:.1f}" stroke="{_esc(color)}" stroke-width="1"/>')
    elif icon == "balance":
        parts.append(f'<line x1="{cx:.1f}" y1="{cy - s:.1f}" x2="{cx:.1f}" '
                     f'y2="{cy + s * .7:.1f}" stroke="{_esc(color)}" stroke-width="1"/>')
        parts.append(f'<line x1="{cx - s * .8:.1f}" y1="{cy + s * .5:.1f}" x2="{cx + s * .8:.1f}" '
                     f'y2="{cy + s * .5:.1f}" stroke="{_esc(color)}" stroke-width="1"/>')
    elif icon == "computer":
        parts.append(f'<rect x="{cx - s:.1f}" y="{cy - s * .5:.1f}" width="{2 * s:.1f}" '
                     f'height="{1.3 * s:.1f}" {kw}/>')
        parts.append(f'<line x1="{cx - s * .8:.1f}" y1="{cy - s * .7:.1f}" x2="{cx + s * .8:.1f}" '
                     f'y2="{cy - s * .7:.1f}" stroke="{_esc(color)}" stroke-width="1"/>')
    elif icon == "cell":
        parts.append(f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{s:.1f}" ry="{s * .75:.1f}" {kw}/>')
    elif icon == "molecule":
        for dx, dy in ((-.5, .3), (.3, .45), (.1, -.45)):
            parts.append(f'<circle cx="{cx + dx * s:.1f}" cy="{cy + dy * s:.1f}" '
                         f'r="{s * .22:.1f}" {kw}/>')
    parts.append('</g>')
    return "".join(parts)


# ---------------------------------------------------------------------------
# Legend: semantic edge entries (from used types) + category swatches
# ---------------------------------------------------------------------------
def semantic_legend_entries(edge_types):
    """Return the list of edge semantic entries for the legend, in a stable order."""
    out = []
    for t in sorted(edge_types):
        if t in SEMANTIC and t not in ("follows", "depends_on", "parallel"):
            out.append({"type": t, "sem": SEMANTIC[t]})
    return out
