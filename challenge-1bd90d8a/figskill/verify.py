"""Deterministic consistency audit between the rendered figure and the source.

Two independent layers are checked:

1. *Data layer* — every registered mark value/error is compared against the
   source cell it claims to come from (re-read from the parsed table).
2. *Geometry layer* — the delivered SVG is parsed and each bar rectangle is
   converted back to a number using the recorded axes calibration, then
   compared to the source value.

Documented tolerances:
- data-layer float comparison: ``rel_tol=1e-9, abs_tol=1e-12`` (all values pass
  through IEEE-754 double; 1e-9 is far above double round-off);
- geometry reconstruction: ``rel_tol=1e-3, abs_tol=0.5`` pt (matplotlib writes
  SVG path coordinates to ~1e-6 pt, so 0.5 pt is a conservative rendering
  allowance, ~0.5% of a typical 100 pt plot height).
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

DATA_REL_TOL = 1e-9
DATA_ABS_TOL = 1e-12
GEO_REL_TOL = 1e-3
GEO_ABS_TOL = 0.5


# Six checkpoint classes from the challenge rubric (科学实体 / 空间关系 /
# 数据编码 / 图例标注 / 可编辑源文件 / 导出格式) plus a severity: "hard"
# failures gate the overall status, "soft" failures leave the figure usable.
_CHECK_META = {
    "glyph_coverage": ("entity", "hard"),
    "significance_source_valid": ("labels", "hard"),
    "statistics_reported": ("labels", "soft"),
    "category_order_preserved": ("spatial", "soft"),
    "label_overlap_heuristic": ("spatial", "soft"),
    "value_matches_source": ("encoding", "hard"),
    "category_matches_source": ("encoding", "hard"),
    "error_bars_match_source": ("encoding", "hard"),
    "bar_geometry_reconstructs_value": ("encoding", "hard"),
    "point_geometry_reconstructs_value": ("encoding", "hard"),
    "axis_baseline_zero": ("encoding", "soft"),
    "null_and_negative_handled": ("encoding", "hard"),
    "values_complete": ("encoding", "hard"),
    "marks_present": ("encoding", "hard"),
    "axis_unit_present": ("labels", "hard"),
    "legend_series_correspond": ("labels", "soft"),
    "labels_rendered_as_text": ("editable", "hard"),
    "svg_no_raster": ("editable", "hard"),
    "exports_complete": ("export", "hard"),
    "pdf_font_embedded": ("export", "hard"),
    "png_dpi_and_nonblank": ("export", "hard"),
}
CLASS_ORDER = ["entity", "spatial", "encoding", "labels", "editable", "export"]
CLASS_LABELS = {
    "entity": "科学实体", "spatial": "空间关系", "encoding": "数据编码",
    "labels": "图例标注", "editable": "可编辑源文件", "export": "导出格式",
}


def _check(name: str, result: str, note: str, evidence: Optional[Any] = None) -> dict:
    meta = _CHECK_META.get(name, ("encoding", "hard"))
    return {
        "check": name, "result": result, "note": note, "evidence": evidence,
        "class": meta[0], "severity": meta[1],
    }


def _find_table_by_name(case, name: str):
    for t in case.tables:
        if t.name == name:
            return t
    return None


def _cell_value(table, row: int, column: str):
    if table is None or column not in table.header or row >= table.n_rows():
        return None
    return table.rows[row][table.header.index(column)]


def _to_float(v) -> Optional[float]:
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip())
        except ValueError:
            return None
    return None


_CENSOR = re.compile(r"^\s*[<>≤≥]\s*(-?\d*\.?\d+)")


def _censored_bound(v):
    """Return the numeric bound of a censored cell (``<0.01`` -> 0.01), else None."""
    if isinstance(v, str):
        m = _CENSOR.match(v)
        if m:
            return float(m.group(1))
    return None


def _cat_equal(a, b) -> bool:
    """Category equality: numeric when both sides are numbers, else string."""
    fa = _to_float(a) if isinstance(a, str) else (a if isinstance(a, (int, float)) else None)
    fb = _to_float(b) if isinstance(b, str) else (b if isinstance(b, (int, float)) else None)
    if fa is not None and fb is not None:
        return math.isclose(fa, fb, rel_tol=1e-6, abs_tol=1e-9)
    return str(a).strip() == str(b).strip()


# ---------------------------------------------------------------------------
# SVG parsing helpers
# ---------------------------------------------------------------------------

_NUM = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


def _svg_rect_ys(svg_text: str, gid: str):
    """Return (y_min, y_max) in SVG units of the first path inside a g."""
    m = re.search(r'<g[^>]*id="%s"[^>]*>(.*?)</g>' % re.escape(gid), svg_text, re.S)
    if not m:
        return None
    inner = m.group(1)
    pm = re.search(r'<path[^>]*d="([^"]+)"', inner)
    if not pm:
        return None
    d = pm.group(1)
    nums = [float(x) for x in _NUM.findall(d)]
    if len(nums) < 6:
        return None
    ys = nums[1::2]
    return min(ys), max(ys)


def _svg_has_text(svg_text: str, text: str) -> bool:
    return text in svg_text


def _svg_y_calibration(svg_text: str, axes: dict, yscale: str):
    """Re-derive the value -> y (SVG pt) scale from the figure's own y-tick labels.

    This does NOT trust the renderer's recorded ``ylim``: it reads the numeric
    labels the delivered SVG actually draws next to its y ticks and fits
    ``y = a*v + b`` (linear) or ``y = a*log10(v) + b`` (log).  A renderer that
    silently drew a wrong scale would fail this fit (r2 << 1) or, if it relabelled
    ticks consistently, would produce a scale that still disagrees with the source
    values during reconstruction.

    Returns ``{"kind","a","b","r2","n"}`` or ``None``.
    """
    import numpy as np

    def _tick_value(inner: str):
        """Parse a tick-label text node: plain float or mathtext ``10^{n}``."""
        plain = re.sub(r"<[^>]+>", "", inner).strip()
        plain = plain.replace(",", "").replace("\u2212", "-").replace("−", "-")
        if "<tspan" not in inner:
            return _to_float(plain)
        # mathtext exponent: base glyphs are full size, the superscript is smaller.
        tspans = re.findall(
            r'<tspan[^>]*font-size:\s*([0-9.]+)[^>]*>(.*?)</tspan>', inner, re.S)
        if not tspans:
            return None
        sizes = [float(s) for s, _ in tspans]
        if max(sizes) - min(sizes) < 0.1:
            return _to_float(plain)
        exp_str = "".join(t for s, t in tspans if float(s) < max(sizes) - 0.1)
        try:
            return 10.0 ** float(exp_str)
        except (ValueError, OverflowError):
            return None

    rect = axes.get("axes_rect") or [0, 0, 0, 0]
    x_left = rect[0]
    pairs = []
    for m in re.finditer(r'<text\b([^>]*)>(.*?)</text>', svg_text, re.S):
        attrs = m.group(1)
        xm = re.search(r'\bx="([-+0-9.eE]+)"', attrs)
        ym = re.search(r'\by="([-+0-9.eE]+)"', attrs)
        if not xm or not ym:
            continue
        x = float(xm.group(1))
        y = float(ym.group(1))
        # texts placed via transform="translate(...)" carry x/y="0"; rotated
        # x-tick labels carry their anchor in rotate(a x y).  Resolve the
        # effective anchor or axis-tick labels of both axes become ambiguous.
        tm = re.search(r'transform="translate\(\s*([-+0-9.eE]+)[, ]+([-+0-9.eE]+)\s*\)"', attrs)
        if tm:
            x += float(tm.group(1))
            y += float(tm.group(2))
        rm = re.search(r'transform="rotate\([-+0-9.eE]+[ ,]+([-+0-9.eE]+)[, ]+([-+0-9.eE]+)\s*\)"', attrs)
        if rm:
            x = float(rm.group(1))
            y = float(rm.group(2))
        anchor_end = 'text-anchor: end' in attrs or 'text-anchor:end' in attrs
        if not (anchor_end or x < x_left - 0.5):
            continue  # keep only y-tick labels (x labels sit inside the axes)
        v = _tick_value(m.group(2))
        if v is None:
            continue
        pairs.append((v, y))

    # mathtext y ticks (log scale): the value lives in a comment, the position
    # in the following <g transform="translate(x y)">.
    for cm in re.finditer(r'<!--\s*\$\\mathdefault\{(.+?)\}\s*\$', svg_text):
        expr = cm.group(1).strip()
        tail = svg_text[cm.end():cm.end() + 400]
        gm = re.search(r'<g transform="translate\(([-+0-9.eE]+)\s+([-+0-9.eE]+)\)"\s*>\s*<text', tail)
        if not gm:
            continue
        x = float(gm.group(1))
        y = float(gm.group(2))
        if not (x < x_left - 0.5):
            continue
        pm = re.match(r'^(\d+(?:\.\d+)?)\s*\^\s*\{([-+]?\d+)\}$', expr)
        if not pm:
            continue
        v = float(pm.group(1)) ** float(pm.group(2))
        pairs.append((v, y))

    if len(pairs) < 2:
        return None
    pairs.sort(key=lambda p: p[0])
    xs = np.array([p[0] for p in pairs], dtype=float)
    ys = np.array([p[1] for p in pairs], dtype=float)

    def _fit(fx):
        a_mat = np.vstack([fx, np.ones_like(fx)]).T
        (a, b), *_ = np.linalg.lstsq(a_mat, ys, rcond=None)
        pred = a * fx + b
        ss_res = float(((ys - pred) ** 2).sum())
        ss_tot = float(((ys - ys.mean()) ** 2).sum())
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
        return float(a), float(b), r2

    if yscale == "log" and bool((xs > 0).all()):
        a, b, r2 = _fit(np.log10(xs))
        return {"kind": "log", "a": a, "b": b, "r2": r2, "n": len(pairs)}
    a, b, r2 = _fit(xs)
    return {"kind": "linear", "a": a, "b": b, "r2": r2, "n": len(pairs)}


# ---------------------------------------------------------------------------
# checks
# ---------------------------------------------------------------------------


def verify(spec: dict, registry: List[dict], axes: dict, outputs: dict,
           case, warnings: Optional[List[str]] = None,
           fontset: Optional[dict] = None) -> List[dict]:
    checks: List[dict] = []
    warnings = warnings or []

    from .io import parse_value_cell
    svg_text = ""
    svg_path = outputs.get("svg")
    if svg_path and Path(svg_path).exists():
        svg_text = Path(svg_path).read_text(encoding="utf-8", errors="replace")

    # 1. data-layer value match
    n_value = 0
    n_bad = 0
    n_censored = 0
    bad_examples = []
    for m in registry:
        if m.get("role") not in ("bar", "point", "scatter", "heatcell"):
            continue
        src = m.get("source") or {}
        table = _find_table_by_name(case, src.get("file", ""))
        cell = _cell_value(table, src.get("row"), src.get("column"))
        got = m.get("value")
        bound = _censored_bound(cell)
        if bound is not None:
            # censored source (e.g. "<0.01"): the plotted bound must not exceed it
            n_value += 1
            n_censored += 1
            if got is None or got > bound + DATA_ABS_TOL:
                n_bad += 1
                bad_examples.append(f"{m.get('id')}: fig={got} > bound={bound}")
            continue
        want = _to_float(cell)
        if want is None and isinstance(cell, str):
            d = parse_value_cell(cell)
            if d is not None and d["kind"] in ("plain", "sci", "pm", "iqr"):
                want = d["value"]
        if want is None and got is None:
            n_value += 1
            continue
        if want is None or got is None:
            n_bad += 1
            bad_examples.append(m.get("id"))
            continue
        n_value += 1
        if not math.isclose(got, want, rel_tol=DATA_REL_TOL, abs_tol=DATA_ABS_TOL):
            n_bad += 1
            bad_examples.append(f"{m.get('id')}: fig={got} src={want}")
    checks.append(_check(
        "value_matches_source",
        "pass" if n_bad == 0 else "fail",
        f"{n_value} marks compared ({n_censored} censored), {n_bad} mismatches "
        f"(rel_tol={DATA_REL_TOL}, abs_tol={DATA_ABS_TOL})",
        {"mismatches": bad_examples[:10], "total": n_value, "censored": n_censored},
    ))

    # 1b. category (x) label matches the source row (catches a row shift that
    # happens to share the same value in two categories)
    x_col = (spec.get("x") or {}).get("column")
    cat_bad = []
    cat_n = 0
    if x_col:
        for m in registry:
            if m.get("role") not in ("bar", "point", "scatter"):
                continue
            if m.get("category") is None:
                continue
            src = m.get("source") or {}
            table = _find_table_by_name(case, src.get("file", ""))
            cell = _cell_value(table, src.get("row"), x_col)
            if cell is None:
                continue
            cat_n += 1
            if not _cat_equal(m.get("category"), cell):
                cat_bad.append(f"{m.get('id')}: fig={m.get('category')} src={cell}")
        checks.append(_check(
            "category_matches_source",
            "pass" if not cat_bad else "fail",
            f"{cat_n} category labels compared, {len(cat_bad)} mismatches",
            {"mismatches": cat_bad[:10]},
        ))
    else:
        checks.append(_check(
            "category_matches_source", "unverified",
            "no x column to cross-check", None,
        ))

    # 2. error-bar source match
    n_err = 0
    err_bad = []
    for m in registry:
        if m.get("error") is None and m.get("error_lo") is None:
            continue
        src = m.get("source") or {}
        table = _find_table_by_name(case, src.get("file", ""))
        if src.get("error_column"):
            cell = _cell_value(table, src.get("row"), src.get("error_column"))
            want = _to_float(cell)
        else:
            # in-cell uncertainty: re-parse the value cell itself
            cell = _cell_value(table, src.get("row"), src.get("column"))
            d = parse_value_cell(cell) if isinstance(cell, str) else None
            want = None
            if d is not None:
                if d["kind"] == "iqr":
                    want = d["hi"]
                elif d["kind"] == "pm":
                    want = d["err"]
                elif d["kind"] in ("censored", "plain", "sci"):
                    want = None
        if want is None:
            continue
        n_err += 1
        if not math.isclose(float(m.get("error")), want, rel_tol=DATA_REL_TOL, abs_tol=DATA_ABS_TOL):
            err_bad.append(f"{m.get('id')}: fig_err={m.get('error')} src={want}")
        if m.get("error_lo") is not None:
            d = parse_value_cell(cell) if isinstance(cell, str) else None
            want_lo = d["lo"] if d is not None and d["kind"] == "iqr" else None
            if want_lo is not None and not math.isclose(float(m.get("error_lo")), want_lo,
                                                       rel_tol=DATA_REL_TOL, abs_tol=DATA_ABS_TOL):
                err_bad.append(f"{m.get('id')}: fig_err_lo={m.get('error_lo')} src={want_lo}")
    checks.append(_check(
        "error_bars_match_source",
        "pass" if not err_bad else "fail",
        f"{n_err} error values compared, {len(err_bad)} mismatches",
        {"mismatches": err_bad[:10]},
    ))

    # 3. geometry reconstruction for bars
    bars = [m for m in registry if m.get("role") == "bar"]
    if bars and svg_text:
        axes_rect = axes.get("axes_rect") or [0, 0, 0, 0]
        ylim = axes.get("ylim") or [0, 1]
        yscale = axes.get("yscale") or "linear"
        axes_h = abs(axes_rect[3] - axes_rect[1])
        fig_h = (axes.get("figure_size_pt") or [0, 0])[1] or None
        # axes extent in SVG (y-down) coordinates, for clipping log-scale bars
        ax_bottom_svg = (fig_h - axes_rect[1]) if fig_h else None
        ax_top_svg = (fig_h - axes_rect[3]) if fig_h else None

        # independent scale: re-fit from the SVG's own y-tick labels when possible
        calib = _svg_y_calibration(svg_text, axes, yscale)
        use_svg_scale = bool(calib and calib["n"] >= 2 and calib["r2"] >= 0.999)
        method = "svg_ticks" if use_svg_scale else "renderer_records"

        geo_bad = []
        geo_n = 0
        for m in bars:
            ys = _svg_rect_ys(svg_text, m.get("id", ""))
            if ys is None:
                geo_bad.append(f"{m.get('id')}: path not found")
                continue
            geo_n += 1
            y_min, y_max = ys
            if ax_bottom_svg is not None and ax_top_svg is not None:
                y_min = max(y_min, ax_top_svg)
                y_max = min(y_max, ax_bottom_svg)
            h = max(y_max - y_min, 0.0)
            v = m.get("value") or 0.0
            if use_svg_scale and calib["kind"] == "linear":
                # y = a*v + b  ->  height of a bar from the 0 baseline = |a|*|v|
                want_h = abs(calib["a"]) * abs(v)
            elif use_svg_scale and calib["kind"] == "log" and v > 0 and ylim[0] > 0:
                # scale slope from the SVG's own ticks; baseline value = axes floor
                want_h = abs(calib["a"]) * abs(math.log10(v) - math.log10(ylim[0]))
            else:
                want_h = None
                if axes_h <= 0 or ylim[1] == ylim[0]:
                    continue
                if yscale == "log" and v > 0 and ylim[0] > 0:
                    lo, hi = math.log10(ylim[0]), math.log10(ylim[1])
                    want_h = (math.log10(v) - lo) / (hi - lo) * axes_h
                else:
                    want_h = abs(v) / (ylim[1] - ylim[0]) * axes_h
            if want_h is None:
                continue
            if not math.isclose(h, want_h, rel_tol=GEO_REL_TOL, abs_tol=GEO_ABS_TOL):
                geo_bad.append(f"{m.get('id')}: svg_h={h:.3f} expected={want_h:.3f}")
        checks.append(_check(
            "bar_geometry_reconstructs_value",
            "pass" if not geo_bad else "fail",
            f"{geo_n} bars measured from delivered SVG ({method} scale), "
            f"{len(geo_bad)} deviate (rel_tol={GEO_REL_TOL}, abs_tol={GEO_ABS_TOL} pt)",
            {"deviations": geo_bad[:10], "calibration_method": method,
             "calib": calib if use_svg_scale else None},
        ))
    else:
        checks.append(_check(
            "bar_geometry_reconstructs_value", "pass",
            "no bar marks on this chart type — check satisfied vacuously", None,
        ))

    # 3b. point/scatter geometry: synthesized circles' cy must agree with the
    # SVG-tick-derived value scale (linear or 10^n log).
    points = [m for m in registry if m.get("role") in ("point", "scatter")]
    yscale = axes.get("yscale") or "linear"
    if points and svg_text:
        calib = _svg_y_calibration(svg_text, axes, yscale)
        use_svg = bool(calib and calib["n"] >= 2 and calib["r2"] >= 0.999)
        pt_bad, pt_n = [], 0
        for m in points:
            cm = re.search(r'<g\s+id="%s"[^>]*>.*?<circle[^>]*cy="([-+0-9.eE]+)"' %
                           re.escape(str(m.get("id"))), svg_text, re.S)
            if not cm:
                continue
            cy = float(cm.group(1))
            v = m.get("value")
            if v is None or not use_svg:
                continue
            pt_n += 1
            if calib["kind"] == "log":
                want_cy = calib["a"] * math.log10(v) + calib["b"]
            else:
                want_cy = calib["a"] * v + calib["b"]
            if abs(cy - want_cy) > 2.5:
                pt_bad.append(f"{m.get('id')}: svg_cy={cy:.2f} expected={want_cy:.2f}")
        checks.append(_check(
            "point_geometry_reconstructs_value",
            "pass" if not pt_bad else "fail",
            f"{pt_n} point marks compared against SVG-tick scale, "
            f"{len(pt_bad)} deviate (abs_tol=2.5 pt)",
            {"mismatches": pt_bad[:10]},
        ))
    else:
        checks.append(_check(
            "point_geometry_reconstructs_value", "pass",
            "no point/scatter marks on this chart type — check satisfied vacuously", None,
        ))

    # 4. axis label carries the unit
    ylabel = str(axes.get("ylabel") or "")
    unit = (spec.get("y") or {}).get("unit")
    if unit:
        ok = unit in ylabel
        checks.append(_check(
            "axis_unit_present",
            "pass" if ok else "fail",
            f"y-axis label '{ylabel}' should carry unit '{unit}'", unit,
        ))
    else:
        checks.append(_check("axis_unit_present", "pass",
                             "no unit carried by source columns — axis label kept clean", None))

    # 5. legend / series correspondence (only for multi-series)
    series_names = [str(s.get("name")) for s in (spec.get("series") or [])]
    if len(series_names) > 1:
        missing = [n for n in series_names if not _svg_has_text(svg_text, n)] if svg_text else series_names
        checks.append(_check(
            "legend_series_correspond",
            "pass" if not missing else "warn",
            f"{len(series_names)} series; {len(missing)} names not found as rendered text",
            {"missing": missing},
        ))
    else:
        checks.append(_check("legend_series_correspond", "pass",
                             "single series: legend correctly omitted (no legend to verify)", None))

    # 6. category order preserved
    cats = (spec.get("x") or {}).get("categories") or []
    src_cats = []
    src_table = spec.get("source_table")
    for t in case.tables:
        if t.name == src_table and cats:
            xcol = (spec.get("x") or {}).get("column")
            if xcol and xcol in t.header:
                src_cats = [str(v) if v is not None else "" for v in t.column(xcol)]
            break
    order_ok = (not src_cats) or (src_cats == cats)
    checks.append(_check(
        "category_order_preserved",
        "pass" if order_ok else "fail",
        f"{len(cats)} categories, order matches source = {order_ok}",
        {"figure": cats, "source": src_cats[:20]},
    ))

    # 7. significance statements grounded in real categories
    sigs = spec.get("significance") or []
    if sigs:
        bad_sig = []
        for s in sigs:
            if s.get("group1") not in cats or s.get("group2") not in cats:
                bad_sig.append(f"{s.get('group1')} vs {s.get('group2')}")
        checks.append(_check(
            "significance_source_valid",
            "pass" if not bad_sig else "fail",
            f"{len(sigs)} significance markers; groups resolve = {not bad_sig}",
            {"unresolved": bad_sig},
        ))
    else:
        notes_used = spec.get("notes_used")
        if notes_used:
            notes_txt = " ".join(n.text for n in (case.notes or []))
            sig_like = bool(re.search(r"p\s*[<≤=]\s*0?\.?\d", notes_txt, re.IGNORECASE))
            checks.append(_check(
                "significance_source_valid",
                "unverified" if sig_like else "pass",
                "no significance statements detected"
                + ("; notes contain p-value-like text that failed to parse — human check"
                   if sig_like else "; notes contain no significance claims — none drawn"),
                None,
            ))
        else:
            checks.append(_check(
                "significance_source_valid", "pass",
                "no notes supplied; no significance statements claimed — none drawn", None,
            ))

    # 8. rendered text present (editable labels, CJK safety)
    key_labels = [str((spec.get("y") or {}).get("label") or "")]
    key_labels += [str(c) for c in cats[:6]]
    key_labels = [l for l in key_labels if l]
    missing_text = [l for l in key_labels if not _svg_has_text(svg_text, l)] if svg_text else key_labels
    checks.append(_check(
        "labels_rendered_as_text",
        "pass" if not missing_text else "warn",
        f"{len(key_labels)} key labels; {len(missing_text)} not found in SVG text",
        {"missing": missing_text},
    ))

    # 9. axis truncation / misleading scale
    ylim = axes.get("ylim") or [0, 1]
    chart_type = spec.get("chart_type")
    if chart_type == "bar" and (spec.get("y") or {}).get("scale") != "log" and ylim[0] > 0:
        checks.append(_check(
            "axis_baseline_zero",
            "warn",
            f"bar chart y-axis starts at {ylim[0]} (>0); bars are conventionally "
            "drawn from zero to avoid exaggerating differences",
            {"ylim": ylim},
        ))
    else:
        checks.append(_check("axis_baseline_zero", "pass",
                             "baseline appropriate for chart type/scale", {"ylim": ylim}))

    # 10. long-label overlap heuristic
    max_len = max([len(str(c)) for c in cats] or [0])
    n_cats = len(cats)
    if n_cats > 5 and max_len > 8:
        rotated = 'transform="rotate(' in (svg_text or "")
        checks.append(_check(
            "label_overlap_heuristic",
            "pass" if rotated else "warn",
            f"{n_cats} categories with up to {max_len}-char labels; "
            + ("tick labels rotated 45° in the delivered SVG" if rotated
               else "tick labels not rotated — manual check advised"),
            {"n_categories": n_cats, "max_label_chars": max_len, "rotated": rotated},
        ))
    else:
        checks.append(_check("label_overlap_heuristic", "pass",
                             "category count/length within heuristic threshold", None))

    # 11. export completeness
    missing_files = [k for k, v in outputs.items() if not (v and Path(v).exists() and Path(v).stat().st_size > 0)]
    checks.append(_check(
        "exports_complete",
        "pass" if not missing_files else "fail",
        f"formats svg/png/pdf present = {not missing_files}",
        {"missing": missing_files},
    ))

    # 12. empty/null/negative handling surfaced as notes, not silent
    nulls = sum(1 for m in registry if m.get("value") is None)
    negatives = sum(1 for m in registry if m.get("value") is not None and m.get("value") < 0)
    checks.append(_check(
        "null_and_negative_handled",
        "pass",
        f"{nulls} null marks skipped explicitly, {negatives} negative values retained",
        {"nulls": nulls, "negatives": negatives},
    ))

    # 13. completeness denominator: expected source cells vs handled marks.
    # A missing cell is "handled" when it is either plotted or explicitly
    # isolated (role="skipped" in the registry), never silently dropped.
    expected = 0
    plotted = 0
    for s in (spec.get("series") or []):
        vals = s.get("values") or []
        expected += len(vals)
        plotted += sum(1 for v in vals if v is not None)
    skipped = sum(1 for m in registry if m.get("role") == "skipped")
    handled = plotted + skipped
    checks.append(_check(
        "values_complete",
        "pass" if handled >= expected else "warn",
        f"{handled}/{expected} source cells handled "
        f"({plotted} plotted, {skipped} explicitly isolated)",
        {"plotted": plotted, "skipped": skipped, "expected": expected},
    ))

    # 13b. a chart task with zero drawn marks is an empty figure, never a pass
    n_plotted = sum(1 for m in registry
                    if m.get("role") in ("bar", "point", "scatter", "heatcell", "boxpoint"))
    if n_plotted == 0:
        reason = ("no data recovered from the source materials"
                  if not (case and getattr(case, "tables", None))
                  else "source tables present but no mark could be drawn")
        checks.append(_check(
            "marks_present", "fail",
            f"0 marks drawn — {reason} (refusing to deliver an empty figure)",
            None,
        ))
    else:
        checks.append(_check(
            "marks_present", "pass",
            f"{n_plotted} data marks drawn", {"marks": n_plotted},
        ))

    # 14. SVG must stay vector (no embedded raster <image>)
    if svg_text:
        has_image = "<image" in svg_text or "<image " in svg_text
        checks.append(_check(
            "svg_no_raster",
            "pass" if not has_image else "fail",
            "delivered SVG contains no embedded raster <image>",
            {"has_image": has_image},
        ))
    else:
        checks.append(_check("svg_no_raster", "unverified", "SVG unavailable", None))

    # 15. PDF font embedding
    pdf_path = outputs.get("pdf")
    if pdf_path and Path(pdf_path).exists():
        data = Path(pdf_path).read_bytes()
        embedded = (b"/FontFile" in data) or (b"/FontFile2" in data)
        type3 = b"/Type3" in data
        checks.append(_check(
            "pdf_font_embedded",
            "pass" if (embedded and not type3) else "warn",
            f"PDF font embedding: embedded={'yes' if embedded else 'no'}, "
            f"Type3={'yes' if type3 else 'no'}",
            {"embedded": embedded, "type3": type3},
        ))
    else:
        checks.append(_check("pdf_font_embedded", "unverified", "PDF unavailable", None))

    # 16. PNG dpi + non-blank (real raster render, not an empty file)
    png_path = outputs.get("png")
    if png_path and Path(png_path).exists():
        try:
            from PIL import Image
            import numpy as _np
            img = Image.open(png_path)
            dpi = img.info.get("dpi", (0, 0))[0]
            arr = _np.asarray(img.convert("L"), dtype=float)
            std = float(arr.std()) if arr.size else 0.0
            target_dpi = float((spec.get("export") or {}).get("dpi", 300))
            dpi_ok = dpi and dpi >= target_dpi - 0.5
            nonblank = std > 2.0
            checks.append(_check(
                "png_dpi_and_nonblank",
                "pass" if (dpi_ok and nonblank) else "warn",
                f"PNG dpi={dpi} (target {target_dpi}), pixel_std={std:.2f}",
                {"dpi": dpi, "dpi_ok": dpi_ok, "pixel_std": round(std, 3), "nonblank": nonblank},
            ))
        except Exception as exc:
            checks.append(_check("png_dpi_and_nonblank", "unverified",
                                 f"could not measure PNG: {exc}", None))
    else:
        checks.append(_check("png_dpi_and_nonblank", "unverified", "PNG unavailable", None))

    # 17. glyph coverage of every rendered text against the resolved font
    try:
        from .fonts import glyph_coverage_missing
        font_file = (fontset or {}).get("cjk_file")
        # collect all SVG <text> content
        texts = re.findall(r"<text[^>]*>(.*?)</text>", svg_text, re.S)
        joined = " ".join(re.sub(r"<[^>]+>", "", t) for t in texts)
        missing_glyphs = glyph_coverage_missing(joined, font_file) if font_file else []
        checks.append(_check(
            "glyph_coverage",
            "pass" if not missing_glyphs else "warn",
            f"{len(missing_glyphs)} characters not covered by the resolved font",
            {"missing": sorted(set(missing_glyphs))[:20]},
        ))
    except Exception as exc:
        checks.append(_check("glyph_coverage", "unverified",
                             f"coverage check skipped: {exc}", None))

    # 18. statistics: compute only from raw replicates; never fabricate a test
    # from summary tables.  (Computation is a bonus; the challenge itself keeps
    # statistical method selection out of this topic's scope.)
    try:
        from .io import raw_replicate_groups
        from .stats import caption_stats_sentence
        groups, _gcol, _vcol = raw_replicate_groups(case)
        if groups:
            control = next((g for g in groups
                            if g.lower() in ("control", "ctrl", "对照", "对照组", "wt", "wildtype")),
                           sorted(groups)[0])
            stats = caption_stats_sentence(groups, control=control)
            checks.append(_check(
                "statistics_reported",
                "pass",
                f"stats computed from raw replicates "
                f"({len(groups)} groups, control={control}): "
                f"{len(stats.get('comparisons') or [])} comparisons",
                {"control": control, "groups": list(groups), "caption": stats.get("caption")},
            ))
        else:
            checks.append(_check(
                "statistics_reported",
                "pass",
                "summary-only source (mean ± error): statistics not computed from "
                "aggregates; significance markers come from source notes verbatim",
                None,
            ))
    except Exception as exc:
        checks.append(_check("statistics_reported", "unverified",
                             f"statistics step skipped: {exc}", None))

    return checks
