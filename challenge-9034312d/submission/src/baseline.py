"""Naive baseline renderer used for the in-run gain comparison.

This is what a reasoning agent typically produces with **no Skill loaded**:
a fixed grid of plain boxes with straight connector lines — no ports, no
orthogonal routing, no legend, no provenance attributes, no checks and no
exports.  It reads the *same* spec.json the Skill engine reads, so the
comparison isolates what the engine adds (layout, ports, legend, checks,
provenance, evidence, exports) and not the quality of the agent's extraction.

Run automatically by the runner on every diagram case; the measured diff is
written to ``gain_report.json`` and summarised in ``result.json.gain_report``.
It is a self-measured comparison, not a platform benchmark score.
"""

import json
import os
import sys

PALETTE = ["#c9d7e8", "#d5e8d4", "#ffe6cc", "#e1d5e7", "#f8cecc", "#fff2cc"]
BOX_W, BOX_H, GAP_X, GAP_Y, COLS = 180, 60, 50, 50, 4


def baseline_positions(nodes):
    pos = {}
    for i, n in enumerate(nodes):
        row, col = divmod(i, COLS)
        pos[n.get("id")] = (40 + col * (BOX_W + GAP_X), 40 + row * (BOX_H + GAP_Y),
                            BOX_W, BOX_H)
    return pos


def baseline_render(spec, out_dir, svg_name="baseline.svg"):
    """Draw the naive figure; returns (svg_path, positions, stats)."""
    os.makedirs(out_dir, exist_ok=True)
    nodes = spec.get("nodes") or spec.get("entities") or []
    edges = spec.get("edges") or spec.get("relations") or spec.get("connections") or []
    if not nodes:
        return None, {}, {"nodes": 0, "edges": 0}
    pos = baseline_positions(nodes)
    width = max(x + w for x, y, w, h in pos.values()) + 40
    height = max(y + h for x, y, w, h in pos.values()) + 40
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d">' % (width, height)]
    for i, n in enumerate(nodes):
        x, y, w, h = pos[n.get("id")]
        fill = PALETTE[i % len(PALETTE)]
        label = str(n.get("label") or n.get("id") or "?").replace("&", "&amp;").replace("<", "&lt;")
        parts.append('<rect x="%s" y="%s" width="%s" height="%s" rx="6" fill="%s" stroke="#333"/>'
                     % (x, y, w, h, fill))
        parts.append('<text x="%s" y="%s" text-anchor="middle" font-size="12" '
                     'font-family="sans-serif">%s</text>' % (x + w / 2, y + h / 2 + 4, label))
    for e in edges:
        if e.get("source") not in pos or e.get("target") not in pos:
            continue
        x0, y0, w0, h0 = pos[e["source"]]
        x1, y1, w1, h1 = pos[e["target"]]
        parts.append('<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="#333" '
                     'stroke-width="1.2"/>' % (x0 + w0, y0 + h0 / 2, x1, y1 + h1 / 2))
    parts.append('</svg>')
    svg_text = "\n".join(parts) + "\n"
    svg_path = os.path.join(out_dir, svg_name)
    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(svg_text)
    return svg_path, pos, {"nodes": len(nodes), "edges": len(edges),
                           "svg_bytes": len(svg_text.encode("utf-8"))}


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("usage: baseline.py spec.json out_dir")
        sys.exit(2)
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        spec = json.load(f)
    path, pos, stats = baseline_render(spec, sys.argv[2])
    print(json.dumps({"svg": path, "stats": stats}, ensure_ascii=False))
