"""Chart specification: from tables + notes to a data-to-visual encoding.

The spec is a plain, JSON-serialisable dict that ``render`` consumes.  It is
built deterministically from the parsed tables and the task/notes, and can be
overridden field-by-field with a ``spec.json`` written by the agent when the
automatic inference needs a correction.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from .io import Case, Table, in_cell_errors, parse_unit_from_label

# ---------------------------------------------------------------------------
# error / n column detection
# ---------------------------------------------------------------------------

_SD_PAT = re.compile(r"\bSD\b|\bSTD\b|standard\s*dev", re.IGNORECASE)
_SEM_PAT = re.compile(r"\bSEM\b|\bSE\b|\bSE\s*M\b|standard\s*error", re.IGNORECASE)
_CI_PAT = re.compile(r"\bCI\b|conf(?:idence)?\s*interval", re.IGNORECASE)
_N_PAT = re.compile(r"^\s*n\s*$|^\s*N\s*$|\bn\b.*(group|sample|per)|replicate", re.IGNORECASE)


def error_type_of(name: str) -> Optional[str]:
    """Detect an error-column semantics from a column name.

    Column names in the wild use separators ("TNF_SEM", "TNF SD", "SD (a.u.)",
    "CI95"), so detection splits on ``_``/whitespace/parens and matches whole
    tokens rather than relying on ``\\b`` (which breaks on underscores).
    """
    s = str(name)
    for token in re.split(r"[_\s()]+", s):
        up = token.upper()
        if up in ("SD", "STD", "STDEV", "DEVIATION"):
            return "SD"
        if up in ("SEM", "SE", "S.E.", "STE", "STDE", "ERROR", "ERR", "STD.ERROR"):
            return "SEM"
        if up == "CI" or up.startswith("CI") or up.startswith("CONF"):
            return "CI"
    return None


def is_n_column(name: str) -> bool:
    return bool(_N_PAT.search(name))


def _is_categorical(table: Table, col: str) -> bool:
    # only pure-text columns are categorical; a "mixed" column is a measurement
    # column with a few censored/missing cells and must stay on the value side
    return table.column_kind.get(col, "text") == "text"


def _is_numeric(table: Table, col: str) -> bool:
    return table.column_kind.get(col, "text") in ("numeric", "mixed")


# ---------------------------------------------------------------------------
# significance parsing from free text
# ---------------------------------------------------------------------------

def _p_to_marker(p: float) -> str:
    if p <= 0.001:
        return "***"
    if p <= 0.01:
        return "**"
    if p <= 0.05:
        return "*"
    return "ns"


_P_VALUE = re.compile(r"p\s*(?P<op>[<>=])\s*(?P<val>\d*\.?\d+)", re.IGNORECASE)
_NS = re.compile(r"\bn\.?s\.?\b|not\s+significant|no\s+significant", re.IGNORECASE)
_MARK = re.compile(r"p\s*[<>=]\s*\d*\.?\d+|\bn\.?s\.?\b|not\s+significant", re.IGNORECASE)
_WINDOW = 110


def _cat_patterns(categories: List[str]) -> List[Tuple[str, re.Pattern]]:
    """(category, regex) pairs with ASCII-only word boundaries, longest first."""
    out = []
    for c in sorted(categories, key=len, reverse=True):
        out.append((c, re.compile(r"(?<![A-Za-z0-9_])" + re.escape(c) + r"(?![A-Za-z0-9_])")))
    return out


def _nearest_two_in_window(window: str, categories: List[str]):
    """Last two category mentions (by position) inside a text window."""
    mentions = []
    for c, pat in _cat_patterns(categories):
        for m in pat.finditer(window):
            mentions.append((m.start(), c))
    mentions.sort()
    if len(mentions) < 2:
        return None
    return mentions[-2][1], mentions[-1][1]


def _explicit_reference(window: str, categories: List[str]):
    """Return the reference of the most recent '与B相比' / '与 B 相比' phrase.

    Chinese significance text often states the reference once
    ("与对照组相比，低剂量组…；高剂量组…"), so the reference may sit far from a
    later p-value.  ``None`` if no explicit reference phrase is found.
    """
    best = None
    for c, _ in _cat_patterns(categories):
        pat = re.compile(r"与\s*" + re.escape(c) + r"\s*相比")
        for m in pat.finditer(window):
            if best is None or m.start() > best[0]:
                best = (m.start(), c)
    return best[1] if best else None


def _nearest_category(window: str, categories: List[str], exclude: Optional[str]):
    """Category mention closest to the end of *window*, excluding *exclude*."""
    best = None
    for c, pat in _cat_patterns(categories):
        if c == exclude:
            continue
        for m in pat.finditer(window):
            if best is None or m.start() > best[0]:
                best = (m.start(), c)
    return best[1] if best else None


def parse_significance(notes_text: str, categories: List[str]) -> List[dict]:
    """Extract significance statements and bind them to real category labels.

    For each p-value / "n.s." marker the pair is resolved as:
    1. an explicit ``与B相比`` reference phrase (the subject is the category
       nearest the marker); else
    2. the two nearest category mentions in the preceding window.

    This handles both "A was significantly higher than B" and the Chinese
    "与对照组相比，低剂量组显著升高（p<0.05）" forms, including a shared reference
    stated once at the start of a sentence.
    """
    found: List[dict] = []
    text = re.sub(r"\s*\n+\s*", " ", notes_text or "")
    if not text:
        return found
    seen_pairs = set()
    for m in _MARK.finditer(text):
        start = m.start()
        window = text[max(0, start - _WINDOW):start]
        ref = _explicit_reference(window, categories)
        if ref is not None:
            subject = _nearest_category(window, categories, exclude=ref)
            pair = (subject, ref) if subject and subject != ref else None
        else:
            pair = _nearest_two_in_window(window, categories)
        if pair is None:
            continue
        a, b = pair
        if a == b:
            continue
        key = tuple(sorted((a, b)))
        if key in seen_pairs:
            continue
        seen_pairs.add(key)

        pm = _P_VALUE.match(m.group(0))
        if pm:
            op = pm.group("op")
            p = float(pm.group("val"))
            if op == ">" and p >= 0.05:
                p = 1.0
            marker = _p_to_marker(p)
            p_text = f"p{op}{pm.group('val')}"
        else:
            p, marker, p_text = 1.0, "ns", "n.s."
        found.append({
            "group1": a, "group2": b, "p": p,
            "p_text": p_text, "marker": marker, "source": "notes",
            "quote": window.strip(),
        })
    return found


# ---------------------------------------------------------------------------
# spec building
# ---------------------------------------------------------------------------


def detect_style_from_task(task: str) -> Optional[str]:
    """Pick a journal style preset from the task text; None when unspecified.

    Conservative: targets named journals (word-boundary match) and Chinese
    journal conventions (GB/T).  Never fires on generic words like
    "scientific" (English match uses ``\b`` word boundaries).
    """
    t = task or ""
    tl = t.lower()
    if "gb/t" in tl or "国标" in t or "中文期刊" in t or "cn-journal" in tl:
        return "cn-journal"
    if "plos" in tl:
        return "plos"
    if "ieee" in tl:
        return "ieee"
    if re.search(r"\bcell\b", tl) and ("press" in tl or "期刊" in t):
        return "cell-press"
    if re.search(r"\bnature\b", tl):
        return "nature"
    if re.search(r"\bscience\b", tl) and ("advanc" in tl or "期刊" in t or "格式" in t or "style" in tl):
        return "science"
    return None


def _chart_type_from_task(task: str, hint: Optional[str]) -> str:
    t = (task or "").lower()
    if hint:
        h = hint.lower()
        for key in ("bar", "line", "scatter", "box", "heatmap", "heat map", "multi"):
            if key in h:
                return "box" if "box" in h else key.split(" ")[0]
    if "box" in t or "箱" in task:
        return "box"
    if "heat" in t or "热" in task:
        return "heatmap"
    if "scatter" in t or "散点" in task or "correlation" in t:
        return "scatter"
    if "line" in t or "折线" in task or "time course" in t or "kinetics" in t:
        return "line"
    if "bar" in t or "柱" in task or "histogram" in t:
        return "bar"
    return "bar"


def _match_error_column(table: Table, value_col: str) -> Tuple[Optional[str], Optional[str]]:
    """Return (error_column, error_type) for a value column, if any."""
    base, unit = parse_unit_from_label(value_col)
    candidates = []
    for h in table.header:
        if h == value_col:
            continue
        et = error_type_of(h)
        if et is None:
            continue
        # score by shared stem
        hbase, _ = parse_unit_from_label(h)
        score = 0
        if base and hbase and (base in hbase or hbase in base):
            score += 2
        if unit and unit in h:
            score += 1
        candidates.append((score, h, et))
    if not candidates:
        # try a bare "SD"/"SEM"/"SE" column
        for h in table.header:
            et = error_type_of(h)
            if et and h.strip().lower() in ("sd", "sem", "se", "ci", "error"):
                return h, et
        return None, None
    candidates.sort(key=lambda c: -c[0])
    return candidates[0][1], candidates[0][2]


def _series_errors(table: Table, value_col: str):
    """(err_col, errors, errors_lo, error_type, ci_cols) for a value column.

    Prefers an explicit SD/SEM/CI column; else parses uncertainty embedded in
    the value cells (``mean ± sd`` or ``median (Q1–Q3)``).  For explicit
    low/high CI columns, errors are expressed as deviations and ``ci_cols``
    carries the source column names so the verifier can recompute them.
    """
    err_col, err_type = _match_error_column(table, value_col)
    if err_col:
        return (err_col, table.numeric_column(err_col), None, err_type, None)
    # explicit low/high boundary columns (CI / range) around the value column:
    #   activ (IU/mg), activ CI_low, activ CI_high   (or Lower/Upper / 下限/上限)
    if value_col in table.header:
        i = table.header.index(value_col)
        hdr = table.header
        lower = upper = None
        lo_name = hi_name = None
        for lo_j, hi_j in ((i + 1, i + 2), (i + 2, i + 1)):
            if lo_j >= len(hdr) or hi_j >= len(hdr):
                continue
            names = {str(hdr[lo_j]), str(hdr[hi_j])}
            lo_hits = [n for n in names if any(t in n.lower()
                       for t in ("low", "lower", "lb", "下限", "lower_ci", "ci_low", "95低"))]
            hi_hits = [n for n in names if any(t in n.lower()
                       for t in ("high", "upper", "ub", "上限", "upper_ci", "ci_high", "95高", "'high"))]
            if lo_hits and hi_hits and names == set(lo_hits + hi_hits):
                lower = table.numeric_column(hdr[lo_j]) if str(hdr[lo_j]) in lo_hits else None
                upper = table.numeric_column(hdr[hi_j]) if str(hdr[hi_j]) in hi_hits else None
                if lower is not None or upper is not None:
                    lo_name = str(hdr[lo_j]) if lower is not None else None
                    hi_name = str(hdr[hi_j]) if upper is not None else None
                    break
        if lower or upper:
            means = table.numeric_column(value_col) or []
            errs = []
            errs_lo = []
            for k, mm in enumerate(means):
                u = float(upper[k]) if upper and k < len(upper) and upper[k] is not None else None
                l = float(lower[k]) if lower and k < len(lower) and lower[k] is not None else None
                if mm is None:
                    errs.append(None)
                    errs_lo.append(None)
                    continue
                errs.append(u - mm if u is not None else None)
                errs_lo.append(mm - l if l is not None else None)
            if any(e is not None for e in errs) or any(e is not None for e in errs_lo):
                ci_cols = {"high": hi_name, "low": lo_name}
                return (None, errs, errs_lo, "CI bounds (explicit columns)", ci_cols)
    ic = in_cell_errors(table, value_col)
    if ic is None:
        return (None, None, None, None, None)
    if ic["kind"] == "iqr":
        label = "median (Q1–Q3)"
    else:
        label = "in-cell ±"
        head_low = (value_col or "").lower()
        if "sem" in head_low or "s.e" in head_low:
            label = "SEM (in-cell)"
        elif "sd" in head_low or "s.d" in head_low:
            label = "SD (in-cell)"
    return (None, ic["errors"], ic["errors_lo"], label, None)


def _parse_axis_ranges(task_text: str) -> dict:
    """Parse explicit axis-range constraints from the task text.

    Recognises narrow formulations only, to avoid mistaking prose numbers for
    limits:  ``y轴范围为0–100`` / ``y 轴 0~100`` / ``x axis 1e-3 to 10`` /
    ``ylim(0, 1)``.  Returns ``{"x": [lo, hi], "y": [lo, hi]}`` (absent keys
    mean no constraint).
    """
    out: dict = {}
    if not task_text:
        return out
    num = r"[-+]?\d+(?:[,.]\d+)?(?:[eE][-+]?\d+)?"
    for axis, tag in (("y", ("y轴", "纵轴", "ylim", "y-axis", "y axis")),
                      ("x", ("x轴", "横轴", "xlim", "x-axis", "x axis"))):
        for t in tag:
            # 范围/取值范围 followed by a-b, or 'to' with plain lim text
            bounds = (
                rf"\s*[\(\[（]?({num})\s*(?:[,~～至到\-–—]|to)\s*({num})\s*[\)\]）]?"
            )
            pat = re.compile(
                rf"{re.escape(t)}[^0-9。；;，,\n]{{0,14}}?"
                rf"(?:范围|取值范围|为|在|to|[:=])?" + bounds
                + rf"|\b{re.escape(t)}\s*[\(\[（]?({num})\s*,\s*({num})\s*[\)\]）]?"
            )
            m = pat.search(str(task_text))
            if m:
                lo = m.group(1) if m.group(1) is not None else m.group(3)
                hi = m.group(2) if m.group(2) is not None else m.group(4)
                try:
                    flo, fhi = float(lo), float(hi)
                except (TypeError, ValueError):
                    continue
                if flo != fhi:
                    out[axis] = [min(flo, fhi), max(flo, fhi)]
                    break
    return out


def _find_n_column(table: Table) -> Optional[str]:
    for h in table.header:
        if is_n_column(h):
            return h
    return None


def _detect_layout(table: Table) -> Tuple[str, Optional[str]]:
    """Return (layout, group_column).  wide = one category col + many numeric
    value cols; long = category + value + optional group."""
    cats = [h for h in table.header if _is_categorical(table, h)]
    nums = [h for h in table.header if _is_numeric(table, h) and not is_n_column(h)
            and error_type_of(h) is None]
    if len(cats) >= 1 and len(nums) >= 2:
        return "wide", None
    if len(cats) >= 2 and len(nums) >= 1:
        # likely long format: one cat is x, another is group
        return "long", None
    if len(cats) >= 1 and len(nums) == 1:
        return "long", None
    return "wide", None


def build_spec(case: Case, table: Optional[Table] = None) -> dict:
    """Build a chart spec from the case.  Returns a JSON-safe dict."""
    table = table or (case.tables[0] if case.tables else None)
    notes_text = "\n".join(n.text for n in case.notes)
    chart_type = _chart_type_from_task(case.task, case.chart_type)
    style = detect_style_from_task(case.task) or "nature"

    spec: Dict[str, Any] = {
        "chart_type": chart_type,
        "title": None,
        "x": None,
        "y": None,
        "series": [],
        "significance": [],
        "n": None,
        "style": style,
        "export": {
            "formats": ["svg", "png", "pdf"],
            "dpi": 300,
            "size_in": [3.6, 2.8],
        },
        "layout": "wide",
        "group": None,
        "notes_used": bool(notes_text),
    }

    if table is None:
        spec["parse_warnings"] = ["no tabular material found"]
        return spec

    spec["source_table"] = table.name
    layout, group = _detect_layout(table)
    spec["layout"] = layout

    cats = [h for h in table.header if _is_categorical(table, h)]
    nums = [h for h in table.header if _is_numeric(table, h)
            and not is_n_column(h) and error_type_of(h) is None]

    if layout == "wide" or len(nums) >= 2:
        # x = first categorical column (or first column overall)
        x_col = cats[0] if cats else table.header[0]
        categories = [str(v) if v is not None else "" for v in table.column(x_col)]
        # a numeric first column is a continuous x axis (dose / time), not a category
        x_is_numeric = _is_numeric(table, x_col) and not _is_categorical(table, x_col)
        x_values = table.numeric_column(x_col) if x_is_numeric else None
        series_cols = [h for h in nums if h != x_col]
        if not series_cols and len(nums) == 0:
            series_cols = [h for h in table.header if _is_numeric(table, h)][:1]
        spec["x"] = {
            "column": x_col,
            "label": x_col,
            "categories": categories,
            "kind": "numeric" if x_is_numeric else "categorical",
            "values": x_values,
        }
        # group column for wide layout is the x category itself
        spec["layout"] = "wide"
        for col in series_cols:
            err_col, errs, errs_lo, err_type, ci_cols = _series_errors(table, col)
            label, unit = parse_unit_from_label(col)
            spec["series"].append({
                "name": label or col,
                "column": col,
                "label": col,
                "unit": unit,
                "values": table.numeric_column(col),
                "x_values": x_values,
                "error_column": err_col,
                "error_type": err_type,
                "errors": errs,
                "errors_lo": errs_lo,
                "ci_bounds": ci_cols,
                "source_file": table.name,
                "source_column": col,
                "source_rows": list(range(table.n_rows())),
                "error_source_column": err_col if err_col else col,
            })
    else:
        # long layout: cat + value (+ optional group)
        x_col = cats[0] if cats else table.header[0]
        y_col = nums[0]
        group_col = None
        if len(cats) >= 2:
            group_col = cats[1] if cats[1] != x_col else (cats[0] if cats[0] != x_col else None)
        xvals = [str(v) if v is not None else "" for v in table.column(x_col)]
        yvals = table.numeric_column(y_col)
        label, unit = parse_unit_from_label(y_col)
        err_col, errvals, errvals_lo, err_type, ci_cols = _series_errors(table, y_col)

        if group_col:
            groups = []
            seen = set()
            for v in table.column(group_col):
                if v not in seen:
                    seen.add(v)
                    groups.append(str(v))
            spec["group"] = group_col
            if len(set(xvals)) < len(xvals):
                spec.setdefault("parse_warnings", []).append(
                    "duplicate x labels kept 1:1 with source rows inside each group")
            spec["x"] = {
                "column": x_col,
                "label": x_col,
                "categories": xvals,
                "kind": "categorical",
            }
            for g in groups:
                idxs = [i for i, v in enumerate(table.column(group_col)) if str(v) == g]
                spec["series"].append({
                    "name": g,
                    "column": y_col,
                    "label": label or y_col,
                    "unit": unit,
                    "values": [yvals[i] for i in idxs],
                    "x_values": [xvals[i] for i in idxs],
                    "error_column": err_col,
                    "error_type": err_type,
                    "errors": [errvals[i] for i in idxs] if errvals else None,
                    "errors_lo": [errvals_lo[i] for i in idxs] if errvals_lo else None,
                    "ci_bounds": ci_cols,
                    "source_file": table.name,
                    "source_column": y_col,
                    "source_rows": idxs,
                    "error_source_column": err_col  if err_col else y_col,
                })
        else:
            x_is_numeric = _is_numeric(table, x_col) and not _is_categorical(table, x_col)
            num_xvals = table.numeric_column(x_col) if x_is_numeric else None
            # duplicate category labels are kept 1:1 with source rows (each bar
            # stays bound to its own cell); no silent aggregation.
            if not x_is_numeric and len(set(xvals)) < len(xvals):
                spec.setdefault("parse_warnings", []).append(
                    "duplicate category labels kept as separate bars (1:1 with "
                    "source rows); no aggregation performed without instruction")
            spec["x"] = {
                "column": x_col,
                "label": x_col,
                "categories": xvals,
                "kind": "numeric" if x_is_numeric else "categorical",
                "values": num_xvals,
            }
            spec["series"] = [{
                "name": label or y_col,
                "column": y_col,
                "label": y_col,
                "unit": unit,
                "values": yvals,
                "x_values": num_xvals if x_is_numeric else xvals,
                "error_column": err_col,
                "error_type": err_type,
                "errors": errvals,
                "errors_lo": errvals_lo,
                "ci_bounds": ci_cols,
                "source_file": table.name,
                "source_column": y_col,
                "source_rows": list(range(table.n_rows())),
                "error_source_column": err_col if err_col else y_col,
            }]

    # shared y label / unit from the first series
    if spec["series"]:
        first = spec["series"][0]
        spec["y"] = {
            "label": (first["name"] if layout == "long" else first["label"]) or "value",
            "unit": first.get("unit"),
            "scale": "linear",
        }
        # if several series share the same unit, keep the unit in the axis label
        units = {s.get("unit") for s in spec["series"]}
        if len(units) == 1 and next(iter(units)):
            spec["y"]["unit"] = next(iter(units))

    n_col = _find_n_column(table)
    if n_col:
        spec["n"] = {"column": n_col, "values": table.numeric_column(n_col)}

    categories = (spec["x"] or {}).get("categories", [])
    spec["significance"] = parse_significance(notes_text, categories)

    # auto log scale if magnitudes span > 3 decades and all positive
    all_vals = [v for s in spec["series"] for v in (s.get("values") or []) if v is not None]
    if all_vals and min(all_vals) > 0 and max(all_vals) / min(all_vals) > 1000:
        spec["y"]["scale"] = "log"

    # x log scale: explicit request in the task + numeric decades-spanning x
    xspec = spec["x"] or {}
    if xspec.get("column") and table:
        xvals = [v for v in table.numeric_column(xspec["column"]) if v is not None]
        if xvals and min(xvals) > 0 and max(xvals) / min(xvals) > 100:
            task_t = (case.task or "").lower()
            if "log" in task_t or "对数" in task_t:
                xspec = dict(xspec)
                xspec["scale"] = "log"
                spec["x"] = xspec

    # explicit axis-range constraints from the task text (e.g. "y轴范围为0–1")
    ranges = _parse_axis_ranges(case.task or "")
    if ranges.get("y"):
        spec["y"]["limits"] = ranges["y"]
    if ranges.get("x") and spec.get("x"):
        xspec = dict(spec["x"])
        xspec["limits"] = ranges["x"]
        spec["x"] = xspec

    return spec
