"""Generate the editable SVG, apply source-preserving edits, and diff.

The SVG is hand-written (no raster images), uses selectable <text>, stable
object ids, semantic layers, and explicit polygon arrowheads (LibreOffice-safe).
Every scientific object carries data-* provenance attributes so a reviewer can
re-anchor it to the spec.json / source material.
"""

import math
import re
import xml.etree.ElementTree as ET

import model


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return (f"{v:.4f}").rstrip("0").rstrip(".")
    return str(v)


# --------------------------------------------------------------------------
# drawing helpers
# --------------------------------------------------------------------------
def _rect(x, y, w, h, fill, stroke, stroke_w=1.0, rx=0, cls="", ident="", extra=""):
    a = f'class="{cls}" ' if cls else ""
    i = f'id="{ident}" ' if ident else ""
    rx = f'rx="{rx}" ' if rx else ""
    return (f'<rect {i}{a}x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
            f'{rx}fill="{fill}" stroke="{stroke}" stroke-width="{stroke_w}" {extra}/>')


def _text(x, y, s, fs, fill, weight="normal", anchor="start", cls="", ident="", extra="", halo=False):
    a = f'class="{cls}" ' if cls else ""
    i = f'id="{ident}" ' if ident else ""
    w = f'font-weight="{weight}" ' if weight != "normal" else ""
    h = 'paint-order="stroke" stroke="#ffffff" stroke-width="5" stroke-linejoin="round" ' if halo else ""
    return (f'<text {i}{a}x="{x:.1f}" y="{y:.1f}" font-size="{fs}" fill="{fill}" '
            f'text-anchor="{anchor}" {w}{h}{extra}>{esc(s)}</text>')


def _line(x1, y1, x2, y2, stroke, width, dash=None, cls="", ident="", extra=""):
    a = f'class="{cls}" ' if cls else ""
    i = f'id="{ident}" ' if ident else ""
    d = f'stroke-dasharray="{dash}" ' if dash else ""
    return (f'<line {i}{a}x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{stroke}" stroke-width="{width}" {d}{extra}/>')


def _polygon(points, fill, stroke, stroke_w=1.0, cls="", ident="", extra=""):
    a = f'class="{cls}" ' if cls else ""
    i = f'id="{ident}" ' if ident else ""
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    return (f'<polygon {i}{a}points="{pts}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{stroke_w}" {extra}/>')


def _group(ident, children, extra=""):
    return f'<g id="{ident}" {extra}>{"".join(children)}</g>'


# --------------------------------------------------------------------------
# hatch patterns (grayscale double-encoding for multi-series charts)
# --------------------------------------------------------------------------
_HATCH_SHAPES = [
    ('<line x1="0" y1="8" x2="8" y2="0" stroke="#1f2733" stroke-width="1.2" stroke-opacity="0.4"/>', 8),
    ('<line x1="0" y1="0" x2="8" y2="8" stroke="#1f2733" stroke-width="1.2" stroke-opacity="0.4"/>', 8),
    ('<path d="M0,0 L8,8 M8,0 L0,8" stroke="#1f2733" stroke-width="0.9" stroke-opacity="0.4"/>', 8),
    ('<circle cx="4" cy="4" r="1.3" fill="#1f2733" fill-opacity="0.4"/>', 8),
    ('<path d="M4,0 L4,8 M0,4 L8,4" stroke="#1f2733" stroke-width="0.9" stroke-opacity="0.4"/>', 8),
    ('<line x1="4" y1="0" x2="4" y2="8" stroke="#1f2733" stroke-width="1.2" stroke-opacity="0.4"/>', 8),
    ('<circle cx="4" cy="4" r="2" fill="none" stroke="#1f2733" stroke-width="0.9" stroke-opacity="0.4"/>', 8),
]
_LINE_DASHES = ["", "6,3", "2,2", "1,3", "10,3,2,3", "8,2,1,2", "4,4"]


def hatch_defs():
    parts = [f'<pattern id="hatch-{i}" patternUnits="userSpaceOnUse" '
             f'width="{s}" height="{s}">{inner}</pattern>'
             for i, (inner, s) in enumerate(_HATCH_SHAPES)]
    return '<defs>' + "".join(parts) + '</defs>'


def hatch_fill(si):
    return f"url(#hatch-{si % len(_HATCH_SHAPES)})"


def line_dash(si):
    return _LINE_DASHES[si % len(_LINE_DASHES)]


# --------------------------------------------------------------------------
# edges
# --------------------------------------------------------------------------
def _edge_geometry(src, dst, style):
    """Center-to-center edge clipped to box borders + arrowhead triangle."""
    x1, y1, w1, h1 = src
    x2, y2, w2, h2 = dst
    c1x, c1y = x1 + w1 / 2, y1 + h1 / 2
    c2x, c2y = x2 + w2 / 2, y2 + h2 / 2
    dx, dy = c2x - c1x, c2y - c1y
    length = (dx * dx + dy * dy) ** 0.5 or 1.0
    ux, uy = dx / length, dy / length
    # shrink endpoints to the box boundaries
    def clip(cx, cy, w, h, ux, uy):
        # half-extents along the unit direction
        tx = (w / 2) / (abs(ux) or 1e-9)
        ty = (h / 2) / (abs(uy) or 1e-9)
        t = min(tx, ty)
        return cx + ux * t, cy + uy * t
    ax1, ay1 = clip(c1x, c1y, w1, h1, ux, uy)
    ax2, ay2 = clip(c2x, c2y, w2, h2, -ux, -uy)
    return ax1, ay1, ax2, ay2


def _arrow_head(x2, y2, ux, uy, size, fill):
    # triangle pointing along (ux,uy) at the target endpoint
    px, py = -uy, ux
    tip = (x2, y2)
    base = (x2 - ux * size, y2 - uy * size)
    a = (base[0] + px * size * 0.5, base[1] + py * size * 0.5)
    b = (base[0] - px * size * 0.5, base[1] - py * size * 0.5)
    return _polygon([tip, a, b], fill, fill)


def _tee_head(x2, y2, ux, uy, size, fill):
    px, py = -uy, ux
    a = (x2 + px * size * 0.6, y2 + py * size * 0.6)
    b = (x2 - px * size * 0.6, y2 - py * size * 0.6)
    return _line(a[0], a[1], b[0], b[1], fill, 2.4)


def _open_head(x2, y2, ux, uy, size, fill):
    px, py = -uy, ux
    tip = (x2, y2)
    base = (x2 - ux * size, y2 - uy * size)
    a = (base[0] + px * size * 0.5, base[1] + py * size * 0.5)
    b = (base[0] - px * size * 0.5, base[1] - py * size * 0.5)
    seg = f'<polyline points="{tip[0]:.1f},{tip[1]:.1f} {a[0]:.1f},{a[1]:.1f} {b[0]:.1f},{b[1]:.1f}" '
    return (seg + f'fill="none" stroke="{fill}" stroke-width="1.6"/>')


def _relation_svg(rel, pos, style):
    src, dst = rel["source"], rel["target"]
    if src not in pos or dst not in pos:
        return ""
    ax1, ay1, ax2, ay2 = _edge_geometry(pos[src], pos[dst], style)
    spec = model.RELATION_KINDS.get(rel["kind"], {"arrow": None, "dash": None})
    stroke = style["ink"]
    width = float(style["arrow_width"])
    dash = spec.get("dash")
    parts = []
    line = _line(ax1, ay1, ax2, ay2, stroke, width, dash=dash,
                 ident=f"rel-{rel['id']}",
                 extra=f'data-relation-id="{esc(rel["id"])}" data-kind="{esc(rel["kind"])}"')
    parts.append(line)
    dx, dy = ax2 - ax1, ay2 - ay1
    L = (dx * dx + dy * dy) ** 0.5 or 1.0
    ux, uy = dx / L, dy / L
    size = 10.0
    arrow = spec.get("arrow")
    if arrow == "arrow":
        parts.append(_arrow_head(ax2, ay2, ux, uy, size, stroke))
    elif arrow == "tee":
        parts.append(_tee_head(ax2, ay2, ux, uy, size, stroke))
    elif arrow == "open":
        parts.append(_open_head(ax2, ay2, ux, uy, size, stroke))
    elif arrow == "dots":
        # association: small filled dots at BOTH ends, no direction implied
        parts.append(f'<circle cx="{ax1:.1f}" cy="{ay1:.1f}" r="3.2" fill="{stroke}"/>')
        parts.append(f'<circle cx="{ax2:.1f}" cy="{ay2:.1f}" r="3.2" fill="{stroke}"/>')
    # modification badge (P / −P / Ub ...) on a white disc at the midpoint
    badge = spec.get("badge")
    if badge:
        mx, my = (ax1 + ax2) / 2.0, (ay1 + ay2) / 2.0
        fs = float(style["small_size"])
        parts.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="{fs * 0.42:.1f}" '
                     f'fill="#ffffff" stroke="{stroke}" stroke-width="1.0"/>')
        parts.append(_text(mx, my + fs * 0.34, badge, fs, stroke, weight="bold",
                           anchor="middle", ident=f"rel-badge-{rel['id']}"))
    # optional label: offset perpendicular to the edge, white halo for legibility
    if rel.get("label"):
        mx, my = (ax1 + ax2) / 2, (ay1 + ay2) / 2
        fs = float(style["small_size"])
        off = fs * 0.55
        # perpendicular "up" direction (uy, -ux) so a horizontal edge gets label above
        lx = mx + uy * off
        ly = my - ux * off - fs * 0.2
        parts.append(_text(lx, ly, rel["label"], fs, style["ink"],
                           anchor="middle", halo=True,
                           ident=f"rel-label-{rel['id']}"))
    return "".join(parts)


# --------------------------------------------------------------------------
# charts
# --------------------------------------------------------------------------
def _chart_svg(ch, x, y, w, h, style, ident=""):
    kind = (ch.get("kind") or ch.get("type") or "bar")
    table_pts = ch.get("table_points")
    table_mode = bool(table_pts)
    if table_mode:
        # table-driven: categories/values/errors come from the real data file;
        # every bar carries its source cell (data-cell) for read-back verification
        cats = [str(p["label"]) for p in table_pts]
        cells = [str(p.get("cell") or f"r{i}") for i, p in enumerate(table_pts)]
        series = [{
            "label": ch.get("y_label") or ch.get("unit") or "value",
            "values": [p.get("value") for p in table_pts],
            "error": [p.get("error") for p in table_pts],
            "lower": [p.get("lower") for p in table_pts],
            "upper": [p.get("upper") for p in table_pts],
        }]
    else:
        cats = [str(c) for c in (ch.get("categories") or [])]
        cells = []
        series = [s for s in (ch.get("series") or []) if isinstance(s, dict)]
    title = ch.get("title") or ""
    x_label = ch.get("x_label") or ch.get("xlabel") or ""
    y_label = ch.get("y_label") or ch.get("ylabel") or ""
    unit = (series[0].get("unit") if series else "") or ch.get("unit") or ""

    fs = float(style["small_size"])
    from layout import wrap as _wrap
    title_lines = _wrap(title, fs, max(40.0, w - 26))[:2] if title else []
    title_h = fs * 1.45 * max(1, len(title_lines)) + 8
    legend_h = fs * 1.7 + 6
    xlabel_h = fs * 1.5 + 4
    ax_top = y + title_h
    ax_bottom = y + h - legend_h - xlabel_h
    ax_left = x + 54
    ax_right = x + w - 12
    plot_w = ax_right - ax_left
    plot_h = ax_bottom - ax_top

    parts = []
    for li, ln in enumerate(title_lines):
        parts.append(_text(x, y + 10 + fs * 1.3 * li + fs * 0.75, ln, fs, style["ink"],
                           weight="bold", ident=f"chart-title-{ident}",
                           extra=f'data-chart-id="{esc(ident)}"' if li == 0 else ""))
    parts.append(_line(ax_left, ax_top, ax_left, ax_bottom, style["ink"], 1.2))  # y axis
    parts.append(_line(ax_left, ax_bottom, ax_right, ax_bottom, style["ink"], 1.2))  # x axis

    vals = []
    for s in series:
        err = s.get("error") or []
        lo_s = s.get("lower") or []
        up_s = s.get("upper") or []
        for i, v in enumerate(s.get("values", [])):
            if isinstance(v, (int, float)):
                vals.append(float(v))
                if isinstance(err, (list, tuple)) and i < len(err) and isinstance(err[i], (int, float)):
                    vals.append(float(v) + float(err[i]))
                if isinstance(up_s, (list, tuple)) and i < len(up_s) and isinstance(up_s[i], (int, float)):
                    vals.append(float(up_s[i]))
    vmin = min(vals) if vals else 0.0
    vmax = max(vals) if vals else 1.0
    if vmin == vmax:
        vmax = vmin + 1.0
    pad_r = (vmax - vmin) * 0.08 or 0.1
    # headroom for printed value labels and significance brackets (absolute
    # pixels converted back to value units so labels never leave the plot)
    raw_span = (vmax - vmin) or 1.0
    sig_head = 3.4 * fs * raw_span / max(plot_h, 1.0) if (ch.get("significance") or []) else 0.0
    label_head = max(raw_span * 0.10, 1.5 * fs * raw_span / max(plot_h, 1.0))
    lo = min(0.0, vmin) if kind == "bar" else vmin - pad_r
    hi = vmax + pad_r + label_head + sig_head
    span = (hi - lo) or 1.0

    def ypos(v):
        return ax_bottom - (float(v) - lo) / span * plot_h

    for v in _nice_ticks(lo, hi, 4):
        yy = ypos(v)
        parts.append(_line(ax_left - 3, yy, ax_left, yy, style["muted"], 1.0))
        parts.append(_text(ax_left - 6, yy + fs * 0.34, _fmt(v), fs, style["muted"],
                           anchor="end"))
    if y_label:
        parts.append(_text(ax_left - 44, ax_top + plot_h / 2, y_label, fs, style["ink"],
                           anchor="middle",
                           extra='transform="rotate(-90 ' + f'{ax_left - 44:.1f},{ax_top + plot_h / 2:.1f}' + ')"'))

    ncat = len(cats) or 1
    nser = len(series) or 1
    group_w = plot_w / ncat
    bar_w = min(34, group_w * 0.8 / nser)
    for ci, cat in enumerate(cats):
        cx = ax_left + group_w * ci + group_w / 2
        # adaptive category label: shrink, then truncate with ellipsis, so
        # adjacent category labels never overlap; full label kept in data attr
        from layout import text_w as _tw
        lbl, lbl_fs = cat, fs
        lw = _tw(lbl, lbl_fs)
        if lw > group_w - 8:
            lbl_fs = max(fs * 0.62, fs * (group_w - 8) / lw)
            lw = _tw(lbl, lbl_fs)
            if lw > group_w - 8:
                while lbl and _tw(lbl + "…", lbl_fs) > group_w - 8:
                    lbl = lbl[:-1]
                lbl = lbl + "…"
        parts.append(_text(cx, ax_bottom + xlabel_h - 4, lbl, lbl_fs, style["ink"], anchor="middle",
                           extra=f'data-full-label="{esc(cat)}"' if lbl != cat else ""))
        for si, s in enumerate(series):
            color = model.palette_hex(si)
            vals_s = s.get("values", [])
            v = float(vals_s[ci]) if ci < len(vals_s) and isinstance(vals_s[ci], (int, float)) else None
            bx = cx - group_w * 0.4 + (si + 0.5) * (group_w * 0.8 / nser)
            cell_attr = f' data-cell="{esc(cells[ci])}"' if table_mode and ci < len(cells) else ""
            chart_attr = f' data-chart="{esc(ident)}"' if table_mode else ""
            if kind == "bar" and v is not None:
                y0 = ypos(0.0 if lo <= 0 <= hi else lo)
                yv = ypos(v)
                yy = min(y0, yv)
                hh = abs(yv - y0)
                parts.append(_rect(bx - bar_w / 2, yy, bar_w, hh, color, style["ink"], 0.8,
                                   cls="bar", ident=f"chart-{ident}-{si}-{ci}",
                                   extra=f'data-series="{esc(s.get("label", ""))}" data-cat="{esc(cat)}" data-value="{_fmt(v)}"{cell_attr}{chart_attr}'))
                # grayscale double-encoding: hatch overlay (transparent pattern on top)
                parts.append(_rect(bx - bar_w / 2, yy, bar_w, hh, hatch_fill(si), "none", 0,
                                   extra='pointer-events="none"'))
                vtop = yv
                err = s.get("error")
                if err and ci < len(err) and isinstance(err[ci], (int, float)):
                    e = float(err[ci])
                    ey_top = ypos(v + e); ey_bot = ypos(v - e)
                    parts.append(_line(bx, ey_top, bx, ey_bot, style["ink"], 1.0))
                    vtop = min(vtop, ey_top)
                lo_s, up_s = s.get("lower"), s.get("upper")
                if (isinstance(lo_s, (list, tuple)) and ci < len(lo_s)
                        and isinstance(lo_s[ci], (int, float)) and not isinstance(lo_s[ci], bool)):
                    lv = float(lo_s[ci])
                    uv = float(up_s[ci]) if isinstance(up_s, (list, tuple)) and \
                        ci < len(up_s) and isinstance(up_s[ci], (int, float)) else v
                    parts.append(_line(bx, ypos(uv), bx, ypos(lv), style["ink"], 1.0))
                    vtop = min(vtop, ypos(uv))
                # value printed on the figure (thinned for very many categories)
                if ncat <= 9 or ci % max(1, (ncat + 8) // 9) == 0:
                    parts.append(_text(bx, vtop - fs * 0.62, _fmt(v), fs * 0.88, style["ink"],
                                       anchor="middle", ident=f"chart-{ident}-{si}-{ci}-val",
                                       extra=f'data-val-label="{esc(_fmt(v))}"'))
            elif kind == "bar" and v is None and table_mode:
                # non-numeric source cell: visible N/A marker, value NOT invented
                y0 = ypos(0.0 if lo <= 0 <= hi else lo)
                parts.append(_text(bx, y0 - fs * 0.7, "N/A", fs * 0.8, style["muted"],
                                   anchor="middle", ident=f"chart-{ident}-{si}-{ci}-na",
                                   extra=f'data-cell="{esc(cells[ci])}" data-chart="{esc(ident)}"'))
            elif kind in ("line", "points") and v is not None:
                pts = []
                for j in range(ncat):
                    vj = series[si].get("values", [])
                    if j < len(vj) and isinstance(vj[j], (int, float)):
                        pts.append((j, ax_left + group_w * j + group_w / 2, ypos(float(vj[j]))))
                # asymmetric CI band (fill_between lower/upper bounds)
                lo_s, up_s = s.get("lower"), s.get("upper")
                if kind == "line" and len(pts) > 1 and \
                        isinstance(lo_s, (list, tuple)) and isinstance(up_s, (list, tuple)):
                    band_lo, band_up = [], []
                    for j, px, py in pts:
                        if j < len(lo_s) and isinstance(lo_s[j], (int, float)) \
                                and j < len(up_s) and isinstance(up_s[j], (int, float)):
                            band_lo.append((px, ypos(float(lo_s[j]))))
                            band_up.append((px, ypos(float(up_s[j]))))
                    if len(band_lo) > 1:
                        lo_p = " ".join(f"{px:.1f},{py:.1f}" for px, py in band_lo)
                        up_p = " ".join(f"{px:.1f},{py:.1f}" for px, py in reversed(band_up))
                        parts.append(f'<polygon points="{lo_p} {up_p}" fill="{color}" '
                                     f'fill-opacity="0.14" stroke="none"/>')
                if kind == "line" and len(pts) > 1:
                    p = " ".join(f"{px:.1f},{py:.1f}" for _, px, py in pts)
                    dash = line_dash(si)
                    dattr = f' stroke-dasharray="{dash}"' if dash else ""
                    parts.append(f'<polyline points="{p}" fill="none" stroke="{color}" stroke-width="2.2"{dattr}/>')
                for j, px, py in pts:
                    extra = ""
                    if table_mode and j < len(cells):
                        extra = (f' data-cell="{esc(cells[j])}" data-chart="{esc(ident)}" '
                                 f'data-value="{_fmt(series[si]["values"][j])}"')
                    parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.6" fill="{color}" '
                                 f'stroke="{style["ink"]}" stroke-width="0.7"{extra}/>')
                    # thinned value labels so dense line charts stay readable
                    if ncat <= 9 or j % max(1, (ncat + 8) // 9) == 0 or j == ncat - 1:
                        parts.append(_text(px, py - fs * 0.75, _fmt(series[si]["values"][j]),
                                           fs * 0.88, style["ink"], anchor="middle",
                                           ident=f"chart-{ident}-{si}-{j}-val",
                                           extra=f'data-val-label="{esc(_fmt(series[si]["values"][j]))}"'))

    # significance brackets (group comparisons: p-value/asterisk above the bars)
    for sig in (ch.get("significance") or []):
        a, b = sig.get("a"), sig.get("b")
        try:
            ia = cats.index(str(a)) if a is not None else -1
            ib = cats.index(str(b)) if b is not None else -1
        except ValueError:
            continue
        if ia < 0 or ib < 0:
            continue
        xa = ax_left + group_w * ia + group_w / 2
        xb = ax_left + group_w * ib + group_w / 2
        tops = {}
        for s2 in series:
            for kk in (ia, ib):
                vv = s2.get("values", [])
                if not (kk < len(vv) and isinstance(vv[kk], (int, float))):
                    continue
                t = ypos(float(vv[kk]))
                err2 = s2.get("error")
                if err2 and kk < len(err2) and isinstance(err2[kk], (int, float)):
                    t = min(t, ypos(float(vv[kk]) + float(err2[kk])))
                tops[kk] = min(tops.get(kk, t), t)
        if len(tops) < 2:
            continue
        y_bracket = min(tops.values()) - fs * 1.5
        parts.append(_line(xa, y_bracket, xa, tops[ia], style["ink"], 1.0))
        parts.append(_line(xa, y_bracket, xb, y_bracket, style["ink"], 1.0))
        parts.append(_line(xb, y_bracket, xb, tops[ib], style["ink"], 1.0))
        parts.append(_text((xa + xb) / 2, y_bracket - fs * 0.32, str(sig.get("label") or "*"),
                           fs * 0.85, style["ink"], anchor="middle",
                           ident=f"chart-{ident}-sig-{ia}-{ib}",
                           extra=f'data-significance="{esc(str(sig.get("label") or "*"))}"'))

    # legend + unit on a clean bottom line
    lx = ax_left
    ly = y + h - legend_h + fs * 0.9
    for si, s in enumerate(series):
        color = model.palette_hex(si)
        parts.append(_rect(lx, ly - fs * 0.7, 14, 14, color, style["ink"], 0.8,
                           cls="legend-swatch", ident=f"legend-{ident}-{si}"))
        parts.append(_rect(lx, ly - fs * 0.7, 14, 14, hatch_fill(si), "none", 0,
                           extra='pointer-events="none"'))
        parts.append(_text(lx + 19, ly + 4, s.get("label", ""), fs, style["ink"]))
        lx += 19 + text_w(s.get("label", "") or "", fs) + 20
    if unit:
        parts.append(_text(ax_right, ly + 4, f"单位: {unit}", fs, style["muted"], anchor="end"))
    if x_label:
        parts.append(_text((ax_left + ax_right) / 2, y + h - 4, x_label, fs, style["muted"], anchor="middle"))
    return "".join(parts)


def text_w(t, fs):
    from layout import text_w as _tw
    return _tw(t, fs)


def _nice_ticks(lo, hi, n=5):
    """Return n round tick values covering [lo, hi]."""
    span = (hi - lo) or 1.0
    raw_step = span / max(1, n - 1)
    mag = 10 ** math.floor(math.log10(raw_step))
    for mult in (1.0, 2.0, 5.0, 10.0):
        step = mult * mag
        if raw_step <= step:
            break
    start = math.floor(lo / step) * step
    ticks = []
    v = start
    while v <= hi + 1e-9 and len(ticks) <= n + 2:
        if v >= lo - 1e-9:
            ticks.append(round(v, 6))
        v += step
    if not ticks:
        ticks = [lo, hi]
    return ticks


# --------------------------------------------------------------------------
# main SVG
# --------------------------------------------------------------------------
def generate_svg(norm, scene, style, spec_hash="", num_flags=None):
    W = scene["canvas"]["width"]
    H = scene["canvas"]["height"]
    dpi = scene["canvas"].get("dpi", 300)
    ink = style["ink"]
    parts = []
    parts.append(hatch_defs())

    # background
    parts.append(_rect(0, 0, W, H, style["background"], "none", 0, cls="layer-background"))

    # title
    if scene["title"]["text"]:
        t = _text(scene["title"]["x"], scene["title"]["y"] + float(style["title_size"]) * 0.85,
                  scene["title"]["text"], float(style["title_size"]), ink, weight="bold",
                  ident="title")
        parts.append(_group("layer-title", [t]))

    # mechanism
    if scene["mechanism"]:
        m = scene["mechanism"]
        g = []
        g.append(_rect(m["x"], m["y"], m["w"], m["h"], "#f4f7fb", style["grid"], 1.0,
                       cls="layer-mechanism", ident="mechanism-area"))
        # compartment bands behind entities
        ent_by_id = {e["id"]: e for e in norm["entities"]}
        for b in m.get("bands") or []:
            if b["style"] == "membrane" and b.get("membrane_cy") is not None:
                cy = b["membrane_cy"]
                g.append(_rect(m["x"] + 8, cy - 6, m["w"] - 16, 12, "#f6e7b4", "none", 0,
                               ident=f"band-membrane-{b['id']}", extra='pointer-events="none"'))
                g.append(_line(m["x"] + 8, cy - 6, m["x"] + m["w"] - 8, cy - 6, "#c9a544", 1.6,
                              ident=f"membrane-top-{b['id']}"))
                g.append(_line(m["x"] + 8, cy + 6, m["x"] + m["w"] - 8, cy + 6, "#c9a544", 1.6,
                              ident=f"membrane-bottom-{b['id']}"))
                g.append(_text(m["x"] + 16, cy - 12, b["label"], float(style["small_size"]),
                               style["muted"], ident=f"band-label-{b['id']}",
                               extra=f'data-compartment="{esc(b["id"] or "")}"'))
            elif b.get("label"):
                g.append(_rect(m["x"] + 8, b["y0"], m["w"] - 16, b["y1"] - b["y0"],
                               "none", style["grid"], 1.0, rx=10,
                               ident=f"band-{b['id']}",
                               extra=f'stroke-dasharray="4 4" data-compartment="{esc(b["id"] or "")}" '
                                     f'pointer-events="none"'))
                g.append(_text(m["x"] + 16, b["y0"] + 20, b["label"], float(style["small_size"]),
                               style["muted"], ident=f"band-label-{b['id']}"))
        pos = m["nodes"]
        for rel in m["edges"]:
            g.append(_relation_svg(rel, pos, style))
        for eid, (x, y, w, h) in pos.items():
            ent = ent_by_id.get(eid) or {}
            role = ent.get("role") or ""
            comp = ent.get("compartment") or ""
            italic = role in model.ITALIC_ROLES
            rx = 12 if role in model.MEMBRANE_ROLES else 6
            g.append(_rect(x, y, w, h, style["panel_fill"], ink, 1.2, rx=rx,
                           cls="entity", ident=f"ent-{eid}",
                           extra=f'data-entity-id="{esc(eid)}" data-role="{esc(role)}" '
                                 f'data-compartment="{esc(comp)}"'))
            it = 'font-style="italic" ' if italic else ""
            g.append(_text(x + w / 2, y + h / 2 + float(style["body_size"]) * 0.35,
                           ent.get("label", eid), float(style["body_size"]), ink, anchor="middle",
                           ident=f"ent-label-{eid}", extra=it))
        parts.append(_group("layer-mechanism", g))

    # center charts (for the 'center' template)
    if scene.get("center_charts"):
        g = []
        for ch, rect in scene["center_charts"]:
            x, y, w, h = rect
            g.append(_chart_svg(ch, x, y, w, h, style, ident=ch.get("id") or "center-chart"))
        parts.append(_group("layer-charts", g))

    # panels
    g = []
    for p in scene["panels"]:
        x, y, w, h = p["x"], p["y"], p["w"], p["h"]
        dominant = p["role"] == "result" and bool(p.get("charts") or p.get("items"))
        g.append(_rect(x, y, w, h,
                       "#f2f7ff" if dominant else style["panel_fill"],
                       style["accent"] if dominant else style["panel_stroke"],
                       2.0 if dominant else 1.4,
                       rx=style["panel_radius"], cls="panel", ident=f"panel-{p['role']}",
                       extra=f'data-role="{esc(p["role"])}"'
                             + (' data-dominant="true"' if dominant else "")))
        # reading-order badge
        g.append(_text(x + 12, y + 18, str(p["reading_order"]), float(style["small_size"]),
                       style["accent"], weight="bold", anchor="middle"))
        g.append(_text(x + 30, y + float(style["heading_size"]) * 0.78, p["heading"],
                       float(style["heading_size"]), ink, weight="bold",
                       ident=f"heading-{p['role']}"))
        yy = y + float(style["heading_size"]) + 26
        for ln in p["lines"]:
            if not ln:
                yy += style["body_size"] * 0.6
                continue
            is_item = ln.startswith(("•", "限定:"))
            fs = float(p["fs_small"] if is_item else p["fs_body"])
            g.append(_text(x + 14, yy + fs * 0.8, ln, fs, ink if not is_item else style["muted"]))
            yy += style["body_size"] * 1.38 if not is_item else style["small_size"] * 1.38
        for ch in p["charts"]:
            ch_h = _chart_h(ch, w - 20, float(style["small_size"]))
            g.append(_chart_svg(ch, x + 10, yy + 4, w - 20, ch_h, style,
                                ident=ch.get("id") or f"{p['role']}-chart"))
            yy += ch_h + 10
    parts.append(_group("layer-panels", g))

    # scale bar (microscopy / anatomy panels).  Length and unit are read from the
    # spec, which must itself carry a source quote: never estimated here.
    sb = norm.get("scale_bar")
    if sb and sb.get("length") is not None:
        if scene.get("mechanism"):
            sx = scene["mechanism"]["x"] + scene["mechanism"]["w"] - 210
            sy = scene["mechanism"]["y"] + scene["mechanism"]["h"] - 22
        else:
            sx, sy = W - 250, H - 78
        cap = float(style["caption_size"])
        try:
            sb_len = float(sb["length"])
        except (TypeError, ValueError):
            sb_len = 0.0
        bar_w = 96.0
        label = sb.get("label") or (f"{sb_len:g} {sb.get('unit') or ''}".strip())
        g = [_line(sx, sy, sx + bar_w, sy, ink, 3.0, ident="scale-bar"),
             _line(sx, sy - 5, sx, sy + 5, ink, 2.0, ident="scale-bar-tick-l"),
             _line(sx + bar_w, sy - 5, sx + bar_w, sy + 5, ink, 2.0, ident="scale-bar-tick-r"),
             _text(sx + bar_w + 8, sy + cap * 0.35, label, cap, ink,
                   ident="scale-bar-label",
                   extra=f'data-length="{esc(sb_len)}" data-unit="{esc(sb.get("unit") or "")}"')]
        parts.append(_group("layer-scale-bar", g))

    # footer: legend of relation kinds + scale/size note + number audit
    f = scene["footer"]
    foot = []
    from layout import text_w as _lw
    legend_full = ("箭头: 实线=激活/因果, T=抑制, 虚线=易位/转录(非直接因果)或关联, "
                   "空心=方向未明, 圆点=无向关联, P/Ub 徽标=磷酸化/泛素化")
    legend_short = "实线=激活/因果, T=抑制, 虚线=易位/转录/关联, 空心=方向未明"
    avail = f["w"] - 430  # leave room for the right-side canvas note
    legend = legend_full if _lw(legend_full, float(style["caption_size"])) <= avail else legend_short
    foot.append(_text(f["x"], f["y"] + 12, legend,
                      float(style["caption_size"]), style["muted"], cls="layer-footer"))
    if num_flags:
        joined = ", ".join(str(x) for x in num_flags[:6])
        foot.append(_text(f["x"], f["y"] + 12 + float(style["caption_size"]) * 1.3,
                          f"⚠ 数字未逐字回证: {joined}（请核对原文后补证或删除）",
                          float(style["caption_size"]), style["accent"], cls="layer-footer"))
    foot.append(_text(f["x"] + f["w"], f["y"] + 12,
                      f"画布 {W}×{H}px · {scene['canvas']['dpi']}dpi · 可编辑 SVG",
                      float(style["caption_size"]), style["muted"], anchor="end"))
    parts.append(_group("layer-footer", foot))

    svg = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
           f'<svg xmlns="http://www.w3.org/2000/svg" '
           f'width="{W / dpi * 25.4:.3f}mm" height="{H / dpi * 25.4:.3f}mm" '
           f'viewBox="0 0 {W} {H}" font-family="{esc(style["font_family"])}" '
           f'data-spec-hash="{esc(spec_hash or "sha256-unset")}" data-status="generated">\n'
           + "\n".join(parts) + "\n</svg>\n")
    return svg


def _chart_h(ch, avail_w, fs_small=13.0):
    from layout import _chart_height
    return _chart_height(ch, avail_w, fs_small)


def save_svg(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


# --------------------------------------------------------------------------
# edits + diff
# --------------------------------------------------------------------------
def _find_entity_label(root, eid):
    for el in root.iter():
        if el.tag.endswith("text") and el.get("id") == f"ent-label-{eid}":
            return el
    return None


def apply_edits(svg_text, edits):
    """Apply spec edits; returns (new_svg, changelog)."""
    if not edits:
        return svg_text, []
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError:
        return svg_text, [{"op": "noop", "id": None, "error": "svg unparsable"}]
    log = []
    for ed in edits:
        if not isinstance(ed, dict):
            continue
        op = ed.get("op")
        eid = ed.get("id")
        if op == "set_label" and eid:
            el = _find_entity_label(root, eid)
            if el is not None:
                old = el.text or ""
                el.text = str(ed.get("value", ""))
                log.append({"op": op, "id": eid, "before": old, "after": el.text, "changed": True})
            else:
                log.append({"op": op, "id": eid, "changed": False, "reason": "entity not found"})
        elif op == "recolor" and eid:
            el = root.find(f".//*[@id='ent-{eid}']")
            if el is not None:
                old = el.get("fill")
                el.set("fill", str(ed.get("value", old)))
                log.append({"op": op, "id": eid, "before": old, "after": el.get("fill"), "changed": True})
            else:
                log.append({"op": op, "id": eid, "changed": False, "reason": "entity not found"})
        elif op == "move" and eid:
            el = root.find(f".//*[@id='ent-{eid}']")
            if el is not None:
                dx = float(ed.get("dx", 0)); dy = float(ed.get("dy", 0))
                el.set("x", f"{float(el.get('x', 0)) + dx:.1f}")
                el.set("y", f"{float(el.get('y', 0)) + dy:.1f}")
                lbl = _find_entity_label(root, eid)
                if lbl is not None:
                    lbl.set("x", f"{float(lbl.get('x', 0)) + dx:.1f}")
                    lbl.set("y", f"{float(lbl.get('y', 0)) + dy:.1f}")
                log.append({"op": op, "id": eid, "dx": dx, "dy": dy, "changed": True})
            else:
                log.append({"op": op, "id": eid, "changed": False, "reason": "entity not found"})
        else:
            log.append({"op": op, "id": eid, "changed": False, "reason": "unsupported op"})
    return ET.tostring(root, encoding="unicode"), log


def diff_svg(before, after):
    """Report removed/changed object ids; removed non-empty is a failure signal."""
    def ids(text):
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            return set()
        return {el.get("id") for el in root.iter() if el.get("id")}
    a, b = ids(before), ids(after)
    removed = sorted(a - b)
    added = sorted(b - a)
    return {"removed": removed, "added": added,
            "changed_objects": removed or added,
            "preserved": sorted(a & b)}
