"""Deterministic matplotlib rendering with a mark registry.

Every visual mark gets a stable ``gid`` and a registry entry recording its
role, series, category, source cell and expected display geometry.  The SVG
post-processor and the verifier both read this registry, which is what makes
"figure element -> source value" auditing possible.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .fonts import FontSet, missing_glyph_probe, setup_fonts

DEFAULT_COLORS = [
    "#3B6EA5", "#D95F02", "#7570B3", "#1B9E77",
    "#E7298A", "#66A61E", "#E6AB02", "#A6761D",
]


def load_style(preset: str, style_dir: Optional[Path] = None) -> dict:
    """Load a style preset JSON, merging onto the built-in default."""
    style: Dict[str, Any] = {
        "colors": DEFAULT_COLORS,
        "font_size": 7.0,
        "label_size": 7.5,
        "tick_size": 6.5,
        "legend_size": 6.5,
        "line_width": 0.8,
        "bar_edge": "white",
        "bar_edge_width": 0.4,
        "capsize": 2.0,
        "grid": False,
        "transparent": False,
        "dpi": 300,
        "save_pad_inches": 0.02,
    }
    if style_dir is not None:
        f = style_dir / f"{preset}.json"
        if f.exists():
            try:
                loaded = json.loads(f.read_text(encoding="utf-8"))
                style.update(loaded)
            except Exception:
                pass
    return style


def _apply_style(style: dict, fontset: FontSet) -> None:
    matplotlib.rcParams["font.family"] = fontset.family_list() or ["DejaVu Sans"]
    matplotlib.rcParams["font.size"] = style["font_size"]
    matplotlib.rcParams["axes.linewidth"] = style["line_width"]
    matplotlib.rcParams["xtick.labelsize"] = style["tick_size"]
    matplotlib.rcParams["ytick.labelsize"] = style["tick_size"]
    matplotlib.rcParams["axes.labelsize"] = style["label_size"]
    matplotlib.rcParams["legend.fontsize"] = style["legend_size"]
    matplotlib.rcParams["axes.grid"] = style["grid"]


def _disp(ax, x: float, y: float) -> List[float]:
    """Transform a data point to figure display coordinates (points, y-up)."""
    return list(ax.transData.transform((x, y)))


def _refresh_mark_geometry(ax, registry: List[dict], categories: List[str]) -> None:
    """Recompute display px geometry for synthesized primitives after draw."""
    for m in registry:
        role = m.get("role")
        if role not in ("point", "scatter", "heatcell"):
            continue
        if role == "heatcell":
            parts = str(m.get("id", "")).split("-")
            try:
                si, pi = int(parts[1]), int(parts[2])
            except (IndexError, ValueError):
                continue
            c00 = _disp(ax, pi, si)
            c11 = _disp(ax, pi + 1, si + 1)
            m["geometry"] = {"x0": c00[0], "y0": c00[1], "x1": c11[0], "y1": c11[1]}
            continue
        x, v = m.get("category"), m.get("value")
        if x is None or v is None:
            continue
        try:
            xdata = float(x)
        except (TypeError, ValueError):
            try:
                xdata = float(categories.index(x))
            except (ValueError, TypeError):
                continue
        c = _disp(ax, xdata, v)
        m["geometry"] = {"x0": c[0], "y0": c[1]}


def _series_color(series: List[dict], idx: int, style: dict) -> str:
    colors = style.get("colors") or DEFAULT_COLORS
    return colors[idx % len(colors)]


# ---------------------------------------------------------------------------
# significance brackets
# ---------------------------------------------------------------------------


def _category_index(spec: dict, name: str) -> Optional[int]:
    cats = (spec.get("x") or {}).get("categories") or []
    for i, c in enumerate(cats):
        if str(c).strip() == str(name).strip():
            return i
    return None


def _draw_significance(ax, spec: dict, marks: List[dict], style: dict, registry: List[dict]) -> None:
    """Draw p-value brackets between categories and register each as a mark."""
    entries = spec.get("significance") or []
    if not entries:
        return
    # map category -> (x_center, max_y)
    cat_x: Dict[str, float] = {}
    cat_y: Dict[str, float] = {}
    x = spec.get("x") or {}
    cats = x.get("categories") or []
    for i, c in enumerate(cats):
        cat_x[str(c).strip()] = float(i)
        cat_y[str(c).strip()] = 0.0
    for s in spec.get("series") or []:
        vals = s.get("values") or []
        for i, v in enumerate(vals):
            if v is None:
                continue
            cname = cats[i] if i < len(cats) else str(i)
            key = str(cname).strip()
            err = (s.get("errors") or [None] * len(vals))[i] if s.get("errors") else None
            top = v + (err or 0.0)
            if key in cat_y:
                cat_y[key] = max(cat_y[key], top)

    ymax = max([v for v in cat_y.values() if v] or [1.0])
    ylim_top = ax.get_ylim()[1]
    step = 0.06 * (ylim_top - ax.get_ylim()[0]) if ylim_top > ax.get_ylim()[0] else 0.06 * max(ylim_top, 1)
    n = 0
    for e in entries:
        a, b = str(e.get("group1", "")).strip(), str(e.get("group2", "")).strip()
        if a not in cat_x or b not in cat_x:
            continue
        xa, xb = cat_x[a], cat_x[b]
        lo, hi = sorted((xa, xb))
        base = max(cat_y.get(a, 0.0), cat_y.get(b, 0.0)) + step * (1 + n)
        marker = e.get("marker", "*")
        # bracket line
        (line,) = ax.plot([lo, lo, hi, hi], [base, base + step * 0.4, base + step * 0.4, base],
                          color="#333333", linewidth=style["line_width"] * 0.7, clip_on=False)
        line.set_gid(f"sig-{n}-line")
        txt = ax.text((lo + hi) / 2, base + step * 0.55, marker, ha="center", va="bottom",
                      fontsize=style["tick_size"], color="#333333")
        txt.set_gid(f"sig-{n}")
        registry.append({
            "id": f"sig-{n}", "role": "significance",
            "group1": a, "group2": b, "marker": marker,
            "p_text": e.get("p_text", ""),
            "source": {"file": "notes", "row": None, "column": None,
                       "quote": e.get("quote", "")},
            "geometry": {"x0": _disp(ax, lo, base)[0], "y0": _disp(ax, lo, base)[1],
                         "x1": _disp(ax, hi, base + step * 0.55)[0],
                         "y1": _disp(ax, hi, base + step * 0.55)[1]},
        })
        n += 1


# ---------------------------------------------------------------------------
# renderers
# ---------------------------------------------------------------------------


def render(spec: dict, out_dir: Path, style_dir: Optional[Path] = None,
           fontset: Optional[FontSet] = None) -> dict:
    """Render a spec into out_dir; return outputs + mark registry + style."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    fontset = fontset or setup_fonts()
    style = load_style(spec.get("style", "nature"), style_dir)
    _apply_style(style, fontset)

    chart_type = spec.get("chart_type", "bar")
    size = spec.get("export", {}).get("size_in", [3.6, 2.8])
    dpi = spec.get("export", {}).get("dpi", style.get("dpi", 300))
    transparent = bool(spec.get("export", {}).get("transparent", style.get("transparent", False)))

    fig, ax = plt.subplots(figsize=tuple(size), dpi=dpi)
    registry: List[dict] = []
    xspec = spec.get("x") or {}
    categories = xspec.get("categories") or []

    series = spec.get("series") or []
    if chart_type == "bar":
        _render_bars(ax, spec, series, categories, style, registry)
    elif chart_type == "line":
        _render_lines(ax, spec, series, categories, style, registry)
    elif chart_type == "scatter":
        _render_scatter(ax, spec, series, categories, style, registry)
    elif chart_type == "box":
        _render_box(ax, spec, series, categories, style, registry)
    elif chart_type == "heatmap":
        _render_heatmap(ax, spec, series, categories, style, registry)
    else:
        _render_bars(ax, spec, series, categories, style, registry)

    # x log scale (line/scatter charts of decades-spanning concentrations)
    if xspec.get("scale") == "log" and chart_type in ("line", "scatter"):
        ax.set_xscale("log")
    if xspec.get("limits") and chart_type in ("line", "scatter"):
        ax.set_xlim(*xspec["limits"])

    # axis labels
    if xspec.get("label"):
        ax.set_xlabel(str(xspec["label"]))
    yspec = spec.get("y") or {}
    ylabel = yspec.get("label", "")
    if yspec.get("unit"):
        ylabel = f"{ylabel} ({yspec['unit']})" if ylabel else yspec["unit"]
    if ylabel:
        ax.set_ylabel(str(ylabel))
    if yspec.get("scale") == "log":
        ax.set_yscale("log")
    if yspec.get("limits"):
        ax.set_ylim(*yspec["limits"])
        # bars trimmed by an explicit range still carry their true value: the
        # capped bar is annotated at the limit so no number is silently lost
        if chart_type == "bar" and yspec.get("scale") != "log":
            n_series = max(len(series), 1)
            total_w = 0.8
            w = total_w / n_series
            for si, s in enumerate(series):
                for ci, v in enumerate(s.get("values") or []):
                    if v is None or v <= yspec["limits"][1]:
                        continue
                    xpos = ci - total_w / 2 + w / 2 + si * w if n_series > 1 else ci
                    ax.text(xpos, yspec["limits"][1],
                            f"{float(v):g}", ha="center", va="bottom",
                            fontsize=style["tick_size"] * 0.8, color="#b00020",
                            gid=f"capped-{s.get('name','')}-{ci}")
    if spec.get("title"):
        ax.set_title(str(spec["title"]))

    _draw_significance(ax, spec, series, style, registry)

    # legend only when there is more than one series
    if len(series) > 1:
        handles = []
        for i, s in enumerate(series):
            import matplotlib.patches as mpatches
            handles.append(mpatches.Patch(
                color=_series_color(series, i, style), label=str(s.get("name", ""))
            ))
        leg = ax.legend(handles=handles, frameon=False, ncol=len(handles),
                        bbox_to_anchor=(0.0, 1.02, 1.0, 0.102),
                        loc="lower left", mode="expand")
        if leg:
            leg.set_gid("legend")

    # n annotation (sample size)
    _draw_n(ax, spec, categories, style, registry)

    ax.set_axisbelow(True)
    fig.tight_layout(pad=0.3)
    fig.canvas.draw()  # finalise axes bbox so the calibration is exact

    # transData is only valid after draw: recompute per-mark display geometry
    # (point/scatter/heatcell primitives are synthesized into the SVG from
    # these values; stale pre-layout transforms produced garbage positions).
    _refresh_mark_geometry(ax, registry, categories)

    # glyph probe: every rendered label must resolve to a real glyph under the
    # configured font fallback chain (matplotlib >= 3.7 warns per character
    # when *no* family covers it — that is the tofu case we must never ship).
    glyph_warnings: list = []
    try:
        from matplotlib.text import Text
        all_text = "".join(
            t.get_text() or "" for t in fig.findobj(Text) if t.get_text()
        )
        glyph_warnings = missing_glyph_probe(all_text)
    except Exception:
        pass

    # record the data limits and axes rect used, for the verifier
    xlim = list(ax.get_xlim())
    ylim = list(ax.get_ylim())
    pt_per_px = 72.0 / dpi  # SVG backend always writes at 72 dpi (points)
    axes_rect = [v * pt_per_px for v in (ax.bbox.x0, ax.bbox.y0, ax.bbox.x1, ax.bbox.y1)]
    fig_width_pt = fig.get_size_inches()[0] * 72.0
    fig_height_pt = fig.get_size_inches()[1] * 72.0

    # convert recorded mark geometry from display pixels to SVG points
    for m in registry:
        g = m.get("geometry")
        if g:
            for k in ("x0", "y0", "x1", "y1"):
                if g.get(k) is not None:
                    g[k] = g[k] * pt_per_px

    svg_path = out_dir / "figure.svg"
    png_path = out_dir / "figure.png"
    pdf_path = out_dir / "figure.pdf"
    # SVG keeps figure coordinates (bbox_inches=None) so the geometry audit can
    # recover numbers from the rendered paths against the recorded axes rect.
    fig.savefig(svg_path, format="svg", transparent=transparent,
                bbox_inches=None)
    fig.savefig(png_path, format="png", dpi=dpi, transparent=transparent,
                bbox_inches="tight", pad_inches=style.get("save_pad_inches", 0.02))
    fig.savefig(pdf_path, format="pdf", transparent=transparent,
                bbox_inches="tight", pad_inches=style.get("save_pad_inches", 0.02))
    plt.close(fig)

    return {
        "outputs": {
            "svg": str(svg_path),
            "png": str(png_path),
            "pdf": str(pdf_path),
        },
        "marks": registry,
        "style": style,
        "axes": {
            "xlim": xlim,
            "ylim": ylim,
            "xscale": xspec.get("scale", "linear"),
            "axes_rect": axes_rect,
            "xlabel": xspec.get("label"),
            "ylabel": ylabel,
            "yscale": yspec.get("scale", "linear"),
            "limits_y": yspec.get("limits"),
            "limits_x": xspec.get("limits"),
            "glyph_warnings": glyph_warnings,
            "categories": categories,
            "figure_size_pt": [fig_width_pt, fig_height_pt],
            "dpi": float(fig.dpi),
        },
        "fontset": fontset.to_dict(),
        "series_names": [s.get("name") for s in series],
    }


def _set_categorical_xticks(ax, categories) -> None:
    n = len(categories)
    ax.set_xticks(range(n))
    ax.set_xticklabels([str(c) for c in categories])
    max_len = max([len(str(c)) for c in categories] or [0])
    if n > 4 and max_len > 6:
        import matplotlib.pyplot as plt
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    elif n > 8 and max_len > 4:
        import matplotlib.pyplot as plt
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")


def _render_bars(ax, spec, series, categories, style, registry) -> None:
    n_series = len(series)
    n_cat = len(categories)
    total_w = 0.8
    w = total_w / max(n_series, 1)
    log_scale = (spec.get("y") or {}).get("scale") == "log"
    base = ax.get_ylim()[0] if log_scale else 0.0
    for si, s in enumerate(series):
        vals = s.get("values") or []
        errs = s.get("errors") or [None] * len(vals)
        errs_lo = s.get("errors_lo")
        errs_lo = errs_lo if isinstance(errs_lo, list) and len(errs_lo) == len(vals) else None
        color = _series_color(series, si, style)
        for ci, (v, e) in enumerate(zip(vals, errs)):
            if v is None:
                # failure isolation: the drop is explicit and auditable, never silent
                registry.append({
                    "id": f"bar-{si}-{ci}", "role": "skipped", "series": s.get("name"),
                    "category": categories[ci] if ci < n_cat else str(ci), "value": None, "error": None,
                    "error_type": s.get("error_type"),
                    "reason": "value missing or non-numeric (isolated, not drawn)",
                    "source": {"file": s.get("source_file"), "row": (s.get("source_rows") or [ci])[ci] if (s.get("source_rows") or [ci]) and ci < len(s.get("source_rows") or [ci]) else ci,
                               "column": s.get("source_column")},
                })
                continue
            e_lo = errs_lo[ci] if errs_lo else None
            xpos = ci - total_w / 2 + w / 2 + si * w if n_series > 1 else ci
            b = ax.bar([xpos], [v - base], width=w * 0.92, bottom=base,
                       color=color,
                       edgecolor=style.get("bar_edge", "white"),
                       linewidth=style.get("bar_edge_width", 0.4))
            gid = f"bar-{si}-{ci}"
            b[0].set_gid(gid)
            err_top = err_bottom = None
            if e is not None and not (isinstance(e, float) and math.isnan(e)):
                err_top, err_bottom = v + e, v - e
                yerr = [[e_lo], [e]] if (errs_lo and e_lo is not None) else [e]
                (_, caps, _) = ax.errorbar(
                    [xpos], [v], yerr=yerr, fmt="none",
                    ecolor="#333333", elinewidth=style["line_width"] * 0.8,
                    capsize=style.get("capsize", 2.0), capthick=style["line_width"] * 0.8,
                )
                for c in caps:
                    c.set_gid(f"{gid}-errbar")
            registry.append({
                "id": gid, "role": "bar", "series": s.get("name"), "category": categories[ci] if ci < n_cat else str(ci),
                "value": v, "error": e, "error_lo": e_lo if (errs_lo and e_lo is not None) else None,
                "error_type": s.get("error_type"),
                "source": {"file": s.get("source_file"), "row": (s.get("source_rows") or [ci])[ci] if (s.get("source_rows") or [ci]) and ci < len(s.get("source_rows") or [ci]) else ci,
                           "column": s.get("source_column"), "error_column": s.get("error_source_column"),
                           "ci_bounds": s.get("ci_bounds")},
                "geometry": {"x0": _disp(ax, xpos - w * 0.46, base)[0], "y0": _disp(ax, xpos - w * 0.46, base)[1],
                             "x1": _disp(ax, xpos + w * 0.46, v)[0], "y1": _disp(ax, xpos + w * 0.46, v)[1]},
            })
    if categories:
        _set_categorical_xticks(ax, categories)


def _render_lines(ax, spec, series, categories, style, registry) -> None:
    for si, s in enumerate(series):
        vals = s.get("values") or []
        errs = s.get("errors") or [None] * len(vals)
        errs_lo = s.get("errors_lo")
        errs_lo = errs_lo if isinstance(errs_lo, list) and len(errs_lo) == len(vals) else None
        xs = s.get("x_values") if s.get("x_values") else list(range(len(vals)))
        color = _series_color(series, si, style)
        valid = []
        for pi, (x, v, e) in enumerate(zip(xs, vals, errs)):
            if v is None:
                registry.append({
                    "id": f"point-{si}-{pi}", "role": "skipped", "series": s.get("name"),
                    "category": x, "value": None, "error": e, "error_type": s.get("error_type"),
                    "reason": "value missing or non-numeric (isolated, not drawn)",
                    "source": {"file": s.get("source_file"), "row": (s.get("source_rows") or [pi])[pi] if s.get("source_rows") and pi < len(s.get("source_rows")) else pi,
                               "column": s.get("source_column")},
                })
                continue
            valid.append((x, v, e, errs_lo[pi] if errs_lo else None))
        if not valid:
            continue
        xx = [x for x, _, _, _ in valid]
        yy = [v for _, v, _, _ in valid]
        (line,) = ax.plot(xx, yy, color=color, linewidth=style["line_width"], marker="o",
                          markersize=3.0, label=s.get("name"))
        line.set_gid(f"line-{si}")
        # points as individual marks
        for pi, (x, v, e, e_lo) in enumerate(valid):
            gid = f"point-{si}-{pi}"
            registry.append({
                "id": gid, "role": "point", "series": s.get("name"),
                "category": x, "value": v, "error": e,
                "error_lo": e_lo if (errs_lo and e_lo is not None) else None,
                "error_type": s.get("error_type"),
                "color": color,
                "source": {"file": s.get("source_file"), "row": (s.get("source_rows") or [pi])[pi] if s.get("source_rows") and pi < len(s.get("source_rows")) else pi,
                           "column": s.get("source_column")},
                "geometry": {"x0": _disp(ax, x, v)[0], "y0": _disp(ax, x, v)[1]},
            })
        if any(e is not None or lo is not None for _, _, e, lo in valid):
            err_arr = [e for _, _, e, _ in valid]
            lo_arr = [lo for _, _, _, lo in valid]
            yerr = [lo_arr, err_arr] if any(lo is not None for lo in lo_arr) else err_arr
            ax.errorbar(xx, yy, yerr=yerr, fmt="none", ecolor="#333333",
                        elinewidth=style["line_width"] * 0.8, capsize=style.get("capsize", 2.0))
    if categories and not any(s.get("x_values") for s in series):
        _set_categorical_xticks(ax, categories)


def _render_scatter(ax, spec, series, categories, style, registry) -> None:
    for si, s in enumerate(series):
        vals = s.get("values") or []
        xs = s.get("x_values") if s.get("x_values") else list(range(len(vals)))
        errs = s.get("errors") or [None] * len(vals)
        errs_lo = s.get("errors_lo")
        errs_lo = errs_lo if isinstance(errs_lo, list) and len(errs_lo) == len(vals) else None
        color = _series_color(series, si, style)
        valid = []
        for pi, (x, v, e) in enumerate(zip(xs, vals, errs)):
            if v is None:
                registry.append({
                    "id": f"scatter-{si}-{pi}", "role": "skipped", "series": s.get("name"),
                    "category": x, "value": None, "error": e, "error_type": s.get("error_type"),
                    "reason": "value missing or non-numeric (isolated, not drawn)",
                    "source": {"file": s.get("source_file"), "row": (s.get("source_rows") or [pi])[pi] if s.get("source_rows") and pi < len(s.get("source_rows")) else pi,
                               "column": s.get("source_column")},
                })
                continue
            valid.append((x, v, e, errs_lo[pi] if errs_lo else None))
        if not valid:
            continue
        xx = [x for x, _, _, _ in valid]
        yy = [v for _, v, _, _ in valid]
        ax.scatter(xx, yy, color=color, s=12, linewidths=0.4, edgecolors="white", label=s.get("name"))
        for pi, (x, v, e, e_lo) in enumerate(valid):
            gid = f"scatter-{si}-{pi}"
            registry.append({
                "id": gid, "role": "scatter", "series": s.get("name"), "category": x,
                "value": v, "error": e, "error_type": s.get("error_type"),
                "error_lo": e_lo if (errs_lo and e_lo is not None) else None,
                "color": color,
                "source": {"file": s.get("source_file"), "row": (s.get("source_rows") or [pi])[pi] if s.get("source_rows") and pi < len(s.get("source_rows")) else pi,
                           "column": s.get("source_column")},
                "geometry": {"x0": _disp(ax, x, v)[0], "y0": _disp(ax, x, v)[1]},
            })
        if any(e is not None or lo is not None for _, _, e, lo in valid):
            lo_arr = [lo for _, _, _, lo in valid]
            err_arr = [e for _, _, e, _ in valid]
            yerr = [lo_arr, err_arr] if any(lo is not None for lo in lo_arr) else err_arr
            ax.errorbar(xx, yy, yerr=yerr, fmt="none", ecolor="#333333",
                        elinewidth=style["line_width"] * 0.8, capsize=style.get("capsize", 2.0))
    if categories and not any(s.get("x_values") for s in series):
        _set_categorical_xticks(ax, categories)


def _render_box(ax, spec, series, categories, style, registry) -> None:
    data = [s.get("values") for s in series]
    labels = [str(s.get("name", "")) for s in series]
    data = [[v for v in d if v is not None] for d in data]
    bp = ax.boxplot(data, labels=labels, patch_artist=True,
                    medianprops=dict(color="#222222", linewidth=style["line_width"]))
    for i, patch in enumerate(bp["boxes"]):
        patch.set_facecolor(_series_color(series, i, style))
        patch.set_alpha(0.7)
        patch.set_gid(f"box-{i}")
    for i, med in enumerate(bp["medians"]):
        med.set_gid(f"box-{i}-median")
    # compute the quartile stats ourselves (identical to matplotlib's defaults:
    # np.percentile linear interpolation, whiskers snapped to the outermost
    # datum still inside 1.5 IQR), so the geometry audit has known numbers.
    for si, s in enumerate(series):
        vals_ok = [v for v in (s.get("values") or []) if v is not None]
        if not vals_ok:
            continue
        import numpy as _np
        q1 = float(_np.percentile(vals_ok, 25))
        med = float(_np.percentile(vals_ok, 50))
        q3 = float(_np.percentile(vals_ok, 75))
        iqr = q3 - q1
        lo_cut, hi_cut = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        wlo = min((v for v in vals_ok if v >= lo_cut), default=q1)
        whi = max((v for v in vals_ok if v <= hi_cut), default=q3)
        registry.append({
            "id": f"box-{si}", "role": "box", "series": s.get("name"),
            "stats": {"q1": q1, "median": med, "q3": q3,
                      "whisker_lo": wlo, "whisker_hi": whi, "n": len(vals_ok)},
            "source": {"file": s.get("source_file"),
                       "column": s.get("source_column")},
        })
    for si, s in enumerate(series):
        vals = [v for v in (s.get("values") or []) if v is not None]
        for pi, v in enumerate(vals):
            registry.append({
                "id": f"box-{si}-{pi}", "role": "boxpoint", "series": s.get("name"),
                "value": v,
                "source": {"file": s.get("source_file"), "row": (s.get("source_rows") or [pi])[pi] if s.get("source_rows") and pi < len(s.get("source_rows")) else pi,
                           "column": s.get("source_column")},
            })


def _refresh_box_geometry(ax, registry, category_count: int) -> None:
    """After draw(), record each box's data->display positions so the verifier
    can reconstruct the quartile statistics from the delivered SVG."""
    try:
        trans = ax.transData
    except Exception:
        return
    n = category_count or 1
    for m in registry:
        if m.get("role") != "box" or not isinstance(m.get("stats"), dict):
            continue
        st = m["stats"]
        idx = int(str(m.get("id", "box-0-")).split("-", 2)[1] or 0)
        x = idx + 1.0 if n else 0.0
        try:
            g = {}
            for key, v in (("y_q1", st["q1"]), ("y_median", st["median"]),
                           ("y_q3", st["q3"]), ("y_wlo", st["whisker_lo"]),
                           ("y_whi", st["whisker_hi"])):
                g[key] = [float(trans.transform((x, v))[0]),
                          float(trans.transform((x, v))[1])]
            g["x_center"] = float(trans.transform((x, 0.0))[0])
            m["geometry"] = g
        except Exception:
            continue


def _render_heatmap(ax, spec, series, categories, style, registry) -> None:
    import numpy as np
    from matplotlib import colors as mcolors
    vals = [s.get("values") for s in series]
    mat = np.array([[v if v is not None else np.nan for v in row] for row in vals], dtype=float)
    nrows, ncols = mat.shape
    X, Y = np.meshgrid(np.arange(ncols + 1), np.arange(nrows + 1))
    finite = mat[np.isfinite(mat)]
    vmin, vmax = (float(finite.min()), float(finite.max())) if finite.size else (0.0, 1.0)
    if vmax <= vmin:
        vmax = vmin + 1.0
    # a listed colormap keeps the colorbar as vector rects (no embedded raster)
    n_levels = 40
    cmap = mcolors.ListedColormap(plt.cm.viridis(np.linspace(0, 1, n_levels)))
    norm = mcolors.BoundaryNorm(np.linspace(vmin, vmax, n_levels + 1), n_levels)
    mesh = ax.pcolormesh(X, Y, mat, cmap=cmap, norm=norm, shading="flat",
                         edgecolors="white", linewidth=0.3)
    mesh.set_gid("heatmap")
    try:
        cbar = ax.figure.colorbar(mesh, ax=ax, fraction=0.046, pad=0.04)
        if cbar is not None:
            cbar.set_gid("heatmap-colorbar")
    except Exception:
        pass
    ax.set_xticks(np.arange(ncols) + 0.5, [str(c) for c in categories], rotation=45, ha="right")
    ax.set_yticks(np.arange(nrows) + 0.5, [str(s.get("name", "")) for s in series])
    for si, s in enumerate(series):
        for pi, v in enumerate(s.get("values") or []):
            if v is not None:
                c00 = _disp(ax, pi, si)
                c11 = _disp(ax, pi + 1, si + 1)
                try:
                    _cell_color = mcolors.to_hex(cmap(norm(v)))
                except Exception:
                    _cell_color = "#440154"
                registry.append({
                    "id": f"heat-{si}-{pi}", "role": "heatcell", "series": s.get("name"),
                    "category": categories[pi] if pi < len(categories) else str(pi),
                    "value": v, "color": _cell_color,
                    "source": {"file": s.get("source_file"), "row": (s.get("source_rows") or [pi])[pi] if s.get("source_rows") and pi < len(s.get("source_rows")) else pi,
                               "column": s.get("source_column")},
                    "geometry": {"x0": c00[0], "y0": c00[1], "x1": c11[0], "y1": c11[1]},
                })


def _draw_n(ax, spec, categories, style, registry) -> None:
    nspec = spec.get("n")
    if not nspec:
        return
    vals = nspec.get("values") or []
    # annotate under each category if one n per category
    for i, n in enumerate(vals):
        if n is None:
            continue
        ypos = ax.get_ylim()[0]
        t = ax.text(i, ypos, f"n={int(n)}", ha="center", va="top",
                    fontsize=style["tick_size"] * 0.9, color="#555555")
        t.set_gid(f"n-{i}")
        col = nspec.get("column")
        registry.append({
            "id": f"n-{i}", "role": "n_label", "value": float(int(n)),
            "category": str(categories[i]) if i < len(categories) else None,
            "source": {"column": col, "row": i},
        })
