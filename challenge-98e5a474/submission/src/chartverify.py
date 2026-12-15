"""Independent post-export verification for data-driven charts.

This module deliberately does NOT import chart.py: it re-derives the expected
glyph set straight from ``chart_spec`` and compares it against the emitted SVG,
so the traceability check is an independent witness, not a same-source
circular argument.

API (all pure functions over plain data):

- ``reverse_readback(chart_spec, svg_text) -> {"ok", "issues", "expected",
  "found"}`` — re-derives the expected (series, x, y, locator, row ordinal)
  per source row, parses every mark element carrying ``data-source-records``
  from the SVG, and checks both directions: every expected source row has a
  matching mark and every mark matches a source row, with x/y values and the
  ``data-source-locators``/``data-source-records`` provenance intact.

- ``legend_usage_equality(chart_spec, svg_text) -> {"ok", "issues", "used",
  "legend"}`` — derives the series set actually used (series that draw at
  least one mark) from the spec and extracts legend entries from the SVG
  (``class="legend-swatch"`` / ``class="legend-label"`` elements carrying
  ``data-series-name``, the format emitted by chart.py). Both directions are
  compared 1:1: every used series needs a legend entry, every legend entry
  needs a used series AND a corresponding graphic mark element in the SVG.

- ``verify_missing_values(chart_spec) -> issues`` — checks the spec itself:
  a row whose y is missing while err/n are declared is an error
  (``chart_missing_value``, "never invent a value"); a blank cell (y null
  with err/n also null) is a warning (``chart_blank_cell``, leave it blank
  and explain in notes); a row missing x while y is present is an error.
  Missing ``transform`` declarations are intentionally skipped (no info
  issues are emitted).

All issues use the uniform format ``{"level": "error"|"warning", "code": str,
"msg": str}``. Mismatches found in the SVG are reported as warnings
(``chart_reverse_mismatch``, ``chart_glyph_trace_missing``, ``legend_mismatch``)
— they flag the artifact, never crash the harness.
"""

import json
import re
import xml.etree.ElementTree as ET

_ENTITIES = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}


def _issue(level, code, msg):
    return {"level": level, "code": code, "msg": msg}


def _chart(spec):
    """Accept either the chart dict or a wrapper spec with a 'chart' key."""
    if isinstance(spec, dict) and "chart" in spec and "series" not in spec:
        return spec["chart"]
    return spec or {}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _lname(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else tag


def _unescape_attr(v):
    """Inverse of the XML attribute escaping used by chart._attr_escape."""
    def repl(m):
        body = m.group(1)
        if body in _ENTITIES:
            return _ENTITIES[body]
        if body.startswith("#x"):
            try:
                return chr(int(body[2:], 16))
            except ValueError:
                return m.group(0)
        if body.startswith("#"):
            try:
                return chr(int(body[1:]))
            except ValueError:
                return m.group(0)
        return m.group(0)
    return re.sub(r"&([^;]+);", repl, str(v or ""))


def _decode_locators(raw):
    """Undo XML attribute escaping, then JSON-decode the locator string."""
    u = _unescape_attr(raw)
    try:
        v = json.loads(u)
    except ValueError:
        v = u
    if not isinstance(v, str):
        v = str(v)
    return v


def _x_equal(a, b):
    """Compare x values: numeric comparison when both sides are numeric."""
    na, nb = _num(a), _num(b)
    if na is not None and nb is not None:
        return abs(na - nb) < 1e-9 * max(1.0, abs(na), abs(nb))
    return str(a) == str(b)


def _y_equal(a, b):
    return a is not None and b is not None and abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))


def _expected_rows(chart):
    """Independently re-derive the expected (series, x, y, locator, ordinal).

    Mirrors the spec semantics of chart rendering: a row is drawn when its y
    parses as a number; the row ordinal is 1-based over ALL rows of the
    series (skipped rows keep their place).
    """
    out = []
    for si, s in enumerate(chart.get("series", []) or []):
        if not isinstance(s, dict):
            continue
        name = s.get("name", "series")
        rows = s.get("rows", [])
        if not isinstance(rows, list):
            continue
        for i, r in enumerate(rows):
            if not isinstance(r, dict):
                continue
            y = _num(r.get("y"))
            if y is None:
                continue
            src = r.get("source") or r.get("evidence")
            loc = ""
            if isinstance(src, dict):
                lv = src.get("locator", "")
                loc = str(lv) if lv else ""
            out.append({"series": name, "series_index": si, "row_ordinal": i + 1,
                        "x": r.get("x"), "y": y, "locator": loc})
    return out


def _parse_mark_id(gid):
    m = re.fullmatch(r"mark-(\d+)-(\d+)", gid or "")
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)))


def _parse_marks(root):
    """Parse every mark element out of the SVG.

    ``found``: elements carrying ``data-source-records`` with their extracted
    (series, series_index-from-id, x, y, locators, records).
    ``mark_like``: groups that look like marks (id ``mark-*`` or carrying
    ``data-y``) together with whether their provenance attributes are present
    — this catches tampered marks whose attributes were deleted.
    """
    found, mark_like = [], []
    for el in root.iter():
        tag = _lname(el.tag)
        gid = el.get("id") or ""
        recs = el.get("data-source-records")
        locs_raw = el.get("data-source-locators")
        if recs is not None:
            si_ri = _parse_mark_id(gid)
            found.append({"id": gid,
                          "series": el.get("data-series"),
                          "series_index": si_ri[0] if si_ri else None,
                          "x": el.get("data-x"),
                          "y": _num(el.get("data-y")),
                          "records_raw": recs,
                          "records": _num(recs),
                          "locators": _decode_locators(locs_raw or "")})
        if tag == "g" and (gid.startswith("mark-") or el.get("data-y") is not None):
            mark_like.append({"id": gid,
                              "has_records": recs is not None,
                              "has_locators": locs_raw is not None})
    return found, mark_like


def reverse_readback(chart_spec, svg_text):
    """Independently re-derive the expected glyph set and check it against the
    SVG marks in both directions, including provenance attributes."""
    chart = _chart(chart_spec)
    expected = _expected_rows(chart)
    issues = []
    try:
        root = ET.fromstring(svg_text)
    except Exception as e:
        return {"ok": False,
                "issues": [_issue("warning", "chart_reverse_mismatch",
                                  "SVG unparseable: %s" % str(e)[:80])],
                "expected": expected, "found": []}
    found, mark_like = _parse_marks(root)
    by_idx = {(e["series_index"], e["row_ordinal"]): e for e in expected}
    by_name = {}
    for e in expected:
        by_name.setdefault(str(e["series"]), []).append(e)
    seen = set()
    for f in found:
        key = None
        if f["series_index"] is not None and f["records"] is not None and \
                float(f["records"]).is_integer():
            key = (f["series_index"], int(float(f["records"])))
        e = by_idx.get(key) if key is not None else None
        if e is None:  # fall back to unique series name + records
            cands = [c for c in by_name.get(str(f["series"]), [])
                     if f["records"] is not None and
                     c["row_ordinal"] == int(float(f["records"]))]
            e = cands[0] if len(cands) == 1 else None
        if e is None:
            issues.append(_issue(
                "warning", "chart_reverse_mismatch",
                "mark %s (records=%s) has no matching source row"
                % (f["id"] or f["series"] or "?", f["records_raw"])))
            continue
        mkey = (e["series_index"], e["row_ordinal"])
        if mkey in seen:
            issues.append(_issue(
                "warning", "chart_reverse_mismatch",
                "mark %s duplicates source row (series='%s', row=%d)"
                % (f["id"], e["series"], e["row_ordinal"])))
        seen.add(mkey)
        if f["series"] is not None and str(f["series"]) != str(e["series"]):
            issues.append(_issue(
                "warning", "chart_reverse_mismatch",
                "mark %s: data-series '%s' != expected '%s'"
                % (f["id"], f["series"], e["series"])))
        if not _x_equal(f["x"], e["x"]):
            issues.append(_issue(
                "warning", "chart_reverse_mismatch",
                "mark %s: x '%s' != spec x '%s'" % (f["id"], f["x"], e["x"])))
        if not _y_equal(f["y"], e["y"]):
            issues.append(_issue(
                "warning", "chart_reverse_mismatch",
                "mark %s: y '%s' != spec y %s" % (f["id"], f["y"], e["y"])))
        # (b) provenance of the mark itself
        if e["locator"] and e["locator"] not in (f["locators"] or ""):
            issues.append(_issue(
                "warning", "chart_glyph_trace_missing",
                "mark %s: data-source-locators does not contain locator '%s'"
                % (f["id"], e["locator"])))
    for e in expected:
        if (e["series_index"], e["row_ordinal"]) not in seen:
            issues.append(_issue(
                "warning", "chart_reverse_mismatch",
                "source row (series='%s', row=%d, x=%s, y=%s) has no mark in SVG"
                % (e["series"], e["row_ordinal"], e["x"], e["y"])))
    for m in mark_like:
        if not m["has_records"]:
            issues.append(_issue(
                "warning", "chart_glyph_trace_missing",
                "mark element '%s' is missing data-source-records" % m["id"]))
        if not m["has_locators"]:
            issues.append(_issue(
                "warning", "chart_glyph_trace_missing",
                "mark element '%s' is missing data-source-locators" % m["id"]))
    found_out = [{"id": f["id"], "series": f["series"], "x": f["x"], "y": f["y"],
                  "source_locators": f["locators"], "source_records": f["records_raw"]}
                 for f in found]
    expected_out = [{"series": e["series"], "x": e["x"], "y": e["y"],
                     "locator": e["locator"], "source_records": e["row_ordinal"]}
                    for e in expected]
    return {"ok": not issues, "issues": issues,
            "expected": expected_out, "found": found_out}


def legend_usage_equality(chart_spec, svg_text):
    """Check the legend against the actually used series, both directions."""
    chart = _chart(chart_spec)
    used = []
    for s in chart.get("series", []) or []:
        if not isinstance(s, dict):
            continue
        rows = s.get("rows", [])
        if not isinstance(rows, list):
            continue
        if any(isinstance(r, dict) and _num(r.get("y")) is not None for r in rows):
            used.append(s.get("name", "series"))
    issues = []
    try:
        root = ET.fromstring(svg_text)
    except Exception as e:
        return {"ok": False,
                "issues": [_issue("warning", "legend_mismatch",
                                  "SVG unparseable: %s" % str(e)[:80])],
                "used": sorted(used), "legend": []}
    legend = []
    for el in root.iter():
        cls = (el.get("class") or "").split()
        if _lname(el.tag) == "rect" and "legend-swatch" in cls:
            legend.append(el.get("data-series-name"))
        elif _lname(el.tag) == "text" and "legend-label" in cls:
            nm = el.get("data-series-name")
            if nm is not None and nm not in legend:
                legend.append(nm)
    drawn_series = set()
    for el in root.iter():
        if el.get("data-series") is not None and \
                el.get("data-source-records") is not None:
            drawn_series.add(el.get("data-series"))
    used_set = set(used)
    legend_set = {l for l in legend if l is not None}
    for u in sorted(used_set):
        if u not in legend_set:
            issues.append(_issue(
                "warning", "legend_mismatch",
                "series '%s' is drawn but missing from the legend" % u))
    for l in sorted(legend_set):
        if l not in used_set:
            issues.append(_issue(
                "warning", "legend_mismatch",
                "legend entry '%s' has no used series" % l))
    for l in sorted(legend_set & used_set):
        if l not in drawn_series:
            issues.append(_issue(
                "warning", "legend_mismatch",
                "legend entry '%s' has no corresponding graphic element" % l))
    for l in sorted(set(legend)):
        cnt = legend.count(l)
        if cnt > 1:
            issues.append(_issue(
                "warning", "legend_mismatch",
                "legend entry '%s' appears %d times (expected exactly 1)" % (l, cnt)))
    # legend swatch fill must equal the mark fill of its series (advisory)
    swatches = {}
    for el in root.iter():
        cls = (el.get("class") or "").split()
        if _lname(el.tag) == "rect" and "legend-swatch" in cls:
            swatches.setdefault(el.get("data-series-name"), []).append(el.get("fill"))
    mark_fills = {}
    for el in root.iter():
        ds = el.get("data-series")
        if ds is None:
            continue
        f = el.get("fill") or el.get("stroke")
        if f:
            mark_fills.setdefault(ds, set()).add(f)
    for name, fills in swatches.items():
        mf = mark_fills.get(name)
        if mf and not (set(fills) & mf):
            issues.append(_issue(
                "advisory", "legend_color_mismatch",
                "legend swatch color for '%s' (%s) does not match its drawn "
                "marks (%s)" % (name, ",".join(str(x) for x in fills),
                                ",".join(sorted(mf)))))
    return {"ok": not issues, "issues": issues,
            "used": sorted(used_set), "legend": sorted(legend_set)}


def verify_missing_values(chart_spec):
    """Check the chart spec for declared-but-missing values. Returns issues.

    - y missing (or not parseable as a number) while err/n are declared:
      error ``chart_missing_value`` — values are never invented.
    - y null with err/n also null (blank cell): warning ``chart_blank_cell``
      — leave the cell blank and explain it in notes.
    - x missing while y is present: error ``chart_missing_value`` — the mark
      cannot be placed without inventing an x.
    - Missing ``transform`` declarations are intentionally skipped: no
      info-level issues are emitted.
    """
    chart = _chart(chart_spec)
    issues = []
    for s in chart.get("series", []) or []:
        if not isinstance(s, dict):
            continue
        name = s.get("name", "series")
        rows = s.get("rows", [])
        if not isinstance(rows, list):
            continue
        for i, r in enumerate(rows):
            if not isinstance(r, dict):
                continue
            y_raw = r.get("y")
            x_raw = r.get("x")
            has_aux = r.get("err") is not None or r.get("n") is not None
            y_ok = y_raw is not None and _num(y_raw) is not None
            if not y_ok:
                if has_aux:
                    issues.append(_issue(
                        "error", "chart_missing_value",
                        "series '%s' row %d: y 缺失（err/n 已声明）——不发明数值"
                        % (name, i + 1)))
                else:
                    issues.append(_issue(
                        "advisory", "chart_blank_cell",
                        "series '%s' row %d: y 为空 cell（err/n 亦为空）——"
                        "建议留白并在 notes 中说明" % (name, i + 1)))
            elif x_raw is None:
                issues.append(_issue(
                    "error", "chart_missing_value",
                    "series '%s' row %d: x 缺失，无法定位 mark——不发明数值"
                    % (name, i + 1)))
    return issues
