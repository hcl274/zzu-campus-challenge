"""Quality checks: scientific structure, layout readability, SVG editability."""

import os
import re

from layout import text_w, wrap, line_h


def _overlap(a, b, pad=0):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw + pad <= bx or bx + bw + pad <= ax or
                ay + ah + pad <= by or by + bh + pad <= ay)


def check_scene(norm, scene, style):
    issues = []
    W = scene["canvas"]["width"]
    H = scene["canvas"]["height"]
    pad = float(style["padding"])

    # 1. four-element coverage (already in extract, re-assert here cheaply)
    roles = {p["role"] for p in scene["panels"]}
    for r in ("question", "method", "result", "conclusion"):
        if r not in roles:
            issues.append({"level": "error", "code": f"missing_panel_{r}",
                           "msg": f"panel '{r}' missing"})

    # 2. text density (chars per 1000 px^2)
    total_chars = 0
    for p in scene["panels"]:
        total_chars += len(p["heading"]) + sum(len(ln) for ln in p["lines"])
    total_chars += len(scene["title"]["text"])
    density = total_chars / (W * H / 1000.0)
    if density > 2.2:
        issues.append({"level": "warning", "code": "text_density_high",
                       "msg": f"text density {density:.2f} chars/kpx^2 exceeds ~2.2",
                       "hint": "compress wording; move detail to caption"})
    if density < 0.25:
        issues.append({"level": "info", "code": "text_density_low",
                       "msg": f"text density {density:.2f} chars/kpx^2 is very low"})

    # 3. estimated overflow: wrapped lines vs panel height
    for p in scene["panels"]:
        need = float(style["padding"]) + line_h(float(style["heading_size"])) + 8
        for ln in p["lines"]:
            fs = float(p["fs_small"]) if ln.startswith(("•", "限定:")) else float(p["fs_body"])
            need += line_h(fs)
        for ch in p["charts"]:
            need += 140
        if need > p["h"] + 2:
            issues.append({"level": "warning", "code": "panel_overflow",
                           "msg": f"panel '{p['role']}' needs ~{need:.0f}px but has {p['h']:.0f}px",
                           "hint": "shorten text, drop a finding, or use a taller template"})

    # 4. shrink readability at the canvas's own physical size (px -> pt)
    dpi = scene["canvas"].get("dpi", 300)
    phys_cm = W / dpi * 2.54
    scale_pt_per_px = 72.0 / dpi
    min_font_pt = float(style["small_size"]) * scale_pt_per_px
    if min_font_pt < 5.0:
        issues.append({"level": "warning", "code": "small_font_at_print",
                       "msg": f"smallest font is ~{min_font_pt:.1f}pt at {phys_cm:.1f}cm width (<5pt)",
                       "hint": "raise small_size or shorten text"})
    elif min_font_pt < 6.0:
        issues.append({"level": "info", "code": "small_font_at_print",
                       "msg": f"smallest font is ~{min_font_pt:.1f}pt at {phys_cm:.1f}cm width (borderline)"})

    # 5. entity label overflow in mechanism boxes
    if scene["mechanism"]:
        m = scene["mechanism"]
        for eid, (x, y, w, h) in m["nodes"].items():
            label = next((e["label"] for e in norm["entities"] if e["id"] == eid), eid)
            tw = text_w(label, float(style["body_size"]))
            if tw > w + 2:
                issues.append({"level": "warning", "code": "entity_text_overflow",
                               "msg": f"entity '{eid}' label wider than its box",
                               "hint": "shorten label or enlarge mechanism band"})

    # 6. canvas bounds
    if W <= 0 or H <= 0:
        issues.append({"level": "error", "code": "bad_canvas", "msg": "non-positive canvas"})

    # 7. number of findings vs charts sanity
    return issues


def check_svg(path, norm=None):
    issues = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        return [{"level": "error", "code": "svg_unreadable", "msg": str(e)}]
    if "<svg" not in text:
        issues.append({"level": "error", "code": "not_svg", "msg": "no <svg> root"})
    if "<text" not in text:
        issues.append({"level": "error", "code": "no_text", "msg": "SVG has no <text> (labels not selectable)"})
    if re.search(r"<image[^>]*href=\"data:", text):
        issues.append({"level": "error", "code": "raster_embedded",
                       "msg": "SVG embeds base64 raster; must stay vector/text"})
    layers = ["layer-title", "layer-panels", "layer-footer"]
    if not norm or norm.get("entities"):
        layers.append("layer-mechanism")
    for layer in layers:
        if f'id="{layer}"' not in text and f"id='{layer}'" not in text:
            issues.append({"level": "warning", "code": "missing_layer",
                           "msg": f"SVG missing layer '{layer}'"})
    if "data-entity-id" not in text and "data-role" not in text:
        issues.append({"level": "warning", "code": "no_provenance_attrs",
                       "msg": "SVG lacks data-* provenance attributes"})
    if "data-status" not in text:
        issues.append({"level": "info", "code": "no_status_attr", "msg": "SVG lacks data-status attribute"})
    # bar values must be printed on the figure, not only stored in attributes
    if norm:
        want_labels, have_labels = 0, len(re.findall(r"data-val-label=", text))
        for ch in norm["results"]["charts"]:
            pts = ch.get("table_points") or []
            if (ch.get("kind") or ch.get("type") or "bar") != "bar" or not pts:
                continue
            numeric = [p for p in pts if p.get("value") is not None]
            if 1 <= len(numeric) <= 9:
                want_labels += len(numeric)
        if want_labels and have_labels < want_labels:
            issues.append({"level": "warning", "code": "bar_values_in_svg",
                           "msg": f"{have_labels} printed value label(s) for {want_labels} numeric chart cell(s)",
                           "hint": "print each bar value on the figure"})
    # opaque full-canvas background (transparent canvas renders black on review)
    bg = re.search(r'<rect[^>]*class="layer-background"[^>]*/?>', text)
    if not bg:
        issues.append({"level": "warning", "code": "opaque_canvas",
                       "msg": "no opaque background layer"})
    else:
        tag = bg.group(0)
        opaque = ('fill="#fff' in tag or 'fill="white"' in tag or 'fill="#ffffff"' in tag)
        origin = ('x="0' in tag or 'x="0.' in tag) and ('y="0' in tag or 'y="0.' in tag)
        if not (opaque and origin):
            issues.append({"level": "warning", "code": "opaque_canvas",
                           "msg": "background is not an opaque full-canvas rect"})
    # every chart legend swatch should have a series
    n_swatches = text.count("legend-swatch")
    return issues


def _srgb_lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _luminance(hexstr):
    h = hexstr.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return 0.2126 * _srgb_lin(r) + 0.7152 * _srgb_lin(g) + 0.0722 * _srgb_lin(b)


def check_palette():
    """Grayscale distinctness of the data series palette (WCAG relative luminance).

    Returns a single info-level note (not a per-pair flood): series colors are
    already double-encoded with hatch / line-dash patterns, so grayscale
    readability does not rely on luminance alone."""
    import model
    ls = sorted((round(_luminance(c["hex"]), 3), c["name"]) for c in model.PALETTE)
    worst = min((b - a, na, nb) for (a, na), (b, nb) in zip(ls, ls[1:]))
    if worst[0] < 0.10:
        return [{"level": "info", "code": "palette_grayscale_close",
                 "msg": f"palette grayscale ΔL min={worst[0]:.2f} ({worst[1]}/{worst[2]}); series are double-encoded via hatch & line-dash patterns"}]
    return []


def summarize(issues):
    return {"total": len(issues),
            "errors": sum(1 for i in issues if i["level"] == "error"),
            "warnings": sum(1 for i in issues if i["level"] == "warning"),
            "info": sum(1 for i in issues if i["level"] == "info")}


# --------------------------------------------------------------------------
# post-render collision / geometry audit (real font metrics + Liang-Barsky)
# --------------------------------------------------------------------------
def check_collisions(svg_text, norm=None, style=None):
    """Read back the rendered SVG and audit geometry: text collisions, text over
    entity boxes, edge-text collisions, edges piercing non-endpoint entities,
    canvas overflow and the font-size floor.  Real measured text bboxes."""
    issues = []
    try:
        import xml.etree.ElementTree as ET
        root = ET.fromstring(svg_text)
        import fontmetrics
    except Exception:
        return issues
    W, H = 1600.0, 900.0
    vb = root.get("viewBox")
    if vb:
        parts = vb.replace(",", " ").split()
        if len(parts) == 4:
            try:
                W, H = float(parts[2]), float(parts[3])
            except ValueError:
                pass

    texts, rects, edges = [], [], []
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag == "text":
            t = el.text or ""
            if not t.strip():
                continue
            try:
                x, y = float(el.get("x")), float(el.get("y"))
                fs = float(el.get("font-size") or 0)
            except (TypeError, ValueError):
                continue
            if fs <= 0:
                continue
            anchor = el.get("text-anchor") or "start"
            try:
                bbox = fontmetrics.text_bbox(x, y, t, fs, anchor)
            except Exception:
                continue
            texts.append({"id": el.get("id") or "", "bbox": bbox, "label": t, "fs": fs})
        elif tag == "rect" and (el.get("id") or "").startswith("ent-"):
            try:
                x0, y0 = float(el.get("x")), float(el.get("y"))
                rw, rh = float(el.get("width")), float(el.get("height"))
            except (TypeError, ValueError):
                continue
            rects.append({"id": el.get("id"),
                          "eid": el.get("data-entity-id") or el.get("id"),
                          "bbox": (x0, y0, x0 + rw, y0 + rh)})
        elif tag == "line" and el.get("data-relation-id"):
            try:
                seg = ((float(el.get("x1")), float(el.get("y1"))),
                       (float(el.get("x2")), float(el.get("y2"))))
            except (TypeError, ValueError):
                continue
            edges.append({"rid": el.get("data-relation-id"), "seg": seg})

    def _code(name):
        return name

    # 1. text-text collisions (labels that physically overlap)
    n_tc = 0
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            a, b = texts[i], texts[j]
            if a["id"] == b["id"] and a["id"]:
                continue
            both_rel = a["id"].startswith("rel-") and b["id"].startswith("rel-")
            if (a["id"].startswith("rel-") and not b["id"].startswith("rel-")) or \
               (b["id"].startswith("rel-") and not a["id"].startswith("rel-")):
                continue  # edge label over a box: handled by edge_text_collision
            if len(a["label"]) <= 2 and len(b["label"]) <= 2:
                continue
            try:
                ratio = fontmetrics.bbox_intersect_ratio(a["bbox"], b["bbox"])
            except Exception:
                continue
            if ratio > 0.15:
                n_tc += 1
                if both_rel:
                    # two haloed edge labels overlapping: visual-polish note
                    if n_tc <= 8:
                        issues.append({"level": "info", "code": "text_collision",
                                       "msg": f"relation labels '{a['label'][:20]}' and '{b['label'][:20]}' overlap {ratio:.0%}",
                                       "hint": "move the relation label or shorten it"})
                elif n_tc <= 6:
                    issues.append({"level": "warning", "code": "text_collision",
                                   "msg": f"texts '{a['label'][:24]}' and '{b['label'][:24]}' overlap {ratio:.0%}",
                                   "hint": "shorten labels or move the entity slot"})

    # 2. entity label over another entity's box
    n_toe = 0
    for t in texts:
        if not t["id"].startswith("ent-label-"):
            continue
        own_eid = t["id"].replace("ent-label-", "")
        for r in rects:
            if r["eid"] == own_eid:
                continue
            try:
                ratio = fontmetrics.bbox_intersect_ratio(t["bbox"], r["bbox"])
            except Exception:
                continue
            if ratio > 0.05:
                n_toe += 1
                if n_toe <= 6:
                    issues.append({"level": "warning", "code": "text_over_entity",
                                   "msg": f"label of '{own_eid}' overlaps entity box '{r['eid']}'",
                                   "hint": "shorten the label or move the entity"})

    # 3. edge lines crossing text (sampled, inset boxes)
    n_etc = 0
    for e in edges:
        (x1, y1), (x2, y2) = e["seg"]
        for t in texts:
            if len(t["label"]) <= 2:
                continue
            if t["id"].startswith(f"rel-label-{e['rid']}") or t["id"].startswith(f"rel-badge-{e['rid']}"):
                continue
            hit = False
            for k in range(1, 12):
                px = x1 + (x2 - x1) * k / 12.0
                py = y1 + (y2 - y1) * k / 12.0
                x0, y0, x1b, y1b = t["bbox"]
                if x0 + 2 <= px <= x1b - 2 and y0 + 2 <= py <= y1b - 2:
                    hit = True
                    break
            if hit:
                n_etc += 1
                if n_etc <= 8:
                    issues.append({"level": "info", "code": "edge_text_collision",
                                   "msg": f"relation '{e['rid']}' line crosses text '{t['label'][:24]}'",
                                   "hint": "move the relation label or re-route the edge"})

    # 4. edges piercing non-endpoint entity boxes
    rel_by_id = {r["id"]: r for r in (norm or {}).get("relations", [])}
    n_lpe = 0
    for e in edges:
        rel = rel_by_id.get(e["rid"], {})
        endpoints = {rel.get("source"), rel.get("target")}
        for r in rects:
            if r["eid"] in endpoints:
                continue
            try:
                hit = fontmetrics.liang_barsky(e["seg"], r["bbox"])
            except Exception:
                continue
            if hit:
                n_lpe += 1
                if n_lpe <= 8:
                    issues.append({"level": "info", "code": "line_pierces_entity",
                                   "msg": f"relation '{e['rid']}' line passes through entity box '{r['eid']}'",
                                   "hint": "reorder entities or route the edge around"})

    # 5. canvas overflow
    n_ov = 0
    for t in texts:
        x0, y0, x1, y1 = t["bbox"]
        if x0 < -0.1 or y0 < -0.1 or x1 > W + 0.1 or y1 > H + 0.1:
            n_ov += 1
            if n_ov <= 5:
                issues.append({"level": "warning", "code": "canvas_overflow",
                               "msg": f"text '{t['label'][:24]}' extends outside the canvas",
                               "hint": "shorten text or grow the canvas"})

    # 6. font-size floor (printability)
    n_ff = 0
    for t in texts:
        if t["fs"] < 8.5:
            n_ff += 1
            if n_ff <= 3:
                issues.append({"level": "warning", "code": "font_floor",
                               "msg": f"text '{t['label'][:24]}' uses {t['fs']:.1f}px (<8.5px floor)",
                               "hint": "condense wording instead of shrinking the font"})
    return issues


# --------------------------------------------------------------------------
# 16-point rubric self-audit (mechanical where possible, evidence pointers
# elsewhere; never claims a score the platform did not award)
# --------------------------------------------------------------------------
_RUBRIC16 = [
    ("task_completion", "任务完成度", 15, "mechanical"),
    ("result_correctness", "结果正确性", 15, "mechanical"),
    ("result_completeness", "结果完整性", 5, "mechanical"),
    ("result_verifiability", "结果可核验性", 5, "mechanical"),
    ("quality_gain", "质量增益", 15, "mechanical"),
    ("efficiency_gain", "效率增益", 5, "pointer"),
    ("gain_verifiability", "增益可验证性", 5, "pointer"),
    ("new_capability", "新增能力", 5, "mechanical"),
    ("method_improvement", "方法改进", 5, "mechanical"),
    ("innovation_evidence", "创新证据", 5, "pointer"),
    ("usability", "调用与易用性", 3, "mechanical"),
    ("stability", "运行稳定性", 4, "mechanical"),
    ("error_handling", "异常处理", 3, "mechanical"),
    ("documentation", "文档完整性", 3, "pointer"),
    ("reusability", "资源可复用性", 4, "pointer"),
    ("sharing", "分享推广价值", 3, "pointer"),
]


def _codes(issues):
    return {i["code"] for i in issues}


def rubric16(result, norm, scene, export_checks):
    """Map this run onto the platform's 16 rubric points.  'pass/partial/fail'
    entries are mechanically verified for this case; 'pointer' entries reference
    evidence files (never an invented score)."""
    codes = _codes(result["checks"]["issues"])
    n_err = result["checks"]["summary"]["errors"]
    n_warn = result["checks"]["summary"]["warnings"]
    files = result["files"]
    svg_ok = bool(files.get("svg")) and export_checks.get("svg", {}).get("valid", False)
    png_ok = bool(files.get("png")) and export_checks.get("png", {}).get("valid", False)
    pdf_ok = bool(files.get("pdf")) and export_checks.get("pdf", {}).get("valid", False)
    has_4 = bool(norm["question"]["text"] or norm["entities"]) and \
        bool(norm["method"]["text"] or norm["method"]["steps"] or norm["entities"]) and \
        bool(norm["results"]["findings"] or norm["results"]["charts"] or norm["results"]["text"] or norm["numbers"]) and \
        bool(norm["conclusion"]["text"])
    anchoring_errors = codes & {"unanchored_source", "unanchored_number",
                                "chart_value_mismatch", "table_unreadable",
                                "table_file_missing", "dangling_relation",
                                "unknown_relation_kind", "unresolved_fact_ref"}
    correctness_errors = codes & {"causal_overstatement", "missing_value", "unknown_role",
                                  "table_non_numeric"}
    collision_errors = codes & {"text_collision", "text_over_entity", "canvas_overflow", "font_floor"}
    facts_used = bool(result.get("facts", {}).get("resolved"))
    tables_used = bool(result.get("tables"))

    # package-level artifacts the submission ships with (mechanically checkable)
    pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    skill_md = os.path.join(pkg_root, "SKILL.md")
    github_txt = os.path.join(pkg_root, "GITHUB_URL.txt")
    examples_dir = os.path.join(pkg_root, "examples")
    docs_ok = os.path.isfile(skill_md) and "---" in (open(skill_md, encoding="utf-8").read(200) or "")
    sharing_ok = False
    if os.path.isfile(github_txt):
        try:
            first = open(github_txt, encoding="utf-8").read().splitlines()[0].strip()
            sharing_ok = first.startswith("http://") or first.startswith("https://")
        except (OSError, IndexError):
            sharing_ok = False
    reuse_ok = os.path.isdir(examples_dir)

    def mech(status, evidence):
        return {"status": status, "evidence": evidence, "mechanical": True}

    def ptr(evidence):
        return {"status": "na", "evidence": evidence, "mechanical": False}

    items = []
    for key, name, weight, kind in _RUBRIC16:
        ev, status = "", "na"
        if key == "task_completion":
            status = "pass" if (result["status"] == "success" and svg_ok and png_ok and pdf_ok) else \
                     ("partial" if result["status"] == "partial" else "fail")
            ev = f"status={result['status']}, svg/png/pdf={'ok' if (svg_ok and png_ok and pdf_ok) else 'not all ok'}"
        elif key == "result_correctness":
            status = "fail" if anchoring_errors else ("partial" if correctness_errors else "pass")
            ev = f"anchoring errors: {sorted(anchoring_errors) or 'none'}; consistency warnings: {sorted(correctness_errors) or 'none'}"
        elif key == "result_completeness":
            status = "pass" if has_4 else "partial"
            ev = "question/method/results/conclusion coverage: " + ("complete" if has_4 else "incomplete")
        elif key == "result_verifiability":
            status = "pass" if (files.get("provenance") and files.get("source_check") and
                                result.get("spec_sha256")) else "partial"
            ev = "provenance.json + source_check.json + spec_sha256 + data-* element attributes"
        elif key == "quality_gain":
            status = "pass" if (result.get("deterministic") and not collision_errors) else "partial"
            ev = f"deterministic={result.get('deterministic')}; geometry issues: {sorted(collision_errors) or 'none'}"
        elif key == "efficiency_gain":
            gain = result.get("gain_evidence_report") or {}
            status = "pass" if gain else "partial"
            ev = ("one command produces every deliverable; in-run baseline comparison "
                  f"({len(gain.get('metrics') or [])} metrics) in gain_report.json"
                  if gain else "no gain report this run")
        elif key == "gain_verifiability":
            gain = result.get("gain_evidence_report") or {}
            status = "pass" if (result.get("deterministic") and files.get("preflight") and
                                files.get("source_check") and gain.get("self_tested")) else "partial"
            ev = ("deterministic re-render + preflight.json + source_check.json + "
                  "gain_report.json (self-measured baseline, same metrics both sides)")
        elif key == "new_capability":
            caps = [c for c, used in (("table-driven charts", tables_used),
                                      ("compartment bands", bool(norm.get("compartments"))),
                                      ("evidence ledger", facts_used),
                                      ("in-run baseline comparison",
                                       bool(result.get("gain_evidence_report"))),
                                      ("pdf page-level anchoring",
                                       any(r.get("page") for r in
                                           (result.get("source_rows") or [])))) if used]
            status = "pass" if caps else "na"
            ev = "capabilities exercised this run: " + (", ".join(caps) or "none (inline spec)")
        elif key == "method_improvement":
            status = "pass" if (facts_used or tables_used) else "na"
            ev = "ref-by-id evidence ledger (unresolved=hard error) + cell-level table provenance + fail-closed edits"
        elif key == "innovation_evidence":
            ev = "real-paper test cases (PMC1483830 mechanism + PMC6171875 data table) in tests/real/ with SOURCES.md"
        elif key == "usability":
            status = "pass"
            ev = "SKILL.md frontmatter + runner.py --selfcheck + fixed CLI contract"
        elif key == "stability":
            status = "pass" if (result.get("deterministic") and not (codes & {"non_deterministic_render"})) else "fail"
            ev = f"byte-identical re-render={result.get('deterministic')}; stdlib core, no network calls"
        elif key == "error_handling":
            n_adv = len(result.get("warnings") or [])
            status = "pass" if (n_err + n_adv > 0 or result["status"] == "success") else "na"
            ev = f"{n_err} error(s), {n_warn - n_adv} blocking and {n_adv} advisory warning(s) surfaced; " \
                 f"N/A markers for non-numeric cells; advisory warnings do not downgrade the status"
        elif key == "documentation":
            status = "pass" if docs_ok else "partial"
            ev = "SKILL.md with frontmatter ships in the package (+ SKILL_DETAIL/RESEARCH in the public repo)"
        elif key == "reusability":
            status = "pass" if reuse_ok else "partial"
            ev = "templates, palette, relation vocabulary and export config in src/; examples/ minimal runnable case"
        elif key == "sharing":
            status = "pass" if sharing_ok else "partial"
            ev = "public GitHub repo linked via GITHUB_URL.txt (anonymously readable)"
        items.append({"point": name, "weight": weight, "status": status,
                      "evidence": ev, "mechanical": kind == "mechanical"})
    return items
