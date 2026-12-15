"""Naive baseline renderer: what a reasoning agent typically produces when it
draws the figure itself with no skill loaded.

The baseline reads the SAME spec.json (so the comparison isolates the skill's
value, not the extraction quality) and draws plain boxes + straight lines with
no ports, no layout, no legend, no provenance, no checks, no PNG/PDF.

This is the honest comparator for the validation harness: every capability
the skill adds on top of this baseline (checks, exports, provenance,
evidence verification, audit) is a measured, reproducible gain — see
run_validation.py for the diff table and validation/results.json.
"""

import json
import os
import sys

PALETTE = ["#c9d7e8", "#d5e8d4", "#ffe6cc", "#e1d5e7", "#f8cecc", "#fff2cc"]


def baseline_render(spec, out_dir):
    """Returns (status, files_written, svg_bytes)."""
    os.makedirs(out_dir, exist_ok=True)
    nodes = spec.get("nodes") or spec.get("entities") or []
    edges = spec.get("edges") or spec.get("relations") or spec.get("connections") or []
    if not nodes:
        return ("no_nodes", [], 0)
    # fixed grid: 180x60 boxes, 40px gaps, straight lines
    pos = {}
    for i, n in enumerate(nodes):
        row, col = divmod(i, 4)
        pos[n.get("id")] = (40 + col * 230, 40 + row * 110)
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="600">']
    for i, n in enumerate(nodes):
        x, y = pos[n["id"]]
        fill = PALETTE[i % len(PALETTE)]
        label = str(n.get("label") or n.get("id") or "?")
        parts.append(f'<rect x="{x}" y="{y}" width="180" height="60" rx="6" '
                     f'fill="{fill}" stroke="#333"/>')
        parts.append(f'<text x="{x + 90}" y="{y + 34}" text-anchor="middle" '
                     f'font-size="12">{label}</text>')
    for e in edges:
        if e.get("source") not in pos or e.get("target") not in pos:
            continue
        x0, y0 = pos[e["source"]]
        x1, y1 = pos[e["target"]]
        parts.append(f'<line x1="{x0 + 180}" y1="{y0 + 30}" x2="{x1}" y2="{y1 + 30}" '
                     f'stroke="#333" stroke-width="1.2" marker-end="none"/>')
    parts.append('</svg>')
    svg_text = "\n".join(parts) + "\n"
    svg_path = os.path.join(out_dir, "baseline.svg")
    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(svg_text)
    return ("ok", [svg_path], len(svg_text.encode("utf-8")))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("usage: baseline.py spec.json out_dir")
        sys.exit(2)
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        spec = json.load(f)
    status, files, nbytes = baseline_render(spec, sys.argv[2])
    print(status, files, nbytes)
