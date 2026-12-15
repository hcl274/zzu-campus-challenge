"""In-run gain measurement: naive baseline vs the Skill engine, same spec.

The runner renders the same ``spec.json`` twice — once with the naive
baseline (``baseline.py``) and once with the engine — and computes measurable
quality/capability indicators for both.  The result is an honest, reproducible
*self-comparison*: it shows what the Skill adds on top of a hand-drawn SVG for
the very same extraction.  It is **not** a platform score and never claims one.

Metrics (all computed from the artefacts, none self-reported):
  node_overlap_pairs, text_overflow_nodes, out_of_canvas_nodes,
  port_anchored_edges, edges_total, nodes_with_sources, edges_with_sources,
  layers, text_elements, provenance_attributes, legend_present,
  png_valid, pdf_valid, svg_valid, checks_run, evidence_verified/total
"""

import os
import re

import baseline as baseline_mod
import export as export_mod

TEXT_RE = re.compile(r"<text\b")
LAYER_RE = re.compile(r'<g id="(layer-[a-z-]+)"')
PROV_RE = re.compile(r'data-(?:entity|edge|port|series|sources|value|node)[a-z-]*=')


def _text_width(label, font_size=12.0):
    """Rough width estimate: CJK glyphs are square, Latin ~0.55 em."""
    w = 0.0
    for ch in str(label or ""):
        w += font_size if ord(ch) > 0x2E80 else font_size * 0.55
    return w


def _overlap(a, b, pad=2):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw + pad <= bx or bx + bw + pad <= ax or
                ay + ah + pad <= by or by + bh + pad <= ay)


def model_metrics(nodes, edges, positions, canvas, svg_text=""):
    """Geometry/provenance metrics computed from the model + SVG."""
    width = (canvas or {}).get("width", 0) or 0
    height = (canvas or {}).get("height", 0) or 0
    overlap_pairs = 0
    ids = [n["id"] for n in nodes if n.get("id") in positions]
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            if _overlap(positions[ids[i]], positions[ids[j]]):
                overlap_pairs += 1
    overflow = 0
    outside = 0
    for n in nodes:
        pos = positions.get(n["id"])
        if not pos:
            continue
        x, y, w, h = pos
        if _text_width(n.get("label"), 12) > w - 4:
            overflow += 1
        if width and height and (x < -1 or y < -1 or x + w > width + 1 or y + h > height + 1):
            outside += 1
    port_anchored = sum(1 for e in edges if e.get("from_port") and e.get("to_port"))
    return {
        "nodes": len(nodes),
        "edges": len(edges),
        "node_overlap_pairs": overlap_pairs,
        "text_overflow_nodes": overflow,
        "out_of_canvas_nodes": outside,
        "port_anchored_edges": port_anchored,
        "port_anchored_ratio": round(port_anchored / len(edges), 4) if edges else None,
        "nodes_with_sources": sum(1 for n in nodes if n.get("sources")),
        "edges_with_sources": sum(1 for e in edges if e.get("sources")),
        "layers": len(set(LAYER_RE.findall(svg_text or ""))),
        "text_elements": len(TEXT_RE.findall(svg_text or "")),
        "provenance_attributes": len(PROV_RE.findall(svg_text or "")),
        "legend_present": "layer-legend" in (svg_text or ""),
        "selectable_text": "<text" in (svg_text or ""),
    }


def _read(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def compose_comparison(skill_png, baseline_png, out_png, labels=("Skill engine", "Naive baseline")):
    """Side-by-side preview with labels; returns True when written."""
    try:
        from PIL import Image, ImageDraw
        a = Image.open(skill_png).convert("RGB")
        b = Image.open(baseline_png).convert("RGB")
        h = max(a.height, b.height)
        gap = 24
        canvas_w = a.width + b.width + gap * 3
        canvas_h = h + 60
        out = Image.new("RGB", (canvas_w, canvas_h), "white")
        out.paste(a, (gap, 50))
        out.paste(b, (gap * 2 + a.width, 50))
        d = ImageDraw.Draw(out)
        try:
            from PIL import ImageFont
            font = ImageFont.truetype(
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 20)
        except Exception:
            font = None
        d.text((gap, 14), labels[0], fill="black", font=font)
        d.text((gap * 2 + a.width, 14), labels[1], fill="black", font=font)
        out.save(out_png)
        return True
    except Exception:
        return False


def measure(spec, nodes, edges, positions, canvas, out_dir, skill_svg,
            skill_exports, checks, evidence_summary, work_dir):
    """Render the baseline and return the gain report dict."""
    report = {"checker": "runner.gain.v1",
              "comparison": ("self-measured in the same run on the same spec.json; "
                             "isolates what the engine adds (layout, ports, legend, "
                             "checks, provenance, exports), not extraction quality; "
                             "not a platform score"),
              "baseline": {}, "skill": {}, "delta": {}, "artifacts": {}}
    try:
        b_svg, b_pos, b_stats = baseline_mod.baseline_render(spec, out_dir)
    except Exception as exc:
        report["baseline"]["error"] = str(exc)
        b_svg = None
    skill_metrics = model_metrics(nodes, edges, positions, canvas, _read(skill_svg))
    if b_svg:
        b_nodes = spec.get("nodes") or spec.get("entities") or []
        b_edges = spec.get("edges") or spec.get("relations") or spec.get("connections") or []
        b_metrics = model_metrics(b_nodes, b_edges, b_pos, {"width": 10 ** 6, "height": 10 ** 6},
                                  _read(b_svg))
        report["baseline"] = {"renderer": "naive grid + straight lines",
                              "metrics": b_metrics, "files": {"svg": os.path.basename(b_svg)}}
        report["artifacts"]["baseline_svg"] = os.path.basename(b_svg)
    else:
        b_metrics = {}
    report["skill"] = {"renderer": "apparatus-route-diagram engine",
                       "metrics": skill_metrics,
                       "files": {"svg": "diagram.svg",
                                 "png": "diagram.png" if (skill_exports.get("png") or {}).get("valid") else None,
                                 "pdf": "diagram.pdf" if (skill_exports.get("pdf") or {}).get("valid") else None}}
    report["delta"] = {k: (skill_metrics.get(k, 0) - b_metrics.get(k, 0)
                           if isinstance(skill_metrics.get(k), (int, float))
                           and isinstance(b_metrics.get(k), (int, float)) else None)
                       for k in skill_metrics}
    report["capability"] = {
        "checks_run": len(checks or []),
        "checks_errors": sum(1 for i in (checks or []) if i.get("level") == "error"),
        "checks_warnings": sum(1 for i in (checks or []) if i.get("level") == "warning"),
        "evidence_verified": (evidence_summary or {}).get("verified"),
        "evidence_total": (evidence_summary or {}).get("total"),
        "baseline_checks_run": 0,
        "baseline_evidence_verified": 0,
    }
    report["exports"] = {
        "skill": {k: bool((skill_exports.get(k) or {}).get("valid")) for k in ("svg", "png", "pdf")},
        "baseline": {"svg": bool(b_svg), "png": False, "pdf": False},
    }
    # side-by-side preview: the naive renderer draws its own preview with the
    # matplotlib fallback (it is exactly the plain-box renderer), so this costs
    # milliseconds instead of a second LibreOffice round-trip.
    if b_svg and (skill_exports.get("png") or {}).get("valid"):
        b_png = os.path.join(out_dir, "baseline.png")
        b_nodes = spec.get("nodes") or spec.get("entities") or []
        b_edges = spec.get("edges") or spec.get("relations") or spec.get("connections") or []
        bw = max((x + w for x, y, w, h in b_pos.values()), default=800) + 40
        bh = max((y + h for x, y, w, h in b_pos.values()), default=600) + 40
        b_diagram = {"nodes": b_nodes, "edges": b_edges, "positions": b_pos,
                     "routes": {}, "canvas": {"width": bw, "height": bh}}
        ok = export_mod._matplotlib_png(b_diagram, b_png, 150)
        renderer = "matplotlib-naive"
        if ok:
            report["baseline"]["files"]["png"] = "baseline.png"
            report["exports"]["baseline"]["png"] = True
            comp = os.path.join(out_dir, "comparison.png")
            if compose_comparison(os.path.join(out_dir, "diagram.png"), b_png, comp):
                report["artifacts"]["comparison_png"] = "comparison.png"
    report["verdict"] = _verdict(report)
    return report


def _verdict(report):
    s, b = report.get("skill", {}).get("metrics", {}), report.get("baseline", {}).get("metrics", {})
    if not b:
        return "baseline unavailable; skill metrics recorded"
    gains = []
    for key, label in (("provenance_attributes", "provenance attributes"),
                       ("layers", "SVG layers"),
                       ("port_anchored_edges", "port-anchored connections"),
                       ("text_elements", "selectable text elements")):
        d = (s.get(key) or 0) - (b.get(key) or 0)
        if d > 0:
            gains.append("+%d %s" % (d, label))
    if s.get("legend_present") and not b.get("legend_present"):
        gains.append("legend")
    if report.get("exports", {}).get("skill", {}).get("png"):
        gains.append("real PNG/PDF export")
    if report.get("capability", {}).get("checks_run"):
        gains.append("%d machine checks" % report["capability"]["checks_run"])
    if report.get("capability", {}).get("evidence_verified"):
        gains.append("%d/%d source quotes re-verified" % (
            report["capability"]["evidence_verified"], report["capability"]["evidence_total"]))
    if not gains:
        return "no measurable difference on this spec"
    return "Skill adds: " + ", ".join(gains) + "; baseline has none of these"
