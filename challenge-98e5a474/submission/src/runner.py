"""Orchestrator: source material + extraction -> editable SVG -> PNG/PDF -> result.json.

The reasoning agent produces ``spec.json`` (entities, relations, optional
compartments/layout/style) by reading the real source material; this runner does
everything deterministic after that point and never fabricates scientific
content itself.

Usage:
  python3 runner.py --case /input/case.json --task /input/task.md \
      --spec /app/work/spec.json --work /app/work --out /app/output
  python3 runner.py --selfcheck
"""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import model
import extract
import layout
import svg
import validate
import export as export_mod
import figeye
import chart as chart_mod


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(obj, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return path


def _run_cmd(args, timeout=90):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except Exception as e:
        return -1, "", str(e)


def _sha256_file(path):
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return ""


def render_pdf_pages(pdf_path, work_dir, max_pages=8, dpi=150):
    """Rasterize PDF pages to PNG so the agent can actually view source figures."""
    if not shutil.which("pdftoppm"):
        return []
    pages = []
    for n in range(1, max_pages + 1):
        prefix = os.path.join(work_dir, f"source-page-{n}")
        rc, _, _ = _run_cmd(["pdftoppm", "-png", "-r", str(dpi), "-f", str(n), "-l", str(n),
                             "-singlefile", pdf_path, prefix], timeout=90)
        png = prefix + ".png"
        if rc == 0 and os.path.exists(png):
            pages.append({"page": n, "path": png, "sha256": _sha256_file(png)})
        else:
            break
    return pages


def build_probe(src_dir):
    h = hashlib.sha256()
    try:
        for f in sorted(os.listdir(src_dir)):
            if f.endswith(".py"):
                with open(os.path.join(src_dir, f), "rb") as fh:
                    h.update(fh.read())
    except OSError:
        pass
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "code_sha256": h.hexdigest(),
        "tools": {c: bool(shutil.which(c)) for c in
                  ("pdftotext", "pdftoppm", "soffice", "rsvg-convert", "inkscape", "gs")},
    }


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


def _material_paths(materials, input_dir):
    """Yield (original_path, absolute_path) for each material."""
    if isinstance(materials, dict):
        materials = [materials]
    if isinstance(materials, str):
        materials = [materials]
    for m in materials or []:
        if isinstance(m, str):
            path = m
        elif isinstance(m, dict):
            path = m.get("path")
        else:
            continue
        if not path:
            continue
        full = path if os.path.isabs(path) else os.path.join(input_dir, path)
        yield path, full


def read_materials(materials, input_dir):
    """Read material files into a single normalized text blob for re-anchoring.

    ``materials`` may be a list of dicts ({type, path}), a list of paths, or a
    single dict/path. Only text files (txt/md/csv/tsv/json) are read; binary
    PDFs are left to the agent (the runner records that it could not re-anchor
    against them).
    """
    blob = []
    meta = []
    if isinstance(materials, dict):
        materials = [materials]
    if isinstance(materials, str):
        materials = [materials]
    for m in materials or []:
        if isinstance(m, str):
            path, kind = m, "text"
        elif isinstance(m, dict):
            path = m.get("path"); kind = m.get("type", "text")
        else:
            continue
        if not path:
            continue
        full = path if os.path.isabs(path) else os.path.join(input_dir, path)
        if not os.path.exists(full):
            meta.append({"path": path, "readable": False, "reason": "missing"})
            continue
        if str(full).lower().endswith(".pdf"):
            meta.append({"path": path, "readable": False, "reason": "binary pdf (agent handles)"})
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
    s = re.sub(r"[·•∙·]", ".", s)
    s = s.replace("×", "x").replace("−", "-").replace("–", "-")
    return s.lower()


def source_check(entities, relations, material_text):
    """Re-anchor every source quote into the material text (normalized)."""
    norm_mat = _norm(material_text)
    results = []
    def check(item, kind):
        for s in item.get("sources", []):
            q = s.get("quote", "")
            loc = s.get("locator", "")
            anchored = bool(q) and _norm(q) in norm_mat
            results.append({
                "kind": kind, "id": item["id"], "locator": loc, "quote": q[:200],
                "anchored": anchored if q else None,
                "note": "verbatim quote found in material" if anchored else
                        ("empty quote" if not q else "quote NOT found in material (may be paraphrased)"),
            })
    for e in entities:
        check(e, "entity")
    for r in relations:
        check(r, "relation")
    anchored = sum(1 for x in results if x["anchored"] is True)
    total_quoted = sum(1 for x in results if x["anchored"] is not None)
    return results, {"anchored": anchored, "total_quoted": total_quoted,
                     "material_chars": len(material_text)}


def _number_tokens(s):
    return set(re.findall(r"\d+(?:\.\d+)?(?:%|[eE][+-]?\d+)?", str(s)))


def check_numeric_consistency(entities, material_text=""):
    """Every number in a label/attr must also appear somewhere in the material."""
    if not material_text:
        return []
    mat_num = _number_tokens(material_text)
    issues = []
    for e in entities:
        label_num = _number_tokens(e.get("label", ""))
        attr_num = set()
        for v in (e.get("attrs") or {}).values():
            attr_num |= _number_tokens(v)
        for n in sorted(label_num | attr_num):
            if mat_num and n not in mat_num:
                issues.append({"level": "warning", "code": "numeric_not_in_quote",
                               "msg": f"entity {e['id']}: number '{n}' not found in material"})
    return issues


_INHIBIT_WORDS = ("抑制", "阻断", "负调控", "下调", "inhibit", "suppress", "block",
                  "repress", "reduce", "downregulat", "attenuat")
_ACTIVATE_WORDS = ("激活", "促进", "正调控", "上调", "activate", "promote", "enhance",
                   "induce", "stimulate", "upregulat")


def check_relation_wording(relations):
    """Flag a relation whose type contradicts the sign words in its own quote."""
    issues = []
    for r in relations:
        q = " ".join(s.get("quote", "") for s in r.get("sources", [])).lower()
        if r["type"] == "activates" and any(w in q for w in _INHIBIT_WORDS):
            issues.append({"level": "warning", "code": "relation_type_wording_mismatch",
                           "msg": f"relation {r['id']}: type 'activates' but quote contains inhibitory wording"})
        if r["type"] == "inhibits" and any(w in q for w in _ACTIVATE_WORDS):
            issues.append({"level": "warning", "code": "relation_type_wording_mismatch",
                           "msg": f"relation {r['id']}: type 'inhibits' but quote contains activating wording"})
    return issues


def collect_sources(entities, relations):
    seen = set(); out = []
    for e in entities:
        for s in e.get("sources", []):
            k = json.dumps(s, ensure_ascii=False, sort_keys=True)
            if k not in seen:
                seen.add(k); out.append(s)
    for r in relations:
        for s in r.get("sources", []):
            k = json.dumps(s, ensure_ascii=False, sort_keys=True)
            if k not in seen:
                seen.add(k); out.append(s)
    return out


def build_provenance(entities, relations, compartments):
    def rows(items, kind):
        return [{"kind": kind, "id": it["id"], "label": it.get("label"),
                 "type": it.get("type") if "type" in it else None,
                 "sources": it.get("sources", []),
                 "uncertainty": it.get("uncertainty")}
                for it in items]
    return {"entities": rows(entities, "entity"),
            "relations": rows(relations, "relation"),
            "compartments": rows(compartments, "compartment")}


def build_evidence(entities, relations, compartments):
    """Baseline evidence rows: claim + source + quote + element_id."""
    rows = []
    for e in entities:
        for s in e.get("sources", []):
            rows.append({"claim": e.get("label", ""), "source": s.get("locator", ""),
                         "quote": s.get("quote", ""), "element_type": "entity",
                         "element_id": e["id"]})
    for r in relations:
        for s in r.get("sources", []):
            rows.append({"claim": f"{r['source']} --{r['type']}--> {r['target']}",
                         "source": s.get("locator", ""), "quote": s.get("quote", ""),
                         "element_type": "relation", "element_id": r["id"]})
    for c in compartments:
        for s in c.get("sources", []):
            rows.append({"claim": f"compartment {c.get('label', '')}",
                         "source": s.get("locator", ""), "quote": s.get("quote", ""),
                         "element_type": "compartment", "element_id": c["id"]})
    return rows


def build_verification(all_issues, export_checks, eye):
    ver = []
    for i in all_issues:
        res = "fail" if i["level"] == "error" else ("warning" if i["level"] == "warning" else "pass")
        ver.append({"check": i.get("code", "issue"), "result": res, "detail": i.get("msg", "")})
    for k, v in (export_checks or {}).items():
        if k in ("svg", "png", "pdf") and isinstance(v, dict):
            ok = v.get("valid", v.get("exists", False))
            ver.append({"check": f"export_{k}", "result": "pass" if ok else "fail",
                        "detail": str(v.get("note") or v)})
    if eye.get("summary"):
        ver.append({"check": "render_figeye", "result": "pass" if eye["summary"].get("errors", 0) == 0 else "fail",
                    "detail": str(eye["summary"])})
    return ver


def map_case_status(status, entities):
    if status == "failed":
        return "blocked" if not entities else "failed"
    if status == "success":
        return "complete"
    return "incomplete"


def _run_chart(spec, case_id, output_contract, work_dir, out_dir, input_dir="/input"):
    """Data-driven chart case: bar/line/scatter from series[].rows[]. """
    chart_spec = spec.get("chart") or {}
    svg_text = chart_mod.render_chart_svg(chart_spec)
    svg_path = os.path.join(out_dir, "figure.svg")
    svg.save_svg(svg_path, svg_text)
    png_path = os.path.join(out_dir, "figure.png")
    pdf_path = os.path.join(out_dir, "figure.pdf")
    png_ok, png_renderer, png_note = export_mod.render_png(svg_path, png_path, None, dpi=300)
    pdf_ok, pdf_renderer, pdf_note = export_mod.render_pdf(svg_path, pdf_path, None)
    export_checks = {
        "svg": export_mod.verify_svg(svg_path),
        "png": export_mod.verify_png(png_path) if png_ok else {"exists": False, "note": png_note},
        "pdf": export_mod.verify_pdf(pdf_path) if pdf_ok else {"exists": False, "note": pdf_note},
        "png_renderer": png_renderer, "pdf_renderer": pdf_renderer,
    }
    eye = figeye.run_checks(png_path, pdf_path, dpi_min=300) if png_ok and pdf_ok else {
        "issues": [{"level": "unverified", "code": "figeye_skipped", "msg": "render failed; fig-eye skipped"}],
        "summary": {"total": 0, "errors": 0, "warnings": 0, "unverified": 1}}
    data_map = chart_mod.build_data_map(chart_spec)
    evidence = []
    for m in data_map:
        src = m["source"]
        if src:
            evidence.append({"claim": f"{m['series']}: x={m['x']} y={m['y']}",
                             "source": src.get("locator", ""), "quote": src.get("quote", ""),
                             "element_type": "data_mark", "element_id": m["element_id"]})
    # source re-anchoring for data rows
    material_text, material_meta = read_materials(spec.get("materials"), input_dir)
    norm_mat = _norm(material_text)
    src_check_rows, quote_issues = [], []
    for m in data_map:
        src = m.get("source") or {}
        q = src.get("quote", "")
        anchored = bool(q) and _norm(q) in norm_mat
        src_check_rows.append({"kind": "data_mark", "id": m["element_id"], "quote": q[:200],
                               "anchored": anchored if q else None,
                               "note": "verbatim quote found in material" if anchored else
                                       ("empty quote" if not q else "quote NOT found in material")})
        if material_text and anchored is False:
            quote_issues.append({"level": "warning", "code": "quote_not_anchored",
                                 "msg": f"data_mark {m['element_id']}: quote not found verbatim in material"})
        # numeric consistency: every drawn y/err/n must appear in its quote
        mark_nums = (_number_tokens(str(m["y"])) | _number_tokens(str(m.get("error")))
                     | _number_tokens(str(m.get("n"))))
        quote_nums = _number_tokens(q)
        for nn in sorted(mark_nums):
            if quote_nums and nn not in quote_nums:
                quote_issues.append({"level": "warning", "code": "numeric_not_in_quote",
                                     "msg": f"data_mark {m['element_id']}: number '{nn}' not found in quote"})
    src_check_summary = {"anchored": sum(1 for r in src_check_rows if r["anchored"] is True),
                         "total_quoted": sum(1 for r in src_check_rows if r["anchored"] is not None),
                         "material_chars": len(material_text)}
    issues = [i for i in eye["issues"] if i["level"] in ("error", "warning")] + quote_issues
    status = "success" if (png_ok and pdf_ok and not issues) else "partial"
    verification = build_verification(issues, export_checks, eye)
    result = {
        "case_id": case_id, "status": status, "kind": "chart",
        "parse": {"status": "ok", "notes": []},
        "case_status": "complete" if status == "success" else "incomplete",
        "artifact": {"editable_source": "figure.svg",
                     "exports": [x for x in ("figure.png", "figure.pdf") if
                                 (x == "figure.png" and png_ok) or (x == "figure.pdf" and pdf_ok)],
                     "preview": "figure.png" if png_ok else None},
        "chart": chart_spec, "data_map": data_map, "evidence": evidence,
        "verification": verification, "change_log": [], "missing_information": [],
        "uncertainty": [], "files": {"svg": "figure.svg",
                                     "png": "figure.png" if png_ok else None,
                                     "pdf": "figure.pdf" if pdf_ok else None,
                                     "data_map": "data_map.json",
                                     "source_check": "source_check.json"},
        "checks": {"issues": issues, "summary": validate.summarize(issues), "figeye": eye},
        "exports": export_checks,
        "export_attempts": [{"artifact": "png", "renderer": png_renderer, "ok": png_ok},
                            {"artifact": "pdf", "renderer": pdf_renderer, "ok": pdf_ok}],
    }
    filled, unfilled = fill_output_contract(output_contract, result)
    result["output_contract"] = filled
    result["unfilled_output_contract"] = unfilled
    result["contract_compliance"] = [{"key": k, "filled": k not in unfilled, "value": v}
                                     for k, v in filled.items()]
    write_json(data_map, os.path.join(out_dir, "data_map.json"))
    write_json({"case_id": case_id, "rows": src_check_rows, "summary": src_check_summary},
               os.path.join(out_dir, "source_check.json"))
    write_json({"case_id": case_id, "files": material_meta},
               os.path.join(out_dir, "materials.json"))
    write_json(result, os.path.join(out_dir, "result.json"))
    write_json(spec, os.path.join(work_dir, "spec.json"))
    return result


def _contract_value(key, original, result):
    kl = str(key).lower()
    f = result.get("files", {})
    # schema descriptor form ({"type": "string"|"array"}) → fill by key semantics
    if isinstance(original, dict) and "type" in original and not any(
            isinstance(v, (dict, list)) for v in original.values() if v != "type"):
        original = original["type"]
    # object-valued contracts for file collections are filled key-by-key
    if kl in ("files", "exports", "artifacts", "outputs") and isinstance(original, dict):
        return {k: _contract_value(k, v, result) for k, v in original.items()}
    if kl == "status":
        return result.get("status")
    if kl == "case_status":
        return result.get("case_status")
    if kl == "parse":
        return result.get("parse")
    if kl in ("kind", "task", "workorder"):
        return original if isinstance(original, str) else "figure"
    if kl in ("files", "artifacts", "outputs"):
        return [x for x in (f.get("svg"), f.get("png"), f.get("pdf"), "result.json") if x]
    if kl in ("exports",):
        return [x for x in (f.get("png"), f.get("pdf")) if x]
    if kl in ("editable_source", "editable_svg", "editable", "svg"):
        return f.get("svg")
    if kl == "png":
        return f.get("png")
    if kl == "pdf":
        return f.get("pdf")
    if kl in ("evidence",):
        return result.get("evidence")
    if kl in ("verification",):
        return result.get("verification")
    if kl in ("change_log", "modification_log"):
        return result.get("change_log")
    if kl in ("missing_information", "null_reasons"):
        return result.get("missing_information")
    if kl in ("data_map",):
        return result.get("data_map")
    if kl in ("contract_compliance", "compliance_checks"):
        return result.get("contract_compliance")
    if "manifest" in kl or "provenance" in kl or "source_register" in kl:
        return f.get("provenance")
    if "preflight" in kl:
        return f.get("preflight")
    if "uncertain" in kl:
        return result.get("uncertainty")
    if "change" in kl or "edit" in kl:
        return result.get("change_log") or result.get("changelog")
    if kl in result and kl not in ("exports", "checks", "sources", "entities", "relations", "files"):
        return result[kl]
    return None


def fill_output_contract(contract, result):
    filled, unfilled = {}, []
    for key, original in contract.items():
        val = _contract_value(key, original, result)
        filled[key] = val
        if val is None:
            unfilled.append(key)
    return filled, unfilled


def run(spec, case_id, output_contract, work_dir, out_dir, input_dir="/input",
        style_extra=None, layout_type=None):
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)

    # -- early safety draft: honest partial result.json before any heavy step --
    draft = _envelope(case_id, "partial", "incomplete",
                      note="safety draft written before rendering; replaced by final result",
                      unfilled=list(output_contract))
    write_json(draft, os.path.join(out_dir, "result.json"))

    try:
        return _run_pipeline(spec, case_id, output_contract, work_dir, out_dir,
                             input_dir, style_extra, layout_type)
    except Exception as e:  # noqa: BLE001 — the harness must always get a result.json
        failed = _envelope(case_id, "failed", "failed",
                           error=str(e), error_type=type(e).__name__,
                           traceback=traceback.format_exc(limit=8),
                           unfilled=list(output_contract))
        write_json(failed, os.path.join(out_dir, "result.json"))
        return failed


def _envelope(case_id, status, case_status, **extra):
    """Minimal schema-compliant result envelope (also used on failure)."""
    env = {
        "case_id": case_id, "status": status, "case_status": case_status,
        "parse": {"status": "failed" if status == "failed" else "partial", "notes": []},
        "artifact": {"editable_source": None, "exports": [], "preview": None},
        "evidence": [], "verification": [], "change_log": [], "missing_information": [],
        "uncertainty": [], "data_map": [], "visual_review": [],
        "export_attempts": [], "contract_compliance": [], "output_contract": {},
        "unfilled_output_contract": extra.get("unfilled", []),
        "files": {},
    }
    env.update({k: v for k, v in extra.items() if k != "unfilled"})
    return env


def _run_pipeline(spec, case_id, output_contract, work_dir, out_dir, input_dir,
                  style_extra=None, layout_type=None):
    raw_entities = spec.get("entities", [])
    if spec.get("kind") == "chart" or (spec.get("chart") and not raw_entities):
        return _run_chart(spec, case_id, output_contract, work_dir, out_dir, input_dir)
    raw_relations = spec.get("relations", [])
    raw_compartments = spec.get("compartments", [])
    entities, e_issues = extract.normalize_entities(raw_entities)
    relations, r_issues = extract.normalize_relations(raw_relations, entities)
    compartments, c_issues = extract.normalize_compartments(raw_compartments, entities)
    contradictions = extract.detect_contradictions(relations)

    style = model.default_style(spec.get("style") or {})
    if style_extra:
        style.update(style_extra)
    if layout_type is None:
        layout_type = spec.get("layout_type")

    positions, canvas, layout_warns = layout.layout_diagram(entities, relations, style,
                                                            layout_type, compartments)
    for e in entities:
        if e["id"] in positions:
            x, y, w, h = positions[e["id"]]
            e["position"] = {"x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "h": round(h, 1)}

    svg_text = svg.generate_svg(entities, relations, positions, canvas, style,
                                compartments=compartments)
    svg_path = os.path.join(out_dir, "figure.svg")
    svg.save_svg(svg_path, svg_text)

    diag = {"entities": entities, "relations": relations, "compartments": compartments,
            "positions": positions, "canvas": canvas}
    diag_issues = validate.check_diagram(entities, relations, positions, canvas, style)
    svg_issues = validate.check_svg(svg_path)

    # exports at 300 DPI
    png_path = os.path.join(out_dir, "figure.png")
    pdf_path = os.path.join(out_dir, "figure.pdf")
    png_ok, png_renderer, png_note = export_mod.render_png(svg_path, png_path, diag, dpi=300)
    pdf_ok, pdf_renderer, pdf_note = export_mod.render_pdf(svg_path, pdf_path, diag)
    export_checks = {
        "svg": export_mod.verify_svg(svg_path),
        "png": export_mod.verify_png(png_path) if png_ok else {"exists": False, "note": png_note},
        "pdf": export_mod.verify_pdf(pdf_path) if pdf_ok else {"exists": False, "note": pdf_note},
        "png_renderer": png_renderer, "pdf_renderer": pdf_renderer,
    }
    eye = figeye.run_checks(png_path, pdf_path, dpi_min=300) if png_ok and pdf_ok else {
        "issues": [{"level": "unverified", "code": "figeye_skipped", "msg": "render failed; fig-eye skipped"}],
        "summary": {"total": 0, "errors": 0, "warnings": 0, "unverified": 1}}

    # optional source-preserving edits
    changelog, diff = [], None
    edits = spec.get("edits") or []
    edited_path = None
    if edits:
        edited_svg, changelog = svg.apply_edits(svg_text, edits)
        edited_path = os.path.join(out_dir, "figure_edited.svg")
        svg.save_svg(edited_path, edited_svg)
        diff = svg.diff_svg(svg_text, edited_svg)

    # provenance + source re-anchoring
    sources = collect_sources(entities, relations)
    provenance = build_provenance(entities, relations, compartments)
    material_text, material_meta = read_materials(spec.get("materials"), input_dir)
    src_check_rows, src_check_summary = source_check(entities, relations, material_text)
    provenance["source_check_summary"] = src_check_summary
    provenance["material_files"] = material_meta

    # render PDF source pages for visual review (the agent must actually view
    # source figures, not only extract text)
    rendered_pages = {}
    for opath, fpath in _material_paths(spec.get("materials"), input_dir):
        if str(fpath).lower().endswith(".pdf"):
            pages = render_pdf_pages(fpath, work_dir)
            if pages:
                rendered_pages[opath] = pages
    probe = build_probe(os.path.dirname(os.path.abspath(__file__)))
    visual_review = spec.get("visual_review") or []
    # gate: if source figure pages were rendered but the agent has not actually
    # viewed them, the case cannot be 'complete'
    vr_issues = []
    if rendered_pages and not visual_review:
        vr_issues.append({"level": "warning", "code": "visual_review_missing",
                          "msg": f"{len(rendered_pages)} source page(s) rendered but no visual_review recorded"})

    uncertainty = [{"entity": e["id"], "note": e["uncertainty"]}
                   for e in entities if e.get("uncertainty")]
    uncertainty += [{"relation": r["id"], "note": r["uncertainty"]}
                    for r in relations if r.get("uncertainty")]

    # un-anchored source quotes become issues (a claim not verbatim in the
    # material must not pass silently)
    quote_issues = []
    if material_text:
        for x in src_check_rows:
            if x["anchored"] is False:
                quote_issues.append({"level": "warning", "code": "quote_not_anchored",
                                     "msg": f"{x['kind']} {x['id']}: quote not found verbatim in material"})
        if src_check_summary["total_quoted"] and src_check_summary["anchored"] == 0:
            quote_issues.append({"level": "warning", "code": "no_quote_anchored",
                                 "msg": "no source quote re-anchored into material; verify all evidence"})

    all_issues = (e_issues + r_issues + c_issues + diag_issues + svg_issues
                  + eye["issues"] + contradictions_to_issues(contradictions) + quote_issues
                  + check_numeric_consistency(entities, material_text)
                  + check_relation_wording(relations)
                  + vr_issues)
    errors = [i for i in all_issues if i["level"] == "error"]
    if not entities:
        status = "failed"
    elif errors:
        status = "partial"
    elif all_issues:
        status = "partial"
    else:
        status = "success"

    files = {
        "svg": "figure.svg",
        "png": "figure.png" if png_ok else None,
        "pdf": "figure.pdf" if pdf_ok else None,
        "svg_edited": "figure_edited.svg" if edited_path else None,
        "provenance": "provenance.json",
        "preflight": "preflight.json",
        "source_check": "source_check.json",
        "spec": "spec.json",
    }
    # baseline result envelope (parse / case_status / artifact / evidence /
    # verification / change_log / missing_information / uncertainty)
    evidence_rows = build_evidence(entities, relations, compartments)
    verification_rows = build_verification(all_issues, export_checks, eye)
    missing_info = [{"field": i.get("code", ""), "reason": i.get("msg", "")}
                    for i in all_issues if i["level"] == "error"]
    parse_ok = not any(i["level"] == "error" for i in e_issues)
    result = {
        "case_id": case_id,
        "status": status,
        "parse": {"status": "ok" if parse_ok else "partial",
                  "notes": [i["msg"] for i in e_issues]},
        "case_status": map_case_status(status, entities),
        "artifact": {"editable_source": files.get("svg"),
                     "exports": [x for x in (files.get("png"), files.get("pdf")) if x],
                     "preview": files.get("png")},
        "layout_type": canvas.get("layout_type"),
        "canvas": canvas,
        "entities": entities,
        "relations": relations,
        "compartments": compartments,
        "sources": sources,
        "files": files,
        "evidence": evidence_rows,
        "verification": verification_rows,
        "change_log": changelog,
        "missing_information": missing_info,
        "data_map": [],
        "visual_review": visual_review,
        "probe": probe,
        "rendered_source_pages": rendered_pages,
        "checks": {"issues": all_issues, "summary": validate.summarize(all_issues),
                   "contradictions": contradictions, "layout_warnings": layout_warns,
                   "figeye": eye},
        "exports": export_checks,
        "export_attempts": [{"artifact": "png", "renderer": png_renderer, "ok": png_ok},
                            {"artifact": "pdf", "renderer": pdf_renderer, "ok": pdf_ok}],
        "changelog": changelog,
        "diff": diff,
        "uncertainty": uncertainty,
        "limits": [i for i in all_issues if i["level"] in ("error", "warning")],
        "human_confirm": [
            "verify every entity/relation label against the source material",
            "verify arrow directions and hierarchy against the source",
            "verify numeric values and units in labels/attrs",
        ],
    }
    filled, unfilled = fill_output_contract(output_contract, result)
    result["output_contract"] = filled
    result["unfilled_output_contract"] = unfilled
    result["contract_compliance"] = [{"key": k, "filled": k not in unfilled, "value": v}
                                     for k, v in filled.items()]

    # write the supporting JSON files
    write_json(provenance, os.path.join(out_dir, "provenance.json"))
    write_json({"case_id": case_id, "status": status, "summary": validate.summarize(all_issues),
                "issues": all_issues, "figeye": eye,
                "package": {"files": files}},
               os.path.join(out_dir, "preflight.json"))
    write_json({"case_id": case_id, "rows": src_check_rows, "summary": src_check_summary},
               os.path.join(out_dir, "source_check.json"))
    write_json({"case_id": case_id, "files": material_meta, "rendered_pages": rendered_pages},
               os.path.join(out_dir, "materials.json"))
    write_json(probe, os.path.join(out_dir, "probe.json"))
    write_json(result, os.path.join(out_dir, "result.json"))
    write_json(spec, os.path.join(work_dir, "spec.json"))
    return result


def contradictions_to_issues(contradictions):
    return [{"level": "error", "code": "contradiction", "msg": c["msg"]} for c in contradictions]


def selfcheck():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    checks = []
    for f in ("SKILL.md", "GITHUB_URL.txt"):
        checks.append({"file": f, "exists": os.path.exists(os.path.join(root, f))})
    try:
        import model, extract, layout, svg, validate, export, figeye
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", help="path to /input/case.json")
    ap.add_argument("--task", help="path to /input/task.md")
    ap.add_argument("--spec", help="path to extraction spec.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--input", default="/input")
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

    try:
        spec = read_json(args.spec)
    except (ValueError, json.JSONDecodeError) as e:
        print(json.dumps({"error": f"spec.json is not valid JSON: {e}"}, ensure_ascii=False))
        return 2
    if not isinstance(spec, dict):
        print(json.dumps({"error": "spec.json must be a JSON object"}, ensure_ascii=False))
        return 2
    case, task, case_id, contract, materials = load_case(args.case, args.task)
    spec.setdefault("materials", materials)
    result = run(spec, case_id, contract, args.work, args.out, args.input, layout_type=args.layout)
    checks = result.get("checks", {})
    summary = checks.get("summary", {})
    figeye_summary = checks.get("figeye", {}).get("summary", {}) if isinstance(checks.get("figeye"), dict) else {}
    exports = {}
    for k, v in (result.get("exports") or {}).items():
        if k in ("png", "pdf", "svg"):
            exports[k] = v.get("valid") if isinstance(v, dict) else v
    print(json.dumps({
        "status": result.get("status"), "case_id": result.get("case_id"),
        "error": result.get("error"), "files": result.get("files", {}),
        "checks_summary": summary,
        "figeye_summary": figeye_summary,
        "exports": exports,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
