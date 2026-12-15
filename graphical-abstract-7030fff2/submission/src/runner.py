"""Orchestrator: spec.json -> editable SVG -> PNG/PDF -> result.json.

The reasoning agent produces ``spec.json`` (science + sources) by reading the
real material; this runner does everything deterministic after that and never
fabricates scientific content itself.

Deterministic pipeline (same spec + materials => byte-identical outputs):
  spec -> normalize -> facts expansion -> table ingestion -> layout -> SVG
       -> collision audit -> PNG/PDF -> chart-value verification -> result.json

Usage:
  python3 runner.py --case /input/case.json --task /input/task.md \
      --spec /app/work/spec.json --work /app/work --out /app/output \
      [--input /input] [--facts facts.json]
  python3 runner.py --selfcheck
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import model
import extract
import layout
import svg
import validate
import export as export_mod
import facts as facts_mod
import tables as tables_mod
import audit
import baseline as baseline_mod


REF_RE = re.compile(r"^F\d+$")


def _sha256_file(path):
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()[:16]
    except OSError:
        return None


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(obj, path):
    """Atomic write: tmp file + os.replace so a crash never leaves a torn JSON."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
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


def _pdf_pages(path):
    """Per-page text of a PDF, with whatever the sandbox has.

    Returns (pages, extractor, note).  Never raises: a PDF that cannot be read is
    reported as unreadable, so the agent's own reading stays the only evidence and
    that fact is recorded instead of being papered over."""
    try:
        r = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", path, "-"],
                           capture_output=True, timeout=120)
        if r.returncode == 0:
            txt = r.stdout.decode("utf-8", "replace")
            if txt.strip():
                return [p for p in txt.split("\f")], "pdftotext -layout", None
    except Exception as e:  # noqa: BLE001 - any failure falls through to pypdf
        note = f"pdftotext failed: {e}"
    else:
        note = "pdftotext produced no text"
    try:
        try:
            from pypdf import PdfReader
        except ImportError:
            from PyPDF2 import PdfReader  # type: ignore
        reader = PdfReader(path)
        pages = [(pg.extract_text() or "") for pg in reader.pages]
        if any(p.strip() for p in pages):
            return pages, "pypdf", None
        return [], None, "pypdf produced no text (scanned image?)"
    except Exception as e:  # noqa: BLE001
        return [], None, f"{note}; pypdf failed: {e}"


def read_materials(materials, input_dir):
    """Read materials into a normalized text blob for re-anchoring.

    PDFs are parsed for real (pdftotext, then pypdf) and split into pages so a
    source quote can be reported with the page it was found on.  Returns
    (blob, meta, page_index) where page_index maps path -> [page text, ...]."""
    blob, meta, page_index = [], [], {}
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
            pages, extractor, note = _pdf_pages(full)
            if pages:
                blob.append("\n".join(pages))
                page_index[path] = pages
                meta.append({"path": path, "readable": True, "kind": "pdf",
                             "chars": sum(len(p) for p in pages),
                             "pages": len(pages), "extractor": extractor})
            else:
                meta.append({"path": path, "readable": False, "kind": "pdf",
                             "reason": note or "pdf text extraction unavailable"})
            continue
        try:
            with open(full, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
            blob.append(text)
            meta.append({"path": path, "readable": True, "chars": len(text)})
        except OSError as e:
            meta.append({"path": path, "readable": False, "reason": str(e)})
    return "\n".join(blob), meta, page_index


def _loose(s):
    """Hyphenation-tolerant form: pdftotext keeps line-break hyphens that the
    agent's quote (read from the rendered page) does not carry."""
    return _norm(s).replace("-", "")


def annotate_pages(rows, page_index, field="quote"):
    """Record the page each verified quote/number was found on (when known)."""
    if not page_index:
        return rows
    prepared = [(path, [_loose(p) for p in pages]) for path, pages in page_index.items()]
    for row in rows:
        key = _loose(row.get(field) or "")
        if not key:
            continue
        for _path, pages in prepared:
            hit = next((i for i, p in enumerate(pages, 1) if key in p), None)
            if hit:
                row["page"] = hit
                break
    return rows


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


# --------------------------------------------------------------------------
# evidence ledger (facts.json)
# --------------------------------------------------------------------------
def load_facts_for(norm, input_dir, spec_dir):
    """Load the evidence ledger: norm['facts_file'] (resolved against input_dir,
    spec_dir, then cwd) or norm['facts'] inline. Returns (facts, source_label)."""
    inline = norm.get("facts")
    path = (norm.get("facts_file") or "").strip()
    if path:
        candidates = [path, os.path.join(input_dir, path), os.path.join(spec_dir, path)]
        for cand in candidates:
            if os.path.isfile(cand):
                return facts_mod.load_facts(cand), cand
        raise facts_mod.FactError(f"facts file not found: '{path}' "
                                  f"(searched input_dir '{input_dir}' and spec dir)")
    if inline:
        return dict(inline), "<inline facts>"
    return None, None


def expand_fact_refs(norm, facts):
    """Expand evidence-ledger refs ({"ref":"F3"} or a bare "F3" string) into
    verbatim quotes.  Returns (resolved_count, unresolved_ids, used_fact_texts).
    Unresolved ids are collected (never silently dropped); the caller turns them
    into error-level issues."""
    if not facts:
        return 0, [], []
    resolved, unresolved, used = 0, set(), {}

    def expand(sources):
        nonlocal resolved
        for s in sources:
            if s.get("ref"):
                fid = str(s["ref"])
                if fid in facts and facts[fid].get("text"):
                    f = facts[fid]
                    s["quote"] = str(f["text"])
                    s["locator"] = f"{f.get('locator') or ''} @ {f.get('source') or ''}".strip(" @")
                    s["fact_id"] = fid
                    used[fid] = f
                    resolved += 1
                else:
                    unresolved.add(fid)
                    s["quote"], s["locator"] = "", ""
            elif isinstance(s.get("quote"), str) and REF_RE.match(s["quote"].strip()):
                fid = s["quote"].strip()
                if fid in facts and facts[fid].get("text"):
                    f = facts[fid]
                    s["quote"] = str(f["text"])
                    s["locator"] = f"{f.get('locator') or ''} @ {f.get('source') or ''}".strip(" @")
                    s["fact_id"] = fid
                    used[fid] = f
                    resolved += 1
                else:
                    unresolved.add(fid)
                    s["quote"], s["locator"] = "", ""

    def walk(items):
        for it in items:
            expand(it.get("sources") or [])
    walk([norm["question"], norm["method"], norm["results"], norm["conclusion"]])
    for st in norm["method"]["steps"]:
        expand(st.get("sources") or [])
    for f in norm["results"]["findings"]:
        expand(f.get("sources") or [])
    for ch in norm["results"]["charts"]:
        expand(ch.get("sources") or [])
    for e in norm["entities"]:
        expand(e.get("sources") or [])
    for r in norm["relations"]:
        expand(r.get("sources") or [])
    for n in norm["numbers"]:
        expand(n.get("sources") or [])
    return resolved, sorted(unresolved), [f["text"] for f in used.values()]


# --------------------------------------------------------------------------
# strict re-anchoring
# --------------------------------------------------------------------------
def number_check(numbers, material_text, fact_texts, page_index=None):
    norm_mat = _norm(material_text)
    loose_mat = _loose(material_text)
    fact_mats = [_norm(t) for t in fact_texts]
    rows = []
    for n in numbers:
        key = _norm(n["value"])
        anchor, match = "none", ""
        found = bool(key)
        if key:
            if key in norm_mat:
                anchor, match = "text", "exact"
            elif key.replace("-", "") in loose_mat:
                anchor, match = "text", "hyphenation-tolerant"
            elif any(key in fm for fm in fact_mats):
                anchor, match = "fact", "exact"
            else:
                found = False
        rows.append({"value": n["value"], "where": n["where"], "anchor": anchor,
                     "anchored": found if key else None, "match": match,
                     "note": {"text": "verbatim found in text material",
                              "fact": "found verbatim in its evidence-ledger fact",
                              "table": "read from a source data table cell",
                              "none": "NOT found (may be in a binary source/table the runner cannot read)"}[anchor]})
    annotate_pages(rows, page_index, field="value")
    anchored = sum(1 for r in rows if r["anchored"] is True)
    return rows, {"numbers": len(rows), "anchored": anchored,
                  "unanchored": sum(1 for r in rows if r["anchored"] is False),
                  "material_chars": len(material_text)}


def source_check(norm, material_text, page_index=None, checkable=True):
    """Verify every quote against the material text.

    ``checkable=False`` (no text-extractable material at all) marks rows as
    ``anchored: None`` = "not machine-checkable" instead of silently passing or
    silently failing them; the runner reports that gap explicitly."""
    norm_mat = _norm(material_text)
    loose_mat = _loose(material_text)
    rows = []
    def check(item, kind, ident):
        for s in item.get("sources", []):
            q = s.get("quote", "")
            nq = _norm(q)
            if not checkable:
                anchored = None
            else:
                anchored = bool(q) and (nq in norm_mat or nq.replace("-", "") in loose_mat)
            rows.append({"kind": kind, "id": ident, "locator": s.get("locator", ""),
                         "fact_id": s.get("fact_id", ""),
                         "quote": q[:200], "anchored": anchored if q else None})
    check(norm["question"], "question", "question")
    check(norm["method"], "method", "method")
    for i, st in enumerate(norm["method"]["steps"]):
        check(st, "method_step", f"step{i}")
    check(norm["results"], "results", "results")
    for i, f in enumerate(norm["results"]["findings"]):
        check(f, "finding", f"finding{i}")
    for ch in norm["results"]["charts"]:
        check(ch, "chart", ch["id"])
    check(norm["conclusion"], "conclusion", "conclusion")
    for e in norm["entities"]:
        check(e, "entity", e["id"])
    for r in norm["relations"]:
        check(r, "relation", r["id"])
    for i, n in enumerate(norm["numbers"]):
        check(n, "number", f"number{i}")
    if norm.get("scale_bar"):
        check(norm["scale_bar"], "scale_bar", "scale_bar")
    annotate_pages(rows, page_index)
    anchored = sum(1 for r in rows if r["anchored"] is True)
    total = sum(1 for r in rows if r["anchored"] is not None)
    return rows, {"anchored": anchored, "total_quoted": total}


# --------------------------------------------------------------------------
# table-driven charts
# --------------------------------------------------------------------------
def load_table_charts(norm, input_dir):
    """For each chart declaring source_file: read the data file, extract the
    bound columns into cell-level points, and attach them to the chart.
    Returns (issues, summary)."""
    issues, summary = [], []
    for ch in norm["results"]["charts"]:
        if not ch.get("source_file"):
            continue
        fname = ch["source_file"]
        full = fname if os.path.isabs(fname) else os.path.join(input_dir, fname)
        if not os.path.isfile(full):
            issues.append({"level": "error", "code": "table_file_missing",
                           "msg": f"chart '{ch['id']}' data file not found: '{fname}'"})
            ch["table_error"] = "file missing"
            continue
        try:
            tb = tables_mod.load_table(full)
            pts = tables_mod.extract_series(tb, ch["category_column"],
                                            ch["value_column"], ch["error_column"] or None,
                                            ch.get("lower_column") or None,
                                            ch.get("upper_column") or None)
        except tables_mod.TableError as e:
            issues.append({"level": "error", "code": "table_unreadable", "msg": str(e)})
            ch["table_error"] = str(e)[:300]
            continue
        nonnum = [p for p in pts if p.get("value") is None]
        ch["table_points"] = pts
        ch["table_kind"] = tb["kind"]
        summary.append({"chart": ch["id"], "file": fname, "kind": tb["kind"],
                        "points": len(pts), "nonnumeric": len(nonnum)})
        if nonnum:
            issues.append({"level": "warning", "code": "table_non_numeric",
                           "msg": f"chart '{ch['id']}': {len(nonnum)} non-numeric cell(s) "
                                  f"({', '.join(p['cell'] for p in nonnum[:4])}); "
                                  f"rendered as N/A markers, values not invented"})
    return issues, summary


def verify_rendered_charts(svg_text, norm):
    """Read back the rendered chart values from the SVG and compare them with
    the source table cells (tolerance 1e-9).  Returns (issues, rows)."""
    issues, rows = [], []
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError:
        return issues, rows
    for ch in norm["results"]["charts"]:
        pts = ch.get("table_points")
        if not pts:
            continue
        drawn = {}
        for el in root.iter():
            tag = el.tag.split("}")[-1]
            if tag in ("rect", "circle") and el.get("data-chart") == ch["id"] \
                    and el.get("data-cell"):
                try:
                    drawn[el.get("data-cell")] = float(el.get("data-value"))
                except (TypeError, ValueError):
                    pass
        for p in pts:
            cell = p.get("cell")
            if p.get("value") is None:
                if cell in drawn:
                    issues.append({"level": "error", "code": "chart_value_mismatch",
                                   "msg": f"chart '{ch['id']}' cell {cell} is non-numeric in source "
                                          f"but a value was rendered"})
                rows.append({"chart": ch["id"], "cell": cell, "source": None,
                             "drawn": drawn.get(cell), "ok": cell not in drawn})
                continue
            d = drawn.get(cell)
            ok = d is not None and abs(d - p["value"]) <= 1e-9 * max(1.0, abs(p["value"]))
            rows.append({"chart": ch["id"], "cell": cell, "source": p["value"],
                         "drawn": d, "ok": ok})
            if not ok:
                issues.append({"level": "error", "code": "chart_value_mismatch",
                               "msg": f"chart '{ch['id']}' cell {cell}: rendered {d} != source {p['value']}",
                               "hint": "renderer must map data values 1:1 to the source table"})
        ok_n = sum(1 for r in rows if r["ok"] and r["chart"] == ch["id"])
        if ok_n == len(pts):
            issues.append({"level": "info", "code": "table_values_verified",
                           "msg": f"chart '{ch['id']}': {len(pts)} rendered value(s) match source cells"})
    return issues, rows


_CONTRACT_META_KEYS = {"description", "notes", "note", "format", "title", "$schema",
                      "schema", "type", "version", "instructions"}


def contract_keys(contract):
    """Field names result.json must carry, whatever shape the contract uses.

    Seen in the wild: a plain map of field->requirement, a list of names, and
    wrapper objects such as {"required_fields": [...]} / {"fields": {...}} /
    {"properties": {...}}.  Unknown shapes fall back to the top-level keys so a
    field is never silently dropped."""
    if isinstance(contract, dict):
        for wrapper in ("required_fields", "result_fields", "required", "fields", "properties"):
            v = contract.get(wrapper)
            if isinstance(v, list) and v:
                return [str(x.get("name") if isinstance(x, dict) else x) for x in v]
            if isinstance(v, dict) and v:
                return [str(k) for k in v.keys()]
        keys = [str(k) for k in contract.keys() if str(k).lower() not in _CONTRACT_META_KEYS]
        return keys or [str(k) for k in contract.keys()]
    if isinstance(contract, list):
        return [str(x.get("name") if isinstance(x, dict) else x) for x in contract]
    if isinstance(contract, str) and contract.strip():
        return [contract]
    return []


def fill_output_contract(contract, result):
    """Populate every original output_contract key; echo literals if we cannot map."""
    filled, unfilled = {}, []
    files = result.get("files", {}) or {}
    files_list = [v for v in files.values() if v]
    for key in contract_keys(contract):
        original = contract.get(key) if isinstance(contract, dict) else None
        kl = str(key).lower()
        val = result.get(key, result.get(kl))
        if val is None and ("editable" in kl or "svg" in kl):
            val = files.get("svg")
        elif val is None and ("pptx" in kl or "office" in kl or "slide" in kl):
            val = files.get("pptx") or files.get("office_preview")
        elif val is None and "preview" in kl:
            val = files.get("office_preview") or files.get("png")
        elif val is None and "file" in kl or val is None and "artifact" in kl:
            val = files_list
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


def _diff_spec(prev, cur, path="$", out=None):
    """Minimal structural diff of two specs (runtime keys scrubbed)."""
    if out is None:
        out = []
    if isinstance(prev, dict) and isinstance(cur, dict):
        keys = sorted(set(prev) | set(cur))
        for k in keys:
            if k.startswith("_") or k in ("table_points", "table_kind"):
                continue
            _diff_spec(prev.get(k), cur.get(k), f"{path}.{k}", out)
    elif isinstance(prev, list) and isinstance(cur, list):
        if json.dumps(prev, sort_keys=True, ensure_ascii=False) != \
                json.dumps(cur, sort_keys=True, ensure_ascii=False):
            out.append(path)
    elif prev != cur:
        out.append(path)
    return out


def _ppt_slides_from_norm(norm, canvas):
    """Map the abstract onto editable PPTX boxes (native shapes + text)."""
    W, H = 12.8, 7.2
    boxes = []
    if norm.get("title"):
        boxes.append({"x": 0.6, "y": 0.22, "w": W - 1.2, "h": 0.62,
                      "text": norm["title"], "fs": 22, "bold": True, "align": "c",
                      "shape": "text", "id": "box-title"})
    order = {"question": 0, "method": 1, "results": 2, "conclusion": 3}
    pan_w = (W - 1.8) / 4 - 0.15
    for key, sec in (("question", norm["question"]), ("method", norm["method"]),
                     ("results", norm["results"]), ("conclusion", norm["conclusion"])):
        i = order[key]
        x = 0.6 + i * (pan_w + 0.2)
        body = str(sec.get("text") or "")
        if key == "method":
            for st in sec.get("steps", []):
                if st.get("label"):
                    body += ("\n• " if body else "• ") + st["label"]
        if key == "results":
            for f in sec.get("findings", []):
                line = str(f.get("label") or "")
                if f.get("value") is not None:
                    line += f" {f['value']}" + (f" {f['unit']}" if f.get("unit") else "")
                if line:
                    body += ("\n" if body else "") + "• " + line
        boxes.append({"x": x, "y": 1.05, "w": pan_w, "h": 0.5, "shape": "rect",
                      "fill": "EEF3FB", "line": "3B7DD8",
                      "text": str(sec.get("heading") or key), "fs": 15, "bold": True,
                      "align": "l", "id": f"box-panel-{key}"})
        if body:
            boxes.append({"x": x, "y": 1.62, "w": pan_w, "h": 3.6, "shape": "text",
                          "text": body, "fs": 11, "align": "l", "id": f"box-panel-{key}-body"})
    # first table-driven bar chart as native editable shapes (rect + value text)
    for chidx, chn in enumerate(norm["results"]["charts"][:1]):
        pts = [p for p in (chn.get("table_points") or [])
               if isinstance(p.get("value"), (int, float))]
        if not pts:
            continue
        base_x, base_y, cw, chh = 0.8, 5.35, 5.7, 1.3
        maxv = max(float(p["value"]) for p in pts) or 1.0
        nb = len(pts)
        bw = cw / nb * 0.58
        boxes.append({"x": base_x, "y": base_y - 0.35, "w": cw, "h": 0.35,
                      "shape": "text", "text": str(chn.get("title") or "Chart"), "fs": 12,
                      "bold": True, "align": "c", "id": f"box-chart-{chidx}-title"})
        for j, p in enumerate(pts):
            v = float(p["value"])
            bx = base_x + cw * (j + 0.5) / nb - bw / 2
            bh = max(0.04, chh * (v / maxv) * 0.8)
            by = base_y + chh * 0.82 - bh
            boxes.append({"x": bx, "y": by, "w": bw, "h": bh, "shape": "rect",
                          "fill": "3B7DD8", "line": "1F4E79", "text": "",
                          "id": f"box-chart-{chidx}-bar-{j}"})
            boxes.append({"x": bx - 0.2, "y": by - 0.26, "w": bw + 0.4, "h": 0.24,
                          "shape": "text", "text": f"{v:g}", "fs": 10, "align": "c",
                          "id": f"box-chart-{chidx}-val-{j}"})
            boxes.append({"x": bx - 0.2, "y": base_y + chh * 0.84, "w": bw + 0.4, "h": 0.24,
                          "shape": "text", "text": str(p.get("label") or ""), "fs": 9,
                          "align": "c", "id": f"box-chart-{chidx}-cat-{j}"})
    return [{"title": norm.get("title") or "Graphical Abstract", "boxes": boxes}]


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

    spec_dir = os.path.dirname(os.path.abspath(norm.get("_spec_path", ""))) or work_dir
    material_text, material_meta, page_index = read_materials(norm.get("materials"), input_dir)

    # evidence ledger: load + expand refs (unresolved ids are hard errors)
    facts, facts_label = None, None
    facts_meta = {"used": False, "file": None, "count": 0, "resolved": 0, "unresolved": []}
    fact_texts = []
    if norm.get("facts_file") or norm.get("facts"):
        try:
            facts, facts_label = load_facts_for(norm, input_dir, spec_dir)
        except facts_mod.FactError as e:
            facts_meta["error"] = str(e)
        if facts is not None:
            resolved, unresolved, fact_texts = expand_fact_refs(norm, facts)
            facts_meta.update({"used": True, "file": facts_label,
                               "count": len(facts), "resolved": resolved,
                               "unresolved": unresolved})

    # anchoring blob: the real text materials are authoritative.  Fact texts
    # are NOT self-anchoring: when text material exists, every used fact must
    # itself be verbatim in the material.  Only when no text material is
    # extractable (binary/hidden source) do the ledger quotes serve as the
    # anchor reference, and that is recorded explicitly.
    anchor_blob = material_text
    verbatim_fact_texts = []
    bad_fact_ids = []
    if material_text:
        norm_mat_facts = _norm(material_text)
        for fid, f in (facts or {}).items():
            if not any(s.get("fact_id") == fid for _it in
                       [norm["question"], norm["method"], norm["results"], norm["conclusion"]]
                       for s in _it.get("sources", [])) \
               and not any(s.get("fact_id") == fid for e in norm["entities"]
                           for s in e.get("sources", [])) \
               and not any(s.get("fact_id") == fid for r in norm["relations"]
                           for s in r.get("sources", [])) \
               and not any(s.get("fact_id") == fid for n in norm["numbers"]
                           for s in n.get("sources", [])):
                continue  # unused fact: not checked
            if _norm(str(f.get("text", ""))) in norm_mat_facts:
                verbatim_fact_texts.append(str(f["text"]))
            else:
                bad_fact_ids.append(fid)
                material_meta.append({"path": f"facts:{fid}", "readable": True,
                                      "chars": len(str(f.get("text", ""))),
                                      "reason": "fact text NOT verbatim in the text material"})
    elif fact_texts:
        anchor_blob = "\n".join(fact_texts)
        verbatim_fact_texts = list(fact_texts)
        material_meta.append({"path": f"facts:{facts_label}", "readable": True,
                              "chars": len(anchor_blob),
                              "note": "primary material not text-extractable; quotes anchored to the evidence ledger"})

    # structural checks (normalize issues + spec-level checks + fact veracity)
    struct_issues = extract.check_spec(norm, norm.get("_normalize_issues"))
    numbers = extract.collect_numbers(norm)
    if facts_meta.get("unresolved"):
        struct_issues.append({"level": "error", "code": "unresolved_fact_ref",
                              "msg": "unresolved evidence-ledger ids: " +
                                     ", ".join(facts_meta["unresolved"]),
                              "hint": "fix the fact ids in spec.json or add them to facts.json"})
    for fid in bad_fact_ids:
        struct_issues.append({"level": "warning", "code": "fact_not_verbatim",
                              "msg": f"evidence-ledger fact {fid} is not verbatim in the text material",
                              "hint": "re-extract the quote from the material or drop the fact"})

    # provenance + re-anchoring (done before SVG so unanchored numbers are visible)
    src_rows, src_summary = source_check(norm, anchor_blob, page_index,
                                         checkable=bool(anchor_blob))
    num_rows, num_summary = number_check(numbers, anchor_blob, verbatim_fact_texts,
                                         page_index)

    # table-driven charts: read real data files before layout/rendering
    table_issues, table_summary = load_table_charts(norm, input_dir)
    # table-derived numbers are cell-anchored by construction
    for ch in norm["results"]["charts"]:
        for p in ch.get("table_points") or []:
            if p.get("value") is None:
                continue
            num_rows.append({"value": p["value"],
                             "where": f"chart.{ch['id']}.{p['cell']}",
                             "anchor": "table", "anchored": True,
                             "note": "read from a source data table cell"})
    if num_rows:
        num_summary = {"numbers": len(num_rows),
                       "anchored": sum(1 for r in num_rows if r["anchored"] is True),
                       "unanchored": sum(1 for r in num_rows if r["anchored"] is False),
                       "material_chars": len(anchor_blob)}

    has_content = bool(norm["question"]["text"] or norm["results"]["findings"] or
                       norm["entities"] or norm["results"]["charts"])
    declared = norm.get("materials") or []
    missing_mats = [m for m in material_meta
                    if not m.get("readable") and m.get("reason") == "missing"]
    if declared and len(missing_mats) == len(declared):
        struct_issues.append({"level": "warning", "code": "material_missing",
                              "msg": "every declared material file is missing: "
                                     + ", ".join(str(m.get("path")) for m in missing_mats[:5]),
                              "hint": "check the paths in case.json; deliver the skeleton and say so"})
    elif has_content and not anchor_blob:
        struct_issues.append({"level": "warning", "code": "sources_not_verifiable",
                              "msg": "no text-extractable material: source quotes are agent-verified "
                                     "only and could not be machine-checked",
                              "hint": "if the source is a scanned PDF, record the limitation in uncertainty"})
    # anchor blob present => unanchored quotes/numbers are real problems (downgrade to partial)
    if anchor_blob:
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
    svg_issues += validate.check_collisions(svg_text, norm, style)

    # determinism: same spec + style must render byte-identical SVG
    scene2 = layout.layout_abstract(norm, style, canvas)
    svg_text2 = svg.generate_svg(norm, scene2, style, spec_hash=spec_hash, num_flags=num_flags)
    deterministic = svg_text == svg_text2
    if not deterministic:
        svg_issues.append({"level": "error", "code": "non_deterministic_render",
                           "msg": "two renders of the same spec differ"})

    # rendered-value verification against source table cells
    chart_issues, chart_rows = verify_rendered_charts(svg_text, norm)
    svg_issues += chart_issues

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

    # optional source-preserving edits (fail-closed: an op that changed nothing
    # or removed objects is an error, never a silent no-op)
    changelog, diff = [], None
    edited_path = None
    if norm.get("edits"):
        edited_svg, changelog = svg.apply_edits(svg_text, norm["edits"])
        failed_ops = [c for c in changelog if not c.get("changed")]
        if failed_ops:
            svg_issues.append({"level": "error", "code": "edit_not_applied",
                               "msg": f"{len(failed_ops)} edit op(s) did not change anything: " +
                                      ", ".join(f"{c.get('op')}:{c.get('id')} ({c.get('reason')})"
                                                for c in failed_ops[:5])})
        edited_path = os.path.join(out_dir, "graphical_abstract_edited.svg")
        svg.save_svg(edited_path, edited_svg)
        diff = svg.diff_svg(svg_text, edited_svg)
        if diff["removed"]:
            svg_issues.append({"level": "error", "code": "edit_removed_objects",
                               "msg": f"edit removed {len(diff['removed'])} object(s): {diff['removed'][:5]}"})

    # source-preserving edit of a PROVIDED editable figure (the official edit
    # case): patch only the targeted elements; everything else must stay
    # byte-identical; every op must carry evidence; unmatched ops are errors.
    edit_info = None
    if norm.get("edit_source"):
        es = norm["edit_source"]
        src_name = es.get("file")
        ops = [o for o in (es.get("ops") or []) if isinstance(o, dict)]
        evidence = es.get("evidence") or []
        if src_name:
            src_full = src_name if os.path.isabs(src_name) else os.path.join(input_dir, src_name)
            if not os.path.isfile(src_full):
                svg_issues.append({"level": "error", "code": "edit_source_missing",
                                   "msg": f"provided editable source not found: '{src_name}'"})
            else:
                try:
                    import editfile
                except Exception as e:
                    svg_issues.append({"level": "error", "code": "editfile_unavailable",
                                       "msg": f"editfile module failed: {e}"})
                else:
                    ext = os.path.splitext(src_full)[1].lower()
                    out_edit = os.path.join(out_dir, "edited_" + os.path.basename(src_full))
                    if ext == ".svg":
                        rep = editfile.edit_svg(src_full, ops, out_edit)
                    elif ext in (".pptx", ".ppt"):
                        rep = editfile.edit_pptx(src_full, ops, out_edit)
                    else:
                        rep = {"applied": 0, "changed": [],
                               "missed": [{"op": str(o.get("op")), "reason": f"unsupported source type '{ext}'"}
                                          for o in ops],
                               "bytes_before": os.path.getsize(src_full), "bytes_after": None}
                    edit_info = {"source": src_name, "output": os.path.basename(out_edit),
                                 "ops": ops, "ops_applied": rep.get("applied", 0),
                                 "missed": rep.get("missed", []), "changed": rep.get("changed", []),
                                 "bytes_before": rep.get("bytes_before"),
                                 "bytes_after": rep.get("bytes_after"),
                                 "evidence": evidence}
                    if rep.get("missed"):
                        svg_issues.append({"level": "error", "code": "edit_op_missed",
                                           "msg": f"{len(rep['missed'])} edit op(s) unmatched on the provided source: " +
                                                  ", ".join(str(m.get("id") or m.get("op")) for m in rep["missed"][:5]),
                                           "hint": "fail-closed: no silent partial edits"})
                    # rendered previews of the edited source (SVG or Office)
                    if ext == ".svg":
                        ok_p, _eng, _note = export_mod.render_png(
                            out_edit, os.path.join(out_dir, "edited_preview.png"), None,
                            dpi=int(canvas["dpi"]))
                        edit_info["preview_png"] = "edited_preview.png" if ok_p else None
                    elif ext in (".pptx", ".ppt"):
                        try:
                            pdf_cand = export_mod.soffice_pdf(out_edit, out_dir)
                            if pdf_cand:
                                edit_info["preview_pdf"] = os.path.basename(pdf_cand)
                            else:
                                edit_info["preview_note"] = "office->pdf preview unavailable"
                        except Exception as e:
                            edit_info["preview_note"] = f"office preview failed: {e}"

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
    for n in norm["numbers"]:
        add_sources(n)

    provenance = {
        "case_id": case_id,
        "question": norm["question"],
        "method": norm["method"],
        "results": norm["results"],
        "conclusion": norm["conclusion"],
        "entities": norm["entities"],
        "relations": norm["relations"],
        "compartments": norm["compartments"],
        "sources": sources,
        "numbers": numbers,
        "source_check_summary": src_summary,
        "number_check_summary": num_summary,
        "material_files": material_meta,
        "facts": facts_meta,
        "tables": table_summary,
        "spec_sha256": spec_hash,
    }

    uncertainty = []
    for e in norm["entities"]:
        if e.get("uncertainty"):
            uncertainty.append({"entity": e["id"], "note": e["uncertainty"]})
    for f in norm["results"]["findings"]:
        if not f.get("sources"):
            uncertainty.append({"finding": f["label"], "note": "no source locator"})
    for ch in norm["results"]["charts"]:
        if ch.get("table_error"):
            uncertainty.append({"chart": ch["id"], "note": f"table not usable: {ch['table_error']}"})

    # ---- coverage + layout metrics on the real rendered file -----------------
    coverage_report, coverage_issues = audit.coverage(norm, src_rows, svg_text, scene)
    metrics = audit.layout_metrics(svg_text, canvas)
    all_issues = (struct_issues + table_issues + scene_issues + svg_issues
                  + validate.check_palette() + coverage_issues
                  + audit.layout_issues(metrics))
    errors = [i for i in all_issues if i["level"] == "error"]
    warnings = [i for i in all_issues if i["level"] == "warning"]

    # ---- editable Office deliverable (contract-driven; stdlib OOXML builder) ----
    pptx_out, pptx_info = None, None
    contract_key_list = [str(k).lower() for k in output_contract.keys()] if isinstance(output_contract, dict) else []
    want_office = any(("pptx" in k or "ppt" in k or "office" in k or "slide" in k or "diagram" in k)
                      for k in contract_key_list) or "pptx" in norm.get("deliverables", [])
    if want_office:
        try:
            import pptx as pptx_mod
            rep = pptx_mod.build_pptx(_ppt_slides_from_norm(norm, canvas),
                                      os.path.join(out_dir, "graphical_abstract.pptx"))
            pptx_out = "graphical_abstract.pptx"
            pptx_info = dict(rep)
            # real rendered preview of the Office file for inspection
            tmpd = os.path.join(work_dir, "pptx_preview")
            os.makedirs(tmpd, exist_ok=True)
            try:
                pdfc = export_mod.soffice_pdf(os.path.join(out_dir, pptx_out), tmpd)
                if pdfc:
                    import shutil as _sh
                    _sh.copyfile(pdfc, os.path.join(out_dir, "office_preview.pdf"))
                    pptx_info["preview_pdf"] = "office_preview.pdf"
                else:
                    pptx_info["preview_note"] = "office->pdf preview unavailable"
            except Exception as e:
                pptx_info["preview_note"] = f"office preview failed: {e}"
        except Exception as e:
            svg_issues.append({"level": "warning", "code": "pptx_failed",
                               "msg": f"editable Office export failed: {e}"})

    # ---- gain evidence: which baseline failure classes the pipeline intercepts ----
    gain_evidence = {
        "baseline_failure_classes_intercepted": [
            "numbers without source anchors",
            "quotes not verbatim in the material",
            "causal overstatement (correlation drawn as causation)",
            "missing units / missing comparison baselines",
            "dangling relation endpoints / unknown relation kinds",
            "unresolved evidence-ledger fact ids",
            "rendered bar values diverging from source table cells",
            "canvas overflow / colliding labels / font below the readability floor",
            "non-deterministic re-render of the same spec",
            "empty panels / missing question-method-results-conclusion",
            "edit ops that matched nothing (fail-closed)",
            "non-numeric cells rendered as invented numbers instead of N/A",
        ],
        "this_run": {
            "errors": len(errors), "warnings": len(warnings),
            "unanchored_numbers": num_summary.get("unanchored", 0),
            "unanchored_sources": sum(1 for r in src_rows if r.get("anchored") is False),
            "chart_cells_verified": len(chart_rows),
            "chart_cell_mismatches": sum(1 for r in chart_rows if not r.get("ok")),
            "facts_resolved": facts_meta.get("resolved", 0),
            "deterministic_render": bool(deterministic),
        },
    }

    # ---- auto change-log: diff against the previously saved spec snapshot ----
    snapshot_path = os.path.join(work_dir, "spec.snapshot.json")
    auto_changes = []
    if os.path.isfile(snapshot_path):
        try:
            auto_changes = _diff_spec(read_json(snapshot_path), norm)
        except Exception:
            auto_changes = []
    write_json(norm, snapshot_path)

    files = {
        "svg": "graphical_abstract.svg",
        "png": "graphical_abstract.png" if png_ok else None,
        "pdf": "graphical_abstract.pdf" if pdf_ok else None,
        "svg_edited": "graphical_abstract_edited.svg" if edited_path else None,
        "edited_source": edit_info["output"] if edit_info else None,
        "edit_report": "edit_report.json" if edit_info else None,
        "pptx": pptx_out,
        "office_preview": (pptx_info or {}).get("preview_pdf"),
        "provenance": "provenance.json",
        "preflight": "preflight.json",
        "source_check": "source_check.json",
    }

    # ---- status: one predicate, same list that feeds ``limits`` --------------
    svg_valid = bool(export_checks.get("svg", {}).get("valid"))
    export_valid = bool(export_checks.get("png", {}).get("valid")) or \
        bool(export_checks.get("pdf", {}).get("valid"))
    deliverables_ok = svg_valid and export_valid
    if not deliverables_ok:
        all_issues.append({"level": "warning", "code": "export_failed",
                           "msg": "editable SVG or its PNG/PDF export is missing or invalid",
                           "hint": "keep the SVG and report the blocked export honestly"})
    provisional = {"case_id": case_id, "status": "partial", "files": files,
                   "entities": norm["entities"], "relations": norm["relations"],
                   "changelog": changelog, "uncertainty": uncertainty,
                   "exports": export_checks, "coverage": coverage_report, "limits": []}
    _filled_probe, unfilled = fill_output_contract(output_contract, provisional)
    if unfilled:
        all_issues.append({"level": "warning", "code": "unfilled_output_contract",
                           "msg": "output_contract field(s) without a value: "
                                  + ", ".join(map(str, unfilled)),
                           "hint": "map each contract key to a real artifact or value"})
    status, status_reasons, status_counts = audit.derive_status(
        has_content, all_issues, unfilled, deliverables_ok)

    # ---- in-run baseline comparison (self-measured, never a platform score) ---
    gain_report, gain_files = None, {}
    try:
        base_svg = baseline_mod.render_baseline_svg(norm, canvas)
        os.makedirs(os.path.join(out_dir, "baseline"), exist_ok=True)
        base_svg_path = os.path.join(out_dir, "baseline", "baseline.svg")
        with open(base_svg_path, "w", encoding="utf-8") as f:
            f.write(base_svg)
        base_metrics = audit.measure_svg(base_svg)
        try:
            base_metrics["text_collisions"] = sum(
                1 for i in validate.check_collisions(base_svg, norm, style)
                if i["code"] in ("text_collision", "text_over_entity", "canvas_overflow"))
        except Exception:
            base_metrics["text_collisions"] = None
        base_metrics["words_on_canvas"] = audit.layout_metrics(base_svg, canvas)["words_on_canvas"]
        skill_metrics = audit.measure_svg(svg_text)
        skill_metrics["text_collisions"] = sum(
            1 for i in svg_issues if i["code"] in ("text_collision", "text_over_entity",
                                                   "canvas_overflow"))
        skill_metrics["words_on_canvas"] = metrics["words_on_canvas"]
        skill_metrics["numbers_verified"] = num_summary.get("anchored", 0)
        skill_metrics["sources_verified"] = src_summary.get("anchored", 0)
        skill_metrics["checks_executed"] = len({i["code"] for i in all_issues} | {
            "four_element_coverage", "source_anchoring", "number_anchoring",
            "deterministic_re_render", "chart_value_readback", "export_verification",
            "geometry_audit", "layout_metrics"})
        gain_files = {"baseline_svg": "baseline/baseline.svg"}
        # side-by-side vector preview: the real skill render next to the baseline
        try:
            cmp_svg = baseline_mod.compare_svg(svg_text, base_svg, canvas)
            cmp_path = os.path.join(out_dir, "baseline", "gain_compare.svg")
            with open(cmp_path, "w", encoding="utf-8") as f:
                f.write(cmp_svg)
            gain_files["side_by_side_svg"] = "baseline/gain_compare.svg"
            if png_ok and os.environ.get("GA_GAIN_COMPARE_PNG", "1") != "0":
                ok_c, _eng, _note = export_mod.render_png(
                    cmp_path, os.path.join(out_dir, "baseline", "gain_compare.png"), None,
                    dpi=max(96, int(canvas["dpi"]) // 2))
                if ok_c:
                    gain_files["side_by_side_png"] = "baseline/gain_compare.png"
        except Exception as e:  # noqa: BLE001
            gain_files["side_by_side_note"] = f"comparison preview unavailable: {e}"
        gain_report = baseline_mod.build_gain_report(
            norm, canvas, svg_text, skill_metrics, base_svg, base_metrics,
            case_id, {"skill_svg": "graphical_abstract.svg", **gain_files})
        write_json(gain_report, os.path.join(out_dir, "gain_report.json"))
        files["gain_report"] = "gain_report.json"
        for k in ("baseline_svg", "side_by_side_svg", "side_by_side_png"):
            if k in gain_files:
                files[k] = gain_files[k]
    except Exception as e:  # noqa: BLE001 - the gain report must never break delivery
        uncertainty.append({"gain_report": f"not produced: {e}"})

    # ---- visual inspection record (honest: pending until a human/agent looks) --
    inspection_path = next((p for p in (os.path.join(out_dir, "visual_inspection.json"),
                                        os.path.join(work_dir, "visual_inspection.json"))
                            if os.path.isfile(p)), os.path.join(out_dir, "visual_inspection.json"))
    inspection = {"status": "pending", "artifacts": [
        {"file": f, "sha256": _sha256_file(os.path.join(out_dir, f))}
        for f in (files.get("png"), files.get("pdf")) if f and
        os.path.isfile(os.path.join(out_dir, f))],
        "note": "open the PNG/PDF and record what you saw; the runner cannot inspect itself"}
    if os.path.isfile(inspection_path):
        try:
            inspection = read_json(inspection_path)
        except Exception:
            pass
    write_json(inspection, os.path.join(out_dir, "visual_inspection.json"))
    if inspection.get("status") != "performed":
        uncertainty.append({"visual_inspection": "pending: open graphical_abstract.png and "
                                                 "record the observation in visual_inspection.json"})

    # ---- unfinished-marker scan (fail-closed) ---------------------------------
    placeholders = audit.placeholder_scan({k: v for k, v in (
        ("title", norm.get("title")), ("question", norm["question"]),
        ("method", norm["method"]), ("results", norm["results"]),
        ("conclusion", norm["conclusion"])) if v})
    if placeholders:
        all_issues.append({"level": "warning", "code": "placeholder_text",
                           "msg": f"{len(placeholders)} unfinished marker(s): "
                                  + ", ".join(p["path"] for p in placeholders[:5])})

    result = {
        "case_id": case_id,
        "status": status,
        "status_policy": audit.STATUS_POLICY,
        "status_reasons": status_reasons,
        "status_counts": status_counts,
        "title": norm["title"],
        "layout": scene["layout"],
        "canvas": canvas,
        "question": norm["question"],
        "method": norm["method"],
        "results": norm["results"],
        "conclusion": norm["conclusion"],
        "entities": norm["entities"],
        "relations": norm["relations"],
        "compartments": norm["compartments"],
        "sources": sources,
        "numbers": numbers,
        "files": files,
        "checks": {"issues": all_issues, "summary": validate.summarize(all_issues),
                   "scene": scene_issues, "svg": svg_issues, "structure": struct_issues,
                   "coverage": coverage_issues, "layout": audit.layout_issues(metrics)},
        "coverage": coverage_report,
        "layout_metrics": metrics,
        "gain_evidence_report": gain_report,
        "visual_inspection": inspection,
        "exports": export_checks,
        "source_check": {"summary": src_summary},
        "number_check": {"summary": num_summary},
        "facts": facts_meta,
        "tables": table_summary,
        "chart_check": {"summary": {"cells": len(chart_rows),
                                    "mismatched": sum(1 for r in chart_rows if not r["ok"])}},
        "spec_sha256": spec_hash,
        "deterministic": deterministic,
        "changelog": changelog,
        "diff": diff,
        "edit_source": edit_info,
        "pptx": pptx_info,
        "gain_evidence": gain_evidence,
        "auto_changes": auto_changes,
        "uncertainty": uncertainty,
        "limits": [i for i in all_issues if i["level"] == "error"
                   or (i["level"] == "warning" and i.get("code") in audit.BLOCKING_WARN_CODES)],
        "warnings": [i for i in all_issues if i["level"] == "warning"
                     and i.get("code") not in audit.BLOCKING_WARN_CODES],
        "human_confirm": [
            "verify every panel wording, entity and relation against the source material",
            "verify numeric values, units, legend and baseline against the source",
            "verify arrow direction and causal vs associational framing",
        ],
    }
    filled, unfilled = fill_output_contract(output_contract, result)
    result["output_contract"] = filled
    result["unfilled_output_contract"] = unfilled
    result["output_contract_raw"] = output_contract

    # 16-point rubric self-audit (mechanical pass/fail + evidence pointers)
    result["rubric16"] = validate.rubric16(result, norm, scene, export_checks)

    write_json(provenance, os.path.join(out_dir, "provenance.json"))
    if edit_info:
        write_json({"case_id": case_id, "edit_source": edit_info,
                    "note": "source-preserving edit of the PROVIDED editable figure; "
                            "unmodified bytes are preserved; unmatched ops are errors"},
                   os.path.join(out_dir, "edit_report.json"))
    write_json({"case_id": case_id, "status": status, "summary": validate.summarize(all_issues),
                "issues": all_issues, "package": {"files": files},
                "exports": export_checks,
                "facts": facts_meta, "tables": table_summary,
                "deterministic": deterministic,
                "rubric16": result["rubric16"]},
               os.path.join(out_dir, "preflight.json"))
    write_json({"case_id": case_id, "source_rows": src_rows, "summary": src_summary,
                "number_rows": num_rows, "number_summary": num_summary,
                "chart_rows": chart_rows},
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
        import tables, facts  # noqa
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

    case, task, case_id, contract, materials = load_case(args.case, args.task)

    # a missing/corrupt spec must still leave an honest result.json behind
    if not args.spec or not os.path.exists(args.spec):
        result = emergency_result(case_id, contract, args.out,
                                  "spec.json not found; the agent never wrote /app/work/spec.json")
        print(json.dumps({"error": "spec.json not found; provide --spec",
                          "status": result["status"]}, ensure_ascii=False))
        return 2
    try:
        spec = read_json(args.spec)
    except Exception as e:  # noqa: BLE001 - invalid JSON must not crash the run
        result = emergency_result(case_id, contract, args.out, f"spec.json unreadable: {e}")
        print(json.dumps({"error": f"spec.json unreadable: {e}",
                          "status": result["status"]}, ensure_ascii=False))
        return 2

    spec_path = os.path.abspath(args.spec)
    norm, issues = extract.normalize_spec(spec)
    norm["_normalize_issues"] = issues
    norm["_spec_path"] = spec_path
    # the spec's own list wins; otherwise fall back to case.json (the spec
    # normalizer always creates an empty list, so setdefault would never fire)
    if not norm.get("materials"):
        norm["materials"] = list(materials)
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
        "chart_check": result["chart_check"]["summary"],
        "facts": result["facts"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
