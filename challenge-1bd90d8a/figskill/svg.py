"""SVG post-processing: make the vector output editable and source-bound.

matplotlib already emits one ``<g id="...">`` per artist gid and, with
``svg.fonttype = "none"``, keeps labels as real ``<text>``.  This module walks
the emitted SVG and, for every registered mark, adds:

- ``data-role`` / ``data-series`` / ``data-category`` / ``data-value``
- ``data-source`` (file:row:column) and ``data-error``
- a ``<title>`` child with the human-readable provenance

plus a root ``<metadata>`` block carrying the figure audit trail.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

try:
    from lxml import etree
except ImportError:  # enrichment degrades gracefully without lxml
    etree = None


def enrich_svg(svg_path: Path, registry: List[dict], spec: dict, axes: dict) -> dict:
    """Annotate an SVG in place; return a summary dict."""
    if etree is None:
        return {"enriched": False, "reason": "lxml unavailable", "marks_annotated": 0}

    text = Path(svg_path).read_text(encoding="utf-8")
    try:
        root = etree.fromstring(text.encode("utf-8"))
    except Exception as exc:
        return {"enriched": False, "reason": f"parse failed: {exc}", "marks_annotated": 0}

    nsmap = root.nsmap
    # find elements by id regardless of namespace
    def find_by_id(eid: str):
        for el in root.iter():
            if el.get("id") == eid:
                return el
        return None

    annotated = 0
    for m in registry:
        el = find_by_id(m.get("id", ""))
        if el is None:
            continue
        el.set("data-role", str(m.get("role", "")))
        el.set("data-series", str(m.get("series", "")))
        el.set("data-category", str(m.get("category", "")))
        if m.get("value") is not None:
            el.set("data-value", _fmt(m.get("value")))
        if m.get("error") is not None:
            el.set("data-error", _fmt(m.get("error")))
        src = m.get("source") or {}
        el.set(
            "data-source",
            f"{src.get('file','')}:{src.get('row','')}:{src.get('column','')}",
        )
        # human-readable tooltip
        for child in list(el):
            if etree.QName(child).localname == "title":
                el.remove(child)
        title = etree.SubElement(el, "title")
        title.text = (
            f"{m.get('role')} {m.get('series','')} {m.get('category','')} = "
            f"{_fmt(m.get('value'))}"
            + (f" +/- {_fmt(m.get('error'))} ({m.get('error_type','')})" if m.get("error") is not None else "")
            + f" [source {src.get('file','')} row {src.get('row','')} col {src.get('column','')}]"
        )
        annotated += 1

    # Matplotlib collapses whole Line2D / scatter / QuadMesh path groups: per
    # data-element primitives never exist in the emitted SVG.  Synthesize a
    # tagged primitive for each such mark so every value stays bound to a
    # real vector element (circle for points, rect for heatmap cells).
    synthesized = _synthesize_mark_primitives(root, registry, axes)
    annotated += synthesized

    # root metadata
    svg = root if etree.QName(root).localname == "svg" else root.find(".//{*}svg")
    if svg is not None:
        md = svg.find("{*}metadata")
        if md is None:
            md = etree.SubElement(svg, "metadata")
        md.text = _metadata_text(spec, axes, len(registry), annotated)

    Path(svg_path).write_bytes(etree.tostring(root, encoding="utf-8"))
    return {
        "enriched": True,
        "marks_annotated": annotated - synthesized,
        "primitives_synthesized": synthesized,
        "marks_total": len(registry),
    }


def _synthesize_mark_primitives(root, registry: List[dict], axes: dict) -> int:
    """Add a tagged vector primitive for marks matplotlib did not emit
    (line/scatter points, heatmap cells).  Returns the number created."""
    SVG = "{http://www.w3.org/2000/svg}"
    existing_ids = set()
    for el in root.iter():
        if el.get("id"):
            existing_ids.add(el.get("id"))
    fig_h_pt = float((axes.get("figure_size_pt") or [0, 0])[1] or 0)
    # registry geometry is already converted to SVG points by render()
    created = 0
    for m in registry:
        if m.get("id") in existing_ids:
            continue
        role = m.get("role")
        geo = m.get("geometry") or {}
        x0, y0 = geo.get("x0"), geo.get("y0")
        if x0 is None or y0 is None:
            continue
        g = etree.SubElement(root, f"{SVG}g")
        g.set("id", str(m.get("id")))
        if role in ("point", "scatter"):
            cx = float(x0)
            cy = fig_h_pt - float(y0)
            prim = etree.SubElement(g, f"{SVG}circle")
            prim.set("cx", f"{cx:.3f}")
            prim.set("cy", f"{cy:.3f}")
            prim.set("r", "2.4")
            prim.set("fill", str(m.get("color") or "#333333"))
            prim.set("fill-opacity", "0.9")
        elif role == "heatcell":
            x1, y1 = geo.get("x1"), geo.get("y1")
            if x1 is None or y1 is None:
                root.remove(g)
                continue
            rx = min(float(x0), float(x1))
            ry = fig_h_pt - max(float(y0), float(y1))
            w = abs(float(x1) - float(x0))
            h = abs(float(y1) - float(y0))
            prim = etree.SubElement(g, f"{SVG}rect")
            prim.set("x", f"{rx:.3f}")
            prim.set("y", f"{ry:.3f}")
            prim.set("width", f"{w:.3f}")
            prim.set("height", f"{h:.3f}")
            prim.set("fill", str(m.get("color") or "#440154"))
        else:
            root.remove(g)
            continue
        g.set("data-role", str(role))
        g.set("data-series", str(m.get("series", "")))
        g.set("data-category", str(m.get("category", "")))
        if m.get("value") is not None:
            g.set("data-value", _fmt(m.get("value")))
        if m.get("error") is not None:
            g.set("data-error", _fmt(m.get("error")))
        src = m.get("source") or {}
        g.set("data-source", f"{src.get('file','')}:{src.get('row','')}:{src.get('column','')}")
        created += 1
    return created


def _fmt(v) -> str:
    if isinstance(v, float):
        if v == int(v) and abs(v) < 1e15:
            return str(int(v))
        return f"{v:.10g}"
    return str(v)


def _metadata_text(spec: dict, axes: dict, total: int, annotated: int) -> str:
    import json

    payload = {
        "generator": "figskill",
        "chart_type": spec.get("chart_type"),
        "series": spec.get("series_names", []),
        "axes": {
            "xlabel": axes.get("xlabel"),
            "ylabel": axes.get("ylabel"),
            "yscale": axes.get("yscale"),
            "categories": axes.get("categories"),
        },
        "marks_total": total,
        "marks_annotated": annotated,
        "note": "data-* attributes bind every mark to its source cell; "
                "labels are editable <text> (svg.fonttype=none).",
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
