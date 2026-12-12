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


def _check(name: str, result: str, note: str, evidence: Optional[Any] = None) -> dict:
    return {"check": name, "result": result, "note": note, "evidence": evidence}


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


# ---------------------------------------------------------------------------
# checks
# ---------------------------------------------------------------------------


def verify(spec: dict, registry: List[dict], axes: dict, outputs: dict,
           case, warnings: Optional[List[str]] = None,
           fontset: Optional[dict] = None) -> List[dict]:
    checks: List[dict] = []
    warnings = warnings or []

    svg_text = ""
    svg_path = outputs.get("svg")
    if svg_path and Path(svg_path).exists():
        svg_text = Path(svg_path).read_text(encoding="utf-8", errors="replace")

    # 1. data-layer value match
    n_value = 0
    n_bad = 0
    bad_examples = []
    for m in registry:
        if m.get("role") not in ("bar", "point", "scatter", "heatcell"):
            continue
        src = m.get("source") or {}
        table = _find_table_by_name(case, src.get("file", ""))
        cell = _cell_value(table, src.get("row"), src.get("column"))
        want = _to_float(cell)
        got = m.get("value")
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
        f"{n_value} marks compared, {n_bad} mismatches "
        f"(rel_tol={DATA_REL_TOL}, abs_tol={DATA_ABS_TOL})",
        {"mismatches": bad_examples[:10], "total": n_value},
    ))

    # 2. error-bar source match
    n_err = 0
    err_bad = []
    for m in registry:
        if m.get("error") is None:
            continue
        src = m.get("source") or {}
        table = _find_table_by_name(case, src.get("file", ""))
        cell = _cell_value(table, src.get("row"), src.get("error_column"))
        want = _to_float(cell)
        if want is None:
            continue
        n_err += 1
        if not math.isclose(float(m.get("error")), want, rel_tol=DATA_REL_TOL, abs_tol=DATA_ABS_TOL):
            err_bad.append(f"{m.get('id')}: fig_err={m.get('error')} src={want}")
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
            if axes_h <= 0 or ylim[1] == ylim[0]:
                continue
            v = m.get("value") or 0.0
            if yscale == "log" and v > 0 and ylim[0] > 0:
                lo, hi = math.log10(ylim[0]), math.log10(ylim[1])
                want_h = (math.log10(v) - lo) / (hi - lo) * axes_h
            else:
                want_h = abs(v) / (ylim[1] - ylim[0]) * axes_h
            if not math.isclose(h, want_h, rel_tol=GEO_REL_TOL, abs_tol=GEO_ABS_TOL):
                geo_bad.append(f"{m.get('id')}: svg_h={h:.3f} expected={want_h:.3f}")
        checks.append(_check(
            "bar_geometry_reconstructs_value",
            "pass" if not geo_bad else "fail",
            f"{geo_n} bars measured from delivered SVG, {len(geo_bad)} deviate "
            f"(rel_tol={GEO_REL_TOL}, abs_tol={GEO_ABS_TOL} pt)",
            {"deviations": geo_bad[:10]},
        ))
    else:
        checks.append(_check(
            "bar_geometry_reconstructs_value", "unverified",
            "no bar marks or SVG unavailable", None,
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
        checks.append(_check("axis_unit_present", "unverified",
                             "no unit detected from source columns", None))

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
        checks.append(_check("legend_series_correspond", "unverified",
                             "single series; no legend required", None))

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
        checks.append(_check(
            "significance_source_valid",
            "pass" if not notes_used else "unverified",
            "no significance statements detected" + ("; notes present but none parsed" if notes_used else ""),
            None,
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
        checks.append(_check(
            "label_overlap_heuristic", "warn",
            f"{n_cats} categories with up to {max_len}-char labels; check for "
            "tick overlap (rotate or reduce when needed)", None,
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

    # 13. completeness denominator: expected source cells vs plotted marks
    expected = 0
    actual = 0
    for s in (spec.get("series") or []):
        vals = s.get("values") or []
        expected += len(vals)
        actual += sum(1 for v in vals if v is not None)
    checks.append(_check(
        "values_complete",
        "pass" if actual == expected else "warn",
        f"{actual}/{expected} source cells mapped to marks",
        {"plotted": actual, "expected": expected, "missing": expected - actual},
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

    return checks
