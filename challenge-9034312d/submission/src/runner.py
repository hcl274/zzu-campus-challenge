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
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import model
import extract
import layout
import svg
import validate
import export as export_mod


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(obj, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return path


def normalize_contract(raw):
    """Normalize output_contract to a dict {key: description}.

    The platform may provide it as a dict, as a list of {name, description},
    or as a JSON-schema object with ``properties``.  We keep the original key
    names so every field can be echoed back under its exact contract name."""
    if isinstance(raw, dict):
        if "properties" in raw and isinstance(raw["properties"], dict):
            return {k: (v.get("description") or v.get("type") or "")
                    for k, v in raw["properties"].items()}
        return {k: v for k, v in raw.items() if not str(k).startswith("$")}
    if isinstance(raw, list):
        return {item.get("name", f"field_{i}"): item.get("description", "")
                for i, item in enumerate(raw) if isinstance(item, dict)}
    return {}


def load_case(case_path, task_path):
    case = read_json(case_path) if case_path and os.path.exists(case_path) else {}
    task = ""
    if task_path and os.path.exists(task_path):
        with open(task_path, "r", encoding="utf-8") as f:
            task = f.read()
    case_id = case.get("case_id") or case.get("id") or (os.path.basename(case_path) if case_path else "case")
    output_contract = normalize_contract(case.get("output_contract") or {})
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
        elif "svg" in kl or "source" in kl or "editable" in kl:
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
            val = result.get("files")
        filled[key] = val
        if val is None:
            unfilled.append(key)
    return filled, unfilled


def run(spec, case_id, output_contract, work_dir, out_dir, kind=None, style_extra=None):
    output_contract = normalize_contract(output_contract)
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)

    raw_nodes = spec.get("nodes") or spec.get("entities") or []
    raw_edges = spec.get("edges") or spec.get("relations") or spec.get("connections") or []
    if kind is None:
        kind = spec.get("kind") or spec.get("diagram_kind") or spec.get("diagram_type")

    nodes, n_issues = extract.normalize_nodes(raw_nodes, kind or "route")
    edges, e_issues = extract.normalize_edges(raw_edges, nodes, kind or "route")
    kind = extract.detect_kind(nodes, edges, kind)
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

    svg_text = svg.generate_svg(nodes, edges, positions, anchors, routes, canvas, style, lanes, kind)
    svg_path = os.path.join(out_dir, "diagram.svg")
    svg.save_svg(svg_path, svg_text)

    diag = {"nodes": nodes, "edges": edges, "positions": positions, "routes": routes, "canvas": canvas}
    diag_issues = validate.check_diagram(nodes, edges, positions, canvas, style, kind)
    svg_issues = validate.check_svg(svg_path)

    png_path = os.path.join(out_dir, "diagram.png")
    pdf_path = os.path.join(out_dir, "diagram.pdf")
    png_ok, png_renderer, png_note = export_mod.render_png(svg_path, png_path, diag, dpi=150)
    pdf_ok, pdf_renderer, pdf_note = export_mod.render_pdf(svg_path, pdf_path, diag)
    export_checks = {
        "svg": export_mod.verify_svg(svg_path),
        "png": export_mod.verify_png(png_path) if png_ok else {"exists": False, "note": png_note},
        "pdf": export_mod.verify_pdf(pdf_path) if pdf_ok else {"exists": False, "note": pdf_note},
        "png_renderer": png_renderer, "pdf_renderer": pdf_renderer,
    }

    changelog = []
    diff = None
    edit_issues = []
    edits = spec.get("edits") or []
    if edits:
        edited_svg, changelog = svg.apply_edits(svg_text, edits)
        edited_path = os.path.join(out_dir, "diagram_edited.svg")
        svg.save_svg(edited_path, edited_svg)
        diff = svg.diff_svg(svg_text, edited_svg)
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

    all_issues = n_issues + e_issues + diag_issues + svg_issues + edit_issues
    errors = [i for i in all_issues if i["level"] == "error"]
    if not nodes:
        status, reason = "failed", "no parts/steps could be extracted"
    elif errors:
        status, reason = "partial", f"{len(errors)} error-level check(s) remain"
    elif any(i["level"] == "warning" for i in all_issues):
        status, reason = "partial", "warning-level check(s) present"
    else:
        status, reason = "success", "all checks passed"

    # content map: node id -> label + source locators; edge id -> source->target + type
    content_map = {
        "nodes": {n["id"]: {"label": n["label"], "category": n.get("category"),
                            "qty": n.get("qty", 1),
                            "sources": [s.get("locator") for s in n.get("sources", [])]}
                  for n in nodes},
        "edges": {e["id"]: {"from": e["source"], "to": e["target"], "type": e["type"],
                            "from_port": e.get("from_port"), "to_port": e.get("to_port"),
                            "sources": [s.get("locator") for s in e.get("sources", [])]}
                  for e in edges},
    }

    result = {
        "case_id": case_id,
        "status": status,
        "status_reason": reason,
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
        },
        "checks": {"issues": all_issues, "summary": validate.summarize(all_issues),
                   "contradictions": contradictions, "layout_warnings": layout_warns},
        "exports": export_checks,
        "changelog": changelog,
        "diff": diff,
        "uncertainty": uncertainty,
        "exceptions": [i for i in all_issues if i["level"] in ("error", "warning")],
        "human_confirm": [
            "verify every part/step label against the source material",
            "verify connection directions and port anchoring against the source",
            "verify flow types (material/energy/signal/mechanical) and numeric units",
        ],
    }
    result["content_map"] = content_map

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
    result["output_contract"] = filled
    result["unfilled_output_contract"] = unfilled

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
        print(json.dumps({"error": "spec.json not found; provide --spec"}, ensure_ascii=False))
        return 2

    spec = read_json(args.spec)
    case, task, case_id, contract, materials = load_case(args.case, args.task)
    result = run(spec, case_id, contract, args.work, args.out, kind=args.kind)
    print(json.dumps({
        "status": result["status"], "case_id": result["case_id"],
        "diagram_kind": result["diagram_kind"],
        "files": result["files"],
        "checks_summary": result["checks"]["summary"],
        "exports": {k: (v.get("valid") if isinstance(v, dict) else v)
                    for k, v in result["exports"].items() if k in ("png", "pdf", "svg")},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
