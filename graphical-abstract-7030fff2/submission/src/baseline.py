"""Naive in-run baseline for the gain comparison.

The platform compares the Skill agent against a plain agent on the same case.
That comparison is run by the platform, not by us; what this module provides is
an **in-run, self-measured** reference point: the very same ``spec.json`` pushed
through a deliberately naive single-pass renderer (one text page, no schema, no
per-element provenance, no legend, no printed values, no checks).  Both renders
are then measured with the *same* functions (``audit.measure_svg`` +
``validate.check_collisions``), so every number in ``gain_report.json`` can be
recomputed from the two SVG files.

This is a pipeline baseline, not a model baseline, and it is labelled as such.
It never claims a platform score.
"""

import os
import re


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def _wrap(text, fs, max_w):
    """Greedy wrap by measured-ish width: CJK per char, latin per word."""
    text = str(text or "")
    lines, cur = [], ""
    for token in re.findall(r"[\u3400-\u9fff]|[A-Za-z0-9][A-Za-z0-9_.%+\-]*|\s+|.", text):
        if token.isspace():
            cur += " "
            continue
        if len(cur + token) * fs * 0.62 > max_w and cur:
            lines.append(cur.strip())
            cur = token
        else:
            cur += token
    if cur.strip():
        lines.append(cur.strip())
    return lines or [""]


def render_baseline_svg(norm, canvas):
    """A plain text page: the four blocks in order, entities as a list, bars
    without legend/value labels.  Deterministic for the same spec."""
    W, H = int(canvas.get("width") or 1600), int(canvas.get("height") or 900)
    dpi = int(canvas.get("dpi") or 300)
    parts = [f'<?xml version="1.0" encoding="UTF-8"?>',
             f'<svg xmlns="http://www.w3.org/2000/svg" width="{W / dpi * 25.4:.3f}mm" '
             f'height="{H / dpi * 25.4:.3f}mm" viewBox="0 0 {W} {H}" '
             f'font-family="Noto Sans CJK SC, Noto Sans, sans-serif">',
             f'<rect x="0" y="0" width="{W}" height="{H}" fill="#ffffff"/>']
    y = 64
    if norm.get("title"):
        parts.append(f'<text x="40" y="{y}" font-size="34" font-weight="bold" '
                     f'fill="#111">{_esc(norm["title"])}</text>')
        y += 56
    sections = []
    if norm["question"].get("text"):
        sections.append(("研究问题", norm["question"]["text"]))
    if norm["method"].get("text") or norm["method"].get("steps"):
        body = norm["method"].get("text") or ""
        body += " " + " ".join(st.get("label", "") for st in norm["method"].get("steps") or [])
        sections.append(("方法", body.strip()))
    if norm["results"].get("text") or norm["results"].get("findings"):
        body = norm["results"].get("text") or ""
        for f in norm["results"].get("findings") or []:
            body += " " + str(f.get("label") or "") + " " + str(f.get("value") or "")
        sections.append(("核心结果", body.strip()))
    if norm["conclusion"].get("text"):
        sections.append(("结论", norm["conclusion"]["text"]))
    for head, body in sections:
        parts.append(f'<text x="40" y="{y}" font-size="24" font-weight="bold" '
                     f'fill="#111">{_esc(head)}</text>')
        y += 34
        for ln in _wrap(body, 20, W - 80)[:4]:
            parts.append(f'<text x="40" y="{y}" font-size="20" fill="#222">{_esc(ln)}</text>')
            y += 28
        y += 18
    ents = ", ".join(e.get("label", "") for e in norm.get("entities") or [])
    if ents:
        for ln in _wrap("实体: " + ents, 20, W - 80)[:3]:
            parts.append(f'<text x="40" y="{y}" font-size="20" fill="#222">{_esc(ln)}</text>')
            y += 28
    # charts as plain bars: no legend, no printed values, no provenance
    bx, by, bw, bh = 60, max(y + 20, H - 220), W - 120, 140
    for ch in norm["results"].get("charts") or []:
        vals = [p.get("value") for p in (ch.get("table_points") or [])]
        if not vals:
            vals = [v for s in (ch.get("series") or []) for v in (s.get("values") or [])]
        vals = [float(v) for v in vals if isinstance(v, (int, float))]
        if not vals:
            continue
        vmax = max(vals) or 1.0
        n = len(vals)
        for i, v in enumerate(vals):
            w = bw / n * 0.6
            h = max(2.0, bh * v / vmax)
            parts.append(f'<rect x="{bx + bw * (i + 0.2) / n:.1f}" y="{by + bh - h:.1f}" '
                         f'width="{w:.1f}" height="{h:.1f}" fill="#8899aa"/>')
        break
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def build_gain_report(norm, canvas, skill_svg, skill_metrics, baseline_svg,
                      baseline_metrics, case_id, artifacts):
    """Assemble the self-measured comparison (never a platform score)."""
    keys = ["provenance_attributes", "legend_entries", "printed_value_labels",
            "layers", "text_elements", "four_element_panels", "min_font_px",
            "text_collisions", "words_on_canvas"]
    rows = []
    for k in keys:
        a, b = skill_metrics.get(k), baseline_metrics.get(k)
        delta = None
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            delta = round(a - b, 3)
        rows.append({"metric": k, "skill": a, "baseline": b, "delta": delta})
    return {
        "case_id": case_id,
        "self_tested": True,
        "scope": "in-run self-comparison on the same spec; NOT a platform or benchmark score",
        "baseline_definition": {
            "kind": "naive single-pass pipeline baseline (not a model baseline)",
            "pipeline": "one text page in reading order; no spec schema, no per-element "
                        "provenance, no legend, no printed values, no export checks",
            "same_input": "identical spec.json and materials",
        },
        "metric_definitions": {
            "provenance_attributes": "count of data-entity-id/data-relation-id/data-cell/"
                                     "data-value/data-source/data-spec-hash attributes",
            "legend_entries": "count of legend swatches (colour/length encoding explained)",
            "printed_value_labels": "count of data-val-label attributes (value printed on the mark)",
            "layers": "count of id=\"layer-*\" groups (editable layer structure)",
            "text_elements": "count of <text> elements (selectable/editable text)",
            "four_element_panels": "count of panels tagged data-role=question|method|result|conclusion",
            "min_font_px": "smallest font-size in the file (px)",
            "text_collisions": "text/text + text/entity overlaps found by the geometry audit",
            "words_on_canvas": "words/CJK characters rendered on the page",
        },
        "metrics": rows,
        "verified_only_by_skill": {
            "numbers_verified_against_material": skill_metrics.get("numbers_verified"),
            "source_quotes_verified": skill_metrics.get("sources_verified"),
            "checks_executed": skill_metrics.get("checks_executed"),
            "baseline": 0,
            "note": "the baseline performs no anchoring and no checks, so these are 0 by construction",
        },
        "artifacts": artifacts,
    }


def _inner(svg_text):
    """Strip the XML declaration and the outer <svg> wrapper."""
    body = re.sub(r"^<\?xml[^>]*\?>\s*", "", svg_text.strip())
    body = re.sub(r"^<svg\b[^>]*>", "", body, count=1)
    body = re.sub(r"</svg>\s*$", "", body, count=1)
    return body


def compare_svg(skill_svg, baseline_svg, canvas):
    """One vector page with both renders side by side (labels above each)."""
    W = int(canvas.get("width") or 1600)
    H = int(canvas.get("height") or 900)
    dpi = int(canvas.get("dpi") or 300)
    gap, head = 40, 56
    total_w, total_h = W * 2 + gap * 3, H + head + gap
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w / dpi * 25.4:.3f}mm" '
        f'height="{total_h / dpi * 25.4:.3f}mm" viewBox="0 0 {total_w} {total_h}" '
        f'font-family="Noto Sans CJK SC, Noto Sans, sans-serif">\n'
        f'<rect x="0" y="0" width="{total_w}" height="{total_h}" fill="#e9edf2"/>\n'
        f'<text x="{gap}" y="{head - 14}" font-size="26" font-weight="bold" fill="#123">'
        f'Skill render: editable SVG, per-element provenance, legend, checked exports</text>\n'
        f'<text x="{W + gap * 2}" y="{head - 14}" font-size="26" font-weight="bold" fill="#123">'
        f'Naive baseline: same spec, plain text page, no provenance</text>\n'
        f'<svg x="{gap}" y="{head}" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
        f'<rect x="0" y="0" width="{W}" height="{H}" fill="#ffffff"/>{_inner(skill_svg)}</svg>\n'
        f'<svg x="{W + gap * 2}" y="{head}" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
        f'<rect x="0" y="0" width="{W}" height="{H}" fill="#ffffff"/>{_inner(baseline_svg)}</svg>\n'
        f'</svg>\n')
