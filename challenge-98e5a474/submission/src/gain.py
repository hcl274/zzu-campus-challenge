"""In-run, same-spec naive control for verifiable (non-score) gain evidence.

The control is deliberately simple: plain SVG, no source registry, no layered
proof pipeline.  It shares the Agent's semantic spec, so it isolates the value
of the deterministic Skill layer; it is NOT the platform's base-Agent run and
no benchmark score is inferred.  All reported numbers are read from artifacts.
"""

from __future__ import annotations

import hashlib
import html
import json
import math
import os
import time
import xml.etree.ElementTree as ET

import export as export_mod


def _write_json(path, obj):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)


def _num(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _plain_mechanism_svg(spec):
    entities = [e for e in spec.get("entities") or [] if isinstance(e, dict) and e.get("id")]
    relations = [r for r in spec.get("relations") or [] if isinstance(r, dict)]
    cols = max(1, min(4, int(math.ceil(math.sqrt(max(1, len(entities)))))))
    width, height = max(640, cols * 230), max(420, ((len(entities) + cols - 1) // cols) * 150 + 110)
    pos = {e["id"]: (40 + (i % cols) * 210, 80 + (i // cols) * 135) for i, e in enumerate(entities)}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 L10 5 L0 10 z" fill="#555"/></marker>'
           '<marker id="tee" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M1 1 L1 9" stroke="#555" stroke-width="2"/></marker></defs>',
           f'<rect width="100%" height="100%" fill="white"/>',
           f'<text x="20" y="34" font-size="20">{html.escape(str(spec.get("figure_title") or (spec.get("style") or {}).get("title") or "Naive diagram control"))}</text>']
    by_id = {e["id"]: e for e in entities}
    for r in relations:
        a, b = by_id.get(r.get("source") or r.get("from")), by_id.get(r.get("target") or r.get("to"))
        if not a or not b:
            continue
        x1, y1 = pos[a["id"]]; x2, y2 = pos[b["id"]]
        marker = "tee" if r.get("type") == "inhibits" else "arrow"
        out.append(f'<line x1="{x1+150}" y1="{y1+42}" x2="{x2}" y2="{y2+42}" stroke="#555" marker-end="url(#{marker})"/>')
    for e in entities:
        x, y = pos[e["id"]]
        out.append(f'<g id="n-{html.escape(e["id"])}"><rect x="{x}" y="{y}" width="155" height="76" fill="#edf1f5" stroke="#667788"/>'
                   f'<text x="{x+77}" y="{y+43}" text-anchor="middle" font-size="13">{html.escape(str(e.get("label") or e["id"]))}</text></g>')
    out.append("</svg>")
    return "\n".join(out), {"entities": len(entities), "relations": len(relations)}


def _plain_chart_svg(spec):
    chart = spec.get("chart") or {}
    series = [s for s in chart.get("series") or [] if isinstance(s, dict)]
    width, height = 900, 600
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<rect width="100%" height="100%" fill="white"/>',
           f'<text x="30" y="32" font-size="19">{html.escape(str(chart.get("title") or "Naive chart control"))}</text>',
           '<line x1="80" y1="500" x2="850" y2="500" stroke="#333"/><line x1="80" y1="70" x2="80" y2="500" stroke="#333"/>']
    labels = []
    for s in series:
        for row in s.get("rows") or []:
            if isinstance(row, dict) and row.get("x") not in (None, ""):
                labels.append(str(row.get("x")))
    labels = list(dict.fromkeys(labels))
    values = [_num(r.get("y")) for s in series for r in s.get("rows") or [] if isinstance(r, dict)]
    values = [v for v in values if v is not None]
    ymax = max(values or [1.0])
    ymax = ymax * 1.15 if ymax > 0 else 1.0
    colors = ["#4477aa", "#ee6677", "#228833", "#aa3377", "#cccc33", "#66ccee"]
    chart_type = chart.get("type") or "bar"
    for si, s in enumerate(series):
        color = colors[si % len(colors)]
        rows = [r for r in s.get("rows") or [] if isinstance(r, dict)]
        points = []
        for ri, row in enumerate(rows):
            x, y = row.get("x"), _num(row.get("y"))
            if y is None or x in (None, ""):
                continue
            idx = labels.index(str(x)) if str(x) in labels else len(labels)
            cx = 110 + (idx + 0.5) * max(20, 700 / max(1, len(labels))) + (si - len(series)/2) * 10
            cy = 500 - y / ymax * 400
            if chart_type == "line":
                points.append(f"{cx},{cy}")
            elif chart_type == "scatter":
                out.append(f'<circle cx="{cx}" cy="{cy}" r="5" fill="{color}"/>')
            else:
                out.append(f'<rect x="{cx-14}" y="{cy}" width="28" height="{max(1,500-cy)}" fill="{color}"/>')
        if points:
            out.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{color}" stroke-width="2"/>')
        out.append(f'<rect x="650" y="{60+si*24}" width="16" height="12" fill="{color}"/>'
                   f'<text x="674" y="{72+si*24}" font-size="12">{html.escape(str(s.get("name") or "series"))}</text>')
    for i, label in enumerate(labels):
        cx = 110 + (i + .5) * max(20, 700 / max(1, len(labels)))
        out.append(f'<text x="{cx}" y="525" text-anchor="middle" font-size="12">{html.escape(label[:24])}</text>')
    out.append(f'<text x="30" y="565" font-size="13">{html.escape(str(chart.get("x_label") or ""))}</text>'
               f'<text x="20" y="60" font-size="13">{html.escape(str(chart.get("y_label") or ""))}</text></svg>')
    return "\n".join(out), {"series": len(series), "labels": len(labels)}


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _naive_edit_svg(source, spec):
    """Generic XML edits: useful control, but no byte-preservation proof."""
    root = ET.fromstring(source)
    parent = {child: par for par in root.iter() for child in par}
    elements = list(root.iter())
    applied, unsupported = [], []

    def target(edit):
        eid = edit.get("id")
        if eid:
            return next((el for el in elements if el.get("id") == eid), None)
        for el in elements:
            if el.get("data-from") == str(edit.get("from")) and el.get("data-to") == str(edit.get("to")):
                return el
        return None

    for edit in spec.get("edits") or []:
        op = edit.get("op")
        el = target(edit)
        if op in ("set_label", "set_text") and el is not None:
            texts = [el] if _local(el.tag) == "text" else [x for x in el.iter() if _local(x.tag) == "text"]
            if texts:
                texts[0].text = str(edit.get("label") if op == "set_label" else edit.get("text"))
                el.set("data-label", str(texts[0].text))
                applied.append(op)
            continue
        if op == "recolor" and el is not None:
            shapes = [el] if _local(el.tag) in ("rect", "path", "circle") else [x for x in el.iter() if _local(x.tag) == "rect"]
            for shape in shapes:
                if edit.get("fill"):
                    shape.set("fill", str(edit["fill"]))
                if edit.get("stroke"):
                    shape.set("stroke", str(edit["stroke"]))
            applied.append(op)
            continue
        if op == "move" and el is not None:
            dx, dy = edit.get("dx", 0), edit.get("dy", 0)
            old = el.get("transform") or ""
            el.set("transform", (old + " " if old else "") + f"translate({dx} {dy})")
            applied.append(op)
            continue
        if op in ("set_attribute", "set_style") and el is not None:
            if op == "set_attribute":
                el.set(str(edit.get("attr")), str(edit.get("value")))
            else:
                el.set("style", str(edit.get("style")))
            applied.append(op)
            continue
        if op == "set_edge" and el is not None:
            path = next((x for x in el.iter() if _local(x.tag) == "path"), None)
            if path is not None:
                path.set("marker-end", "url(#teehead)" if edit.get("type") == "inhibits" else "url(#arrowhead)")
                applied.append(op)
            continue
        if op == "replace_text":
            index = int(edit.get("index") or 1) - 1
            nodes = [x for x in elements if _local(x.tag) == str(edit.get("tag") or "text")]
            if 0 <= index < len(nodes) and nodes[index].text and edit.get("find") in nodes[index].text:
                nodes[index].text = nodes[index].text.replace(str(edit["find"]), str(edit["replace"]))
                applied.append(op)
            continue
        if op == "remove" and el is not None and el in parent:
            parent[el].remove(el)
            applied.append(op)
            continue
        unsupported.append(op)
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    return ET.tostring(root, encoding="unicode"), {"applied": applied, "unsupported": sorted(set(unsupported))}


def _metrics(svg_path, result, kind):
    text = open(svg_path, "r", encoding="utf-8").read() if os.path.isfile(svg_path) else ""
    root = ET.fromstring(text) if text else None
    elements = list(root.iter()) if root is not None else []
    source_attrs = sum(1 for el in elements if any(
        el.get(a) is not None for a in ("data-sources", "data-source", "data-source-records", "data-source-locators")))
    trace_marks = sum(1 for el in elements if el.get("data-x") is not None and el.get("data-y") is not None)
    evidence = result.get("evidence") if isinstance(result, dict) else []
    verification = result.get("verification") if isinstance(result, dict) else []
    summary = (result or {}).get("source_check_summary") or {}
    anchored = summary.get("anchored", 0) if isinstance(summary, dict) else 0
    total = summary.get("total_quoted", 0) if isinstance(summary, dict) else 0
    return {
        "editable_text_elements": sum(1 for el in elements if _local(el.tag) == "text"),
        "semantic_layer_groups": sum(1 for el in elements if str(el.get("id") or "").startswith("layer-")),
        "elements_with_source_attributes": source_attrs,
        "traceable_chart_marks": trace_marks,
        "evidence_rows": len(evidence) if isinstance(evidence, list) else 0,
        "anchored_evidence_items": anchored,
        "evidence_items_checked": total,
        "evidence_anchoring_rate": round(anchored / total, 4) if total else None,
        "verification_pass_rows": sum(1 for row in verification if isinstance(row, dict) and
                                      (row.get("result") == "pass" or row.get("status") == "pass")),
        "preservation_proof_pass": bool(((result or {}).get("edit_provenance") or {}).get("preservation_ok")),
        "operations_with_change_record": len(((result or {}).get("change_log") or [])),
    }


def _side_by_side(final_png, baseline_png, out_path):
    try:
        from PIL import Image, ImageDraw, ImageFont
        with Image.open(final_png) as a, Image.open(baseline_png) as b:
            a, b = a.convert("RGB"), b.convert("RGB")
        a.thumbnail((900, 600)); b.thumbnail((900, 600))
        canvas = Image.new("RGB", (max(940, a.width + b.width + 40), max(a.height, b.height) + 95), "white")
        draw = ImageDraw.Draw(canvas)
        try:
            font = ImageFont.truetype("DejaVuSans.ttf", 16)
        except Exception:
            font = ImageFont.load_default()
        draw.text((20, 12), "SKILL — same spec", fill="black", font=font)
        draw.text((a.width + 40, 12), "NAIVE CONTROL — same spec; not an official baseline", fill="black", font=font)
        canvas.paste(a, (20, 45)); canvas.paste(b, (a.width + 40, 45))
        draw.text((20, max(a.height, b.height) + 55),
                  "In-run deterministic control; metrics describe artifacts, not benchmark scores.", fill="black", font=font)
        canvas.save(out_path)
        return True
    except Exception:
        return False


def attach_gain(spec, result, out_dir, input_dir, kind, original_svg=None):
    """Create control artifacts and attach non-gating gain evidence to result."""
    started = time.monotonic()
    baseline_svg = os.path.join(out_dir, "baseline.svg")
    baseline_png = os.path.join(out_dir, "baseline.png")
    note, control_meta = "", {}
    try:
        if kind == "edit":
            source = original_svg or os.path.join(out_dir, "original.svg")
            with open(source, "r", encoding="utf-8") as fh:
                source_text = fh.read()
            svg_text, control_meta = _naive_edit_svg(source_text, spec)
        elif kind == "chart":
            svg_text, control_meta = _plain_chart_svg(spec)
        else:
            svg_text, control_meta = _plain_mechanism_svg(spec)
        with open(baseline_svg, "w", encoding="utf-8") as fh:
            fh.write(svg_text)
        ok, renderer, note = export_mod.render_png(baseline_svg, baseline_png, None, dpi=150)
        control_meta["png_renderer"] = renderer if ok else None
        control_meta["png_note"] = note
    except Exception as exc:
        control_meta["error"] = f"{type(exc).__name__}: {exc}"
        ok, note = False, control_meta["error"]
    final_svg = os.path.join(out_dir, (result.get("files") or {}).get("svg") or "figure.svg")
    final_png = os.path.join(out_dir, (result.get("files") or {}).get("png") or "figure.png")
    skill_metrics = _metrics(final_svg, result, kind)
    baseline_result = {"evidence": [], "verification": [], "source_check_summary": {}, "edit_provenance": {}}
    baseline_metrics = _metrics(baseline_svg, baseline_result, kind)
    delta = {k: round(skill_metrics[k] - baseline_metrics[k], 4)
             for k in skill_metrics if isinstance(skill_metrics[k], (int, float))
             and isinstance(baseline_metrics.get(k), (int, float))
             and not isinstance(skill_metrics[k], bool)}
    comparison = os.path.join(out_dir, "gain_comparison.png")
    if not (ok and os.path.isfile(final_png) and _side_by_side(final_png, baseline_png, comparison)):
        comparison = None
    report = {
        "schema": "in-run-gain-evidence-v1",
        "case_id": result.get("case_id"), "kind": kind,
        "same_input_sha256": hashlib.sha256(json.dumps(spec, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
        "skill": {"status": result.get("status"), "metrics": skill_metrics,
                  "files": {"svg": (result.get("files") or {}).get("svg"),
                            "png": (result.get("files") or {}).get("png")}},
        "naive_control": {
            "model": "plain SVG / generic XML control; no evidence registry, data trace, or preservation proof",
            "metrics": baseline_metrics,
            "files": {"svg": "baseline.svg" if os.path.isfile(baseline_svg) else None,
                      "png": "baseline.png" if ok else None},
            "control_meta": control_meta,
        },
        "delta_skill_minus_control": delta,
        "side_by_side": "gain_comparison.png" if comparison else None,
        "preview_note": note if not comparison else "real PNG renders from the same spec",
        "elapsed_control_seconds": round(time.monotonic() - started, 3),
        "scope": "Only deterministic rendering/editing/evidence is compared; semantic extraction is shared.",
        "not_official_baseline": True,
        "not_a_benchmark_score": True,
    }
    _write_json(os.path.join(out_dir, "gain_report.json"), report)
    result.setdefault("files", {}).update({
        "gain_report": "gain_report.json",
        "baseline_svg": "baseline.svg" if os.path.isfile(baseline_svg) else None,
        "baseline_png": "baseline.png" if ok else None,
        "gain_comparison": "gain_comparison.png" if comparison else None,
    })
    result["gain_report"] = "gain_report.json"
    result["gain_comparison"] = "gain_comparison.png" if comparison else None
    result["gain_summary"] = {"delta": delta, "not_official_baseline": True,
                              "not_a_benchmark_score": True}
    return report
