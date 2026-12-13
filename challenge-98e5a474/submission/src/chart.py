"""Data-driven scientific chart rendering (bar / line / scatter).

A chart is driven by ``series[].rows[]`` with per-point ``x``/``y``/``err``/
``n`` and an optional per-point source locator/quote. The same data produces
the marks, axes, legend and ``data_map`` so every mark can be traced back to
its source row. Values are drawn verbatim: missing values are never turned
into zero and no statistics are invented.
"""

import json
import math

FONT = 'Arial, Noto Sans, Noto Sans CJK SC, sans-serif'


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _series_rows(chart):
    """Return [(series_name, [{x,y,err,n,source}])] with numeric y."""
    out = []
    for s in chart.get("series", []):
        rows = []
        for r in s.get("rows", []):
            y = _num(r.get("y"))
            if y is None:
                continue
            rows.append({"x": r.get("x"), "y": y,
                         "err": _num(r.get("err")), "n": r.get("n"),
                         "source": r.get("source") or r.get("evidence")})
        out.append((s.get("name", "series"), rows))
    return out


def _is_numeric(vals):
    return all(_num(v) is not None for v in vals)


def build_chart_scales(chart_spec):
    """Declare the scales actually used by the chart (axis ranges / units)."""
    cs = chart_spec or {}
    x_label = cs.get("x_label", "x")
    y_label = cs.get("y_label", "y")
    rows = [r for s in cs.get("series", []) for r in s.get("rows", [])]
    xs = [r.get("x") for r in rows if r.get("x") is not None]
    ys = [r.get("y") for r in rows if r.get("y") is not None]
    errs = [r.get("err") for r in rows if r.get("err") is not None]
    scales = {"x": {"label": x_label, "kind": "categorical" if
                    cs.get("type") in ("bar",) and all(isinstance(x, str) for x in xs)
                    else "linear"},
              "y": {"label": y_label, "kind": "linear"}}
    if xs and all(isinstance(x, (int, float)) for x in xs):
        scales["x"]["min"] = min(xs); scales["x"]["max"] = max(xs)
    if ys:
        ymin = min(ys + ([0.0] if cs.get("type") == "bar" else []))
        ymax = max(ys)
        if errs:
            ymax = max(ymax, max(a + b for a, b in zip(ys, errs)) if len(errs) == len(ys) else ymax)
        scales["y"]["min"] = ymin; scales["y"]["max"] = ymax
    return scales


def build_data_map(chart):
    """Map every mark to its source row (used for data_map.json)."""
    out = []
    for si, (name, rows) in enumerate(_series_rows(chart)):
        for ri, r in enumerate(rows):
            out.append({
                "series": name, "series_index": si, "row_index": ri,
                "x": r["x"], "y": r["y"], "error": r["err"], "n": r["n"],
                "element_id": f"mark-{si}-{ri}",
                "source": r["source"],
            })
    return out


def render_chart_svg(chart, width=680, height=440):
    ctype = chart.get("type", "bar")
    title = chart.get("title", "")
    xlab = chart.get("x_label", chart.get("x", ""))
    ylab = chart.get("y_label", chart.get("y", ""))
    series = _series_rows(chart)
    margin = {"l": 70, "r": 24, "t": 46, "b": 60}
    pw = width - margin["l"] - margin["r"]
    ph = height - margin["t"] - margin["b"]
    # collect x values (categorical keeps first-seen order)
    cat_x = []
    for name, rows in series:
        for r in rows:
            if r["x"] not in cat_x:
                cat_x.append(r["x"])
    numeric_x = _is_numeric(cat_x)
    if numeric_x:
        xs_num = sorted({_num(x) for x in cat_x})
        xmin, xmax = (xs_num[0], xs_num[-1]) if xs_num else (0, 1)
        if xmin == xmax:
            xmax = xmin + 1
        def xpos(v):
            return margin["l"] + (float(v) - xmin) / (xmax - xmin) * pw
    else:
        n = max(1, len(cat_x))
        def xpos(v):
            i = cat_x.index(v) if v in cat_x else 0
            return margin["l"] + (i + 0.5) / n * pw
    all_y = [r["y"] for _, rows in series for r in rows]
    all_err = [r["y"] + (r["err"] or 0) for _, rows in series for r in rows if r["err"] is not None]
    ymin, ymax = 0, max(all_y + all_err + [1]) * 1.15

    def ypos(v):
        return margin["t"] + (1 - (float(v) - ymin) / (ymax - ymin)) * ph

    parts = []
    parts.append('<?xml version="1.0" encoding="UTF-8"?>')
    parts.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                 f'viewBox="0 0 {width} {height}">')
    parts.append(f'<rect width="{width}" height="{height}" fill="#ffffff"/>')
    if title:
        parts.append(f'<text x="{width/2}" y="26" text-anchor="middle" font-size="15" '
                     f'font-weight="bold" font-family="{FONT}" fill="#111">{_esc(title)}</text>')
    # axes
    parts.append(f'<g id="layer-axes" stroke="#444" stroke-width="1">')
    parts.append(f'<line x1="{margin["l"]}" y1="{margin["t"]}" x2="{margin["l"]}" y2="{height-margin["b"]}"/>')
    parts.append(f'<line x1="{margin["l"]}" y1="{height-margin["b"]}" x2="{width-margin["r"]}" y2="{height-margin["b"]}"/>')
    # y ticks
    for i in range(0, 6):
        v = ymin + (ymax - ymin) * i / 5
        y = ypos(v)
        parts.append(f'<line x1="{margin["l"]-4}" y1="{y}" x2="{margin["l"]}" y2="{y}"/>')
        parts.append(f'<text x="{margin["l"]-8}" y="{y+4}" text-anchor="end" font-size="10" '
                     f'font-family="{FONT}" fill="#333">{v:.4g}</text>')
    # x ticks (categorical)
    if not numeric_x:
        n = len(cat_x)
        for i, xv in enumerate(cat_x):
            x = margin["l"] + (i + 0.5) / n * pw
            parts.append(f'<text x="{x}" y="{height-margin["b"]+16}" text-anchor="middle" '
                         f'font-size="10" font-family="{FONT}" fill="#333">{_esc(xv)}</text>')
    parts.append('</g>')
    # axis labels
    if ylab:
        parts.append(f'<text transform="translate(18 {margin["t"]+ph/2}) rotate(-90)" '
                     f'text-anchor="middle" font-size="12" font-family="{FONT}" fill="#111">{_esc(ylab)}</text>')
    if xlab:
        parts.append(f'<text x="{margin["l"]+pw/2}" y="{height-16}" text-anchor="middle" '
                     f'font-size="12" font-family="{FONT}" fill="#111">{_esc(xlab)}</text>')
    # marks
    colors = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#56B4E9", "#E69F00"]
    parts.append('<g id="layer-marks">')
    if ctype == "bar":
        nseries = len(series)
        ncat = len(cat_x) if not numeric_x else 1
        for si, (name, rows) in enumerate(series):
            color = colors[si % len(colors)]
            for ri, r in enumerate(rows):
                x = xpos(r["x"])
                bw = (pw / max(1, len(cat_x))) * 0.7 / max(1, nseries)
                bx = x - (pw / max(1, len(cat_x))) * 0.35 + si * bw
                y = ypos(r["y"])
                y0 = ypos(0)
                src = json.dumps(r["source"], ensure_ascii=False) if r["source"] else ""
                parts.append(f'<g id="mark-{si}-{ri}" data-series="{_esc(name)}" data-x="{_esc(r["x"])}" '
                             f'data-y="{r["y"]}" data-source="{_esc(src)}">')
                parts.append(f'<rect x="{bx:.1f}" y="{min(y,y0):.1f}" width="{bw:.1f}" '
                             f'height="{abs(y0-y):.1f}" fill="{color}" stroke="none"/>')
                if r["err"] is not None:
                    ey = ypos(r["y"] + r["err"])
                    cx = bx + bw / 2
                    parts.append(f'<line x1="{cx:.1f}" y1="{y:.1f}" x2="{cx:.1f}" y2="{ey:.1f}" '
                                 f'stroke="#333" stroke-width="1"/>')
                    parts.append(f'<line x1="{cx-3:.1f}" y1="{ey:.1f}" x2="{cx+3:.1f}" y2="{ey:.1f}" stroke="#333"/>')
                parts.append('</g>')
    else:  # line / scatter
        for si, (name, rows) in enumerate(series):
            color = colors[si % len(colors)]
            pts = [(xpos(r["x"]), ypos(r["y"])) for r in rows]
            if ctype == "line" and len(pts) > 1:
                d = " ".join(f"{'M' if i==0 else 'L'} {x:.1f} {y:.1f}" for i, (x, y) in enumerate(pts))
                parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.8"/>')
            for ri, (r, (x, y)) in enumerate(zip(rows, pts)):
                src = json.dumps(r["source"], ensure_ascii=False) if r["source"] else ""
                parts.append(f'<g id="mark-{si}-{ri}" data-series="{_esc(name)}" data-x="{_esc(r["x"])}" '
                             f'data-y="{r["y"]}" data-source="{_esc(src)}">')
                parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.2" fill="{color}" stroke="#fff" stroke-width="0.8"/>')
                if r["err"] is not None:
                    ey = ypos(r["y"] + r["err"])
                    parts.append(f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x:.1f}" y2="{ey:.1f}" stroke="#333" stroke-width="1"/>')
                parts.append('</g>')
    parts.append('</g>')
    # legend
    if series:
        parts.append('<g id="layer-legend">')
        lx = margin["l"]
        for si, (name, rows) in enumerate(series):
            color = colors[si % len(colors)]
            parts.append(f'<rect x="{lx:.1f}" y="{height-26:.1f}" width="12" height="12" fill="{color}"/>')
            parts.append(f'<text x="{lx+17:.1f}" y="{height-15:.1f}" font-size="11" '
                         f'font-family="{FONT}" fill="#333">{_esc(name)}</text>')
            lx += 24 + len(str(name)) * 6.2
        parts.append('</g>')
    parts.append('</svg>')
    return "\n".join(parts)
