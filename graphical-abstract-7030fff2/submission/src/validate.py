"""Quality checks: scientific structure, layout readability, SVG editability."""

import os
import re

from layout import text_w, wrap, line_h


def _overlap(a, b, pad=0):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw + pad <= bx or bx + bw + pad <= ax or
                ay + ah + pad <= by or by + bh + pad <= ay)


def check_scene(norm, scene, style):
    issues = []
    W = scene["canvas"]["width"]
    H = scene["canvas"]["height"]
    pad = float(style["padding"])

    # 1. four-element coverage (already in extract, re-assert here cheaply)
    roles = {p["role"] for p in scene["panels"]}
    for r in ("question", "method", "result", "conclusion"):
        if r not in roles:
            issues.append({"level": "error", "code": f"missing_panel_{r}",
                           "msg": f"panel '{r}' missing"})

    # 2. text density (chars per 1000 px^2)
    total_chars = 0
    for p in scene["panels"]:
        total_chars += len(p["heading"]) + sum(len(ln) for ln in p["lines"])
    total_chars += len(scene["title"]["text"])
    density = total_chars / (W * H / 1000.0)
    if density > 2.2:
        issues.append({"level": "warning", "code": "text_density_high",
                       "msg": f"text density {density:.2f} chars/kpx^2 exceeds ~2.2",
                       "hint": "compress wording; move detail to caption"})
    if density < 0.25:
        issues.append({"level": "info", "code": "text_density_low",
                       "msg": f"text density {density:.2f} chars/kpx^2 is very low"})

    # 3. estimated overflow: wrapped lines vs panel height
    for p in scene["panels"]:
        need = float(style["padding"]) + line_h(float(style["heading_size"])) + 8
        for ln in p["lines"]:
            fs = float(p["fs_small"]) if ln.startswith(("•", "限定:")) else float(p["fs_body"])
            need += line_h(fs)
        for ch in p["charts"]:
            need += 140
        if need > p["h"] + 2:
            issues.append({"level": "warning", "code": "panel_overflow",
                           "msg": f"panel '{p['role']}' needs ~{need:.0f}px but has {p['h']:.0f}px",
                           "hint": "shorten text, drop a finding, or use a taller template"})

    # 4. shrink readability at the canvas's own physical size (px -> pt)
    dpi = scene["canvas"].get("dpi", 300)
    phys_cm = W / dpi * 2.54
    scale_pt_per_px = 72.0 / dpi
    min_font_pt = float(style["small_size"]) * scale_pt_per_px
    if min_font_pt < 5.0:
        issues.append({"level": "warning", "code": "small_font_at_print",
                       "msg": f"smallest font is ~{min_font_pt:.1f}pt at {phys_cm:.1f}cm width (<5pt)",
                       "hint": "raise small_size or shorten text"})
    elif min_font_pt < 6.0:
        issues.append({"level": "info", "code": "small_font_at_print",
                       "msg": f"smallest font is ~{min_font_pt:.1f}pt at {phys_cm:.1f}cm width (borderline)"})

    # 5. entity label overflow in mechanism boxes
    if scene["mechanism"]:
        m = scene["mechanism"]
        for eid, (x, y, w, h) in m["nodes"].items():
            label = next((e["label"] for e in norm["entities"] if e["id"] == eid), eid)
            tw = text_w(label, float(style["body_size"]))
            if tw > w + 2:
                issues.append({"level": "warning", "code": "entity_text_overflow",
                               "msg": f"entity '{eid}' label wider than its box",
                               "hint": "shorten label or enlarge mechanism band"})

    # 6. canvas bounds
    if W <= 0 or H <= 0:
        issues.append({"level": "error", "code": "bad_canvas", "msg": "non-positive canvas"})

    # 7. number of findings vs charts sanity
    return issues


def check_svg(path, norm=None):
    issues = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        return [{"level": "error", "code": "svg_unreadable", "msg": str(e)}]
    if "<svg" not in text:
        issues.append({"level": "error", "code": "not_svg", "msg": "no <svg> root"})
    if "<text" not in text:
        issues.append({"level": "error", "code": "no_text", "msg": "SVG has no <text> (labels not selectable)"})
    if re.search(r"<image[^>]*href=\"data:", text):
        issues.append({"level": "error", "code": "raster_embedded",
                       "msg": "SVG embeds base64 raster; must stay vector/text"})
    for layer in ("layer-title", "layer-mechanism", "layer-panels", "layer-footer"):
        if f'id="{layer}"' not in text and f"id='{layer}'" not in text:
            issues.append({"level": "warning", "code": "missing_layer",
                           "msg": f"SVG missing layer '{layer}'"})
    if "data-entity-id" not in text and "data-role" not in text:
        issues.append({"level": "warning", "code": "no_provenance_attrs",
                       "msg": "SVG lacks data-* provenance attributes"})
    if "data-status" not in text:
        issues.append({"level": "info", "code": "no_status_attr", "msg": "SVG lacks data-status attribute"})
    # every chart legend swatch should have a series
    n_swatches = text.count("legend-swatch")
    return issues


def summarize(issues):
    return {"total": len(issues),
            "errors": sum(1 for i in issues if i["level"] == "error"),
            "warnings": sum(1 for i in issues if i["level"] == "warning"),
            "info": sum(1 for i in issues if i["level"] == "info")}
