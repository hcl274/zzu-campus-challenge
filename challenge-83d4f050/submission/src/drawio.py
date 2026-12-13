"""Emit editable draw.io / mxGraph diagrams from the same layout objects that
drive ``svg.generate_svg``.

One layout object feeds two editable sources (SVG and draw.io), so canvas
size, node geometry, labels, compartments, edge arrow heads and the legend
stay consistent between both files. This module is standalone and uses only
the Python standard library: the uncompressed draw.io XML is assembled with
plain deterministic string formatting, every attribute value is XML-escaped,
and cells are emitted in a fixed order so the same layout always produces
byte-identical output (no timestamps, no generated ids, no set iteration).

mxGraph conventions enforced here:

  * root cells ``0`` (model root) and ``1`` (default parent layer) come first,
  * compartments are emitted before entity vertices so they stay in the
    background of the drawing,
  * edges are REAL connectors — ``<mxCell edge="1" parent="1" source=".."
    target="..">`` referencing the actual entity cell ids, never floating
    shapes — so draw.io keeps them attached while nodes are moved around,
  * the legend is a single text cell placed at the bottom of the canvas.

Coordinate space: layout coordinates are SVG pixels at 96 dpi and draw.io
uses the same px space, so geometry is copied verbatim. ``PT_TO_PX``
(96 px / 72 pt) is exposed for any pt-based style constant.

Category / arrow style mapping (mirrors ``model.py`` semantics, duplicated
here so the module stays importable on its own):

  * molecule / small_molecule / metabolite -> ellipse shape,
  * process -> dashed box, phenotype -> hexagon,
  * protein_complex / complex -> double border approximated with strokeWidth=2,
  * gene/rna italic labels -> fontStyle=3, upright labels -> fontStyle=1,
  * activation -> filled block arrow, open arrow -> hollow block,
    inhibition -> T bar (endArrow=dash), modification -> hollow circle.
"""

PT_TO_PX = 96 / 72

# ---------------------------------------------------------------------------
# small deterministic helpers
# ---------------------------------------------------------------------------

def _esc(value):
    """Escape a value for safe use inside an XML attribute."""
    return (str(value)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))


def _num(value, default=0):
    """Format a number deterministically: ints stay ints, floats are trimmed."""
    try:
        f = float(value)
    except (TypeError, ValueError):
        f = float(default)
    if abs(f - round(f)) < 1e-9:
        return str(int(round(f)))
    s = "{:.4f}".format(f).rstrip("0").rstrip(".")
    if s in ("", "-", "-0"):
        s = "0"
    return s


def _unique_strs(items, fallback=()):
    """Deduplicate in order, dropping None/blank entries; stable."""
    out, seen = [], set()
    for item in list(items or []) + list(fallback or []):
        if item is None:
            continue
        s = str(item).strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


# ---------------------------------------------------------------------------
# style builders (public interface)
# ---------------------------------------------------------------------------

_MOLECULE_CATEGORIES = ("molecule", "small_molecule", "metabolite")
_COMPLEX_CATEGORIES = ("protein_complex", "complex")


def _node_style(e):
    """Build the draw.io style string for one entity cell.

    Base: ``rounded=1;whiteSpace=wrap;html=1;fillColor=..;strokeColor=..;
    fontSize=12;fontStyle=<3 italic | 1 upright>;`` with the category
    specialisations from the module docstring.
    """
    category = str(e.get("category") or "").lower()
    fill = e.get("fill") or "#eef3f8"
    stroke = e.get("stroke") or "#33475b"
    font_style = 3 if e.get("italic") else 1
    parts = []
    if category in _MOLECULE_CATEGORIES:
        parts.append("ellipse;")
    parts.append(
        "rounded=1;whiteSpace=wrap;html=1;"
        "fillColor={};strokeColor={};fontSize=12;fontStyle={};".format(
            _esc(fill), _esc(stroke), font_style))
    if category == "process":
        parts.append("dashed=1;dashPattern=6 4;")
    elif category == "phenotype":
        parts.append("shape=hexagon;perimeter=hexagonPerimeter2;size=0.12;")
    elif category in _COMPLEX_CATEGORIES:
        parts.append("strokeWidth=2;")
    return "".join(parts)


def _edge_style(r):
    """Build the draw.io style string for one relation cell.

    Base: ``edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;fontSize=10;
    strokeColor=#33475b;`` plus the arrow-head mapping (arrow -> filled
    block, open -> hollow block, tee -> dash T bar, circle -> hollow oval,
    none -> no arrow) and the line mapping (dashed/dotted dash patterns).
    """
    parts = ["edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;fontSize=10;"
             "strokeColor=#33475b;"]
    arrow = str(r.get("arrow") or "none")
    if arrow == "arrow" and r.get("directed", True):
        parts.append("endArrow=block;endFill=1;endSize=6;")
    elif arrow == "open":
        parts.append("endArrow=block;endFill=0;endSize=6;")
    elif arrow == "tee":
        parts.append("endArrow=dash;")   # mxGraph "dash" end renders as a T bar
    elif arrow == "circle":
        parts.append("endArrow=oval;endFill=0;endSize=4;")
    else:                                # "none" or an undirected "arrow"
        parts.append("endArrow=none;")
    line = str(r.get("line") or "solid")
    if line == "dashed":
        parts.append("dashed=1;dashPattern=8 5;")
    elif line == "dotted":
        parts.append("dashed=1;dashPattern=3 4;")
    return "".join(parts)


def _compartment_style(c):
    """Build the draw.io style string for one compartment container.

    Base: ``rounded=1;dashed=1;dashPattern=8 5;html=1;fillColor=none;
    strokeColor=#9aa0a6;fontSize=12;verticalAlign=top;align=left;`` (label
    in the top-left corner); ``membrane`` adds strokeWidth=2, ``nucleus``
    switches to the tighter dashPattern 3 4.
    """
    shape = str(c.get("shape") or "box").lower()
    parts = ["rounded=1;dashed=1;dashPattern=8 5;html=1;fillColor=none;"
             "strokeColor=#9aa0a6;fontSize=12;verticalAlign=top;align=left;"]
    if shape == "membrane":
        parts.append("strokeWidth=2;")
    elif shape == "nucleus":
        parts.append("dashPattern=3 4;")
    return "".join(parts)


# ---------------------------------------------------------------------------
# legend
# ---------------------------------------------------------------------------

_ARROW_GLYPH = {"arrow": "\u2192", "open": "\u21e2", "tee": "\u22a3",
                "circle": "\u25cf", "none": "\u2014"}

# semantic relation type -> arrow head, mirrors model.RELATION_TYPES so the
# legend can annotate types listed in ``legend_relation_types`` even when the
# layout itself carries no relation of that type.
_TYPE_ARROW = {
    "activates": "arrow", "stimulates": "arrow", "produces": "arrow",
    "catalyzes": "arrow", "converts": "arrow", "precedes": "arrow",
    "part_of": "arrow", "contains": "arrow",
    "inhibits": "tee", "represses": "tee",
    "regulates": "open", "translocates": "open", "transports": "open",
    "modifies": "circle", "phosphorylates": "circle",
    "dephosphorylates": "circle", "ubiquitinates": "circle",
    "binds": "none", "interacts": "none", "associates": "none",
}


def _legend_text(layout):
    """One-line legend, e.g.
    ``Legend — protein / gene / phosphorylates (●) / inhibits (⊣)``."""
    cats = _unique_strs(layout.get("legend_categories"),
                        [e.get("category") or "other"
                         for e in layout.get("entities") or []])
    types = _unique_strs(layout.get("legend_relation_types"),
                         [r.get("type") for r in layout.get("relations") or []])
    arrow_by_type = {}
    for r in layout.get("relations") or []:
        t = str(r.get("type") or "")
        if t and t not in arrow_by_type:
            arrow_by_type[t] = str(r.get("arrow") or "none")
    pieces = []
    if cats:
        pieces.append(" / ".join(cats))
    if types:
        pieces.append(" / ".join(
            "{} ({})".format(
                t,
                _ARROW_GLYPH.get(arrow_by_type.get(t)
                                 or _TYPE_ARROW.get(t, "arrow"), "\u2192"))
            for t in types))
    return "Legend \u2014 " + " / ".join(pieces)


# ---------------------------------------------------------------------------
# full-file emitter (public interface)
# ---------------------------------------------------------------------------

def to_drawio(layout, title="pathway"):
    """Serialize a layout dict into complete uncompressed .drawio XML.

    Structure::

        <mxfile><diagram name=title><mxGraphModel dx dy grid gridSize ...>
          <root>
            <mxCell id="0"/> <mxCell id="1" parent="0"/>
            compartments (background containers) -> entities -> edges
            (real source/target connectors) -> legend text cell.
          </root>
        </mxGraphModel></diagram></mxfile>

    Deterministic: identical input layouts yield byte-identical output.
    """
    canvas = layout.get("canvas") or {}
    cw = float(canvas.get("width", 1600) or 1600)
    ch = float(canvas.get("height", 1200) or 1200)

    lines = ['<?xml version="1.0" encoding="UTF-8"?>']
    lines.append('<mxfile host="app.diagrams.net" type="device">')
    lines.append('  <diagram id="diagram-1" name="{}">'.format(_esc(title)))
    lines.append('    <mxGraphModel dx="0" dy="0" grid="0" gridSize="10" '
                 'guides="1" tooltips="1" connect="1" arrows="1" fold="1" '
                 'page="0" pageScale="1" pageWidth="{w}" pageHeight="{h}" '
                 'math="0" shadow="0">'.format(w=_num(cw), h=_num(ch)))
    lines.append('      <root>')
    lines.append('        <mxCell id="0"/>')
    lines.append('        <mxCell id="1" parent="0"/>')

    used_ids = {"0", "1"}

    # 1) compartments first: background containers behind everything.
    for comp in layout.get("compartments") or []:
        cid = str(comp.get("id") or "").strip()
        if not cid or cid in used_ids:
            continue
        used_ids.add(cid)
        lines.append('        <mxCell id="{id}" value="{value}" style="{style}" '
                     'vertex="1" parent="1">'.format(
                         id=_esc(cid), value=_esc(comp.get("label") or ""),
                         style=_esc(_compartment_style(comp))))
        lines.append('          <mxGeometry x="{x}" y="{y}" width="{w}" '
                     'height="{h}" as="geometry"/>'.format(
                         x=_num(comp.get("x", 0)), y=_num(comp.get("y", 0)),
                         w=_num(comp.get("w", 120)), h=_num(comp.get("h", 80))))
        lines.append('        </mxCell>')

    # 2) entity vertices; geometry x/y/width/height copied from the layout.
    entity_ids = set()
    for ent in layout.get("entities") or []:
        eid = str(ent.get("id") or "").strip()
        if not eid or eid in used_ids:
            continue
        used_ids.add(eid)
        entity_ids.add(eid)
        lines.append('        <mxCell id="{id}" value="{value}" style="{style}" '
                     'vertex="1" parent="1">'.format(
                         id=_esc(eid), value=_esc(ent.get("label") or ""),
                         style=_esc(_node_style(ent))))
        lines.append('          <mxGeometry x="{x}" y="{y}" width="{w}" '
                     'height="{h}" as="geometry"/>'.format(
                         x=_num(ent.get("x", 0)), y=_num(ent.get("y", 0)),
                         w=_num(ent.get("w", 120)), h=_num(ent.get("h", 40))))
        lines.append('        </mxCell>')

    # 3) edges as real connectors between existing entity cells.
    for rel in layout.get("relations") or []:
        rid = str(rel.get("id") or "").strip()
        src = str(rel.get("source") or "").strip()
        dst = str(rel.get("target") or "").strip()
        if not rid or src not in entity_ids or dst not in entity_ids:
            continue  # dangling edges would corrupt the mxGraph model
        eid = "edge-" + rid
        if eid in used_ids:
            continue
        used_ids.add(eid)
        label = rel.get("label")
        value = ' value="{}"'.format(_esc(label)) if label else ""
        lines.append('        <mxCell id="{id}"{value} style="{style}" '
                     'edge="1" parent="1" source="{src}" target="{dst}">'.format(
                         id=_esc(eid), value=value, style=_esc(_edge_style(rel)),
                         src=_esc(src), dst=_esc(dst)))
        lines.append('          <mxGeometry relative="1" as="geometry"/>')
        lines.append('        </mxCell>')

    # 4) legend text cell at the bottom of the canvas.
    legend = _legend_text(layout)
    lid = "legend"
    suffix = 1
    while lid in used_ids:
        lid = "legend-{}".format(suffix)
        suffix += 1
    used_ids.add(lid)
    lines.append('        <mxCell id="{id}" value="{value}" '
                 'style="text;html=1;align=left;fontSize=11;" vertex="1" '
                 'parent="1">'.format(id=_esc(lid), value=_esc(legend)))
    lines.append('          <mxGeometry x="20" y="{y}" width="{w}" height="20" '
                 'as="geometry"/>'.format(y=_num(max(4.0, ch - 30)),
                                          w=_num(max(40.0, cw - 40))))
    lines.append('        </mxCell>')

    lines.append('      </root>')
    lines.append('    </mxGraphModel>')
    lines.append('  </diagram>')
    lines.append('</mxfile>')
    return "\n".join(lines) + "\n"


def save_drawio(path, text):
    """Write draw.io XML text to a UTF-8 file and return the path."""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path
