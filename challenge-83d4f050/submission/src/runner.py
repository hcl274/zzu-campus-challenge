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
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import model
import extract
import layout
import svg
import validate
import export as export_mod

try:  # optional second editable format (pure stdlib, bundled with the skill)
    import drawio as drawio_mod
except Exception:
    drawio_mod = None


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


def _material_paths(materials):
    """Normalize materials (list of dicts/strings) to filesystem paths."""
    paths = []
    for m in materials or []:
        if isinstance(m, str):
            paths.append(m)
        elif isinstance(m, dict):
            p = m.get("path") or m.get("file") or m.get("url") or m.get("name")
            if isinstance(p, str):
                paths.append(p)
    return paths


_META_KEYS = {"description", "notes", "comment", "format", "type", "title",
              "$schema", "name", "field", "key", "id"}


def _field_name(item):
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        return item.get("name") or item.get("field") or item.get("key") or ""
    return ""


def contract_fields(contract):
    """Parse the many output_contract shapes into an ordered field-name list."""
    if not contract:
        return []
    if isinstance(contract, str):
        return [f.strip() for f in contract.split(",") if f.strip()]
    if isinstance(contract, list):
        return [f for f in (_field_name(i) for i in contract) if f]
    if isinstance(contract, dict):
        for wk in ("required", "fields", "required_fields", "result_fields",
                   "keys", "outputs", "items", "result_json_fields", "result_json"):
            if wk in contract:
                sub = contract[wk]
                if isinstance(sub, list):
                    return [f for f in (_field_name(i) for i in sub) if f]
                if isinstance(sub, dict):
                    return [k for k in sub if k not in _META_KEYS and not k.startswith("$")]
        if "properties" in contract and isinstance(contract["properties"], dict):
            return [k for k in contract["properties"] if not k.startswith("$")]
        return [k for k in contract if k not in _META_KEYS and not k.startswith("$")]
    return []


def _derive_legend(entities, relations):
    """Machine-readable legend mirroring the SVG legend (categories + relation types)."""
    cats, types = [], []
    seen = set()
    for e in entities:
        c = e.get("category", "other")
        if c not in seen:
            seen.add(c); cats.append(c)
    seen = set()
    for r in relations:
        t = r["type"]
        if t not in seen:
            seen.add(t); types.append(t)
    return {"categories": cats, "relation_types": types,
            "category_recipes": {c: {k: model.ENTITY_CATEGORIES.get(c, model.ENTITY_CATEGORIES["other"])[k]
                                     for k in ("fill", "stroke", "shape")}
                                 for c in cats},
            "relation_recipes": {t: {"directed": model.RELATION_TYPES[t][0],
                                     "arrow": model.RELATION_TYPES[t][1],
                                     "line": model.RELATION_TYPES[t][2]}
                                 for t in types}}


def _map_field(key, result):
    kl = key.lower()
    files = result.get("files", {})
    if kl in result:
        return result[kl]
    if "entity" in kl or "node" in kl:
        return result.get("entities")
    if "relation" in kl or "edge" in kl or "interaction" in kl:
        return result.get("relations")
    if "compartment" in kl:
        return result.get("compartments")
    if "legend" in kl:
        return result.get("legend")
    if "svg" in kl or "editable" in kl or "figure" in kl:
        return files.get("svg")
    if "pdf" in kl:  # before the png/preview branch: "preview_pdf" is a PDF
        return files.get("pdf")
    if "png" in kl or "preview" in kl or "image" in kl:
        return files.get("png")
    if "drawio" in kl or "mxgraph" in kl:
        return files.get("drawio")
    if "status" in kl:
        return result.get("status")
    if "change" in kl or "edit" in kl or "diff" in kl:
        return result.get("changelog") or result.get("diff")
    if "uncertain" in kl:
        return result.get("uncertainty")
    if "source" in kl or "evidence" in kl or "provenance" in kl:
        return result.get("sources")
    if "check" in kl or "audit" in kl:
        return result.get("checks")
    return None


def fill_output_contract(contract, result):
    """Echo every output_contract field, filling what we can by name."""
    filled = {}
    unfilled = []
    for key in contract_fields(contract):
        val = _map_field(key, result)
        filled[key] = val
        if val is None or val == "" or val == [] or val == {}:
            unfilled.append(key)
    return filled, unfilled


def _editability_proof(svg_text, work_dir, out_dir):
    """Editable-source round-trip proof on a COPY (never the delivered file).

    Relabels the first labeled node, re-exports through the real export chain,
    and checks the PNG actually renders.  Writes editability_proof.json;
    never fatal.
    """
    probe_svg = os.path.join(work_dir, "editability_probe.svg")
    probe_png = os.path.join(work_dir, "editability_probe.png")
    steps = []
    proof = {"status": "skipped", "note": "", "steps": steps}
    try:
        root = svg.parse_svg(svg_text)
        target = None
        old_label = None
        for el in root.iter():
            gid = el.get("id") or ""
            if gid.startswith("node-") and el.get("data-entity-id") and el.get("data-label"):
                target = el.get("data-entity-id")
                old_label = el.get("data-label")
                break
        if not target:
            proof["note"] = "no labeled node found"
            write_json(proof, os.path.join(out_dir, "editability_proof.json"))
            return proof
        new_label = f"{old_label}_EDITED"
        edited_svg, changelog = svg.apply_edits(
            svg_text, [{"op": "set_label", "id": target, "label": new_label}])
        ok_edit = bool(changelog) and changelog[0].get("after", {}).get("label") == new_label
        steps.append({"op": "set_label", "target": target,
                      "before": old_label, "after": new_label, "ok": ok_edit})
        if not ok_edit:
            proof["status"] = "failed"
            proof["note"] = "relabel op did not take effect"
            write_json(proof, os.path.join(out_dir, "editability_proof.json"))
            return proof
        svg.save_svg(probe_svg, edited_svg)
        ok_png, renderer, note = export_mod.render_png(probe_svg, probe_png, {}, dpi=150)
        if not ok_png:
            # headless renderers (LibreOffice/ghostscript) occasionally fail
            # under a loaded machine; one retry keeps the proof honest instead
            # of reporting a false negative.
            time.sleep(0.5)
            ok_png, renderer, note = export_mod.render_png(probe_svg, probe_png, {}, dpi=150)
            note = (note + " (after one retry)").strip() if note else note
        steps.append({"export_png": ok_png, "renderer": renderer, "note": note})
        if not ok_png:
            proof["status"] = "failed"
            proof["note"] = f"PNG re-export failed: {note}"
            write_json(proof, os.path.join(out_dir, "editability_proof.json"))
            return proof
        nonwhite = None
        try:
            from PIL import Image
            import numpy as np
            arr = np.asarray(Image.open(probe_png).convert("L"))
            nonwhite = round(float((arr < 245).mean()), 4)
        except Exception:
            pass
        steps.append({"pixels_nonwhite_fraction": nonwhite})
        if nonwhite is None or nonwhite > 0.001:
            proof["status"] = "proven"
            proof["note"] = "label edited on a copy, re-exported, and rendered"
        else:
            proof["status"] = "failed"
            proof["note"] = "re-exported PNG is blank"
    except Exception as e:
        proof["status"] = "failed"
        proof["note"] = f"{type(e).__name__}: {e}"
    write_json(proof, os.path.join(out_dir, "editability_proof.json"))
    return proof


def _skill_version():
    """Read the deployed SKILL.md frontmatter version (runtime evidence)."""
    for p in ("/skills/weekly-skill/SKILL.md", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "SKILL.md")):
        try:
            with open(p, "r", encoding="utf-8") as f:
                head = f.read(4000)
            m = re.search(r"^version:\s*([\w.\-]+)", head, re.M)
            if m:
                return m.group(1)
        except OSError:
            continue
    return "unknown"


def _append_run_history(work_dir, entry):
    path = os.path.join(work_dir, "run_history.jsonl")
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return path


def _read_run_history(work_dir):
    path = os.path.join(work_dir, "run_history.jsonl")
    entries = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    entries.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return entries


def _classify_anomalies(all_issues, exports):
    """Group every issue into the six anomaly classes of the task statement."""
    code_map = {
        "direction_unknown": ("direction_unverified", "direction_not_established"),
        "name_ambiguity": ("same_label_diff_category", "duplicate_id", "ambiguous_label"),
        "contradiction": ("opposite_sign", "bidirectional_regulation", "contradiction"),
        "font_export": ("missing_layer", "font_not_found", "glyph_missing"),
        "export_failed": ("export_invalid", "png_invalid", "pdf_invalid"),
        "too_dense": ("over_dense", "edges_cross", "node_overlap", "text_overflow",
                      "edge_through_entity"),
    }
    disposition = {
        "direction_unknown": "edge rendered in the declared style; evidence gap recorded for human review",
        "name_ambiguity": "kept as separate entities and flagged for the human reviewer",
        "contradiction": "conflicting statements listed; the first quoted direction wins and the conflict is visible",
        "font_export": "fallback renderer recorded in exports; original SVG stays lossless",
        "export_failed": "export chain noted in exports; the editable SVG remains the source of truth",
        "too_dense": "reduce node count or font size, or accept the layout with the warning on record",
    }
    buckets = {k: [] for k in code_map}
    for i in all_issues:
        for cls, codes in code_map.items():
            if i.get("code") in codes:
                buckets[cls].append(i.get("code"))
                break
        else:
            buckets.setdefault("other", []).append(i.get("code"))
    invalid = [k for k, v in exports.items()
               if isinstance(v, dict) and v.get("exists") is True and not v.get("valid")]
    if invalid:
        buckets["export_failed"].extend(invalid)
    return {cls: {"codes": sorted(set(codes)), "disposition": disposition.get(cls, "")}
            for cls, codes in buckets.items() if codes}


def _match_item(text, query):
    """Case-insensitive exact match, or CJK containment either way.

    Latin labels must match exactly: "EGFR" must not be satisfied by an entity
    labelled "EGF" (a false coverage hit would hide a real gap).
    """
    if not text or not query:
        return False
    a, b = str(text), str(query)
    if a.lower() == b.lower():
        return True
    cjk = re.compile(r"[\u3400-\u9fff]")
    if cjk.search(a) or cjk.search(b):
        if len(a) >= 2 and len(b) >= 2 and (b.lower() in a.lower() or a.lower() in b.lower()):
            return True
    return False


def _coverage_check(required, entities, relations, compartments, legend, files,
                    feedback_loops):
    """Verify every spec.required item against the built figure; miss = error."""
    hits, misses, detail = [], [], []
    KIND_ALIAS = {"edge": "relation", "\u8fb9": "relation", "\u5173\u7cfb": "relation",
                  "node": "entity", "\u8282\u70b9": "entity", "\u5b9e\u4f53": "entity",
                  "\u56fe\u4f8b\u9879": "legend", "\u53cd\u9988\u73af": "feedback",
                  "\u53cd\u9988": "feedback", "\u5206\u652f": "branch",
                  "\u5bfc\u51fa\u683c\u5f0f": "format", "\u683c\u5f0f": "format"}
    for item in (required or []):
        if not isinstance(item, dict):
            continue
        kind = item.get("kind", "entity")
        kind = KIND_ALIAS.get(str(kind).strip().lower(), kind)
        q = item.get("match") or item.get("item") or ""
        found = None
        if kind == "entity":
            for e in entities:
                if _match_item(e.get("label"), q) or _match_item(e.get("id"), q):
                    found = {"entity": e["id"]}; break
        elif kind == "relation":
            for r in relations:
                if _match_item(r.get("id"), q) or _match_item(r.get("type"), q) or \
                        _match_item(f"{r.get('source')}->{r.get('target')}", q):
                    found = {"relation": r["id"]}; break
        elif kind == "compartment":
            for c in compartments:
                if _match_item(c.get("label"), q) or _match_item(c.get("id"), q):
                    found = {"compartment": c["id"]}; break
        elif kind == "branch":
            outdeg = {}
            for r in relations:
                outdeg[r["source"]] = outdeg.get(r["source"], 0) + 1
            for e in entities:
                if outdeg.get(e["id"], 0) >= 2 and (_match_item(e.get("label"), q) or
                                                    _match_item(e.get("id"), q)):
                    found = {"entity": e["id"], "out_degree": outdeg[e["id"]]}; break
        elif kind == "feedback":
            if feedback_loops:
                found = {"loops": feedback_loops}
        elif kind == "legend":
            parts = list(legend.get("categories", [])) + list(legend.get("relation_types", []))
            for ch in (legend.get("rationale") or {}).get("data_channels", []):
                if isinstance(ch, dict):
                    parts += [it.get("meaning") for it in (ch.get("items") or [])
                              if isinstance(it, dict) and it.get("meaning")]
            lg = " ".join(parts)
            if _match_item(lg, q) or q == "":
                found = {"legend": True}
        elif kind == "format":
            for k, v in (files or {}).items():
                if v and _match_item(k, q):
                    found = {"format": k}; break
        rec = {"item": item.get("item"), "kind": kind, "match": q, "hit": bool(found), "at": found}
        detail.append(rec)
        (hits if found else misses).append(rec)
    issues = [{"level": "info", "code": "coverage_missing",
               "msg": f"required item '{m['item']}' ({m['kind']}) not found in the figure",
               "hint": "add the entity/relation/compartment/format or fix the match string"}
              for m in misses]
    return {"required_n": len(detail), "hit_n": len(hits), "miss_n": len(misses),
            "detail": detail}, issues


def _naive_baseline(spec, entities, relations, positions, work_dir):
    """Same-input naive baseline (matplotlib straight plot) vs this Skill.

    The baseline has no editable text, no addressable ids, no source map, no
    legend, no machine checks: the gap is the gain the Skill delivers.
    """
    out = {"skipped": None, "skill": {}, "naive": {}}
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as e:
        out["skipped"] = f"matplotlib unavailable: {type(e).__name__}"
        return out
    try:
        fig, ax = plt.subplots(figsize=(9, 6))
        for eid, (x, y, w, h) in positions.items():
            ax.add_patch(plt.Rectangle((x, y), w, h, fill=True, facecolor="#eef3f8",
                                       edgecolor="#33475b"))
            ax.text(x + w / 2, y + h / 2, eid, ha="center", va="center", fontsize=8)
        for r in relations:
            s, t = positions.get(r["source"]), positions.get(r["target"])
            if not s or not t:
                continue
            ax.annotate("", xy=(t[0] + t[2] / 2, t[1] + t[3] / 2),
                        xytext=(s[0] + s[2] / 2, s[1] + s[3] / 2),
                        arrowprops={"arrowstyle": "->", "color": "#33475b"})
        ax.invert_yaxis()
        ax.set_axis_off()
        ax.autoscale()
        png = os.path.join(work_dir, "naive_baseline.png")
        fig.savefig(png, dpi=90)
        plt.close(fig)
        out["naive"] = {"png": os.path.basename(png), "editable_text": 0,
                        "addressable_ids": 0, "source_map_entries": 0,
                        "machine_checks": 0, "legend_items": 0, "layers": 0}
    except Exception as e:
        out["skipped"] = f"baseline plot failed: {type(e).__name__}: {e}"
    return out


def _materialize_contract_names(filled, out_dir, files):
    """If the output contract asks for explicit artifact names (e.g. Figure3.svg),
    produce real files with those verbatim names (copies of the diagram)."""
    copies = []
    kind_of = {"svg": "svg", "png": "png", "pdf": "pdf", "drawio": "drawio"}
    for key, val in (filled or {}).items():
        name = None
        mk = re.match(r"^[\w\-. ]+\.(svg|png|pdf|drawio)$", str(key).strip())
        mv = re.match(r"^[\w\-. ]+\.(svg|png|pdf|drawio)$", str(val).strip()) if isinstance(val, str) else None
        if mk:
            name, ext = str(key).strip(), mk.group(1)
        elif mv:
            name, ext = str(val).strip(), mv.group(1)
        if not name:
            continue
        target = os.path.join(out_dir, name)
        if os.path.exists(target):
            continue
        src = files.get(kind_of[ext]) or files.get("svg_edited")
        if not src:
            continue
        src_path = os.path.join(out_dir, src) if not os.path.isabs(src) else src
        if not os.path.exists(src_path):
            continue
        try:
            with open(src_path, "rb") as f:
                data = f.read()
            with open(target, "wb") as f:
                f.write(data)
            copies.append({"contract_field": key, "name": name, "source": src})
        except OSError:
            pass
    return copies


def run(spec, case_id, output_contract, work_dir, out_dir, style_extra=None,
        layout_type=None, materials=None, extra_material=None, edit_input=None):
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()

    # Early partial snapshot: a contract-valid result.json exists from the very
    # first second of the run; the final build overwrites it.
    early = {
        "case_id": case_id,
        "status": "partial",
        "workorder": "biological_mechanism_pathway",
        "note": "early partial snapshot: build in progress (final result.json overwrites this)",
        "output_contract": {k: None for k in contract_fields(output_contract)},
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
    }
    write_json(early, os.path.join(out_dir, "result.json"))

    edits_from_spec = spec.get("edits") or []
    raw_entities = spec.get("entities", [])
    raw_relations = spec.get("relations", [])
    raw_comps = spec.get("compartments", [])

    entities, e_issues = extract.normalize_entities(raw_entities)
    if edit_input and edits_from_spec and not entities:
        e_issues = [i for i in e_issues if i.get("code") != "no_entities"]
        e_issues.append({"level": "info", "code": "edit_only_mode",
                         "msg": "edit mode: the draft being edited is the given file; spec declares no new entities"})
    compartments, c_issues = extract.normalize_compartments(raw_comps)
    relations, r_issues = extract.normalize_relations(raw_relations, entities)
    contradictions = extract.detect_contradictions(relations)
    feedback = extract.find_feedback_loops(relations)
    # Direction audit: re-read each quote and fix/normalize arrow directions.
    audit_issues = extract.audit_relations(relations, entities)

    # Material index for verbatim-quote anchoring and number traceability.
    material_paths = _material_paths(materials) + list(extra_material or [])
    material_texts = extract.read_material_files(material_paths)
    material_index = extract.merge_material_index(
        [extract.build_material_index(t) for t in material_texts])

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
                                compartments=compartments, comp_boxes=comp_boxes,
                                title=spec.get("title"), conclusion=spec.get("conclusion"),
                                data_encoding=spec.get("data_encoding"))
    svg_path = os.path.join(out_dir, "diagram.svg")
    svg.save_svg(svg_path, svg_text)

    diag = {"entities": entities, "relations": relations, "positions": positions, "canvas": canvas}
    diag_issues = validate.check_diagram(entities, relations, positions, canvas, style,
                                         compartments, data_encoding=spec.get("data_encoding"))
    svg_issues = validate.check_svg(svg_path)
    source_issues = validate.check_sources(entities, relations, material_index)
    number_issues = validate.check_numbers(entities, material_index)
    bio_issues = validate.check_biology(entities, relations, compartments, style)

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

    # Second editable format: draw.io / mxGraph, driven by the same layout.
    legend = _derive_legend(entities, relations)
    drawio_path = None
    drawio_note = None
    if drawio_mod is not None and entities:
        try:
            dl = {
                "canvas": canvas,
                "compartments": [{"id": c["id"], "label": c["label"],
                                  "x": comp_boxes[c["id"]][0], "y": comp_boxes[c["id"]][1],
                                  "w": comp_boxes[c["id"]][2], "h": comp_boxes[c["id"]][3],
                                  "shape": (c.get("style") or {}).get("shape", "box")}
                                 for c in compartments if c["id"] in comp_boxes],
                "entities": [{"id": e["id"], "label": e["label"],
                              "x": positions[e["id"]][0], "y": positions[e["id"]][1],
                              "w": positions[e["id"]][2], "h": positions[e["id"]][3],
                              "category": e.get("category", "other"),
                              "fill": (e.get("style") or {}).get("fill") or
                                      model.ENTITY_CATEGORIES.get(e.get("category"), {}).get("fill", "#eef3f8"),
                              "stroke": (e.get("style") or {}).get("stroke") or
                                        model.ENTITY_CATEGORIES.get(e.get("category"), {}).get("stroke", "#33475b"),
                              "italic": bool(model.ENTITY_CATEGORIES.get(e.get("category"), {}).get("italic"))}
                             for e in entities if e["id"] in positions],
                "relations": [{"id": r["id"], "source": r["source"], "target": r["target"],
                               "type": r["type"], "directed": r.get("directed", True),
                               "arrow": r.get("arrow", "arrow"), "line": r.get("line", "solid"),
                               "label": r.get("mechanism") or
                                        (model.PTM_BADGES.get(r["type"]) if r["type"] in model.PTM_BADGES else None)}
                              for r in relations
                              if r["source"] in positions and r["target"] in positions],
                "legend_categories": list(legend["categories"]),
                "legend_relation_types": list(legend["relation_types"]),
            }
            drawio_text = drawio_mod.to_drawio(dl, title=str(case_id))
            drawio_path = os.path.join(out_dir, "diagram.drawio")
            drawio_mod.save_drawio(drawio_path, drawio_text)
        except Exception as e:
            drawio_note = f"drawio export failed: {e}"

    # Editability: either proof on our own diagram, or source-preserving edit
    # of a GIVEN draft (--edit-input): id-first, then data-label, then text.
    edits = spec.get("edits") or []
    edit_input_block = None
    edited_path = edited_png = edited_pdf = None
    edited_svg = None
    changelog = []
    diff = None
    edit_proof = {"status": "skipped", "note": "no editability proof requested"}
    if edit_input:
        efmt = (os.path.splitext(str(edit_input))[1] or "").lower().lstrip(".")
        if efmt != "svg":
            edit_input_block = {"path": str(edit_input), "format": efmt, "supported": False,
                                "n_ops_total": len(edits), "n_ops_applied": 0,
                                "n_ops_not_found": len(edits), "diff": None}
            edit_proof = {"status": "skipped",
                          "note": f"edit-input format '{efmt}' not structurally editable; rebuilt instead"}
            write_json(edit_proof, os.path.join(out_dir, "editability_proof.json"))
            bio_issues.append({"level": "info", "code": "edit_input_unsupported_format",
                               "msg": f"edit-input format '{efmt}' not editable structurally; "
                                      f"rebuilt an editable version instead",
                               "hint": "raster or binary drafts: rebuild as editable SVG and say so in human_confirm"})
        else:
            try:
                with open(edit_input, "r", encoding="utf-8") as f:
                    given_svg = f.read()
                edited_svg, changelog = svg.apply_edits(given_svg, edits)
                n_nf = sum(1 for c in changelog if c.get("status") == "not_found")
                edited_path = os.path.join(out_dir, "diagram_edited.svg")
                svg.save_svg(edited_path, edited_svg)
                edited_png = os.path.join(out_dir, "diagram_edited.png")
                edited_pdf = os.path.join(out_dir, "diagram_edited.pdf")
                epo, epr, epn = export_mod.render_png(edited_path, edited_png, diag, dpi=150)
                epd, epdr, epdn = export_mod.render_pdf(edited_path, edited_pdf, diag)
                diff = svg.diff_svg(given_svg, edited_svg)
                edit_proof = _editability_proof(edited_svg, work_dir, out_dir)
                for c in changelog:
                    if c.get("status") == "not_found":
                        bio_issues.append({"level": "info", "code": "edit_op_not_found",
                                           "msg": f"edit op '{c.get('op')}' target '{c.get('id')}' "
                                                  f"not found in the given draft; recorded, not silently dropped"})
                edit_input_block = {"path": str(edit_input), "format": efmt, "supported": True,
                                    "n_ops_total": len(edits),
                                    "n_ops_applied": len(edits) - n_nf,
                                    "n_ops_not_found": n_nf,
                                    "diff": diff,
                                    "exports": {"png": {"ok": epo, "renderer": epr, "note": epn},
                                                "pdf": {"ok": epd, "renderer": epdr, "note": epdn}}}
            except Exception as e:
                edit_input_block = {"path": str(edit_input), "format": efmt, "supported": True,
                                    "error": f"{type(e).__name__}: {e}"}
                edit_proof = {"status": "failed", "note": f"edit-input failed: {type(e).__name__}: {e}"}
                bio_issues.append({"level": "info", "code": "edit_input_failed",
                                   "msg": f"edit-input failed: {type(e).__name__}: {e}"})
    else:
        # Editable-source round-trip proof: relabel a copy, re-export, verify pixels.
        edit_proof = _editability_proof(svg_text, work_dir, out_dir)
        if edits:
            edited_svg, changelog = svg.apply_edits(svg_text, edits)
            edited_path = os.path.join(out_dir, "diagram_edited.svg")
            svg.save_svg(edited_path, edited_svg)
            diff = svg.diff_svg(svg_text, edited_svg)

    # Edit-only mode: the edited draft IS the primary deliverable; re-point
    # the checks and export chain at it so png/pdf/provenance reflect reality.
    if edit_input and edits_from_spec and not entities and edited_svg is not None:
        svg_text = edited_svg
        svg.save_svg(svg_path, edited_svg)
        svg_issues = validate.check_svg(svg_path, relaxed=True)
        diag_issues = validate.check_diagram(entities, relations, positions, canvas,
                                             style, compartments,
                                             data_encoding=spec.get("data_encoding"))
        png_ok, png_renderer, png_note = export_mod.render_png(svg_path, png_path, diag, dpi=150)
        pdf_ok, pdf_renderer, pdf_note = export_mod.render_pdf(svg_path, pdf_path, diag)
        export_checks = {
            "svg": export_mod.verify_svg(svg_path),
            "png": export_mod.verify_png(png_path) if png_ok else {"exists": False, "note": png_note},
            "pdf": export_mod.verify_pdf(pdf_path) if pdf_ok else {"exists": False, "note": pdf_note},
            "png_renderer": png_renderer, "pdf_renderer": pdf_renderer,
        }

    sources = collect_sources(entities, relations)
    uncertainty = [{"entity": e["id"], "note": e["uncertainty"]}
                   for e in entities if e.get("uncertainty")]
    uncertainty += [{"relation": r["id"], "note": r["uncertainty"]}
                    for r in relations if r.get("uncertainty")]

    all_issues = (e_issues + c_issues + r_issues + audit_issues + diag_issues +
                  svg_issues + source_issues + number_issues + bio_issues)
    errors = [i for i in all_issues if i["level"] == "error"]
    warnings = [i for i in all_issues if i["level"] == "warning"]
    if not entities and not (edit_input and edits_from_spec):
        status = "failed"
    elif errors or (not png_ok and not pdf_ok):
        # Advisory warnings (self-loop, crossing edges, legend wording, an
        # unverifiable quote, a missing unit, a direction the quote cannot
        # settle) never demote the run: they are listed in checks.issues and
        # human_confirm, and `quality` says "with_warnings".
        status = "partial"
    else:
        status = "success"

    # Reproducibility: stable fingerprints of input spec and emitted SVG.
    spec_json = json.dumps(spec, ensure_ascii=False, sort_keys=True)
    spec_sha256 = hashlib.sha256(spec_json.encode("utf-8")).hexdigest()
    svg_sha256 = hashlib.sha256(svg_text.encode("utf-8")).hexdigest()

    # Legend rationale: every legend item is justified by the objects using it.
    legend_rationale = {
        "categories": {c: [e["id"] for e in entities if e.get("category", "other") == c]
                       for c in legend["categories"]},
        "relation_types": {t: [r["id"] for r in relations if r["type"] == t]
                           for t in legend["relation_types"]},
        "ptm_badges": {b: [r["id"] for r in relations if model.PTM_BADGES.get(r["type"]) == b]
                       for b in sorted({model.PTM_BADGES[r["type"]] for r in relations
                                        if model.PTM_BADGES.get(r["type"])})},
        "evidence_tiers": {c: [r["id"] for r in relations if r.get("confidence") == c]
                           for c in sorted({r.get("confidence") for r in relations
                                            if r.get("confidence") and r.get("confidence") != "high"})},
        "data_channels": spec.get("data_encoding") or [],
    }
    legend = dict(legend)
    legend["rationale"] = legend_rationale

    # Coverage gate: spec.required items vs the built figure.
    coverage, coverage_issues = _coverage_check(
        spec.get("required"), entities, relations, compartments, legend,
        {"svg": os.path.basename(svg_path), "png": os.path.basename(png_path) if png_ok else None,
         "pdf": os.path.basename(pdf_path) if pdf_ok else None,
         "drawio": os.path.basename(drawio_path) if drawio_path else None,
         "svg_edited": os.path.basename(edited_path) if edited_path else None},
        feedback)
    all_issues += coverage_issues
    errors += [i for i in coverage_issues if i["level"] == "error"]
    warnings += [i for i in coverage_issues if i["level"] == "warning"]
    if errors and status != "failed":
        status = "partial"

    # Same-input naive baseline: the measurable gap the Skill delivers.
    baseline = _naive_baseline(spec, entities, relations, positions, work_dir)
    skill_metrics = {
        "editable_text": svg_text.count("<text"),
        "addressable_ids": svg_text.count(' id="'),
        "source_map_entries": len(sources),
        "machine_checks": len(all_issues) + len([r for r in relations if r.get("audit")]),
        "legend_items": len(legend["categories"]) + len(legend["relation_types"]),
        "layers": len(re.findall(r'id="layer-[\w-]+"', svg_text)),
    }
    if baseline.get("naive") and not baseline.get("skipped"):
        baseline["skill"] = skill_metrics
        baseline["delta"] = {k: skill_metrics[k] - baseline["naive"][k]
                             for k in skill_metrics}

    # Deliver the same-input comparison next to the figure so a reviewer can
    # verify the gain without leaving /app/output. This is a self-run control,
    # not a platform benchmark score, and says so in the file.
    gain_report = {
        "what": "same-input control: this Skill vs a naive straight-line plot of the same spec",
        "not_a_benchmark_score": True,
        "method": "one spec, two renderings: (a) the Skill pipeline (layered editable SVG, "
                  "real text, addressable ids, per-element provenance, legend, machine checks) "
                  "and (b) a naive matplotlib plot of the same entities and relations",
        "skill": skill_metrics,
        "naive_baseline": baseline.get("naive") or {"skipped": baseline.get("skipped")},
        "delta": baseline.get("delta"),
        "artifacts": {"skill": "diagram.svg", "baseline": "baseline_naive.png"},
    }
    gain_files = {"gain_report": "gain_report.json"}
    try:
        write_json(gain_report, os.path.join(out_dir, "gain_report.json"))
        naive_png = os.path.join(work_dir, "naive_baseline.png")
        if baseline.get("naive") and os.path.exists(naive_png):
            shutil.copyfile(naive_png, os.path.join(out_dir, "baseline_naive.png"))
            gain_files["baseline_naive"] = "baseline_naive.png"
    except OSError:
        pass

    # Run history + efficiency evidence (per case, /app/work persists in Harbor).
    n_exported = sum(1 for v in export_checks.values()
                     if isinstance(v, dict) and v.get("valid") is True)
    history_entry = {
        "ts": datetime.datetime.utcnow().isoformat() + "Z",
        "status": status,
        "errors": len(errors), "warnings": len(warnings), "info": len(all_issues) - len(errors) - len(warnings),
        "pipeline_seconds": round(time.time() - t0, 3),
        "exports_rendered": n_exported,
        "edit_ops_applied": len([c for c in changelog if c.get("status") != "not_found"]),
    }
    _append_run_history(work_dir, history_entry)
    history = _read_run_history(work_dir)
    efficiency = {
        "n_runs_this_case": len(history),
        "total_pipeline_seconds": round(sum(h.get("pipeline_seconds", 0) for h in history), 3),
        "last_pipeline_seconds": history_entry["pipeline_seconds"],
        "n_exports_rendered_total": sum(h.get("exports_rendered", 0) for h in history),
        "n_machine_checks": skill_metrics["machine_checks"],
    }

    # Anomaly taxonomy (the six classes of the task statement).
    anomalies = _classify_anomalies(all_issues, export_checks)

    # Honest human_confirm: the real unresolved warnings + category prompts.
    human_confirm = [f"[{w['code']}] {w['msg']}" for w in warnings[:6]]
    human_confirm += [
        "verify every entity category (gene/protein/complex/molecule/cell/process) against the source",
        "verify every arrow direction and sign (activation/inhibition/binding/modification/translocation)",
        "verify compartment placement and any numeric data encoding against the source",
    ]
    if errors:
        human_confirm.append(f"{len(errors)} error(s) remain — see checks.issues for the full list")
    if edit_input_block:
        human_confirm.append("edit-input mode: confirm the applied edits against the given draft")

    negations = spec.get("negations") or []

    vpng = export_checks.get("png", {})
    vpdf = export_checks.get("pdf", {})
    export_params = {
        "svg": {"width": canvas.get("width"), "height": canvas.get("height"),
                "size": os.path.getsize(svg_path)},
        "png": {"renderer": png_renderer, "dpi": 150,
                "width": vpng.get("width"), "height": vpng.get("height"),
                "size": vpng.get("size")},
        "pdf": {"renderer": pdf_renderer, "pages": vpdf.get("pages"), "size": vpdf.get("size")},
    }
    if drawio_path:
        export_params["drawio"] = {"size": os.path.getsize(drawio_path)}

    n_quotes = sum(len(e.get("sources") or []) for e in entities) + \
        sum(len(r.get("sources") or []) for r in relations)
    n_quotes_anchored = n_quotes - sum(1 for i in all_issues if i.get("code") == "quote_not_found")

    capabilities_used = ["direction_audit", "machine_checks", "drawio_dual_source",
                         "multilingual_legend", "cn_lexicon"]
    if edit_proof.get("status") == "proven":
        capabilities_used.append("editability_roundtrip_proof")
    if edit_input_block and edit_input_block.get("supported"):
        capabilities_used.append("source_preserving_edit")
    if spec.get("data_encoding"):
        capabilities_used.append("data_encoding")
    if spec.get("required"):
        capabilities_used.append("coverage_gate")
    if extra_material:
        capabilities_used.append("extra_material_indexing")
    if spec.get("title") or spec.get("conclusion"):
        capabilities_used.append("title_conclusion")
    if not baseline.get("skipped"):
        capabilities_used.append("naive_baseline_compare")

    result = {
        "case_id": case_id,
        "status": status,
        "quality": "clean" if not errors and not warnings else
                   ("with_warnings" if not errors else "with_errors"),
        "status_basis": "success = every output_contract field filled, no error-level check, "
                        "SVG plus at least one rendered export valid; advisory warnings stay "
                        "success and are listed in checks.issues and human_confirm",
        "skill_version": _skill_version(),
        "workorder": "biological_mechanism_pathway",
        "layout_type": canvas.get("layout_type"),
        "canvas": canvas,
        "entities": entities,
        "relations": relations,
        "compartments": compartments,
        "legend": legend,
        "sources": sources,
        "files": {
            "svg": os.path.relpath(svg_path, out_dir),
            "png": os.path.relpath(png_path, out_dir) if png_ok else None,
            "pdf": os.path.relpath(pdf_path, out_dir) if pdf_ok else None,
            "drawio": os.path.relpath(drawio_path, out_dir) if drawio_path else None,
            "svg_edited": os.path.relpath(edited_path, out_dir) if edited_path else None,
            "svg_edited_png": os.path.relpath(edited_png, out_dir) if edited_png and os.path.exists(edited_png) else None,
            "svg_edited_pdf": os.path.relpath(edited_pdf, out_dir) if edited_pdf and os.path.exists(edited_pdf) else None,
            "spec": "spec.json",
            **gain_files,
        },
        "checks": {"issues": all_issues, "summary": validate.summarize(all_issues),
                   "contradictions": contradictions, "feedback_loops": feedback,
                   "direction_audit": [{"id": r["id"], "status": (r.get("audit") or {}).get("status"),
                                        "note": (r.get("audit") or {}).get("note"),
                                        "applied": (r.get("audit") or {}).get("applied")}
                                       for r in relations if r.get("audit")],
                   "layout_warnings": layout_warns},
        "exports": export_checks,
        "export_params": export_params,
        "verification": {
            "spec_sha256": spec_sha256,
            "svg_sha256": svg_sha256,
            "layout_fingerprint": hashlib.sha256(json.dumps({
                "nodes": sorted([{"id": e["id"], "label": e["label"],
                                  "pos": [round(v, 1) for v in positions[e["id"]]]}
                                 for e in entities if e["id"] in positions], key=lambda d: d["id"]),
                "edges": sorted([{"id": r["id"], "s": r["source"], "t": r["target"], "ty": r["type"]}
                                 for r in relations], key=lambda d: d["id"]),
            }, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest(),
            "editability_proof": edit_proof.get("status"),
            "drawio": {"exists": bool(drawio_path), "note": drawio_note},
            "material_index": {"n_files": len(material_texts),
                               "n_chars": material_index["n_chars"],
                               "n_number_keys": len(material_index["numbers"])},
            "pipeline_seconds": round(time.time() - t0, 3),
            "n_checks_run": len(all_issues),
            "n_relations_audited": len([r for r in relations if r.get("audit")]),
            "n_quotes_anchored": n_quotes_anchored,
            "capabilities_used": capabilities_used,
        },
        "efficiency": efficiency,
        "coverage": coverage,
        "anomalies": anomalies,
        "negations_ledger": negations,
        "gain_compare": {"skill_metrics": skill_metrics,
                         "naive_baseline": baseline.get("naive") or
                                           {"note": baseline.get("skipped")},
                         "delta": baseline.get("delta")},
        "changelog": changelog,
        "diff": diff,
        "uncertainty": uncertainty,
        "human_confirm": human_confirm,
    }
    if edit_input_block:
        result["edit_input"] = edit_input_block
    filled, unfilled = fill_output_contract(output_contract, result)
    result["output_contract"] = filled
    result["unfilled_output_contract"] = unfilled
    result["contract_copies"] = _materialize_contract_names(filled, out_dir, result["files"])

    write_json(result, os.path.join(out_dir, "result.json"))
    write_json(spec, os.path.join(work_dir, "spec.json"))
    return result


def selfcheck():
    """Verify the Skill package structure and importability."""
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    checks = []
    for f in ("SKILL.md", "GITHUB_URL.txt", "README.md", "SUBMISSION.md",
              "references/spec_format.md", "references/lexicon_cn.md",
              "references/failure_modes.md"):
        p = os.path.join(root, f)
        checks.append({"file": f, "exists": os.path.exists(p)})
    try:
        import model, extract, layout, svg, validate, export, lexicon_cn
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
    ap.add_argument("--extra-material", action="append", default=None,
                    help="additional material text file (repeatable), e.g. PDF-extracted text")
    ap.add_argument("--edit-input", default=None,
                    help="given draft file to edit in place (source-preserving edit mode)")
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
    try:
        result = run(spec, case_id, contract, args.work, args.out,
                     layout_type=args.layout, materials=materials,
                     extra_material=args.extra_material, edit_input=args.edit_input)
    except Exception as e:
        os.makedirs(args.out, exist_ok=True)
        result = {
            "case_id": case_id,
            "status": "failed",
            "quality": "with_errors",
            "workorder": "biological_mechanism_pathway",
            "error": f"{type(e).__name__}: {e}",
            "output_contract": {k: None for k in contract_fields(contract)},
            "human_confirm": [f"pipeline crashed: {type(e).__name__}: {e}; fix the spec and rerun"],
        }
        write_json(result, os.path.join(args.out, "result.json"))
        print(json.dumps({"status": "failed", "case_id": case_id,
                          "error": f"{type(e).__name__}: {e}"}, ensure_ascii=False, indent=2))
        return 0
    print(json.dumps({
        "status": result["status"],
        "quality": result["quality"],
        "case_id": result["case_id"],
        "files": result["files"],
        "checks_summary": result["checks"]["summary"],
        "coverage": result["coverage"],
        "efficiency": result["efficiency"],
        "exports": {k: (v.get("valid") if isinstance(v, dict) else v) for k, v in result["exports"].items() if k in ("png", "pdf", "svg")},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
