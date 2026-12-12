"""Orchestrator: spec.json -> editable SVG -> PNG/PDF -> result.json.

The reasoning agent produces ``spec.json`` (science + sources) by reading the
real material; this runner does everything deterministic after that and never
fabricates scientific content itself.

Usage:
  python3 runner.py --case /input/case.json --task /input/task.md \
      --spec /app/work/spec.json --work /app/work --out /app/output
  python3 runner.py --selfcheck
"""

import argparse
import hashlib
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
    case_id = case.get("case_id") or case.get("id") or \
        (os.path.basename(case_path) if case_path else "case")
    output_contract = case.get("output_contract") or {}
    materials = (case.get("materials") or case.get("inputs") or
                 case.get("files") or case.get("sources") or [])
    return case, task, str(case_id), output_contract, materials


def read_materials(materials, input_dir):
    """Read text materials into a normalized blob for re-anchoring."""
    blob, meta = [], []
    if isinstance(materials, dict):
        materials = [materials]
    if isinstance(materials, str):
        materials = [materials]
    for m in materials or []:
        if isinstance(m, str):
            path, kind = m, "text"
        elif isinstance(m, dict):
            path = m.get("path") or m.get("file") or m.get("name")
            kind = m.get("type", "text")
        else:
            continue
        if not path:
            continue
        full = path if os.path.isabs(path) else os.path.join(input_dir, path)
        if not os.path.exists(full):
            meta.append({"path": path, "readable": False, "reason": "missing"})
            continue
        if str(full).lower().endswith(".pdf"):
            meta.append({"path": path, "readable": False, "reason": "binary pdf (agent parses)"})
            continue
        try:
            with open(full, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
            blob.append(text)
            meta.append({"path": path, "readable": True, "chars": len(text)})
        except OSError as e:
            meta.append({"path": path, "readable": False, "reason": str(e)})
    return "\n".join(blob), meta


def _norm(s):
    s = re.sub(r"\s+", "", str(s))
    for a, b in (("×", "x"), ("−", "-"), ("–", "-"), ("·", "."), ("，", ","),
                 ("。", "."), ("：", ":"), ("（", "("), ("）", ")"), ("％", "%"),
                 ("～", "~"), ("–", "-"),
                 # typographic ligatures + hyphenation + non-breaking space
                 ("ﬁ", "fi"), ("ﬂ", "fl"), ("ﬀ", "ff"), ("ﬃ", "ffi"), ("ﬄ", "ffl"),
                 ("\u00ad", ""), ("\u00a0", " "), ("\u2011", "-")):
        s = s.replace(a, b)
    return s.lower()


def number_check(numbers, material_text):
    norm_mat = _norm(material_text)
    rows = []
    for n in numbers:
        key = _norm(n["value"])
        found = bool(key) and key in norm_mat
        rows.append({"value": n["value"], "where": n["where"],
                     "anchored": found if key else None,
                     "note": "verbatim found in text material" if found else
                             ("empty" if not key else "NOT found in text material (may be in binary PDF/table)")})
    anchored = sum(1 for r in rows if r["anchored"] is True)
    return rows, {"numbers": len(rows), "anchored": anchored,
                  "unanchored": sum(1 for r in rows if r["anchored"] is False),
                  "material_chars": len(material_text)}


def source_check(norm, material_text):
    norm_mat = _norm(material_text)
    rows = []
    def check(item, kind, ident):
        for s in item.get("sources", []):
            q = s.get("quote", "")
            anchored = bool(q) and _norm(q) in norm_mat
            rows.append({"kind": kind, "id": ident, "locator": s.get("locator", ""),
                         "quote": q[:200], "anchored": anchored if q else None})
    check(norm["question"], "question", "question")
    check(norm["method"], "method", "method")
    for i, st in enumerate(norm["method"]["steps"]):
        check(st, "method_step", f"step{i}")
    check(norm["results"], "results", "results")
    for i, f in enumerate(norm["results"]["findings"]):
        check(f, "finding", f"finding{i}")
    check(norm["conclusion"], "conclusion", "conclusion")
    for e in norm["entities"]:
        check(e, "entity", e["id"])
    for r in norm["relations"]:
        check(r, "relation", r["id"])
    anchored = sum(1 for r in rows if r["anchored"] is True)
    total = sum(1 for r in rows if r["anchored"] is not None)
    return rows, {"anchored": anchored, "total_quoted": total}


def fill_output_contract(contract, result):
    """Populate every original output_contract key; echo literals if we cannot map."""
    filled, unfilled = {}, []
    files = result.get("files", {})
    files_list = [v for v in files.values() if v]
    if isinstance(contract, dict):
        items = list(contract.items())
    elif isinstance(contract, list):
        items = [(str(i), v) for i, v in enumerate(contract)]
    elif isinstance(contract, str):
        items = [(contract, contract)]
    else:
        items = []
    for key, original in items:
        kl = str(key).lower()
        val = result.get(key, result.get(kl))
        if val is None and "file" in kl:
            val = files_list
        elif val is None and "svg" in kl:
            val = files.get("svg")
        elif val is None and "png" in kl:
            val = files.get("png")
        elif val is None and "pdf" in kl:
            val = files.get("pdf")
        elif val is None and ("provenance" in kl or "source" in kl or "mapping" in kl):
            val = files.get("provenance")
        elif val is None and ("check" in kl or "preflight" in kl or "verify" in kl):
            val = files.get("preflight")
        elif val is None and "status" in kl:
            val = result.get("status")
        elif val is None and ("entity" in kl):
            val = result.get("entities")
        elif val is None and ("relation" in kl or "edge" in kl):
            val = result.get("relations")
        elif val is None and ("uncertain" in kl):
            val = result.get("uncertainty")
        elif val is None and ("change" in kl or "edit" in kl):
            val = result.get("changelog")
        elif val is None and isinstance(original, (str, bool, int, float)):
            val = original
        filled[key] = val
        if val is None:
            unfilled.append(key)
    return filled, unfilled


def run(norm, case_id, output_contract, work_dir, out_dir, input_dir="/input",
        style_extra=None):
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)

    # safety draft first
    write_json({"case_id": case_id, "status": "partial",
                "note": "safety draft before rendering; replaced by final result",
                "files": {}, "output_contract": {}, "unfilled_output_contract": list(output_contract)},
               os.path.join(out_dir, "result.json"))

    style = model.default_style(norm.get("style"))
    if style_extra:
        style.update(style_extra)
    canvas = model.default_canvas(norm.get("canvas"))

    # structural checks
    struct_issues = extract.check_spec(norm)
    numbers = extract.collect_numbers(norm)

    # provenance + re-anchoring (done before SVG so unanchored numbers are visible)
    material_text, material_meta = read_materials(norm.get("materials"), input_dir)
    src_rows, src_summary = source_check(norm, material_text)
    num_rows, num_summary = number_check(numbers, material_text)
    has_content = bool(norm["question"]["text"] or norm["results"]["findings"] or norm["entities"])
    if has_content and not material_text:
        struct_issues.append({"level": "warning", "code": "material_not_text_extractable",
                              "msg": "no text material readable; sources are agent-verified only (binary/hidden)"})
    # text material present => unanchored quotes/numbers are real problems (downgrade to partial)
    if material_text:
        for r in src_rows:
            if r["anchored"] is False:
                struct_issues.append({"level": "warning", "code": "unanchored_source",
                                      "msg": f"source quote for {r['kind']} '{r['id']}' not verbatim in text material"})
        for r in num_rows:
            if r["anchored"] is False:
                struct_issues.append({"level": "warning", "code": "unanchored_number",
                                      "msg": f"number '{r['value']}' not found in text material ({r['where']})"})
    num_flags = [r["value"] for r in num_rows if r["anchored"] is False]
    spec_hash = hashlib.sha256(
        json.dumps(norm, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]

    scene = layout.layout_abstract(norm, style, canvas)
    scene_issues = validate.check_scene(norm, scene, style)

    svg_text = svg.generate_svg(norm, scene, style, spec_hash=spec_hash, num_flags=num_flags)
    svg_path = os.path.join(out_dir, "graphical_abstract.svg")
    svg.save_svg(svg_path, svg_text)
    svg_issues = validate.check_svg(svg_path, norm)

    # determinism: same spec + style must render byte-identical SVG
    scene2 = layout.layout_abstract(norm, style, canvas)
    svg_text2 = svg.generate_svg(norm, scene2, style, spec_hash=spec_hash, num_flags=num_flags)
    deterministic = svg_text == svg_text2
    if not deterministic:
        svg_issues.append({"level": "error", "code": "non_deterministic_render",
                           "msg": "two renders of the same spec differ"})

    png_path = os.path.join(out_dir, "graphical_abstract.png")
    pdf_path = os.path.join(out_dir, "graphical_abstract.pdf")
    png_ok, png_renderer, png_note = export_mod.render_png(svg_path, png_path, scene, dpi=int(canvas["dpi"]))
    pdf_ok, pdf_renderer, pdf_note = export_mod.render_pdf(svg_path, pdf_path, scene)
    export_checks = {
        "svg": export_mod.verify_svg(svg_path),
        "png": export_mod.verify_png(png_path) if png_ok else {"exists": False, "note": png_note},
        "pdf": export_mod.verify_pdf(pdf_path) if pdf_ok else {"exists": False, "note": pdf_note},
        "png_renderer": png_renderer, "pdf_renderer": pdf_renderer,
    }

    # optional source-preserving edits
    changelog, diff = [], None
    edited_path = None
    if norm.get("edits"):
        edited_svg, changelog = svg.apply_edits(svg_text, norm["edits"])
        edited_path = os.path.join(out_dir, "graphical_abstract_edited.svg")
        svg.save_svg(edited_path, edited_svg)
        diff = svg.diff_svg(svg_text, edited_svg)

    # collect all sources
    sources = []
    seen = set()
    def add_sources(item):
        for s in item.get("sources", []):
            k = json.dumps(s, ensure_ascii=False, sort_keys=True)
            if k not in seen:
                seen.add(k); sources.append(s)
    add_sources(norm["question"]); add_sources(norm["method"]); add_sources(norm["results"])
    add_sources(norm["conclusion"])
    for st in norm["method"]["steps"]:
        add_sources(st)
    for f in norm["results"]["findings"]:
        add_sources(f)
    for e in norm["entities"]:
        add_sources(e)
    for r in norm["relations"]:
        add_sources(r)

    provenance = {
        "case_id": case_id,
        "question": norm["question"],
        "method": norm["method"],
        "results": norm["results"],
        "conclusion": norm["conclusion"],
        "entities": norm["entities"],
        "relations": norm["relations"],
        "sources": sources,
        "numbers": numbers,
        "source_check_summary": src_summary,
        "number_check_summary": num_summary,
        "material_files": material_meta,
        "spec_sha256": spec_hash,
    }

    uncertainty = []
    for e in norm["entities"]:
        if e.get("uncertainty"):
            uncertainty.append({"entity": e["id"], "note": e["uncertainty"]})
    for f in norm["results"]["findings"]:
        if not f.get("sources"):
            uncertainty.append({"finding": f["label"], "note": "no source locator"})

    all_issues = struct_issues + scene_issues + svg_issues + validate.check_palette()
    errors = [i for i in all_issues if i["level"] == "error"]
    warnings = [i for i in all_issues if i["level"] == "warning"]
    if not (norm["question"]["text"] or norm["results"]["findings"] or norm["entities"]):
        status = "failed"
    elif errors or warnings:
        status = "partial"
    else:
        status = "success"

    files = {
        "svg": "graphical_abstract.svg",
        "png": "graphical_abstract.png" if png_ok else None,
        "pdf": "graphical_abstract.pdf" if pdf_ok else None,
        "svg_edited": "graphical_abstract_edited.svg" if edited_path else None,
        "provenance": "provenance.json",
        "preflight": "preflight.json",
        "source_check": "source_check.json",
    }

    result = {
        "case_id": case_id,
        "status": status,
        "title": norm["title"],
        "layout": scene["layout"],
        "canvas": canvas,
        "question": norm["question"],
        "method": norm["method"],
        "results": norm["results"],
        "conclusion": norm["conclusion"],
        "entities": norm["entities"],
        "relations": norm["relations"],
        "sources": sources,
        "numbers": numbers,
        "files": files,
        "checks": {"issues": all_issues, "summary": validate.summarize(all_issues),
                   "scene": scene_issues, "svg": svg_issues, "structure": struct_issues},
        "exports": export_checks,
        "source_check": {"summary": src_summary},
        "number_check": {"summary": num_summary},
        "spec_sha256": spec_hash,
        "changelog": changelog,
        "diff": diff,
        "uncertainty": uncertainty,
        "limits": [i for i in all_issues if i["level"] in ("error", "warning")],
        "human_confirm": [
            "verify every panel wording, entity and relation against the source material",
            "verify numeric values, units, legend and baseline against the source",
            "verify arrow direction and causal vs associational framing",
        ],
    }
    filled, unfilled = fill_output_contract(output_contract, result)
    result["output_contract"] = filled
    result["unfilled_output_contract"] = unfilled

    write_json(provenance, os.path.join(out_dir, "provenance.json"))
    write_json({"case_id": case_id, "status": status, "summary": validate.summarize(all_issues),
                "issues": all_issues, "package": {"files": files},
                "exports": export_checks},
               os.path.join(out_dir, "preflight.json"))
    write_json({"case_id": case_id, "source_rows": src_rows, "summary": src_summary,
                "number_rows": num_rows, "number_summary": num_summary},
               os.path.join(out_dir, "source_check.json"))
    write_json(result, os.path.join(out_dir, "result.json"))
    write_json(norm, os.path.join(work_dir, "spec.json"))
    return result


def selfcheck():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    checks = []
    for f in ("SKILL.md", "GITHUB_URL.txt"):
        checks.append({"file": f, "exists": os.path.exists(os.path.join(root, f))})
    try:
        import model, extract, layout, svg, validate, export  # noqa
        checks.append({"file": "src/*.py", "importable": True})
    except Exception as e:
        checks.append({"file": "src/*.py", "importable": False, "error": str(e)})
    skill_md = os.path.join(root, "SKILL.md")
    fm_ok = False
    if os.path.exists(skill_md):
        with open(skill_md, "r", encoding="utf-8") as f:
            head = f.read(400)
        fm_ok = head.startswith("---") and "name:" in head and "description:" in head
    checks.append({"file": "SKILL.md", "frontmatter": fm_ok})
    return checks


def emergency_result(case_id, output_contract, out_dir, error):
    """Last-resort: always emit a valid result.json even if the pipeline raised."""
    os.makedirs(out_dir, exist_ok=True)
    filled, unfilled = fill_output_contract(output_contract, {"status": "failed"})
    result = {
        "case_id": case_id,
        "status": "failed",
        "error": error[:500],
        "files": {},
        "output_contract": filled,
        "unfilled_output_contract": unfilled,
        "limits": [{"level": "error", "code": "runner_exception", "msg": error[:300]}],
    }
    write_json(result, os.path.join(out_dir, "result.json"))
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case")
    ap.add_argument("--task")
    ap.add_argument("--spec")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--input", default="/input")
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
    norm, issues = extract.normalize_spec(spec)
    norm["_normalize_issues"] = issues
    case, task, case_id, contract, materials = load_case(args.case, args.task)
    norm.setdefault("materials", materials)
    try:
        result = run(norm, case_id, contract, args.work, args.out, args.input)
    except Exception as e:
        result = emergency_result(case_id, contract, args.out, str(e))
        print(json.dumps({"status": result["status"], "case_id": result["case_id"],
                          "error": str(e)}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({
        "status": result["status"], "case_id": result["case_id"],
        "files": result["files"],
        "checks_summary": result["checks"]["summary"],
        "exports": {k: (v.get("valid") if isinstance(v, dict) else v)
                    for k, v in result["exports"].items() if k in ("png", "pdf", "svg")},
        "number_check": result["number_check"]["summary"],
        "source_check": result["source_check"]["summary"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
