"""Orchestrator: source material + extraction -> editable SVG -> PNG/PDF -> result.json.

The reasoning agent produces ``spec.json`` (entities, relations, compartments,
optional layout/style/edits) by reading the real source material; this runner
does everything deterministic after that point and never fabricates scientific
content itself.

Usage:
  python3 runner.py --case /input/case.json --task /input/task.md \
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


def collect_sources(entities, relations):
    seen = set()
    out = []
    for e in entities:
        for s in e.get("sources", []):
            key = json.dumps(s, ensure_ascii=False, sort_keys=True)
            if key not in seen:
                seen.add(key); out.append(s)
    for r in relations:
        for s in r.get("sources", []):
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
        elif "entity" in kl:
            val = result.get("entities")
        elif "relation" in kl or "edge" in kl:
            val = result.get("relations")
        elif "compartment" in kl:
            val = result.get("compartments")
        elif "svg" in kl or "source" in kl or "editable" in kl:
            val = result.get("files", {}).get("svg") or result.get("files")
        elif "png" in kl:
            val = result.get("files", {}).get("png")
        elif "pdf" in kl:
            val = result.get("files", {}).get("pdf")
        elif "status" in kl:
            val = result.get("status")
        elif "change" in kl or "edit" in kl:
            val = result.get("changelog")
        elif "uncertain" in kl:
            val = result.get("uncertainty")
        elif "source" in kl or "evidence" in kl or "provenance" in kl:
            val = result.get("sources")
        filled[key] = val
        if val is None:
            unfilled.append(key)
    return filled, unfilled


def run(spec, case_id, output_contract, work_dir, out_dir, style_extra=None, layout_type=None):
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)

    raw_entities = spec.get("entities", [])
    raw_relations = spec.get("relations", [])
    raw_comps = spec.get("compartments", [])

    entities, e_issues = extract.normalize_entities(raw_entities)
    compartments, c_issues = extract.normalize_compartments(raw_comps)
    relations, r_issues = extract.normalize_relations(raw_relations, entities)
    contradictions = extract.detect_contradictions(relations)
    feedback = extract.find_feedback_loops(relations)

    style = model.default_style(spec.get("style") or {})
    if style_extra:
        style.update(style_extra)
    if layout_type is None:
        layout_type = spec.get("layout_type")

    positions, comp_boxes, canvas, layout_warns = layout.layout_diagram(
        entities, relations, style, layout_type, compartments)
    for e in entities:
        if e["id"] in positions:
            x, y, w, h = positions[e["id"]]
            e["position"] = {"x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "h": round(h, 1)}

    svg_text = svg.generate_svg(entities, relations, positions, canvas, style,
                                compartments=compartments, comp_boxes=comp_boxes)
    svg_path = os.path.join(out_dir, "diagram.svg")
    svg.save_svg(svg_path, svg_text)

    diag = {"entities": entities, "relations": relations, "positions": positions, "canvas": canvas}
    diag_issues = validate.check_diagram(entities, relations, positions, canvas, style, compartments)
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
    edits = spec.get("edits") or []
    if edits:
        edited_svg, changelog = svg.apply_edits(svg_text, edits)
        edited_path = os.path.join(out_dir, "diagram_edited.svg")
        svg.save_svg(edited_path, edited_svg)
        diff = svg.diff_svg(svg_text, edited_svg)

    sources = collect_sources(entities, relations)
    uncertainty = [{"entity": e["id"], "note": e["uncertainty"]}
                   for e in entities if e.get("uncertainty")]
    uncertainty += [{"relation": r["id"], "note": r["uncertainty"]}
                    for r in relations if r.get("uncertainty")]

    all_issues = e_issues + c_issues + r_issues + diag_issues + svg_issues
    errors = [i for i in all_issues if i["level"] == "error"]
    status = "failed" if (not entities and errors) else ("partial" if (all_issues or not entities) else "success")
    if not entities:
        status = "failed"

    result = {
        "case_id": case_id,
        "status": status,
        "workorder": "biological_mechanism_pathway",
        "layout_type": canvas.get("layout_type"),
        "canvas": canvas,
        "entities": entities,
        "relations": relations,
        "compartments": compartments,
        "sources": sources,
        "files": {
            "svg": os.path.relpath(svg_path, out_dir),
            "png": os.path.relpath(png_path, out_dir) if png_ok else None,
            "pdf": os.path.relpath(pdf_path, out_dir) if pdf_ok else None,
            "svg_edited": os.path.relpath(edited_path, out_dir) if edits else None,
            "spec": "spec.json",
        },
        "checks": {"issues": all_issues, "summary": validate.summarize(all_issues),
                   "contradictions": contradictions, "feedback_loops": feedback,
                   "layout_warnings": layout_warns},
        "exports": export_checks,
        "changelog": changelog,
        "diff": diff,
        "uncertainty": uncertainty,
        "human_confirm": [
            "verify every entity category (gene/protein/complex/molecule/cell/process) against the source",
            "verify every arrow direction and sign (activation/inhibition/binding/modification/translocation)",
            "verify compartment placement and any numeric data encoding against the source",
        ],
    }
    filled, unfilled = fill_output_contract(output_contract, result)
    result["output_contract"] = filled
    result["unfilled_output_contract"] = unfilled

    write_json(result, os.path.join(out_dir, "result.json"))
    write_json(spec, os.path.join(work_dir, "spec.json"))
    return result


def selfcheck():
    """Verify the Skill package structure and importability."""
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    checks = []
    for f in ("SKILL.md", "GITHUB_URL.txt"):
        p = os.path.join(root, f)
        checks.append({"file": f, "exists": os.path.exists(p)})
    try:
        import model, extract, layout, svg, validate, export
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
    ap.add_argument("--layout", default=None)
    ap.add_argument("--selfcheck", action="store_true")
    args = ap.parse_args()

    if args.selfcheck:
        checks = selfcheck()
        print(json.dumps(checks, ensure_ascii=False, indent=2))
        return 0 if all(c.get("exists", c.get("importable", True)) for c in checks) else 1

    if not args.spec or not os.path.exists(args.spec):
        print(json.dumps({"error": "spec.json not found; provide --spec"}, ensure_ascii=False))
        return 2

    spec = read_json(args.spec)
    case, task, case_id, contract, materials = load_case(args.case, args.task)
    result = run(spec, case_id, contract, args.work, args.out, layout_type=args.layout)
    print(json.dumps({
        "status": result["status"],
        "case_id": result["case_id"],
        "files": result["files"],
        "checks_summary": result["checks"]["summary"],
        "exports": {k: (v.get("valid") if isinstance(v, dict) else v) for k, v in result["exports"].items() if k in ("png", "pdf", "svg")},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
