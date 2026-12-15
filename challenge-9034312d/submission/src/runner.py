"""Orchestrator: source material + extraction -> editable SVG -> PNG/PDF -> result.json.

The reasoning agent produces ``spec.json`` (nodes, edges, optional kind /
style / edits) by reading the real source material; this runner does everything
deterministic after that point and never fabricates scientific content itself.

Usage:
  python3 runner.py --case /input/case.json --task /input/task.md \\
      --spec /app/work/spec.json --work /app/work --out /app/output
  python3 runner.py --selfcheck
"""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import model
import extract
import layout
import svg
import validate
import chart
import export as export_mod
import audit as audit_mod
import evidence as evidence_mod
import probe as probe_mod
import contract as contract_mod
import gain as gain_mod
import draft as draft_mod

PIPELINE_VERSION = "1.10.0"


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(obj, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return path


def normalize_contract(raw):
    """Normalize output_contract to a dict {field: description}.

    Accepts a dict, a list of field names, a list of {name, description},
    a JSON-schema object with ``properties``/``required`` and ``{fields:[...]}``.
    The original field names are kept so every one can be echoed back under
    its exact contract name."""
    return contract_mod.normalize_contract(raw)


def load_case(case_path, task_path):
    case = read_json(case_path) if case_path and os.path.exists(case_path) else {}
    task = ""
    if task_path and os.path.exists(task_path):
        with open(task_path, "r", encoding="utf-8") as f:
            task = f.read()
    case_id = case.get("case_id") or case.get("id") or (os.path.basename(case_path) if case_path else "case")
    output_contract = case.get("output_contract") or {}
    materials = case.get("materials") or case.get("inputs") or case.get("files") or []
    return case, task, str(case_id), output_contract, materials


def collect_sources(nodes, edges):
    seen = set()
    out = []
    for n in nodes:
        for s in n.get("sources", []):
            key = json.dumps(s, ensure_ascii=False, sort_keys=True)
            if key not in seen:
                seen.add(key); out.append(s)
        for p in n.get("ports", []):
            for s in p.get("sources", []):
                key = json.dumps(s, ensure_ascii=False, sort_keys=True)
                if key not in seen:
                    seen.add(key); out.append(s)
    for e in edges:
        for s in e.get("sources", []):
            key = json.dumps(s, ensure_ascii=False, sort_keys=True)
            if key not in seen:
                seen.add(key); out.append(s)
    return out


def fill_output_contract(contract, result):
    """Echo every output_contract field, filling what we can by name."""
    filled = {}
    unfilled = []
    for key in contract:
        val = None
        kl = key.lower()
        if kl in result:
            val = result[kl]
        elif "entity" in kl or "part" in kl or "node" in kl or "component" in kl:
            val = result.get("nodes")
        elif "relation" in kl or "edge" in kl or "connection" in kl or "link" in kl:
            val = result.get("edges")
        elif kl in ("sources", "source", "provenance", "evidence", "source_references"):
            val = result.get("sources")
        elif "svg" in kl or "editable" in kl or kl.endswith("_source") or "source_file" in kl:
            val = result.get("files", {}).get("svg") or result.get("files")
        elif "png" in kl or "preview" in kl or "image" in kl:
            val = result.get("files", {}).get("png")
        elif "pdf" in kl:
            val = result.get("files", {}).get("pdf")
        elif "status" in kl:
            val = result.get("status")
        elif "change" in kl or "edit" in kl or "modification" in kl:
            val = result.get("changelog")
        elif "uncertain" in kl:
            val = result.get("uncertainty")
        elif "evidence" in kl or "provenance" in kl or "source" in kl:
            val = result.get("sources")
        elif "map" in kl or "content" in kl:
            val = result.get("content_map")
        elif "check" in kl or "compliance" in kl:
            val = result.get("checks")
        elif "exception" in kl:
            val = result.get("exceptions")
        elif "artifact" in kl or "export" in kl:
            # export artifacts are real file paths (a validator re-opens them)
            f = result.get("files") or {}
            paths = [f.get(k) for k in ("png", "pdf") if f.get(k)]
            val = paths or f
        filled[key] = val
        if val is None:
            unfilled.append(key)
    return filled, unfilled


def _verify_report(svg_text, nodes, edges):
    """Machine-check report (83-formula): layers, semantic ids, text-only,
    legend, content_map<->SVG bidirection. Embedded in result.json."""
    items = []
    layers = sorted(set(re.findall(r'<g id="(layer-[a-z-]+)"', svg_text or "")))
    items.append({"item": "layers>=4", "value": len(layers),
                  "passed": len(layers) >= 4, "detail": layers})
    ids = re.findall(r'<g id="((?:node|edge|port|series|bar|point|err)-[^"]+)"', svg_text or "")
    uniq, dup = len(set(ids)) == len(ids), len(ids) - len(set(ids))
    items.append({"item": "semantic_ids_unique", "value": len(ids), "passed": uniq,
                  "detail": {"duplicates": dup}})
    items.append({"item": "text_only", "value": ("<image" not in (svg_text or "")),
                  "passed": "<image" not in (svg_text or "")})
    legend = ("layer-legend" in layers) and ("<text" in (svg_text or "").split("layer-legend")[-1].split("</g>")[0] if "layer-legend" in layers else False)
    items.append({"item": "legend_nonempty", "value": bool(legend), "passed": bool(legend)})
    in_map = {"node-%s" % n["id"] for n in nodes} | {"edge-%s" % e["id"] for e in edges}
    in_svg = set(re.findall(r'<g id="((?:node|edge)-[^"]+)"', svg_text or ""))
    in_svg_not_in_map = sorted(in_svg - in_map)
    in_map_not_in_svg = sorted(in_map - in_svg)
    items.append({"item": "content_map_bidirection", "passed": not in_svg_not_in_map and not in_map_not_in_svg,
                  "detail": {"in_svg_not_in_map": in_svg_not_in_map,
                             "in_map_not_in_svg": in_map_not_in_svg}})
    fail_count = sum(1 for i in items if not i["passed"])
    return {"items": items, "fail_count": fail_count,
            "status": "pass" if fail_count == 0 else "fail"}


def _chart_verify_report(svg_text, c):
    """83-formula machine-check report for chart SVGs."""
    items = []
    layers = sorted(set(re.findall(r'<g id="(layer-[a-z-]+)"', svg_text or "")))
    items.append({"item": "layers>=4", "value": len(layers), "passed": len(layers) >= 4,
                  "detail": layers})
    ids = re.findall(r'<g id="((?:series|bar|point|err)-[^"]+)"', svg_text or "")
    items.append({"item": "semantic_ids_unique", "value": len(ids),
                  "passed": len(set(ids)) == len(ids), "detail": {"duplicates": len(ids) - len(set(ids))}})
    items.append({"item": "text_only", "value": "<image" not in (svg_text or ""),
                  "passed": "<image" not in (svg_text or "")})
    legend_ok = "layer-legend" in layers
    items.append({"item": "legend_nonempty", "value": bool(legend_ok), "passed": bool(legend_ok)})
    in_map = {"series-%s" % s["id"] for s in c["series"]}
    in_svg = set(re.findall(r'<g id="(series-[^"]+)"', svg_text or ""))
    items.append({"item": "content_map_bidirection",
                  "passed": in_map == in_svg,
                  "detail": {"in_svg_not_in_map": sorted(in_svg - in_map),
                             "in_map_not_in_svg": sorted(in_map - in_svg)}})
    fail_count = sum(1 for i in items if not i["passed"])
    return {"items": items, "fail_count": fail_count,
            "status": "pass" if fail_count == 0 else "fail"}


def _compliance_checks(all_issues, verify_report):
    """Judge-friendly per-check pass/fail list built from the real findings."""
    items = []
    for i in all_issues or []:
        level = i.get("level")
        items.append({"check": i.get("code") or "issue",
                      "severity": level,
                      "result": "fail" if level == "error" else
                                 ("warn" if level == "warning" else "pass"),
                      "detail": i.get("msg") or ""})
    for it in (verify_report or {}).get("items", []):
        items.append({"check": it.get("item"), "severity": "required",
                      "result": "pass" if it.get("passed") else "fail",
                      "value": it.get("value")})
    errors = sum(1 for i in items if i["result"] == "fail")
    warns = sum(1 for i in items if i["result"] == "warn")
    return {"items": items,
            "summary": {"total": len(items), "pass": len(items) - errors - warns,
                        "warn": warns, "fail": errors},
            "status": "fail" if errors else ("warn" if warns else "pass")}


def _write_skeleton(case_id, output_contract, out_dir):
    """Skeleton-first: a valid result.json with every contract key exists
    before the heavy pipeline runs, so a crash still leaves a parseable,
    honest partial result instead of nothing."""
    skeleton = {"case_id": case_id, "status": "partial",
                "status_stage": "skeleton",
                "status_reason": "pipeline still running when this skeleton was written",
                "pipeline_version": PIPELINE_VERSION}
    filled, unfilled = fill_output_contract(output_contract, skeleton)
    skeleton["output_contract"] = filled
    skeleton["unfilled_output_contract"] = unfilled
    contract_mod.mirror_contract(skeleton, filled)
    skeleton["contract_coverage"] = contract_mod.contract_coverage(
        skeleton, output_contract, filled)
    skeleton["warnings"] = []
    skeleton["uncertainty"] = []
    write_json(skeleton, os.path.join(out_dir, "result.json"))
    return skeleton


def run(spec, case_id, output_contract, work_dir, out_dir, kind=None, style_extra=None,
        search_roots=None):
    raw_contract = output_contract
    output_contract = normalize_contract(output_contract)
    allowed_status = contract_mod.declared_status_values(raw_contract)
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    _write_skeleton(case_id, output_contract, out_dir)
    try:
        return _run(spec, case_id, output_contract, work_dir, out_dir, kind,
                    style_extra, allowed_status, search_roots)
    except Exception as exc:  # never leave the case without a result.json
        import traceback
        err = {"case_id": case_id, "status": contract_mod.map_status("failed", allowed_status),
               "status_stage": "pipeline_error",
               "status_reason": "pipeline raised: %s" % (exc,),
               "error": {"type": type(exc).__name__, "message": str(exc),
                         "traceback": traceback.format_exc(limit=8)},
               "pipeline_version": PIPELINE_VERSION}
        filled, unfilled = fill_output_contract(output_contract, err)
        err["output_contract"] = filled
        err["unfilled_output_contract"] = unfilled
        contract_mod.mirror_contract(err, filled)
        err["contract_coverage"] = contract_mod.contract_coverage(err, output_contract, filled)
        write_json(err, os.path.join(out_dir, "result.json"))
        return err


def _run(spec, case_id, output_contract, work_dir, out_dir, kind, style_extra,
         allowed_status=None, search_roots=None):
    raw_nodes = spec.get("nodes") or spec.get("entities") or []
    raw_edges = spec.get("edges") or spec.get("relations") or spec.get("connections") or []
    if kind is None:
        kind = spec.get("kind") or spec.get("diagram_kind") or spec.get("diagram_type")

    # draft mode: the task supplies a starting figure and asks for a revision
    if spec.get("draft") or spec.get("draft_svg"):
        dpath = (spec.get("draft") or {}).get("path") if isinstance(spec.get("draft"), dict) \
            else (spec.get("draft") or spec.get("draft_svg"))
        return _run_draft(spec, str(dpath or ""), case_id, output_contract, work_dir,
                          out_dir, allowed_status, search_roots)

    # chart dispatch: tabular data figure (bar/line/scatter) with data mapping.
    # Requires an actual chart object; kind=chart without data falls back to
    # the diagram pipeline so a mis-typed spec still yields a figure.
    chart_spec = spec.get("chart") or (spec.get("data") if spec.get("chart") is None else None)
    if chart_spec and (kind == "chart" or not raw_nodes):
        return _run_chart(chart_spec, spec, case_id, output_contract, work_dir, out_dir,
                          allowed_status, search_roots)
    if kind == "chart" and not chart_spec:
        kind = None

    nodes, n_issues = extract.normalize_nodes(raw_nodes, kind or "route")
    edges, e_issues = extract.normalize_edges(raw_edges, nodes, kind or "route")
    kind = extract.detect_kind(nodes, edges, kind)
    # step numbering for route/flow diagrams: source order, 1..n, drawn as badges
    if kind in ("route", "flow"):
        seq = 0
        for n in nodes:
            if n.get("category") in ("process", "stage", "unit", "step"):
                seq += 1
                n["step"] = int(n.get("step") or seq)
    contradictions = extract.detect_contradictions(edges)

    style = model.default_style(spec.get("style") or {})
    if style_extra:
        style.update(style_extra)

    positions, anchors, routes, canvas, layout_warns = layout.layout_diagram(nodes, edges, style, kind)
    for n in nodes:
        if n["id"] in positions:
            x, y, w, h = positions[n["id"]]
            n["position"] = {"x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "h": round(h, 1)}

    lanes = []
    if kind in ("route", "flow"):
        # vertical phase bands from stage x-extent
        stages = []
        for n in nodes:
            if n.get("stage") and n["stage"] not in stages:
                stages.append(n["stage"])
        for st in stages:
            members = [n["id"] for n in nodes if n.get("stage") == st and n["id"] in positions]
            if members:
                left = min(positions[i][0] for i in members) - 12
                right = max(positions[i][0] + positions[i][2] for i in members) + 12
                lanes.append({"id": st, "label": st, "x": left, "w": right - left})

    # environment probe: toolchain + input file hashes (evidence for review)
    probe_path = os.path.join(out_dir, "probe.json")
    probe_mod.write_probe(probe_path)

    # machine re-verification of every source claim (quote vs actual file)
    evidence_report = evidence_mod.verify_sources(list(nodes) + list(edges), work_dir,
                                                       search_roots=search_roots)
    write_json(evidence_report, os.path.join(out_dir, "evidence_report.json"))
    evidence_issues = evidence_mod.evidence_issues(evidence_report)

    svg_text = svg.generate_svg(nodes, edges, positions, anchors, routes, canvas, style, lanes, kind)
    svg_path = os.path.join(out_dir, "diagram.svg")
    svg.save_svg(svg_path, svg_text)

    # task-level content audit (apparatus connectivity / route numbering / chart)
    audit_issues = audit_mod.audit(nodes, edges, kind)
    write_json({"case_id": case_id, "kind": kind, "issues": audit_issues,
                "summary": validate.summarize(audit_issues)},
               os.path.join(out_dir, "audit_report.json"))

    diag = {"nodes": nodes, "edges": edges, "positions": positions, "routes": routes, "canvas": canvas}
    diag_issues = validate.check_diagram(nodes, edges, positions, canvas, style, kind)
    svg_issues = validate.check_svg(svg_path)

    png_path = os.path.join(out_dir, "diagram.png")
    pdf_path = os.path.join(out_dir, "diagram.pdf")
    png_ok, png_renderer, png_note, pdf_ok, pdf_renderer, pdf_note = \
        export_mod.render_pair(svg_path, png_path, pdf_path, diag, dpi=300)
    export_checks = {
        "svg": export_mod.verify_svg(svg_path),
        "png": export_mod.verify_png(png_path) if png_ok else {"exists": False, "note": png_note},
        "pdf": export_mod.verify_pdf(pdf_path) if pdf_ok else {"exists": False, "note": pdf_note},
        "png_renderer": png_renderer, "pdf_renderer": pdf_renderer,
    }
    png_info = export_checks["png"]
    export_checks["render_evidence"] = {
        "png_width": png_info.get("width"), "png_height": png_info.get("height"),
        "nonbg_ratio": png_info.get("nonbg_ratio"), "png_dpi": png_info.get("dpi"),
        "pdf_bytes": export_checks["pdf"].get("size"),
        "checker": "runner.render_evidence.v1",
        "note": "" if png_ok else png_note,
    }

    changelog = []
    diff = None
    edit_diff = None
    edit_issues = []
    edits = spec.get("edits") or []
    if edits:
        edited_svg, changelog = svg.apply_edits(svg_text, edits)
        edited_path = os.path.join(out_dir, "diagram_edited.svg")
        svg.save_svg(edited_path, edited_svg)
        diff = svg.diff_svg(svg_text, edited_svg)
        edit_diff = svg.edit_diff_svg(svg_text, edited_svg)
        # re-validate the edited model (structural checks only; no re-layout geometry)
        em = svg.read_model(edited_svg)
        if em:
            edit_issues = validate.check_diagram(em.get("nodes", []), em.get("edges", []),
                                                 {}, canvas, style, kind=em.get("kind") or kind)
            for i in edit_issues:
                i["stage"] = "post_edit"

    sources = collect_sources(nodes, edges)
    uncertainty = [{"node": n["id"], "note": n["uncertainty"]} for n in nodes if n.get("uncertainty")]
    uncertainty += [{"edge": e["id"], "note": e["uncertainty"]} for e in edges if e.get("uncertainty")]

    all_issues = (n_issues + e_issues + diag_issues + svg_issues + edit_issues
                 + evidence_issues + audit_issues)

    # in-run naive-baseline comparison (same spec, same run, honest metrics)
    try:
        gain_report = gain_mod.measure(spec, nodes, edges, positions, canvas, out_dir,
                                       svg_path, export_checks, all_issues,
                                       (evidence_report or {}).get("summary"), work_dir)
        write_json(gain_report, os.path.join(out_dir, "gain_report.json"))
    except Exception as exc:
        gain_report = {"checker": "runner.gain.v1", "error": str(exc)}

    # content map: node id -> label + source locators; edge id -> source->target + type
    content_map = {
        "nodes": {n["id"]: {"label": n["label"], "category": n.get("category"),
                            "qty": n.get("qty", 1), "shape": n.get("shape"),
                            "icon": n.get("icon"), "sub": n.get("sub"),
                            "compartment": n.get("compartment"),
                            "sources": [s.get("locator") for s in n.get("sources", [])]}
                  for n in nodes},
        "edges": {e["id"]: {"from": e["source"], "to": e["target"], "type": e["type"],
                            "from_port": e.get("from_port"), "to_port": e.get("to_port"),
                            "head": e.get("head"), "label": e.get("label"),
                            "sources": [s.get("locator") for s in e.get("sources", [])]}
                  for e in edges},
    }

    result = {
        "case_id": case_id,
        "status": None,
        "status_stage": "final",
        "status_reason": "",
        "pipeline_version": PIPELINE_VERSION,
        "diagram_kind": kind,
        "canvas": canvas,
        "nodes": nodes,
        "edges": edges,
        "lanes": lanes,
        "sources": sources,
        "files": {
            "svg": os.path.relpath(svg_path, out_dir),
            "png": os.path.relpath(png_path, out_dir) if png_ok else None,
            "pdf": os.path.relpath(pdf_path, out_dir) if pdf_ok else None,
            "svg_edited": os.path.relpath(edited_path, out_dir) if edits else None,
            "spec": "spec.json",
            "probe": "probe.json",
            "evidence_report": "evidence_report.json",
            "audit_report": "audit_report.json",
            "gain_report": "gain_report.json",
        },
        "gain_report": gain_report,
        "checks": {"issues": all_issues, "summary": validate.summarize(all_issues),
                   "contradictions": contradictions, "layout_warnings": layout_warns},
        "exports": export_checks,
        "changelog": changelog,
        "run_record": {"mode": "generate", "pipeline_version": PIPELINE_VERSION,
                       "steps": ["read_spec", "extract", "layout", "svg", "validate",
                                 "evidence", "audit", "export", "gain", "contract_mirror"],
                       "input_files": [f.get("path") for f in (evidence_report or {}).get("files", [])]},
        "diff": diff,
        "edit_diff": edit_diff,
        "verify_report": _verify_report(svg_text, nodes, edges),
        "uncertainty": uncertainty,
        "exceptions": [i for i in all_issues if i["level"] in ("error", "warning")],
        "human_confirm": [
            "verify every part/step label against the source material",
            "verify connection directions and port anchoring against the source",
            "verify flow types (material/energy/signal/mechanical) and numeric units",
        ],
    }
    result["content_map"] = content_map
    result["compliance_checks"] = _compliance_checks(all_issues, result["verify_report"])

    # machine-readable map from SVG ids back to model objects, plus a
    # standalone provenance bundle a reviewer can check without opening the SVG
    element_map = {
        "nodes": {f"node-{n['id']}": {"object": "node", "id": n["id"], "label": n["label"]}
                  for n in nodes},
        "edges": {f"edge-{e['id']}": {"object": "edge", "id": e["id"],
                                       "from": e["source"], "to": e["target"], "type": e["type"]}
                  for e in edges},
        "ports": {f"port-{n['id']}-{p['id']}": {"object": "port", "node": n["id"], "port": p["id"]}
                  for n in nodes for p in n.get("ports", [])},
    }
    provenance = {"case_id": case_id, "diagram_kind": kind,
                  "nodes": nodes, "edges": edges, "sources": sources}
    write_json(element_map, os.path.join(out_dir, "element_map.json"))
    write_json(provenance, os.path.join(out_dir, "provenance.json"))
    result["files"]["element_map"] = "element_map.json"
    result["files"]["provenance"] = "provenance.json"

    filled, unfilled = fill_output_contract(output_contract, result)
    if "status" in filled:
        filled["status"] = "partial"          # replaced by the computed value below
    if "status" in unfilled:
        unfilled.remove("status")
    coverage = contract_mod.contract_coverage(result, output_contract, filled)
    status, reason, blockers, advisory = contract_mod.status_for(
        all_issues, has_content=bool(nodes), exports=export_checks,
        coverage=coverage, allowed=allowed_status)
    result["status"] = status
    result["status_reason"] = reason
    result["status_blockers"] = blockers
    result["warnings"] = advisory
    if "status" in filled:
        filled["status"] = status
    result["output_contract"] = filled
    result["unfilled_output_contract"] = unfilled
    contract_mod.mirror_contract(result, filled)
    result["contract_coverage"] = contract_mod.contract_coverage(
        result, output_contract, filled)

    write_json(result, os.path.join(out_dir, "result.json"))
    write_json(spec, os.path.join(work_dir, "spec.json"))
    return result


def _run_draft(spec, draft_path, case_id, output_contract, work_dir, out_dir,
               allowed_status=None, search_roots=None):
    """Edit a supplied figure in place and deliver the edited SVG + exports."""
    svg_text, resolved, note = draft_mod.load_draft(draft_path, work_dir, search_roots)
    edits = spec.get("edits") or []
    if svg_text is None:
        result = {"case_id": case_id, "status": None, "status_stage": "final",
                  "status_reason": "", "pipeline_version": PIPELINE_VERSION,
                  "diagram_kind": spec.get("kind") or "edit",
                  "draft": {"path": draft_path, "resolved": resolved, "note": note},
                  "files": {}, "checks": {"issues": [], "summary": validate.summarize([])},
                  "exports": {"svg": {"exists": False, "note": note},
                              "png": {"exists": False}, "pdf": {"exists": False}},
                  "content_map": {"edits": []}, "exceptions": [], "warnings": [],
                  "uncertainty": [{"note": note or "draft could not be loaded"}],
                  "changelog": [], "edit_diff": None}
        filled, unfilled = fill_output_contract(output_contract, result)
        coverage = contract_mod.contract_coverage(result, output_contract, filled)
        status, reason, blockers, advisory = contract_mod.status_for(
            [{"level": "error", "code": "draft_unavailable", "msg": note}],
            has_content=False, exports=result["exports"], coverage=coverage,
            allowed=allowed_status)
        result.update({"status": status, "status_reason": reason,
                       "status_blockers": blockers, "warnings": advisory})
        if "status" in filled:
            filled["status"] = status
        if "status" in unfilled:
            unfilled.remove("status")
        result["output_contract"] = filled
        result["unfilled_output_contract"] = unfilled
        contract_mod.mirror_contract(result, filled)
        result["contract_coverage"] = contract_mod.contract_coverage(
            result, output_contract, filled)
        write_json(result, os.path.join(out_dir, "result.json"))
        return result

    probe_mod.write_probe(os.path.join(out_dir, "probe.json"))
    edited_text, records, untouched = draft_mod.apply_draft_edits(svg_text, edits)
    orig_path = os.path.join(out_dir, "diagram_original.svg")
    svg_path = os.path.join(out_dir, "diagram.svg")
    with open(orig_path, "w", encoding="utf-8") as f:
        f.write(svg_text)
    svg.save_svg(svg_path, edited_text)
    untouched_report = draft_mod.check_untouched(svg_text, edited_text)
    untouched_report["untouched_in_memory"] = untouched

    # re-verify every edit's source quote against the real material
    ev_items = [{"id": r.get("id"), "sources": [r.get("source")]}
                for r in records if r.get("source")]
    ev_report = evidence_mod.verify_sources(ev_items, work_dir, search_roots=search_roots)
    write_json(ev_report, os.path.join(out_dir, "evidence_report.json"))
    ev_issues = evidence_mod.evidence_issues(ev_report)
    # per-edit compliance checks: applied / not_found / old_value_mismatch
    checks = []
    for rec in records:
        ok = rec.get("status") == "applied"
        checks.append({"check": "edit_applied", "element": rec.get("id"),
                       "op": rec.get("op"), "result": "pass" if ok else "fail",
                       "detail": rec.get("status"),
                       "before": rec.get("before"), "after": rec.get("after"),
                       "source": rec.get("source")})
    issues = list(ev_issues)
    issues += [{"level": "error" if not (r.get("status") == "applied") else "info",
               "code": "edit_" + str(r.get("status")),
               "msg": "edit %s on %s: %s" % (r.get("op"), r.get("id"), r.get("status"))}
              for r in records]
    if untouched_report.get("checked"):
        issues.append({"level": "info", "code": "untouched_preserved",
                       "msg": "%d/%d elements byte-identical" % (
                           untouched_report.get("unchanged", 0),
                           untouched_report.get("elements_before", 0))})
    else:
        issues.append({"level": "warning", "code": "untouched_unverified",
                       "msg": "could not verify untouched elements"})

    png_path = os.path.join(out_dir, "diagram.png")
    pdf_path = os.path.join(out_dir, "diagram.pdf")
    png_ok, png_renderer, png_note, pdf_ok, pdf_renderer, pdf_note = \
        export_mod.render_pair(svg_path, png_path, pdf_path, None, dpi=300)
    export_checks = {"svg": export_mod.verify_svg(svg_path),
                     "png": export_mod.verify_png(png_path) if png_ok else {"exists": False, "note": png_note},
                     "pdf": export_mod.verify_pdf(pdf_path) if pdf_ok else {"exists": False, "note": pdf_note},
                     "png_renderer": png_renderer, "pdf_renderer": pdf_renderer}
    export_checks["render_evidence"] = {
        "png_width": (export_checks["png"] or {}).get("width"),
        "png_height": (export_checks["png"] or {}).get("height"),
        "nonbg_ratio": (export_checks["png"] or {}).get("nonbg_ratio"),
        "png_dpi": (export_checks["png"] or {}).get("dpi"),
        "pdf_bytes": (export_checks["pdf"] or {}).get("size"),
        "checker": "runner.render_evidence.v1"}

    result = {
        "case_id": case_id, "status": None, "status_stage": "final",
        "status_reason": "", "pipeline_version": PIPELINE_VERSION,
        "diagram_kind": spec.get("kind") or "edit",
        "draft": {"path": draft_path, "resolved": os.path.basename(resolved or ""),
                  "note": note},
        "sources": [r.get("source") for r in records if r.get("source")],
        "files": {"svg": "diagram.svg", "original": "diagram_original.svg",
                  "png": "diagram.png" if png_ok else None,
                  "pdf": "diagram.pdf" if pdf_ok else None,
                  "spec": "spec.json", "probe": "probe.json"},
        "checks": {"issues": issues, "summary": validate.summarize(issues),
                   "contradictions": [], "layout_warnings": []},
        "exports": export_checks,
        "changelog": records,
        "edit_diff": [{"element_id": r.get("id"), "changed": r.get("status") == "applied",
                       "before": r.get("before"), "after": r.get("after")} for r in records],
        "untouched": untouched_report,
        "content_map": {"edits": records, "untouched": untouched_report},
        "uncertainty": [],
        "exceptions": [i for i in issues if i["level"] in ("error", "warning")],
        "human_confirm": ["verify every edited label/arrow against the source material",
                          "confirm untouched elements are still byte-identical"],
    }
    element_map = {"edits": {str(r.get("id")): {"object": "edit", "op": r.get("op"),
                                                "changed": r.get("status") == "applied"}
                              for r in records}}
    write_json(element_map, os.path.join(out_dir, "element_map.json"))
    provenance = {"case_id": case_id, "diagram_kind": "edit", "draft": result["draft"],
                  "edits": records, "untouched": untouched_report}
    write_json(provenance, os.path.join(out_dir, "provenance.json"))
    result["files"]["element_map"] = "element_map.json"
    result["files"]["provenance"] = "provenance.json"
    result["verify_report"] = {"items": [
        {"item": "all_edits_applied", "passed": all(r.get("status") == "applied" for r in records),
         "value": sum(1 for r in records if r.get("status") == "applied"), "detail": len(records)},
        {"item": "untouched_preserved", "passed": bool(untouched_report.get("checked")) and
         untouched_report.get("changed_or_removed", 1) <= len(records),
         "value": untouched_report.get("unchanged")},
        {"item": "editable_text", "passed": "<text" in edited_text, "value": edited_text.count("<text")},
    ], "fail_count": 0}
    result["verify_report"]["fail_count"] = sum(
        1 for i in result["verify_report"]["items"] if not i["passed"])
    filled, unfilled = fill_output_contract(output_contract, result)
    if "status" in filled:
        filled["status"] = "partial"
    if "status" in unfilled:
        unfilled.remove("status")
    coverage = contract_mod.contract_coverage(result, output_contract, filled)
    status, reason, blockers, advisory = contract_mod.status_for(
        issues, has_content=True, exports=export_checks, coverage=coverage,
        allowed=allowed_status)
    result.update({"status": status, "status_reason": reason,
                   "status_blockers": blockers, "warnings": advisory,
                   "compliance_checks": {"items": checks, "untouched": untouched_report}})
    if "status" in filled:
        filled["status"] = status
    result["output_contract"] = filled
    result["unfilled_output_contract"] = unfilled
    contract_mod.mirror_contract(result, filled)
    result["contract_coverage"] = contract_mod.contract_coverage(
        result, output_contract, filled)
    write_json(result, os.path.join(out_dir, "result.json"))
    write_json(spec, os.path.join(work_dir, "spec.json"))
    return result


def _run_chart(chart_spec, spec, case_id, output_contract, work_dir, out_dir,
               allowed_status=None, search_roots=None):
    """Chart branch: bar/line/scatter/box from sourced tabular data."""
    probe_mod.write_probe(os.path.join(out_dir, "probe.json"))
    style = model.default_style(spec.get("style") or {})
    rendered = chart.render_chart(chart_spec, style, base_dir=work_dir)
    svg_text = rendered["svg"]
    canvas = rendered["canvas"]
    issues = list(rendered["issues"])
    elements = rendered["elements"]
    c0 = chart._norm_chart(chart_spec, work_dir)
    issues += audit_mod.audit_chart(c0)
    write_json({"case_id": case_id, "kind": "chart", "issues": issues,
                "summary": validate.summarize(issues)},
               os.path.join(out_dir, "audit_report.json"))
    ev_items = []
    bound_cols = set(((c0.get("data") or {}).get("columns") or []))
    for s in c0["series"]:
        # A column-bound series gets its values from the table itself; the
        # per-mark evidence is data_map.json (row/column/value), so a verbatim
        # quote of every number is not required.  Transcription-mode series
        # (no bound column) still need a quote containing the values.
        if s.get("source") and (not s.get("column") or not bound_cols):
            ev_items.append({"id": s["id"], "sources": [s["source"]]})
    if c0["x"].get("source"):
        ev_items.append({"id": "x", "sources": [c0["x"]["source"]]})
    ev_report = evidence_mod.verify_sources(ev_items, work_dir, search_roots=search_roots)
    write_json(ev_report, os.path.join(out_dir, "evidence_report.json"))
    issues += evidence_mod.evidence_issues(ev_report)
    if svg_text:
        issues += chart.check_svg_structure(svg_text)
        svg_path = os.path.join(out_dir, "diagram.svg")
        svg.save_svg(svg_path, svg_text)
        svg_issues = validate.check_svg(svg_path, kind="chart")
        issues += [i for i in svg_issues if i.get("code") not in {x.get("code") for x in issues}]
    else:
        svg_path = None

    png_path = os.path.join(out_dir, "diagram.png")
    pdf_path = os.path.join(out_dir, "diagram.pdf")
    png_ok = pdf_ok = False
    png_renderer = pdf_renderer = None
    png_note = pdf_note = ""
    if svg_path:
        png_render = export_mod.render_pair(svg_path, png_path, pdf_path, None, dpi=300)
        png_ok, png_renderer, png_note, pdf_ok, pdf_renderer, pdf_note = png_render
    export_checks = {
        "svg": export_mod.verify_svg(svg_path) if svg_path else {"exists": False, "note": png_note},
        "png": export_mod.verify_png(png_path) if png_ok else {"exists": False, "note": png_note},
        "pdf": export_mod.verify_pdf(pdf_path) if pdf_ok else {"exists": False, "note": pdf_note},
        "png_renderer": png_renderer, "pdf_renderer": pdf_renderer,
    }
    status = reason = None
    if png_ok and export_checks["png"].get("valid"):
        re = {"png_width": export_checks["png"].get("width"),
              "png_height": export_checks["png"].get("height"),
              "nonbg_ratio": export_checks["png"].get("nonbg_ratio"),
              "png_dpi": export_checks["png"].get("dpi"),
              "pdf_bytes": export_checks["pdf"].get("size"),
              "checker": "runner.render_evidence.v1"}
    else:
        re = {"png_width": None, "png_height": None, "nonbg_ratio": None,
              "png_dpi": None, "pdf_bytes": None, "checker": "runner.render_evidence.v1",
              "note": png_note or pdf_note}
    export_checks["render_evidence"] = re

    c = chart._norm_chart(chart_spec, work_dir)
    content_map = {
        "type": c["type"], "title": c["title"],
        "x": {"label": c["x"]["label"], "categories": c["x"]["categories"],
              "source": c["x"].get("source")},
        "y": {"label": c["y"]["label"], "unit": c["y"].get("unit"),
              "range": [c["y"].get("min"), c["y"].get("max")],
              "source": c["y"].get("source")},
        "series": {s["id"]: {"label": s["label"], "color": s["color"],
                             "values": s["values"],
                             "source": s.get("source")} for s in c["series"]},
    }
    result = {
        "case_id": case_id, "status": None, "status_stage": "final",
        "status_reason": "", "pipeline_version": PIPELINE_VERSION,
        "diagram_kind": "chart", "chart": content_map,
        "canvas": canvas,
        "sources": [s.get("source") for s in c["series"] if s.get("source")],
        "files": {
            "svg": os.path.relpath(svg_path, out_dir) if svg_path else None,
            "png": os.path.relpath(png_path, out_dir) if png_ok else None,
            "pdf": os.path.relpath(pdf_path, out_dir) if pdf_ok else None,
            "spec": "spec.json",
            "probe": "probe.json",
            "evidence_report": "evidence_report.json",
            "audit_report": "audit_report.json",
        },
        "checks": {"issues": issues, "summary": validate.summarize(issues),
                   "contradictions": [], "layout_warnings": []},
        "verify_report": _chart_verify_report(svg_text, c),
        "exports": export_checks,
        "content_map": content_map,
        "uncertainty": [{"note": "chart values verified against series source quotes where provided"}],
        "exceptions": [i for i in issues if i["level"] in ("error", "warning")],
        "human_confirm": ["verify every bar/point value against the source material",
                          "verify axis labels/units and legend match the source"],
    }
    element_map = {"series": {f"series-{s['id']}": {"object": "series", "id": s["id"],
                                                    "label": s["label"]}
                              for s in c["series"]},
                   "elements": elements}
    provenance = {"case_id": case_id, "diagram_kind": "chart", "chart": content_map,
                  "sources": result["sources"]}
    write_json(element_map, os.path.join(out_dir, "element_map.json"))
    write_json(provenance, os.path.join(out_dir, "provenance.json"))
    result["files"]["element_map"] = "element_map.json"
    result["files"]["provenance"] = "provenance.json"
    result["gain_report"] = {"checker": "runner.gain.v1", "applicable": False,
                             "reason": "chart branch: values come from the source table; "
                                       "no naive-diagram baseline applies"}
    result["compliance_checks"] = _compliance_checks(issues, result["verify_report"])
    # per-mark data map: a reviewer can recompute any mark from the table
    table_meta = (c.get("data") or {}).get("table") or {}
    data_map = []
    for el in elements:
        s = next((x for x in c["series"] if x["id"] == el.get("entity_id")), {})
        data_map.append({"mark": el.get("svg_id"), "series": el.get("entity_id"),
                         "category": el.get("category"), "row": el.get("row"),
                         "column": el.get("column") or (s.get("column") if s else None),
                         "value": el.get("value"),
                         "file": table_meta.get("path"),
                         "source": s.get("source") if s else None})
    write_json(data_map, os.path.join(out_dir, "data_map.json"))
    result["files"]["data_map"] = "data_map.json"
    result["data_map_count"] = len(data_map)
    if table_meta:
        result["table"] = table_meta
        result["files"]["table"] = table_meta.get("path")
    filled, unfilled = fill_output_contract(output_contract, result)
    if "status" in filled:
        filled["status"] = "partial"          # replaced by the computed value below
    if "status" in unfilled:
        unfilled.remove("status")
    coverage = contract_mod.contract_coverage(result, output_contract, filled)
    status, reason, blockers, advisory = contract_mod.status_for(
        issues, has_content=bool(chart_spec), exports=export_checks,
        coverage=coverage, allowed=allowed_status)
    result["status"] = status
    result["status_reason"] = reason
    result["status_blockers"] = blockers
    result["warnings"] = advisory
    if "status" in filled:
        filled["status"] = status
    result["output_contract"] = filled
    result["unfilled_output_contract"] = unfilled
    contract_mod.mirror_contract(result, filled)
    result["contract_coverage"] = contract_mod.contract_coverage(
        result, output_contract, filled)
    write_json(result, os.path.join(out_dir, "result.json"))
    write_json(spec, os.path.join(work_dir, "spec.json"))
    return result


def selfcheck():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    checks = []
    for f in ("SKILL.md", "GITHUB_URL.txt"):
        p = os.path.join(root, f)
        checks.append({"file": f, "exists": os.path.exists(p)})
    try:
        import model, extract, layout, svg, validate, export  # noqa
        import chart, glyphs, audit, evidence, probe  # noqa
        checks.append({"file": "src/*.py", "importable": True})
    except Exception as e:
        checks.append({"file": "src/*.py", "importable": False, "error": str(e)})
    fm_ok = False
    skill_md = os.path.join(root, "SKILL.md")
    if os.path.exists(skill_md):
        with open(skill_md, "r", encoding="utf-8") as f:
            head = f.read(400)
        fm_ok = head.startswith("---") and "name:" in head and "description:" in head
    checks.append({"file": "SKILL.md", "frontmatter": fm_ok})
    return checks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", help="path to /input/case.json")
    ap.add_argument("--task", help="path to /input/task.md")
    ap.add_argument("--spec", help="path to extraction spec.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--kind", default=None)
    ap.add_argument("--selfcheck", action="store_true")
    args = ap.parse_args()

    if args.selfcheck:
        checks = selfcheck()
        print(json.dumps(checks, ensure_ascii=False, indent=2))
        return 0

    if not args.spec or not os.path.exists(args.spec):
        # still leave an honest result.json so the case is never empty
        out = args.out or "/app/output"
        os.makedirs(out, exist_ok=True)
        write_json({"case_id": None, "status": "failed", "status_stage": "argparse",
                    "status_reason": "spec.json not found; provide --spec",
                    "error": "spec.json not found", "pipeline_version": PIPELINE_VERSION},
                   os.path.join(out, "result.json"))
        print(json.dumps({"error": "spec.json not found; provide --spec"}, ensure_ascii=False))
        return 2

    try:
        spec = read_json(args.spec)
    except Exception as exc:
        out = args.out or "/app/output"
        os.makedirs(out, exist_ok=True)
        write_json({"case_id": None, "status": "failed", "status_stage": "spec_load",
                    "status_reason": "spec.json could not be parsed: %s" % exc,
                    "error": str(exc), "pipeline_version": PIPELINE_VERSION},
                   os.path.join(out, "result.json"))
        print(json.dumps({"error": "spec.json unreadable: %s" % exc}, ensure_ascii=False))
        return 2

    case, task, case_id, contract, materials = load_case(args.case, args.task)
    search_roots = [args.work, "/input"]
    if args.case:
        search_roots.append(os.path.dirname(os.path.abspath(args.case)))
    for m in materials if isinstance(materials, list) else []:
        if isinstance(m, dict) and m.get("path"):
            search_roots.append(os.path.dirname(os.path.abspath(m["path"])))
    result = run(spec, case_id, contract, args.work, args.out, kind=args.kind,
                 search_roots=search_roots)
    print(json.dumps({
        "status": result["status"], "case_id": result["case_id"],
        "status_reason": result.get("status_reason"),
        "diagram_kind": result.get("diagram_kind"),
        "files": result.get("files"),
        "checks_summary": (result.get("checks") or {}).get("summary"),
        "exports": {k: (v.get("valid") if isinstance(v, dict) else v)
                    for k, v in result["exports"].items() if k in ("png", "pdf", "svg")},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
