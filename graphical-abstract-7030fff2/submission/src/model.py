"""Data model and default style for a graphical abstract.

The reasoning agent writes a ``spec.json`` (science content + sources); this
module only normalizes style/geometry and provides the fixed, deterministic
visual vocabulary.  It never invents scientific content.
"""

# -- relation kinds ---------------------------------------------------------
# kind -> how the edge is drawn.  This is the single place where "association"
# is kept visually distinct from "confirmed causal" so a correlation is never
# silently upgraded to a cause in the figure.
#   arrow: "arrow" solid | "tee" inhibition bar | "open" hollow | "dots" both ends | None
#   badge: short glyph rendered on a white disc at the edge midpoint (P, Ub, ...)
RELATION_KINDS = {
    "causes":     {"arrow": "arrow",     "dash": None,    "label": "导致/促进"},
    "inhibits":   {"arrow": "tee",       "dash": None,    "label": "抑制"},
    "promotes":   {"arrow": "arrow",     "dash": None,    "label": "促进"},
    "activates":  {"arrow": "arrow",     "dash": None,    "label": "激活"},
    "correlates": {"arrow": None,        "dash": "6,4",   "label": "相关(非因果)"},
    "associates": {"arrow": None,        "dash": "6,4",   "label": "关联"},
    "association": {"arrow": "dots",     "dash": "6,4",   "label": "关联"},
    "sequence":   {"arrow": "arrow",     "dash": "2,3",   "label": "时序"},
    "contains":   {"arrow": None,        "dash": None,    "label": "包含"},
    "member":     {"arrow": None,        "dash": None,    "label": "属于"},
    "transforms": {"arrow": "arrow",     "dash": None,    "label": "转化为"},
    "converts":   {"arrow": "open",      "dash": None,    "label": "转化为"},
    "binds":      {"arrow": None,        "dash": None,    "label": "结合"},
    "regulates":  {"arrow": "open",      "dash": None,    "label": "调控(方向未明)"},
    "phosphorylates":      {"arrow": "arrow", "dash": None,   "badge": "P",  "label": "磷酸化"},
    "dephosphorylates":    {"arrow": "arrow", "dash": None,   "badge": "−P", "label": "去磷酸化"},
    "ubiquitinates":       {"arrow": "arrow", "dash": None,   "badge": "Ub", "label": "泛素化"},
    "recruits":            {"arrow": "open",  "dash": None,   "label": "招募"},
    "translocation":       {"arrow": "arrow", "dash": "6,5",  "label": "易位"},
    "translocates":        {"arrow": "arrow", "dash": "6,5",  "label": "易位"},
    "transcription_up":    {"arrow": "arrow", "dash": "6,5",  "label": "转录激活"},
    "transcription_down":  {"arrow": "tee",   "dash": "6,5",  "label": "转录抑制"},
}
# Causal vs associative: an edge whose kind is below MUST NOT render a solid
# causal arrowhead.  The layout/validate pass asserts this too.
NON_CAUSAL_KINDS = {"correlates", "associates", "association", "contains",
                    "member", "binds", "regulates"}

# -- entity roles (controlled vocabulary) ------------------------------------
# Italic roles are typographic declarations: gene/mRNA/miRNA/species names are
# italicized by convention; proteins stay upright.
ENTITY_ROLES = {
    "gene", "mrna", "mirna", "protein", "kinase", "phosphatase", "enzyme",
    "complex", "family", "ligand", "receptor", "transporter", "ion",
    "small_molecule", "tf", "cell", "tissue", "organism", "process",
    "stimulus", "material", "device", "sample", "species", "drug",
    "inhibitor", "antibody", "target", "biomarker", "phenotype", "outcome",
}
ITALIC_ROLES = {"gene", "mrna", "mirna", "species"}
# Roles that live in / on the plasma membrane band.
MEMBRANE_ROLES = {"receptor", "transporter"}

# -- compartments -------------------------------------------------------------
# Default top-down ordering used when the spec does not declare compartments.
DEFAULT_COMPARTMENTS = [
    {"id": "not_specified", "label": "cellular localization not specified", "order": -1, "style": "dashed"},
    {"id": "extracellular", "label": "Extracellular", "order": 0, "style": None},
    {"id": "membrane", "label": "Plasma membrane", "order": 1, "style": "membrane"},
    {"id": "cytoplasm", "label": "Cytoplasm", "order": 2, "style": None},
    {"id": "organelle", "label": "Organelle", "order": 3, "style": None},
    {"id": "nucleus", "label": "Nucleus", "order": 4, "style": None},
]


# -- default palette: distinguishable in color + grayscale, with hatches ------
PALETTE = [
    {"name": "blue",    "hex": "#1f77b4", "grayscale": "#5b5b5b"},
    {"name": "orange",  "hex": "#ff7f0e", "grayscale": "#8a8a8a"},
    {"name": "green",   "hex": "#2ca02c", "grayscale": "#707070"},
    {"name": "red",     "hex": "#d62728", "grayscale": "#4a4a4a"},
    {"name": "purple",  "hex": "#9467bd", "grayscale": "#767676"},
    {"name": "brown",   "hex": "#8c564b", "grayscale": "#6d6d6d"},
    {"name": "teal",    "hex": "#17becf", "grayscale": "#818181"},
    {"name": "gray",    "hex": "#7f7f7f", "grayscale": "#7f7f7f"},
]
HATCHES = ["", "///", "\\\\\\", "xxx", "...", "+++", "|||", "ooo"]


def palette_hex(i):
    return PALETTE[i % len(PALETTE)]["hex"]


def palette_grayscale(i):
    return PALETTE[i % len(PALETTE)]["grayscale"]


def hatch(i):
    return HATCHES[i % len(HATCHES)]


DEFAULT_STYLE = {
    "font_family": "Noto Sans CJK SC, Noto Sans, sans-serif",
    "title_size": 44,
    "heading_size": 32,
    "body_size": 26,
    "small_size": 23,
    "caption_size": 21,
    "panel_radius": 12,
    "panel_fill": "#fbfcfe",
    "panel_stroke": "#33475b",
    "ink": "#1f2733",
    "muted": "#5b6773",
    "grid": "#c8d0da",
    "background": "#ffffff",
    "accent": "#1f77b4",
    "warn": "#d62728",
    "arrow_width": 2.0,
    "padding": 24,
    "panel_gap": 24,
}


def default_style(overrides):
    """Return a merged style dict; unknown keys fall back to defaults."""
    style = dict(DEFAULT_STYLE)
    if isinstance(overrides, dict):
        for k, v in overrides.items():
            if v is not None:
                style[k] = v
    return style


CANVAS_DEFAULTS = {"width": 1600, "height": 900, "dpi": 300, "unit": "px"}


def default_canvas(spec_canvas):
    canvas = dict(CANVAS_DEFAULTS)
    if isinstance(spec_canvas, dict):
        for k, v in spec_canvas.items():
            if v is not None:
                canvas[k] = v
    # guard against absurd sizes
    canvas["width"] = max(320, min(4000, int(canvas["width"])))
    canvas["height"] = max(240, min(4000, int(canvas["height"])))
    return canvas


# -- layout templates --------------------------------------------------------
# A two-arm "comparison" template is intentionally NOT provided: the spec schema
# carries a single question/method/result/conclusion, so a per-arm split cannot
# be derived mechanically.  Two-condition studies are served by `center` (two
# entities + a central chart) or `staged` (row per element).
TEMPLATES = ("flow", "center", "staged", "panel")


def panel_roles():
    return ("question", "method", "result", "conclusion")
