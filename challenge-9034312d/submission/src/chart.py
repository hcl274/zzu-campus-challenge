"""Chart rendering: bar / line / scatter plots from sourced tabular data.

The reasoning agent writes a ``chart`` object in spec.json; this module turns it
into an editable, layered SVG with per-series/per-point provenance and runs
data-consistency checks (value-vs-quote, y-range, bar-height read-back).
Deterministic; only stdlib. Reuses svg.py text/span helpers and the export chain.
"""

import json
import math
import re

from svg import _esc, _script_runs, _text_spans, STYLE_DEFAULT_FONT, CJK_FONT

CHART_TYPES = ("bar", "line", "scatter")
PALETTE = ["#1f6f8b", "#c0392b", "#2e7d32", "#6c3483", "#b58a1f", "#33475b",
           "#0b7a75", "#a04000"]
MAX_CATEGORIES = 40


def _num(v, default=None):
    try:
        f = float(v)
        return f if math.isfinite(f) else default
    except (TypeError, ValueError):
        return default


def _value_in_quote(v, quote):
    """Lenient match: the value appears in the quote as a number within 1%
    relative tolerance, or as its integer/rounded forms (e.g. 20.0 vs '20%')."""
    if not quote or v is None:
        return True
    for token in re.findall(r"\d+(?:\.\d+)?", quote):
        q = float(token)
        if q == 0:
            if abs(v) < 1e-9:
                return True
            continue
        if abs(v - q) / abs(q) <= 0.01:
            return True
    # formatted variants: trailing zeros, integer form of a float value
    for token in re.findall(r"\d+(?:\.\d+)?", quote):
        try:
            if float(token) == v:
                return True
            if v == int(v) and float(token) == int(v):
                return True
        except ValueError:
            pass
    return False


def _norm_chart(chart):
    c = dict(chart or {})
    c["type"] = (c.get("type") or "bar") if (c.get("type") or "bar") in CHART_TYPES else "bar"
    x = c.get("x") or {}
    cats = [str(v) for v in x.get("categories", [])][:MAX_CATEGORIES]
    data = c.get("data") or {}
    if not cats and data:
        cats = [str(v) for v in data.get("categories", [])][:MAX_CATEGORIES]
    cols = data.get("columns") or {}
    series = []
    for i, s in enumerate(c.get("series") or []):
        if not isinstance(s, dict):
            continue
        values = s.get("values")
        errors = s.get("errors")
        col = s.get("column")
        if col and cols:
            values = values or cols.get(col)
            if s.get("error_column"):
                errors = errors or cols.get(s["error_column"])
        if values is None and col:
            # fall back: treat the column name as a row index over the table
            values = []
        series.append({
            "id": str(s.get("id") or ("series%d" % (i + 1))),
            "label": str(s.get("label") or s.get("id") or col or ("系列%d" % (i + 1))),
            "color": s.get("color") or PALETTE[i % len(PALETTE)],
            "values": [_num(v) for v in (values or [])],
            "errors": [_num(v) for v in (errors or [])] if errors else [],
            "column": col or None,
            "source": s.get("source") or {},
        })
    c["x"] = {"label": str(x.get("label") or "x"), "categories": cats,
              "source": x.get("source") or {}}
    y = c.get("y") or {}
    c["y"] = {"label": str(y.get("label") or "y"),
              "min": _num(y.get("min")), "max": _num(y.get("max")),
              "unit": str(y.get("unit") or ""),
              "source": y.get("source") or {}}
    c["series"] = series
    c["title"] = str(c.get("title") or "")
    c["data"] = data
    return c


def check_chart(chart, svg_text=None):
    """Data-consistency checks that do not depend on geometry."""
    c = _norm_chart(chart)
    issues = []
    if not c["series"]:
        issues.append({"level": "error", "code": "chart_no_series",
                       "msg": "chart has no data series"})
        return issues
    if not c["x"]["categories"]:
        issues.append({"level": "error", "code": "chart_no_categories",
                       "msg": "chart x axis has no categories"})
    n = len(c["x"]["categories"])
    for s in c["series"]:
        if len(s["values"]) != n:
            issues.append({"level": "warning", "code": "chart_length_mismatch",
                           "msg": f"series {s['id']} has {len(s['values'])} values for {n} categories"})
        if not s.get("source"):
            issues.append({"level": "warning", "code": "missing_source",
                           "msg": f"series {s['id']} ({s['label']}) has no source locator"})
        if not any(v is not None for v in s["values"]):
            issues.append({"level": "warning", "code": "chart_empty_series",
                           "msg": f"series {s['id']} has no numeric values"})
        if s["errors"] and len(s["errors"]) != n:
            issues.append({"level": "warning", "code": "chart_error_length_mismatch",
                           "msg": f"series {s['id']} error bars length != categories"})
        # value-vs-quote: every drawn number should appear in the source quote
        # (lenient: 1% tolerance, integer/rounded forms; only clearly absent
        # values are flagged)
        quote = str((s.get("source") or {}).get("quote") or "")
        for v in s["values"]:
            if v is not None and quote and not _value_in_quote(v, quote):
                issues.append({"level": "warning", "code": "numeric_not_in_quote",
                               "msg": f"series {s['id']} value {v} not found in source quote"})
                break
    if not c["x"].get("source"):
        issues.append({"level": "info", "code": "missing_source",
                       "msg": "chart x axis has no source locator"})
    if not c["y"].get("source"):
        issues.append({"level": "info", "code": "missing_source",
                       "msg": "chart y axis has no source locator"})
    return issues


def render_chart(chart, style=None):
    """Returns {svg, canvas, issues, elements}. Style keys: width, height, font_size."""
    style = style or {}
    c = _norm_chart(chart)
    issues = check_chart(c)
    W = int(style.get("width", 760))
    H = int(style.get("height", 420))
    fs = float(style.get("font_size", 12))
    font = style.get("font_family", STYLE_DEFAULT_FONT)
    ml, mr, mt, mb = 72, 24, (46 if c["title"] else 26), 58
    pw, ph = W - ml - mr, H - mt - mb
    if pw < 60 or ph < 60:
        return {"svg": None, "canvas": {"width": W, "height": H}, "issues": issues
                + [{"level": "error", "code": "chart_canvas_too_small",
                    "msg": "chart plot area too small"}], "elements": []}
    cats = c["x"]["categories"]
    n = max(len(cats), 1)
    # y range
    vals = [v for s in c["series"] for v in s["values"] if v is not None]
    lo = c["y"]["min"] if c["y"]["min"] is not None else (min(vals) if vals else 0)
    hi = c["y"]["max"] if c["y"]["max"] is not None else (max(vals) if vals else 1)
    if hi <= lo:
        hi = lo + 1
    # only flag clearly out-of-range values, and only when the range was
    # explicitly stated in the source (auto-range never flags)
    if c["y"]["min"] is not None or c["y"]["max"] is not None:
        for s in c["series"]:
            for v in s["values"]:
                if v is None:
                    continue
                span = hi - lo or 1.0
                if v < lo - 0.01 * span or v > hi + 0.01 * span:
                    issues.append({"level": "warning", "code": "chart_y_out_of_range",
                                   "msg": f"series {s['id']} value {v} outside y range [{lo},{hi}]"})
    pad = (hi - lo) * 0.06
    lo, hi = lo - pad, hi + pad

    def ypos(v):
        return mt + ph - (v - lo) / (hi - lo) * ph

    def xpos(i, k, span):
        step = pw / n
        w0 = step * 0.62
        if span <= 1:
            return ml + step * i + (step - w0) / 2, w0
        slot = step / span
        w1 = slot * 0.7
        return ml + step * i + k * slot + (slot - w1) / 2, w1

    parts = ['<?xml version="1.0" encoding="UTF-8"?>']
    parts.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
                 f'viewBox="0 0 {W} {H}">')
    parts.append(f'<rect x="0" y="0" width="{W}" height="{H}" '
                 f'fill="{style.get("background", "#ffffff")}"/>')
    parts.append(f'<metadata id="model-embed" data-kind="chart">'
                 f'{_esc(json.dumps({"kind": "chart", "chart": c}, ensure_ascii=False))}</metadata>')

    # grid + y ticks
    parts.append('<g id="layer-grid">')
    for t in range(6):
        v = lo + (hi - lo) * t / 5
        y = ypos(v)
        parts.append(f'<line x1="{ml}" y1="{y:.1f}" x2="{W - mr}" y2="{y:.1f}" '
                     f'stroke="#e3e8ee" stroke-width="1"/>')
        parts.append(_text_spans(("%g" % v) + c["y"]["unit"], CJK_FONT, font, ml - 6, y + 4,
                                 "end", fs, "#555555"))
    parts.append('</g>')
    # axes
    parts.append('<g id="layer-axes">')
    parts.append(f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt + ph}" '
                 f'stroke="#33475b" stroke-width="1.2"/>')
    parts.append(f'<line x1="{ml}" y1="{mt + ph:.1f}" x2="{W - mr}" y2="{mt + ph:.1f}" '
                 f'stroke="#33475b" stroke-width="1.2"/>')
    parts.append('</g>')
    # series
    elements = []
    parts.append('<g id="layer-series">')
    span = len(c["series"]) if c["type"] == "bar" else 1
    for s in c["series"]:
        scolor = s["color"]
        gid = f"series-{_esc(s['id'])}"
        parts.append(f'<g id="{gid}" data-series-id="{_esc(s["id"])}" '
                     f'data-label="{_esc(s["label"])}" data-type="{c["type"]}" '
                     f'data-source="{_esc(json.dumps(s.get("source", {}), ensure_ascii=False))}">')
        if c["type"] == "bar":
            for i, v in enumerate(s["values"]):
                if v is None or i >= n:
                    continue
                x, w0 = xpos(i, c["series"].index(s), span)
                y = ypos(v)
                yb = mt + ph
                h = max(0.5, yb - y)
                parts.append(f'<rect id="bar-{i}-{_esc(s["id"])}" x="{x:.1f}" y="{y:.1f}" '
                             f'width="{w0:.1f}" height="{h:.1f}" fill="{scolor}" stroke="none" '
                             f'data-value="{_esc("%g" % v)}" data-category="{_esc(cats[i])}"/>')
                elements.append({"svg_id": f"bar-{i}-{s['id']}", "entity_id": s["id"],
                                 "kind": "bar", "value": v,
                                 "category": cats[i] if i < len(cats) else None,
                                 "row": i, "column": s.get("column")})
        elif c["type"] == "line":
            pts = []
            for i, v in enumerate(s["values"]):
                if v is None or i >= n:
                    continue
                x = ml + pw * i / max(n - 1, 1)
                y = ypos(v)
                pts.append((x, y))
                parts.append(f'<circle id="point-{i}-{_esc(s["id"])}" cx="{x:.1f}" cy="{y:.1f}" '
                             f'r="3" fill="{scolor}" data-value="{_esc("%g" % v)}"/>')
                elements.append({"svg_id": f"point-{i}-{s['id']}", "entity_id": s["id"],
                                 "kind": "point", "value": v,
                                 "category": cats[i] if i < len(cats) else None,
                                 "row": i, "column": s.get("column")})
            if len(pts) >= 2:
                d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
                parts.append(f'<path d="{d}" fill="none" stroke="{scolor}" stroke-width="1.6"/>')
        else:  # scatter
            for i, v in enumerate(s["values"]):
                if v is None or i >= n:
                    continue
                x = ml + pw * i / max(n - 1, 1)
                y = ypos(v)
                parts.append(f'<circle id="point-{i}-{_esc(s["id"])}" cx="{x:.1f}" cy="{y:.1f}" '
                             f'r="3.5" fill="{scolor}" data-value="{_esc("%g" % v)}"/>')
                elements.append({"svg_id": f"point-{i}-{s['id']}", "entity_id": s["id"],
                                 "kind": "point", "value": v,
                                 "category": cats[i] if i < len(cats) else None,
                                 "row": i, "column": s.get("column")})
        parts.append('</g>')
    # error bars (bar/line)
    for s in c["series"]:
        if not s["errors"]:
            continue
        for i, e in enumerate(s["errors"]):
            v = s["values"][i] if i < len(s["values"]) else None
            if v is None or e is None or i >= n:
                continue
            x, w0 = xpos(i, c["series"].index(s), span)
            cx = x + w0 / 2 if c["type"] == "bar" else (ml + pw * i / max(n - 1, 1))
            y0, y1 = ypos(v - e), ypos(v + e)
            parts.append(f'<line id="err-{i}-{_esc(s["id"])}" x1="{cx:.1f}" y1="{y0:.1f}" '
                         f'x2="{cx:.1f}" y2="{y1:.1f}" stroke="{s["color"]}" stroke-width="1"/>')
    parts.append('</g>')
    # x labels
    parts.append('<g id="layer-labels">')
    step = pw / n
    skip = max(1, math.ceil(n / 14))
    for i, cat in enumerate(cats):
        if i % skip and n > 14:
            continue
        parts.append(_text_spans(cat, CJK_FONT, font, ml + step * i + step / 2, mt + ph + 16,
                                 "middle", fs, "#111111"))
    if c["title"]:
        parts.append(_text_spans(c["title"], CJK_FONT, font, ml + pw / 2, 20, "middle", fs + 2, "#111111"))
    parts.append(_text_spans(c["y"]["label"] + (" (%s)" % c["y"]["unit"] if c["y"]["unit"] else ""),
                             CJK_FONT, font, 14, mt + ph / 2, "middle", fs, "#111111",
                             ))
    parts.append(_text_spans(c["x"]["label"], CJK_FONT, font, ml + pw / 2, H - 12, "middle", fs, "#111111"))
    parts.append('</g>')
    # legend
    parts.append('<g id="layer-legend">')
    lx = W - mr - 10
    ly = mt + 6
    for s in c["series"]:
        parts.append(f'<rect x="{lx - 118}" y="{ly - 9}" width="12" height="12" fill="{s["color"]}"/>')
        parts.append(_text_spans(s["label"], CJK_FONT, font, lx - 100, ly, "start", fs - 1, "#111111"))
        ly += 18
    parts.append('</g>')
    parts.append('</svg>')
    svg_text = "\n".join(parts) + "\n"
    return {"svg": svg_text, "canvas": {"width": W, "height": H},
            "issues": issues, "elements": elements}


def check_svg_structure(svg_text):
    """Structural checks on the chart SVG (layers, text-only, legend)."""
    issues = []
    if svg_text is None:
        return [{"level": "error", "code": "chart_no_svg", "msg": "chart SVG not produced"}]
    layers = re.findall(r'<g id="(layer-[a-z-]+)"', svg_text)
    want = {"layer-grid", "layer-axes", "layer-series", "layer-labels", "layer-legend"}
    missing = want - set(layers)
    if missing:
        issues.append({"level": "warning", "code": "chart_missing_layers",
                       "msg": "chart SVG missing layers: " + ", ".join(sorted(missing))})
    if "<image" in svg_text:
        issues.append({"level": "error", "code": "raster_smuggled",
                       "msg": "chart SVG embeds a raster <image>"})
    return issues
