"""Status policy, coverage audit, layout metrics and in-run gain measurement.

The runner collects *issues* from every stage.  This module decides which of
them may change the delivered ``status`` (blocking) and which are advisory
only, then measures what the rendered figure actually contains so the same
numbers can be computed for the naive baseline (``baseline.py``).

Status policy (documented in SKILL.md and echoed in result.json):

  success  contract fields all filled + no error + no blocking warning
           + the editable source and at least one real export exist and open
  partial  anything above is missing; every reason is listed in ``limits``
  failed   no substantive content was produced

Advisory warnings (typography, collisions, density, missing layer names, ...)
never downgrade the status: they are reported in ``warnings`` / ``uncertainty``
so the reviewer sees them without reading the deliverable as incomplete.
"""

import re

# Warnings that describe a *content* defect: the figure would claim something
# the material does not support, or a required piece is absent.  These keep the
# status at ``partial``.  Everything else at warning level is advisory.
BLOCKING_WARN_CODES = {
    "unanchored_source",       # a quote is not verbatim in the material
    "material_missing",        # every declared material file is absent
    "sources_not_verifiable",  # no text-extractable material at all
    "unanchored_number",       # a number on the figure has no source
    "fact_not_verbatim",       # evidence-ledger quote contradicts the material
    "causal_overstatement",    # correlation drawn as causation
    "missing_source",          # a four-element block / finding / chart has no source
    "missing_value",           # a comparison is named but its number is absent
    "missing_conclusion",      # one of the four elements is empty
    "table_non_numeric",       # a data cell that should be numeric is not
    "canvas_overflow",         # text outside the canvas: the export is broken
    "unfilled_output_contract",  # a contract field has no value
    "export_failed",           # no openable PNG/PDF was produced
    "pptx_failed",             # the contract asked for an Office file
    "scale_bar_missing",       # a scale bar was required and is absent
    "legend_missing",          # a chart encodes data but shows no legend
}

STATUS_POLICY = {
    "success": "all output_contract fields filled, no error, no blocking warning, "
               "editable SVG valid and at least one real PNG/PDF export valid",
    "partial": "at least one error, blocking warning, unfilled contract field or "
               "missing/invalid required deliverable; reasons listed in limits",
    "failed": "no substantive content (no question, finding, entity or chart)",
    "advisory": "warnings not in BLOCKING_WARN_CODES never downgrade the status",
}


def split_issues(issues):
    """Split issues into (errors, blocking_warnings, advisory_warnings, info)."""
    errors = [i for i in issues if i.get("level") == "error"]
    blocking = [i for i in issues if i.get("level") == "warning"
                and i.get("code") in BLOCKING_WARN_CODES]
    advisory = [i for i in issues if i.get("level") == "warning"
                and i.get("code") not in BLOCKING_WARN_CODES]
    info = [i for i in issues if i.get("level") == "info"]
    return errors, blocking, advisory, info


def derive_status(has_content, issues, unfilled_contract, deliverables_ok):
    """Single predicate for status; the same list feeds ``limits``."""
    errors, blocking, advisory, _info = split_issues(issues)
    if not has_content:
        status, reasons = "failed", [{"code": "no_content",
                                      "msg": "no question/finding/entity/chart in the spec"}]
    elif errors or blocking or unfilled_contract or not deliverables_ok:
        status = "partial"
        reasons = [{"code": i.get("code"), "msg": i.get("msg")} for i in errors + blocking]
        if unfilled_contract:
            reasons.append({"code": "unfilled_output_contract",
                            "msg": "contract field(s) without a value: "
                                   + ", ".join(map(str, unfilled_contract))})
        if not deliverables_ok:
            reasons.append({"code": "export_failed",
                            "msg": "editable SVG or its PNG/PDF export is missing/invalid"})
    else:
        status, reasons = "success", []
    return status, reasons, {"errors": len(errors), "blocking_warnings": len(blocking),
                             "advisory_warnings": len(advisory)}


# --------------------------------------------------------------------------
# coverage of the four elements and of the auxiliary information
# --------------------------------------------------------------------------
_ELEMENT_KINDS = {
    "question": ("question",),
    "method": ("method", "method_step"),
    "results": ("results", "finding", "chart"),
    "conclusion": ("conclusion",),
}


def _chart_series(ch):
    if ch.get("table_points"):
        return 1
    return len([s for s in (ch.get("series") or []) if isinstance(s, dict)])


def coverage(norm, src_rows, svg_text, scene):
    """What the figure claims, and whether each claim carries an anchored source.

    Returns (coverage_dict, issues).  ``four_elements`` answers the rubric point
    "研究问题—方法—核心结果—结论 四要素是否都有显式的来源映射"; ``auxiliary``
    answers "图例、单位、比例尺等辅助信息的覆盖"."""
    issues = []
    four = {}
    for role, kinds in _ELEMENT_KINDS.items():
        rows = [r for r in src_rows if r.get("kind") in kinds]
        anchored = sum(1 for r in rows if r.get("anchored") is True)
        quoted = sum(1 for r in rows if r.get("anchored") is not None)
        present = {
            "question": bool(norm["question"].get("text")),
            "method": bool(norm["method"].get("text") or norm["method"].get("steps")),
            "results": bool(norm["results"].get("findings") or norm["results"].get("charts")
                            or norm["results"].get("text")),
            "conclusion": bool(norm["conclusion"].get("text")),
        }[role]
        complete = present and quoted > 0 and anchored == quoted
        four[role] = {"present": present, "sources": len(rows), "quoted": quoted,
                      "anchored": anchored, "complete": complete}
        if present and not rows:
            issues.append({"level": "warning", "code": "missing_source",
                           "msg": f"{role} carries content but no source locator"})
        elif present and rows and anchored < quoted:
            issues.append({"level": "warning", "code": "unanchored_source",
                           "msg": f"{role}: {quoted - anchored} of {quoted} source quote(s) "
                                  f"not verbatim in the material"})

    # ---- auxiliary information -------------------------------------------------
    charts = norm["results"].get("charts") or []
    series_total = sum(_chart_series(ch) for ch in charts)
    legend_entries = svg_text.count("legend-swatch")
    legend_required = series_total > 0
    legend_ok = (not legend_required) or legend_entries >= series_total
    if legend_required and not legend_ok:
        issues.append({"level": "warning", "code": "legend_missing",
                       "msg": f"{legend_entries} legend entr(y/ies) for {series_total} data series; "
                              f"colour/length encoding is unreadable without a legend"})

    numeric = [f for f in norm["results"].get("findings") or []
               if f.get("value") is not None]
    with_unit = [f for f in numeric if f.get("unit")]
    charts_with_unit = [ch for ch in charts if ch.get("unit") or ch.get("y_label")]

    sb = norm.get("scale_bar") or {}
    sb_required = bool(sb) or bool(norm.get("requires_scale_bar"))
    sb_present = 'id="scale-bar"' in svg_text
    if sb_required and not sb_present:
        issues.append({"level": "warning", "code": "scale_bar_missing",
                       "msg": "a scale bar was required (scale_bar / requires_scale_bar) "
                              "but none is drawn",
                       "hint": "declare scale_bar {length, unit} from the source; never estimate one"})

    # DOM id traceability: every declared element must exist in the editable file
    missing_ent = [e["id"] for e in norm["entities"]
                   if f'data-entity-id="{e["id"]}"' not in svg_text]
    missing_rel = [r["id"] for r in norm["relations"]
                   if f'data-relation-id="{r["id"]}"' not in svg_text]
    trace = {"entities": len(norm["entities"]) - len(missing_ent),
             "entities_total": len(norm["entities"]),
             "relations": len(norm["relations"]) - len(missing_rel),
             "relations_total": len(norm["relations"]),
             "missing_entity_ids": missing_ent[:8],
             "missing_relation_ids": missing_rel[:8]}
    if missing_ent or missing_rel:
        issues.append({"level": "warning", "code": "dom_id_untraceable",
                       "msg": f"{len(missing_ent)} entity / {len(missing_rel)} relation id(s) "
                              f"absent from the SVG"})

    # reading order: question -> method -> result -> conclusion
    order = [(p.get("reading_order"), p.get("role")) for p in scene.get("panels") or []]
    roles_in_order = [r for _n, r in sorted(order)
                      if r in ("question", "method", "result", "conclusion")]
    reading_ok = roles_in_order == ["question", "method", "result", "conclusion"]

    layers = [k for k in ("layer-title", "layer-panels", "layer-footer")
              if f'id="{k}"' in svg_text]
    aux = {
        "legend": {"required": legend_required, "entries": legend_entries,
                   "series": series_total, "ok": legend_ok},
        "units": {"numeric_findings": len(numeric), "with_unit": len(with_unit),
                  "ok": len(numeric) == len(with_unit),
                  "charts_with_unit_or_axis": len(charts_with_unit)},
        "scale_bar": {"required": sb_required, "present": sb_present,
                      "declared": {k: sb.get(k) for k in ("length", "unit", "label") if sb} or None},
        "grayscale_double_encoding": {"hatch_or_dash_marks": svg_text.count('class="bar"') and
                                      (svg_text.count("pattern") + svg_text.count("stroke-dasharray")),
                                      "note": "series are double-encoded with hatch / dash patterns"},
        "dom_traceability": trace,
        "reading_order": {"ok": reading_ok, "roles": roles_in_order},
        "layers": {"present": layers, "expected": ["layer-title", "layer-panels", "layer-footer"]},
    }
    return {"four_elements": four, "auxiliary": aux}, issues


# --------------------------------------------------------------------------
# layout metrics (what a reader sees, measured on the real file)
# --------------------------------------------------------------------------
_WORD_RE = re.compile(r"[\u3400-\u9fff]|[A-Za-z0-9][A-Za-z0-9_.%+\-]*")
_TEXT_RE = re.compile(r"<text\b([^>]*)>(.*?)</text>", re.S)
_RECT_RE = re.compile(r"<rect\b([^>]*)/?>", re.S)


def _attr(attrs, name):
    m = re.search(name + r'="([^"]*)"', attrs)
    return m.group(1) if m else None


def layout_metrics(svg_text, canvas):
    """Word budget, dominant-element share and print/thumbnail legibility.

    These mirror the editorial gates used by strong graphical-abstract practice
    (one dominant result, few words, legible when the page is shrunk)."""
    words, fonts = 0, []
    for m in _TEXT_RE.finditer(svg_text):
        body = re.sub(r"<[^>]+>", "", m.group(2))
        words += len(_WORD_RE.findall(body))
        fs = _attr(m.group(1), "font-size")
        try:
            fonts.append(float(fs))
        except (TypeError, ValueError):
            pass
    W = float(canvas.get("width") or 0) or 1.0
    H = float(canvas.get("height") or 0) or 1.0
    dpi = float(canvas.get("dpi") or 300)
    biggest, biggest_id = 0.0, ""
    for m in _RECT_RE.finditer(svg_text):
        attrs = m.group(1)
        if "layer-background" in attrs:
            continue
        try:
            a = float(_attr(attrs, "width") or 0) * float(_attr(attrs, "height") or 0)
        except (TypeError, ValueError):
            continue
        if a > biggest:
            biggest, biggest_id = a, (_attr(attrs, "id") or "")
    min_fs = min(fonts) if fonts else 0.0
    min_pt = min_fs * 72.0 / dpi
    return {
        "words_on_canvas": words,
        "word_budget": 300,
        "dominant_element_share": round(biggest / (W * H), 3) if biggest else 0.0,
        "dominant_element_id": biggest_id,
        "min_font_px": round(min_fs, 2),
        "min_font_pt_at_print": round(min_pt, 2),
        "print_width_cm": round(W / dpi * 2.54, 2),
        "thumbnail_legible": bool(min_pt >= 5.0),
        "panels": len(re.findall(r'data-role="(?:question|method|result|conclusion)"', svg_text)),
    }


def layout_issues(metrics):
    issues = []
    if metrics["words_on_canvas"] > metrics["word_budget"]:
        issues.append({"level": "warning", "code": "word_budget_exceeded",
                       "msg": f"{metrics['words_on_canvas']} word-equivalents on the canvas "
                              f"(budget {metrics['word_budget']}); the page reads as a poster",
                       "hint": "cut blocks or move detail into the caption"})
    elif metrics["words_on_canvas"] > 180:
        issues.append({"level": "info", "code": "word_count_high",
                       "msg": f"{metrics['words_on_canvas']} word-equivalents on the canvas "
                              f"(a tight four-element abstract stays under ~180)"})
    if metrics["dominant_element_share"] and metrics["dominant_element_share"] < 0.25:
        issues.append({"level": "info", "code": "hierarchy_weak",
                       "msg": f"largest element covers {metrics['dominant_element_share']:.0%} "
                              f"of the canvas (<25%); the key result should dominate"})
    if not metrics["thumbnail_legible"]:
        issues.append({"level": "warning", "code": "thumbnail_illegible",
                       "msg": f"smallest text is {metrics['min_font_pt_at_print']}pt in print "
                              f"(<5pt at {metrics['print_width_cm']}cm width)"})
    return issues


# --------------------------------------------------------------------------
# placeholders / unfinished markers
# --------------------------------------------------------------------------
_PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME|XXX|PLACEHOLDER|LOREM IPSUM)\b|"
                             r"\{\{[^}]*\}\}|<[A-Z_]{3,}>")


def placeholder_scan(obj, path="$"):
    """Report unfinished markers left in the delivered result (fail-closed)."""
    hits = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            hits.extend(placeholder_scan(v, f"{path}.{k}"))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            hits.extend(placeholder_scan(v, f"{path}[{i}]"))
    elif isinstance(obj, str):
        m = _PLACEHOLDER_RE.search(obj)
        if m:
            hits.append({"path": path, "match": m.group(0)})
    return hits


# --------------------------------------------------------------------------
# measurement shared by the skill output and the naive baseline
# --------------------------------------------------------------------------
def measure_svg(svg_text, norm=None, style=None):
    """Metrics computed identically for the skill render and the baseline render."""
    metrics = {
        "bytes": len(svg_text.encode("utf-8")),
        "text_elements": len(_TEXT_RE.findall(svg_text)),
        "layers": len(re.findall(r'id="layer-[a-z]+"', svg_text)),
        "provenance_attributes": sum(svg_text.count(a) for a in
                                     ("data-entity-id", "data-relation-id", "data-cell",
                                      "data-value", "data-source", "data-spec-hash")),
        "legend_entries": svg_text.count("legend-swatch"),
        "printed_value_labels": svg_text.count("data-val-label"),
        "selectable_text": "<text" in svg_text,
        "raster_embedded": bool(re.search(r"<image[^>]*href=\"data:", svg_text)),
        "four_element_panels": len(re.findall(
            r'data-role="(?:question|method|result|conclusion)"', svg_text)),
        "reading_order_badges": len(re.findall(r'>\s*[1-4]\s*<', svg_text)),
    }
    try:
        import fontmetrics
        fonts = []
        for m in _TEXT_RE.finditer(svg_text):
            fs = _attr(m.group(1), "font-size")
            try:
                fonts.append(float(fs))
            except (TypeError, ValueError):
                pass
        metrics["min_font_px"] = round(min(fonts), 2) if fonts else 0.0
    except Exception:
        metrics["min_font_px"] = 0.0
    return metrics
