"""Core data model for editable biological mechanism / pathway diagrams.

Everything is a plain JSON-serializable dict so the reasoning agent writes the
spec and the layout / SVG / export / validation stages consume it without
importing this module. The biology-specific backbone is:

  * a closed entity taxonomy (gene / protein / complex / molecule / cell /
    process / phenotype / compartment) so gene-vs-protein and family-vs-member
    confusion is visible instead of silently merged;
  * a closed relation grammar that maps *how the source phrases the mechanism*
    to a directed/undirected arrow shape and line style (activation, inhibition,
    binding, modification, translocation, conversion, unknown direction);
  * explicit ``sources`` (locator + verbatim quote) on every entity and edge;
  * optional ``compartment`` membership so a nuclear protein cannot be placed
    in the cytosol by accident.
"""

import json
import re

# ---------------------------------------------------------------------------
# Entity taxonomy
# ---------------------------------------------------------------------------
# category -> rendering recipe.  Aliases collapse at normalization time.
ENTITY_CATEGORIES = {
    "gene":        {"shape": "gene",        "fill": "#e7f4e4", "stroke": "#2e7d32", "italic": True},
    "protein":     {"shape": "protein",     "fill": "#e3eefc", "stroke": "#1a5fb4", "italic": False},
    "protein_complex": {"shape": "complex", "fill": "#dbe9fb", "stroke": "#1a5fb4", "double": True},
    "complex":     {"shape": "complex",     "fill": "#dbe9fb", "stroke": "#1a5fb4", "double": True},
    "molecule":    {"shape": "molecule",    "fill": "#fdf1dd", "stroke": "#c77700", "italic": False},
    "metabolite":  {"shape": "molecule",    "fill": "#fdf1dd", "stroke": "#c77700", "italic": False},
    "small_molecule": {"shape": "molecule", "fill": "#fdf1dd", "stroke": "#c77700", "italic": False},
    "rna":         {"shape": "rna",         "fill": "#e7f4e4", "stroke": "#2e7d32", "italic": True},
    "receptor":    {"shape": "receptor",    "fill": "#dff2e8", "stroke": "#009E73", "italic": False, "membrane": True},
    "ion_channel": {"shape": "channel",     "fill": "#dff2e8", "stroke": "#009E73", "italic": False, "membrane": True},
    "transporter": {"shape": "channel",     "fill": "#dff2e8", "stroke": "#009E73", "italic": False, "membrane": True},
    "cell":        {"shape": "cell",        "fill": "#f0e7fa", "stroke": "#7b3fae", "italic": False},
    "cell_type":   {"shape": "cell",        "fill": "#f0e7fa", "stroke": "#7b3fae", "italic": False},
    "compartment": {"shape": "compartment", "fill": "#fafafa", "stroke": "#9aa0a6", "italic": False},
    "process":     {"shape": "process",     "fill": "#f2f2f2", "stroke": "#6a6a6a", "dashed": True},
    "biological_process": {"shape": "process", "fill": "#f2f2f2", "stroke": "#6a6a6a", "dashed": True},
    "phenotype":   {"shape": "phenotype",   "fill": "#f6f6f6", "stroke": "#555555", "italic": False},
    "other":       {"shape": "box",         "fill": "#eef3f8", "stroke": "#33475b", "italic": False},
    "concept":     {"shape": "box",         "fill": "#eef3f8", "stroke": "#33475b", "italic": False},
    "component":   {"shape": "box",         "fill": "#eef3f8", "stroke": "#33475b", "italic": False},
}

# Canonical category names to use in specs / results
CANONICAL_CATEGORY = {
    "protein_complex": "protein_complex",
    "complex": "protein_complex",
    "metabolite": "molecule",
    "small_molecule": "molecule",
    "cell_type": "cell",
    "biological_process": "process",
    "concept": "other",
    "component": "other",
}

# ---------------------------------------------------------------------------
# Relation grammar
# ---------------------------------------------------------------------------
# semantic type -> (is_directed, arrow_head, default_line)
# arrow_head ∈ {arrow, open, tee, circle, none}
RELATION_TYPES = {
    "activates":      (True,  "arrow",  "solid"),   # positive regulation A→B
    "stimulates":     (True,  "arrow",  "solid"),   # synonym of activates
    "inhibits":       (True,  "tee",    "solid"),   # negative regulation A⊣B
    "represses":      (True,  "tee",    "solid"),   # synonym of inhibits
    "regulates":      (True,  "open",   "solid"),   # sign not stated in source
    "binds":          (False, "none",   "solid"),   # physical binding (undirected)
    "interacts":      (False, "none",   "solid"),   # generic undirected interaction
    "associates":     (False, "none",   "dotted"),  # proposed / correlation only
    "modifies":       (True,  "circle", "solid"),   # covalent modification
    "phosphorylates": (True,  "circle", "solid"),
    "dephosphorylates": (True, "circle", "solid"),
    "ubiquitinates":  (True,  "circle", "solid"),
    "translocates":   (True,  "open",   "solid"),   # movement between compartments
    "transports":     (True,  "open",   "solid"),   # carries A to B
    "catalyzes":      (True,  "arrow",  "dashed"),  # enzymatic conversion
    "converts":       (True,  "arrow",  "dashed"),
    "produces":       (True,  "arrow",  "solid"),   # generates / synthesizes
    "precedes":       (True,  "arrow",  "dashed"),  # temporal order A then B
    "part_of":        (True,  "arrow",  "solid"),   # A is part of B (usually nested)
    "contains":       (True,  "arrow",  "solid"),   # A contains B (usually nested)
    # --- extended modification / regulation grammar (iteration 4) ---
    "acetylates":     (True,  "circle", "solid"),  # +Ac badge
    "methylates":     (True,  "circle", "solid"),  # +Me badge
    "sumoylates":     (True,  "circle", "solid"),  # +SUMO badge
    "hydroxylates":   (True,  "circle", "solid"),  # +OH badge
    "polyubiquitinates": (True, "circle", "solid"),  # +Ub(n) badge
    "transcriptionally_regulates": (True, "arrow", "dashed"),  # +Tx badge; target is a gene
    "recruits":       (True,  "open",   "dashed"),  # recruitment to a site/complex
    "cleaves":        (True,  "arrow",  "solid"),  # +Cut badge (proteolytic cleavage)
    "degrades":       (True,  "tee",    "dashed"),  # +Deg badge (destabilizes / degrades)
    "translates":     (True,  "arrow",  "dashed"),  # +Tl badge (mRNA -> protein)
    "secretes":       (True,  "open",   "dashed"),  # release to the extracellular space
}

# Modification relations that get a post-translational-modification badge on
# the target node (legend lists one entry per badge actually used).
PTM_BADGES = {
    "modifies": "M",
    "phosphorylates": "+P",
    "dephosphorylates": "-P",
    "ubiquitinates": "Ub",
    "polyubiquitinates": "Ub(n)",
    "acetylates": "Ac",
    "methylates": "Me",
    "sumoylates": "SUMO",
    "hydroxylates": "OH",
    "cleaves": "Cut",
    "degrades": "Deg",
    "transcriptionally_regulates": "Tx",
    "translates": "Tl",
}

# Categories that must sit on a membrane compartment (checked as an error).
MEMBRANE_CATEGORIES = {"receptor", "ion_channel", "transporter"}

# Confidence tiers map to edge dash styles (legend documents each used tier).
EVIDENCE_STYLES = {
    "high":     {"dash": None},
    "medium":   {"dash": "6 3"},
    "low":      {"dash": "3 3"},
    "putative": {"dash": "1.5 2.5", "gray": True},
    "unknown":  {"dash": "1.5 2.5", "gray": True},
}

# Compartment label normalization: free labels -> canonical kind, which drives
# the default panel shape and the vertical stacking order.
COMPARTMENT_KINDS = {
    "extracellular": "extracellular", "extracellular space": "extracellular",
    "plasma membrane": "membrane", "plasmamembrane": "membrane",
    "cell membrane": "membrane", "cellmembrane": "membrane",
    "membrane": "membrane", "pm": "membrane",
    "cytosol": "cytosol", "cytoplasm": "cytosol",
    "nucleus": "nucleus", "nuclear": "nucleus",
    "endosome": "endosome", "er": "er", "endoplasmic reticulum": "er",
    "golgi": "golgi", "golgi apparatus": "golgi",
    "mitochondria": "mitochondria", "mitochondrion": "mitochondria",
}
DEFAULT_COMPARTMENT_ORDER = ["extracellular", "membrane", "cytosol", "endosome",
                             "er", "golgi", "mitochondria", "nucleus", "other"]

ARROW_TYPES = {"arrow", "open", "tee", "circle", "none"}
LAYOUT_TYPES = ("flow", "hierarchy", "concept", "compartments", "grid")

STYLE_DEFAULT = {
    "font_family": 'Arial, "Helvetica Neue", "Noto Sans", "Noto Sans CJK SC", sans-serif',
    "font_size": 12,
    "node_fill": "#eef3f8",
    "node_stroke": "#33475b",
    "edge_stroke": "#33475b",
    "edge_width": 1.5,
    "canvas_margin": 44,
    "min_node_w": 64,
    "min_node_h": 32,
    "node_h_pad": 16,
    "node_v_pad": 10,
    "max_node_w": 210,
    "line_height": 15,
    "grid_x": 170,
    "grid_y": 110,
    "comp_gap": 26,
    "background": "#ffffff",
    "uncertainty_color": "#9aa0a6",
}


def canonical_category(category):
    if not category:
        return "other"
    return CANONICAL_CATEGORY.get(category, category)


def compartment_kind(label):
    """Map a free compartment label to a canonical kind (None if unknown)."""
    s = str(label or "").strip().lower()
    if not s:
        return None
    if s in COMPARTMENT_KINDS:
        return COMPARTMENT_KINDS[s]
    compact = re.sub(r"[^a-z0-9]+", "", s)
    for k, v in COMPARTMENT_KINDS.items():
        if compact == re.sub(r"[^a-z0-9]+", "", k):
            return v
    return None


def compartment_default_order(kind):
    """Canonical stacking position for a compartment kind (99 if unknown)."""
    if kind in DEFAULT_COMPARTMENT_ORDER:
        return DEFAULT_COMPARTMENT_ORDER.index(kind)
    return 99


def new_entity(entity_id, label, category=None, attrs=None, sources=None,
               style=None, uncertainty=None, compartment=None, aliases=None,
               identifiers=None):
    """Create a normalized entity dict."""
    return {
        "id": entity_id,
        "label": str(label).strip(),
        "category": canonical_category(category),
        "attrs": attrs or {},           # {name: {"value":..., "unit":..., "source":...}}
        "sources": sources or [],       # list of source dicts {locator, quote}
        "style": style or {},
        "uncertainty": uncertainty or None,
        "compartment": compartment or None,   # compartment id or None
        "aliases": aliases or [],             # synonym / old names from the source
        "identifiers": identifiers or {},     # e.g. {"uniprot": "...", "hgnc": "..."}
    }


def new_relation(relation_id, source_id, target_id, rtype, sources=None,
                 confidence=None, uncertainty=None, style=None, mechanism=None):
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
        "mechanism": mechanism or None,  # free text: "phosphorylation", "direct binding", ...
        "style": style or {},
    }


def new_compartment(comp_id, label, order=None, style=None):
    return {"id": comp_id, "label": str(label).strip(),
            "order": order, "style": style or {}}


def new_source(locator, quote, kind="text_span"):
    return {"id": "src", "locator": str(locator), "quote": str(quote)[:400], "kind": kind}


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
