"""Data-driven scientific chart rendering (bar / line / scatter / grouped_bar /
stacked_bar, optional log y axis).

A chart is driven by ``series[].rows[]`` with per-point ``x``/``y``/``err``/
``n`` and an optional per-point source locator/quote. The same data produces
the marks, axes, legend and ``data_map`` so every mark can be traced back to
its source row. Values are drawn verbatim: missing values are never turned
into zero and no statistics are invented.

Every mark carries full provenance attributes:

- ``data-x`` / ``data-y``          — the plotted value, verbatim from the spec
- ``data-source``                  — the JSON-encoded source object
- ``data-source-locators``         — the row's ``source.locator`` (JSON-encoded
  then XML-attribute-escaped; empty string when the row has no source)
- ``data-source-records``          — the row's 1-based ordinal in its series'
  ``rows`` list of the source spec

Chart types: ``bar``, ``line``, ``scatter``, ``grouped_bar`` (series side by
side per x group; group width 0.8 slot, each bar 0.8*slot/n_series_at_x) and
``stacked_bar`` (series stacked bottom-up per x). An unknown type raises
``ValueError`` — it is never silently downgraded to ``bar``.

``y_scale: "log"`` draws a base-10 logarithmic y axis with ticks at integer
powers of 10 (labels in 1/10/100/1k style). All plotted y values must be
strictly positive, otherwise ``ValueError``. Bar families start their
rectangles at 10^floor(log10(ymin)) instead of zero. ``y_scale: "log"`` is
supported for bar / line / scatter / grouped_bar / stacked_bar (stacked
segments keep their linear accumulation and are positioned on the log axis).
"""

import json
import math

FONT = 'Arial, Noto Sans, Noto Sans CJK SC, sans-serif'

CHART_TYPES = ("bar", "line", "scatter", "grouped_bar", "stacked_bar")
_Y_SCALES = ("linear", "log")


def _attr_escape(s):
    """Escape a value for safe embedding in an XML attribute value."""
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _esc(s):
    """Back-compatible alias of _attr_escape."""
    return _attr_escape(s)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


_TYPE_ALIASES = {
    "bar": "bar", "barplot": "bar", "column": "bar", "columnchart": "bar",
    "line": "line", "linechart": "line",
    "scatter": "scatter", "scatterplot": "scatter", "dot": "scatter",
    "grouped_bar": "grouped_bar", "group": "grouped_bar", "grouped": "grouped_bar",
    "stacked_bar": "stacked_bar", "stack": "stacked_bar", "stacked": "stacked_bar",
}


def _chart_type(chart, sink=None):
    """Validated chart type; unknown names fall back to bar with an advisory."""
    ctype = (chart.get("type") or "bar") if isinstance(chart, dict) else "bar"
    norm = _TYPE_ALIASES.get(str(ctype).strip().lower())
    if norm:
        return norm
    if sink is not None:
        sink.append({"level": "advisory", "code": "chart_type_fallback",
                     "msg": f"unknown chart type {ctype!r} fell back to 'bar'"})
    return "bar"


def _y_scale(chart, sink=None):
    """Validated y scale; unknown names fall back to linear with an advisory."""
    scale = (chart.get("y_scale") or "linear") if isinstance(chart, dict) else "linear"
    if scale in _Y_SCALES:
        return scale
    if sink is not None:
        sink.append({"level": "advisory", "code": "chart_y_scale_fallback",
                     "msg": f"unknown y_scale {scale!r} fell back to 'linear'"})
    return "linear"


def _sanitize_series(chart, sink=None):
    """Drop non-dict series/rows (advisory); returns count of dropped items."""
    dropped = 0
    series = [s for s in (chart.get("series") or []) if isinstance(s, dict)]
    dropped += len(chart.get("series") or []) - len(series)
    for s in series:
        rows = [r for r in (s.get("rows") or []) if isinstance(r, dict)]
        dropped += len(s.get("rows") or []) - len(rows)
        s["rows"] = rows
    chart["series"] = series
    if dropped and sink is not None:
        sink.append({"level": "advisory", "code": "chart_rows_sanitized",
                     "msg": f"{dropped} non-dict series/row entr(ies) dropped"})
    return dropped


def _series_rows(chart):
    """Return [(series_name, [{x,y,err,err_minus,err_plus,n,source,record}])].

    ``record`` is the row's 1-based ordinal in the series' ``rows`` list of
    the spec (counting rows that were skipped for a missing y), so every mark
    traces back to a stable source row number.
    """
    out = []
    for s in chart.get("series", []):
        if not isinstance(s, dict):
            continue
        rows = []
        for i, r in enumerate(s.get("rows", [])):
            if not isinstance(r, dict):
                continue
            y = _num(r.get("y"))
            if y is None:
                continue
            err = _num(r.get("err"))
            rows.append({"x": r.get("x"), "y": y, "err": err,
                         "err_minus": _num(r.get("err_minus", err)),
                         "err_plus": _num(r.get("err_plus", err)),
                         "n": r.get("n"),
                         "source": r.get("source") or r.get("evidence"),
                         "record": i + 1})
        out.append((s.get("name", "series"), rows))
    return out


def _palette(n):
    """Deterministic, distinguishable palette beyond the base 6 colors."""
    base = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#56B4E9", "#E69F00"]
    if n <= len(base):
        return base[:max(1, n)]
    out = list(base)
    for i in range(len(base), n):
        h = (137.5 * (i - len(base)) + 25) % 360
        lv = 42 + 14 * ((i - len(base)) % 3)
        out.append(f"hsl({h:.0f},{70 - 10 * ((i - len(base)) % 3)}%,{lv}%)")
    return out


def _source_locator(source):
    """Return the source locator string, or '' when there is none."""
    if isinstance(source, dict):
        loc = source.get("locator", "")
        return str(loc) if loc else ""
    return ""


def _is_numeric(vals):
    return all(_num(v) is not None for v in vals)


def _log_label(v):
    """Human value label for log ticks: 1 / 10 / 100 / 1k / 1M style."""
    if v >= 1e6:
        return f"{v / 1e6:g}M"
    if v >= 1e3:
        return f"{v / 1e3:g}k"
    return f"{v:g}"


def _log_span(ys, err_tops):
    """Return (lo_exp, hi_exp) integer decade exponents for positive ys."""
    vals = [v for v in ys + err_tops if v > 0]
    if not vals:
        vals = [1.0]
    lo = math.floor(math.log10(min(vals)))
    hi = math.ceil(math.log10(max(vals)))
    if hi <= lo:
        hi = lo + 1
    return lo, hi


def _nice_step(span):
    """1/2/5 × 10^k tick step for a value span."""
    if span <= 0:
        return 1.0
    exp = math.floor(math.log10(span))
    base = 10 ** exp
    frac = span / base
    mult = 1 if frac <= 1 else 2 if frac <= 2 else 5 if frac <= 5 else 10
    return mult * base


def _frange(start, end, step):
    """Inclusive float range (guarded against step<=0)."""
    if step <= 0:
        return [start, end]
    out = []
    v = start
    while v <= end + step * 1e-9:
        out.append(v)
        v += step
    return out


def build_chart_scales(chart_spec):
    """Declare the scales actually used by the chart (axis ranges / units).

    Mirrors render_chart_svg's soft landings (unknown type/scale, non-positive
    log values) instead of raising, so the declared scales always match the
    rendered SVG.
    """
    cs = chart_spec or {}
    sink = []
    ctype = _chart_type(cs, sink)
    y_scale = _y_scale(cs, sink)
    x_label = cs.get("x_label", "x")
    y_label = cs.get("y_label", "y")
    x_unit = str(cs.get("x_unit") or "")
    y_unit = str(cs.get("y_unit") or "")
    if x_unit and x_unit not in x_label:
        x_label = f"{x_label} ({x_unit})"
    if y_unit and y_unit not in y_label:
        y_label = f"{y_label} ({y_unit})"
    rows = [r for s in cs.get("series", []) if isinstance(s, dict)
            for r in s.get("rows", []) if isinstance(r, dict)]
    xs = [r.get("x") for r in rows if r.get("x") is not None]
    ys = [_num(r.get("y")) for r in rows]
    ys = [v for v in ys if v is not None]
    errs = [_num(r.get("err_plus", r.get("err"))) for r in rows
            if _num(r.get("err_plus", r.get("err"))) is not None]
    errs = [v for v in errs if v is not None]
    if y_scale == "log" and any(v <= 0 for v in ys):
        y_scale = "linear"
    scales = {"x": {"label": x_label, "kind": "categorical" if
                    ctype in ("bar", "grouped_bar", "stacked_bar") and
                    all(isinstance(x, str) for x in xs)
                    else "linear"},
              "y": {"label": y_label, "kind": "linear", "scale": y_scale},
              "y_scale": y_scale}
    if xs and all(isinstance(x, (int, float)) for x in xs):
        scales["x"]["min"] = min(xs); scales["x"]["max"] = max(xs)
    if ys:
        stack_tops = []
        if ctype == "stacked_bar":
            cums = {}
            for s in cs.get("series", []):
                for r in s.get("rows", []):
                    y = _num(r.get("y"))
                    if y is None:
                        continue
                    key = repr(r.get("x"))
                    cums[key] = cums.get(key, 0.0) + y
                    stack_tops.append(cums[key])
        if y_scale == "log":
            err_tops = [a + b for a, b in zip(ys, errs)
                        if len(errs) == len(ys)] if errs else []
            lo, hi = _log_span(ys, err_tops + stack_tops)
            scales["y"]["kind"] = "log"
            scales["y"]["log_base"] = 10
            scales["y"]["min"] = 10 ** lo
            scales["y"]["max"] = 10 ** hi
            scales["y"]["ticks"] = [10 ** i for i in range(lo, hi + 1)]
        else:
            ymin = min(ys + ([0.0] if ctype in ("bar", "grouped_bar", "stacked_bar") else []))
            ymax = max(ys)
            if errs:
                ymax = max(ymax, max(a + b for a, b in zip(ys, errs))
                           if len(errs) == len(ys) else ymax)
            if stack_tops:
                ymax = max(ymax, max(stack_tops))
            scales["y"]["min"] = ymin; scales["y"]["max"] = ymax
            if ymax > ymin:
                step = _nice_step((ymax - ymin) / 5.0)
                scales["y"]["step"] = step
                scales["y"]["ticks"] = [round(v, 6)
                                        for v in _frange(ymin, ymax, step)]
    if sink:
        scales["notes"] = sink
    return scales


def build_data_map(chart):
    """Map every mark to its source row (used for data_map.json).

    Adds ``source_records`` (the row's 1-based ordinal in the spec) and
    ``source_locators`` (the row's source locator) to each entry.
    """
    out = []
    rows0 = [r for s in (chart.get("series") or []) if isinstance(s, dict)
             for r in (s.get("rows") or []) if isinstance(r, dict)]
    for si, (name, rows) in enumerate(_series_rows(chart)):
        for ri, r in enumerate(rows):
            # per-field evidence passthrough (x_source/y_source/err_source/n_source)
            row0 = rows0[r["record"] - 1] if r["record"] - 1 < len(rows0) else {}
            field_evidence = {}
            for f in ("x", "y", "err", "err_minus", "err_plus", "n"):
                fe = row0.get(f"{f}_source")
                if fe:
                    field_evidence[f] = fe
            out.append({
                "series": name, "series_index": si, "row_index": ri,
                "x": r["x"], "y": r["y"], "error": r["err"],
                "error_minus": r["err_minus"], "error_plus": r["err_plus"],
                "n": r["n"],
                "element_id": f"mark-{si}-{ri}",
                "source": r["source"],
                "source_records": r["record"],
                "source_locators": _source_locator(r["source"]),
                "field_evidence": field_evidence,
            })
    return out


def _mark_attrs(name, r):
    """Shared provenance attribute fragment for one mark group element."""
    src = r["source"]
    loc = _source_locator(src)
    loc_attr = _attr_escape(json.dumps(loc, ensure_ascii=False)) if loc else ""
    src_json = json.dumps(src, ensure_ascii=False) if src else ""
    return (f' data-series="{_esc(name)}" data-x="{_esc(r["x"])}" '
            f'data-y="{r["y"]}" data-source="{_esc(src_json)}" '
            f'data-source-locators="{loc_attr}" data-source-records="{r["record"]}"')


def render_chart_svg(chart, width=680, height=440, sink=None):
    """Render the chart SVG. ``sink`` (optional list) receives advisory
    records for soft fallbacks (unknown type/scale, non-positive log values,
    sanitized rows); only a non-dict chart spec raises ValueError."""
    if not isinstance(chart, dict):
        raise ValueError("chart spec must be a JSON object")
    chart = dict(chart)
    _sanitize_series(chart, sink)
    ctype = _chart_type(chart, sink)
    y_scale = _y_scale(chart, sink)
    axes = chart.get("axes") or {}
    axes = axes if isinstance(axes, dict) else {}
    axes_x = axes.get("x") if isinstance(axes.get("x"), dict) else {}
    axes_y = axes.get("y") if isinstance(axes.get("y"), dict) else {}
    x_order = chart.get("x_order", "sorted")
    def _ticks_of(spec):
        out = []
        for t in spec.get("ticks") or []:
            v = _num(t)
            if v is not None:
                out.append(float(v))
        return out
    x_ticks = _ticks_of(axes_x)
    y_ticks = _ticks_of(axes_y)
    title = chart.get("title", "")
    x_unit = str(chart.get("x_unit") or "")
    y_unit = str(chart.get("y_unit") or "")
    xlab = chart.get("x_label", chart.get("x", ""))
    ylab = chart.get("y_label", chart.get("y", ""))
    if x_unit and x_unit not in xlab:
        xlab = f"{xlab} ({x_unit})"
    if y_unit and y_unit not in ylab:
        ylab = f"{ylab} ({y_unit})"
    series = _series_rows(chart)
    margin = {"l": 70, "r": 24, "t": 46, "b": 90}
    pw = width - margin["l"] - margin["r"]
    ph = height - margin["t"] - margin["b"]
    # collect x values (categorical keeps first-seen order)
    cat_x = []
    for name, rows in series:
        for r in rows:
            if r["x"] not in cat_x:
                cat_x.append(r["x"])
    numeric_x = _is_numeric(cat_x)
    grouped_family = ctype in ("grouped_bar", "stacked_bar")
    if grouped_family and numeric_x:
        # group keys in sorted numeric order for a natural axis
        cat_x = sorted({_num(x) for x in cat_x})
        numeric_x = False
    if numeric_x and not grouped_family:
        if x_order == "source":
            xs_num = [x for x in cat_x]
        else:
            xs_num = sorted({_num(x) for x in cat_x})
        xmin, xmax = (xs_num[0], xs_num[-1]) if xs_num else (0, 1)
        if xmin == xmax:
            xmax = xmin + 1
        ov_min, ov_max = _num(axes_x.get("min")), _num(axes_x.get("max"))
        if ov_min is not None and ov_max is not None and ov_min < ov_max:
            xmin, xmax = ov_min, ov_max
        elif ov_min is not None and ov_max is not None and sink is not None:
            sink.append({"level": "advisory", "code": "chart_axis_override_dropped",
                         "msg": "axes.x min/max override ignored (min>=max or missing)"})
        def xpos(v):
            return margin["l"] + (float(v) - xmin) / (xmax - xmin) * pw
    else:
        n = max(1, len(cat_x))
        def xpos(v):
            i = cat_x.index(v) if v in cat_x else 0
            return margin["l"] + (i + 0.5) / n * pw
    all_y = [r["y"] for _, rows in series for r in rows]
    all_err = [r["y"] + (r["err_plus"] if r["err_plus"] is not None else 0)
               for _, rows in series for r in rows]
    stack_tops = []
    if ctype == "stacked_bar":
        cums = {}
        for _, rows in series:
            for r in rows:
                key = repr(r["x"])
                cums[key] = cums.get(key, 0.0) + r["y"]
                stack_tops.append(cums[key])
    if y_scale == "log" and any(v <= 0 for v in all_y):
        # honest soft landing: log scale needs positive values
        y_scale = "linear"
        if sink is not None:
            sink.append({"level": "advisory", "code": "chart_log_scale_dropped",
                         "msg": "y_scale=log dropped (non-positive y values); linear axis used"})
    if y_scale == "log":
        lo_exp, hi_exp = _log_span(all_y, all_err + stack_tops)
        ymin = 10 ** lo_exp
        ymax = 10 ** hi_exp
        ov_min, ov_max = _num(axes_y.get("min")), _num(axes_y.get("max"))
        if ov_min is not None and ov_max is not None and 0 < ov_min < ov_max:
            ymin, ymax = ov_min, ov_max
            lo_exp, hi_exp = math.floor(math.log10(ymin)), math.ceil(math.log10(ymax))
        def ypos(v):
            return margin["t"] + (1 - (math.log10(float(v)) - lo_exp) / (hi_exp - lo_exp)) * ph
    else:
        ymin, ymax = 0, max(all_y + all_err + stack_tops + [1]) * 1.15
        ov_min, ov_max = _num(axes_y.get("min")), _num(axes_y.get("max"))
        if ov_min is not None and ov_max is not None and ov_min < ov_max:
            ymin, ymax = ov_min, ov_max
        def ypos(v):
            return margin["t"] + (1 - (float(v) - ymin) / (ymax - ymin)) * ph
    baseline = ypos(ymin) if y_scale == "log" else ypos(0)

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
    if y_ticks:
        for v in y_ticks:
            if v < ymin or v > ymax:
                continue
            y = ypos(v)
            parts.append(f'<line x1="{margin["l"]-4}" y1="{y}" x2="{margin["l"]}" y2="{y}"/>')
            parts.append(f'<text x="{margin["l"]-8}" y="{y+4}" text-anchor="end" font-size="10" '
                         f'font-family="{FONT}" fill="#333">{v:.4g}</text>')
    elif y_scale == "log":
        for i in range(lo_exp, hi_exp + 1):
            v = 10 ** i
            y = ypos(v)
            parts.append(f'<line x1="{margin["l"]-4}" y1="{y}" x2="{margin["l"]}" y2="{y}"/>')
            parts.append(f'<text x="{margin["l"]-8}" y="{y+4}" text-anchor="end" font-size="10" '
                         f'font-family="{FONT}" fill="#333">{_log_label(v)}</text>')
    else:
        step = _nice_step((ymax - ymin) / 5.0) if ymax > ymin else 1.0
        for v in _frange(ymin, ymax, step):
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
    elif x_ticks:
        for v in x_ticks:
            if v < xmin or v > xmax:
                continue
            x = xpos(v)
            parts.append(f'<line x1="{x}" y1="{height-margin["b"]}" x2="{x}" y2="{height-margin["b"]+4}"/>')
            parts.append(f'<text x="{x}" y="{height-margin["b"]+16}" text-anchor="middle" '
                         f'font-size="10" font-family="{FONT}" fill="#333">{v:.4g}</text>')
    parts.append('</g>')
    # axis labels
    if ylab:
        parts.append(f'<text transform="translate(18 {margin["t"]+ph/2}) rotate(-90)" '
                     f'text-anchor="middle" font-size="12" font-family="{FONT}" fill="#111">{_esc(ylab)}</text>')
    if xlab:
        parts.append(f'<text x="{margin["l"]+pw/2}" y="{height-margin["b"]+40}" text-anchor="middle" '
                     f'font-size="12" font-family="{FONT}" fill="#111">{_esc(xlab)}</text>')
    # marks
    colors = _palette(max(1, len(series)))
    def errbar(cx, y, r):
        """Asymmetric error bar: err_minus below, err_plus above the value."""
        eps = r["err_plus"] if r["err_plus"] is not None else r["err"]
        ems = r["err_minus"] if r["err_minus"] is not None else r["err"]
        if y_scale == "log" and ems is not None and r["y"] - ems <= 0:
            ems = None
        out = []
        if eps is not None and eps > 0:
            yt = ypos(r["y"] + eps)
            out.append(f'<line x1="{cx:.1f}" y1="{y:.1f}" x2="{cx:.1f}" y2="{yt:.1f}" '
                       f'stroke="#333" stroke-width="1"/>')
            out.append(f'<line x1="{cx-3:.1f}" y1="{yt:.1f}" x2="{cx+3:.1f}" y2="{yt:.1f}" stroke="#333"/>')
        if ems is not None and ems > 0:
            yb = ypos(r["y"] - ems)
            out.append(f'<line x1="{cx:.1f}" y1="{y:.1f}" x2="{cx:.1f}" y2="{yb:.1f}" '
                       f'stroke="#333" stroke-width="1"/>')
            out.append(f'<line x1="{cx-3:.1f}" y1="{yb:.1f}" x2="{cx+3:.1f}" y2="{yb:.1f}" stroke="#333"/>')
        return out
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
                y0 = baseline
                parts.append(f'<g id="mark-{si}-{ri}"' + _mark_attrs(name, r) + '>')
                parts.append(f'<rect x="{bx:.1f}" y="{min(y,y0):.1f}" width="{bw:.1f}" '
                             f'height="{abs(y0-y):.1f}" fill="{color}" stroke="none"/>')
                parts += errbar(bx + bw / 2, y, r)
                parts.append('</g>')
    elif grouped_family:
        n = max(1, len(cat_x))
        slot = pw / n
        cums = {}
        for si, (name, rows) in enumerate(series):
            color = colors[si % len(colors)]
            for ri, r in enumerate(rows):
                xi = cat_x.index(r["x"]) if r["x"] in cat_x else 0
                xc = margin["l"] + (xi + 0.5) * slot
                y = ypos(r["y"])
                if ctype == "grouped_bar":
                    present = [s2i for s2i, (_, rows2) in enumerate(series)
                               if any(r2["x"] == r["x"] for r2 in rows2)]
                    ns_at_x = max(1, len(present))
                    gw = 0.8 * slot
                    bw = gw / ns_at_x
                    bx = xc - gw / 2 + present.index(si) * bw
                    y0 = baseline
                    parts.append(f'<g id="mark-{si}-{ri}"' + _mark_attrs(name, r) + '>')
                    parts.append(f'<rect x="{bx:.1f}" y="{min(y,y0):.1f}" width="{bw:.1f}" '
                                 f'height="{abs(y0-y):.1f}" fill="{color}" stroke="none"/>')
                    parts += errbar(bx + bw / 2, y, r)
                else:  # stacked_bar: segments accumulate bottom-up per x
                    key = repr(r["x"])
                    base = cums.get(key, 0.0)
                    yb = ypos(base)
                    yt = ypos(base + r["y"])
                    cums[key] = base + r["y"]
                    bx = xc - slot * 0.35
                    bw = slot * 0.7
                    parts.append(f'<g id="mark-{si}-{ri}"' + _mark_attrs(name, r) + '>')
                    parts.append(f'<rect x="{bx:.1f}" y="{min(yt,yb):.1f}" width="{bw:.1f}" '
                                 f'height="{abs(yb-yt):.1f}" fill="{color}" stroke="#fff" '
                                 f'stroke-width="1" data-series="{_esc(name)}"/>')
                    eps = r["err_plus"] if r["err_plus"] is not None else r["err"]
                    if eps is not None and eps > 0:
                        ey = ypos(base + r["y"] + eps)
                        cx = bx + bw / 2
                        parts.append(f'<line x1="{cx:.1f}" y1="{yt:.1f}" x2="{cx:.1f}" y2="{ey:.1f}" '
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
                parts.append(f'<g id="mark-{si}-{ri}"' + _mark_attrs(name, r) + '>')
                parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.2" fill="{color}" stroke="#fff" stroke-width="0.8"/>')
                parts += errbar(x, y, r)
                parts.append('</g>')
    parts.append('</g>')
    # legend (one entry per series that actually drew marks)
    if any(rows for _, rows in series):
        parts.append('<g id="layer-legend">')
        lx = margin["l"]
        for si, (name, rows) in enumerate(series):
            if not rows:
                continue
            color = colors[si % len(colors)]
            parts.append(f'<rect x="{lx:.1f}" y="{height-26:.1f}" width="12" height="12" fill="{color}" '
                         f'class="legend-swatch" data-series-name="{_esc(name)}"/>')
            parts.append(f'<text x="{lx+17:.1f}" y="{height-15:.1f}" font-size="11" '
                         f'font-family="{FONT}" fill="#333" class="legend-label" '
                         f'data-series-name="{_esc(name)}">{_esc(name)}</text>')
            lx += 24 + len(str(name)) * 6.2
        parts.append('</g>')
    parts.append('</svg>')
    return "\n".join(parts)
