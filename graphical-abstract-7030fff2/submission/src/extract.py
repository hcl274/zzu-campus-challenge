"""Normalize the agent's spec.json and detect scientific-consistency issues.

The agent writes the science; this module turns it into a fixed internal shape
and flags anything that would misrepresent the source material (missing four
elements, causal overstatement, unanchored numbers, missing units/baselines,
dangling relations, ambiguous entities).
"""

import re

from model import (NON_CAUSAL_KINDS, RELATION_KINDS, ENTITY_ROLES, ITALIC_ROLES,
                   MEMBRANE_ROLES, DEFAULT_COMPARTMENTS)


def _as_list(v):
    if v is None:
        return []
    if isinstance(v, list):
        return v
    return [v]


def _norm_text(s):
    s = str(s)
    s = re.sub(r"\s+", "", s)
    for a, b in (("×", "x"), ("−", "-"), ("–", "-"), ("−", "-"), ("·", "."),
                 ("，", ","), ("。", "."), ("：", ":"), ("（", "("), ("）", ")"),
                 ("％", "%"), ("～", "~")):
        s = s.replace(a, b)
    return s.lower()


def _norm_sources(sources):
    out = []
    for s in _as_list(sources):
        if isinstance(s, str):
            out.append({"quote": s, "locator": ""})
        elif isinstance(s, dict):
            if s.get("ref") and not (s.get("quote") or s.get("text")):
                # evidence-ledger reference: expanded later by the runner
                out.append({"ref": str(s["ref"]), "quote": "", "locator": "",
                            "note": str(s.get("note") or "")})
                continue
            q = s.get("quote") or s.get("text") or ""
            loc = s.get("locator") or s.get("location") or s.get("where") or ""
            out.append({"quote": str(q), "locator": str(loc)})
    return out


def _norm_compartments(spec):
    """Normalize spec.compartments (optional); returns (list, issues)."""
    out, issues = [], []
    declared = _as_list(spec.get("compartments"))
    if not declared:
        return out, issues
    seen = set()
    for i, c in enumerate(declared):
        if not isinstance(c, dict):
            continue
        cid = str(c.get("id") or c.get("compartment_id") or "")
        if not cid or cid in seen:
            issues.append({"level": "warning", "code": "bad_compartment",
                           "msg": f"compartment entry {i} has missing/duplicate id"})
            continue
        seen.add(cid)
        style = str(c.get("style") or "")
        if style not in ("", "membrane", "dashed"):
            issues.append({"level": "warning", "code": "bad_compartment_style",
                           "msg": f"compartment '{cid}' style '{style}' unknown; allowed: membrane, dashed"})
        out.append({"id": cid, "label": str(c.get("label") or cid),
                    "order": c.get("order", i), "style": style or None})
    return out, issues


def _norm_numbers(spec):
    out = []
    for n in _as_list(spec.get("numbers")):
        if not isinstance(n, dict):
            continue
        v = n.get("value")
        if v is None:
            continue
        out.append({
            "value": v,
            "unit": str(n.get("unit") or ""),
            "context": str(n.get("context") or n.get("label") or ""),
            "sources": _norm_sources(n.get("sources")),
        })
    return out


def _norm_scale_bar(sb):
    """Optional scale bar: length + unit must come from the source material."""
    if not isinstance(sb, dict):
        return None
    length = sb.get("length", sb.get("value"))
    if length is None:
        return None
    return {"length": length, "unit": str(sb.get("unit") or ""),
            "label": str(sb.get("label") or ""),
            "panel": str(sb.get("panel") or ""),
            "sources": _norm_sources(sb.get("sources"))}


def _norm_edit_source(es):
    """Normalize the provided-figure edit workorder (source-preserving edit)."""
    if not isinstance(es, dict):
        return None
    ops = []
    for o in _as_list(es.get("ops")):
        if isinstance(o, dict) and o.get("op"):
            ops.append({"op": str(o["op"]), "id": str(o.get("id") or ""),
                        "value": str(o.get("value") or ""),
                        "pattern": str(o.get("pattern") or ""),
                        "reason": str(o.get("reason") or ""),
                        "evidence": _norm_sources(o.get("evidence"))})
    return {"file": str(es.get("file") or ""), "ops": ops,
            "evidence": _norm_sources(es.get("evidence"))}


def _norm_charts(spec, issues):
    """Normalize chart definitions; support table-driven (source_file + columns)
    and legacy inline series/categories.  Charts may be declared at top level
    or under results.charts (documented schema); top level wins on id clash."""
    defs = list(_as_list(spec.get("charts"))) + \
        list(_as_list((spec.get("results") or {}).get("charts")))
    seen_ids = set()
    out = []
    for ch in defs:
        if not isinstance(ch, dict):
            continue
        cid = str(ch.get("id") or ch.get("chart_id") or f"chart{len(out) + 1}")
        if cid in seen_ids:
            continue  # top-level definition wins over results.charts duplicate
        seen_ids.add(cid)
        kind = str(ch.get("kind") or ch.get("type") or "bar")
        if kind not in ("bar", "line", "points"):
            issues.append({"level": "warning", "code": "unknown_chart_kind",
                           "msg": f"chart '{cid}' kind '{kind}' unknown; using bar"})
            kind = "bar"
        src_file = ch.get("source_file")
        if src_file and not (ch.get("category_column") and ch.get("value_column")):
            issues.append({"level": "error", "code": "table_columns_missing",
                           "msg": f"chart '{cid}' declares source_file but lacks category_column/value_column"})
        sig = []
        for sg in _as_list(ch.get("significance")):
            if isinstance(sg, dict):
                sig.append({"a": str(sg.get("a") or ""), "b": str(sg.get("b") or ""),
                            "label": str(sg.get("label") or "*")})
        out.append({
            "id": cid,
            "kind": kind,
            "title": str(ch.get("title") or ""),
            "unit": str(ch.get("unit") or ""),
            "x_label": str(ch.get("x_label") or ch.get("xlabel") or ""),
            "y_label": str(ch.get("y_label") or ch.get("ylabel") or ""),
            "source_file": str(src_file) if src_file else "",
            "category_column": str(ch.get("category_column") or ""),
            "value_column": str(ch.get("value_column") or ""),
            "error_column": str(ch.get("error_column") or ""),
            "lower_column": str(ch.get("lower_column") or ""),
            "upper_column": str(ch.get("upper_column") or ""),
            "categories": [str(c) for c in _as_list(ch.get("categories"))],
            "series": [s for s in _as_list(ch.get("series")) if isinstance(s, dict)],
            "significance": sig,
            "sources": _norm_sources(ch.get("sources") or ch.get("source")),
        })
    return out


def _panel_items(spec):
    """Collect entities/relations/chart refs from explicit spec.panels (schema 2)."""
    ents, rels, chart_refs, panel_meta = [], [], {}, []
    for p in _as_list(spec.get("panels")):
        if not isinstance(p, dict):
            continue
        pid = str(p.get("id") or "")
        role = str(p.get("role") or "")
        for it in _as_list(p.get("items")):
            if not isinstance(it, dict):
                continue
            k = str(it.get("kind") or "")
            if k == "entity":
                ents.append(it)
            elif k == "relation":
                rels.append(it)
            elif k == "chart":
                cid = str(it.get("chart_id") or it.get("id") or "")
                if cid:
                    chart_refs.setdefault(cid, []).append({
                        "panel": pid, "title": str(it.get("title") or ""),
                        "sources": _norm_sources(it.get("sources"))})
        panel_meta.append({
            "id": pid, "role": role, "title": str(p.get("title") or ""),
            "text": str(p.get("text") or ""),
            "sources": _norm_sources(p.get("sources")),
        })
    return ents, rels, chart_refs, panel_meta


def _panel_section(panel_meta, role):
    for p in panel_meta:
        if p["role"] == role:
            return p
    return None


def normalize_spec(spec):
    """Return (normalized_dict, issues)."""
    if not isinstance(spec, dict):
        spec = {}
    issues = []
    style = spec.get("style") or {}
    canvas = spec.get("canvas") or {}

    q = spec.get("question") or {}
    m = spec.get("method") or {}
    r = spec.get("results") or {}
    c = spec.get("conclusion") or {}
    if isinstance(q, str):
        q = {"text": q}
    if isinstance(m, str):
        m = {"text": m}
    if isinstance(r, str):
        r = {"text": r}
    if isinstance(c, str):
        c = {"text": c}

    compartments, comp_issues = _norm_compartments(spec)
    issues.extend(comp_issues)
    panel_ents, panel_rels, chart_refs, panel_meta = _panel_items(spec)

    # schema-2 panels: derive the four elements when the spec has no explicit
    # question/method/results/conclusion sections
    if panel_meta and not (q or m or r or c):
        qp = _panel_section(panel_meta, "question")
        mp = _panel_section(panel_meta, "method")
        rp = _panel_section(panel_meta, "results")
        cp = _panel_section(panel_meta, "conclusion")
        mech = next((p for p in panel_meta if p["role"] == "mechanism"), None)
        q = {"text": (qp["text"] if qp else "") or spec.get("goal") or spec.get("subject") or "",
             "sources": (qp["sources"] if qp else [])}
        m = {"text": (mp["text"] if mp else "") or (mech["title"] if mech else "") or "",
             "steps": [], "sources": (mp["sources"] if mp else [])}
        r = {"text": (rp["text"] if rp else ""), "findings": [],
             "charts": [], "sources": (rp["sources"] if rp else [])}
        c = {"text": (cp["text"] if cp else ""), "qualification": "",
             "sources": (cp["sources"] if cp else [])}

    norm = {
        "schema": str(spec.get("schema") or "1"),
        "title": spec.get("title") or "",
        "layout": spec.get("layout") or "flow",
        "style": style,
        "canvas": canvas,
        "compartments": compartments,
        "numbers": _norm_numbers(spec),
        "facts_file": str(spec.get("facts_file") or ""),
        "facts": spec.get("facts") if isinstance(spec.get("facts"), dict) else None,
        "edit_source": _norm_edit_source(spec.get("edit_source")),
        "scale_bar": _norm_scale_bar(spec.get("scale_bar")),
        "requires_scale_bar": bool(spec.get("requires_scale_bar")),
        "deliverables": [str(d) for d in _as_list(spec.get("deliverables"))],
        "question": {
            "heading": q.get("heading") or "研究问题",
            "text": str(q.get("text") or q.get("label") or ""),
            "sources": _norm_sources(q.get("sources")),
        },
        "method": {
            "heading": m.get("heading") or "方法",
            "text": str(m.get("text") or ""),
            "steps": [{"label": str(st.get("label") or st.get("text") or ""),
                       "sources": _norm_sources(st.get("sources"))}
                      for st in _as_list(m.get("steps")) if isinstance(st, dict)],
            "sources": _norm_sources(m.get("sources")),
        },
        "results": {
            "heading": r.get("heading") or "核心结果",
            "text": str(r.get("text") or ""),
            "findings": [
                {"label": str(f.get("label") or f.get("text") or ""),
                 "value": f.get("value"),
                 "unit": str(f.get("unit") or ""),
                 "baseline": str(f.get("baseline") or f.get("comparison") or ""),
                 "sources": _norm_sources(f.get("sources"))}
                for f in _as_list(r.get("findings")) if isinstance(f, dict)
            ],
            "charts": _norm_charts(spec, issues),
            "sources": _norm_sources(r.get("sources")),
        },
        "conclusion": {
            "heading": c.get("heading") or "结论",
            "text": str(c.get("text") or ""),
            "qualification": str(c.get("qualification") or c.get("limit") or ""),
            "sources": _norm_sources(c.get("sources")),
        },
        "entities": [],
        "relations": [],
        "panels": panel_meta,
        "chart_refs": chart_refs,
        "edits": _as_list(spec.get("edits")),
        "materials": _as_list(spec.get("materials")),
    }

    # entities (top-level + panel items; dedupe by id keeps first occurrence)
    seen_ents = set()
    for e in _as_list(spec.get("entities")) + panel_ents:
        if not isinstance(e, dict):
            continue
        eid = str(e.get("id") or "")
        if not eid:
            issues.append({"level": "error", "code": "entity_no_id",
                           "msg": "entity without id", "hint": "assign a stable id"})
            continue
        if eid in seen_ents:
            continue
        seen_ents.add(eid)
        role = str(e.get("role") or e.get("type") or "")
        comp = str(e.get("compartment") or "")
        if role and role not in ENTITY_ROLES:
            issues.append({"level": "warning", "code": "unknown_role",
                           "msg": f"entity {eid} has unknown role '{role}'",
                           "hint": "use one of " + ",".join(sorted(ENTITY_ROLES))})
        if comp and compartments and comp not in {c["id"] for c in compartments}:
            issues.append({"level": "warning", "code": "dangling_compartment",
                           "msg": f"entity {eid} compartment '{comp}' not in declared compartments"})
        if role in MEMBRANE_ROLES and comp and comp != "membrane":
            issues.append({"level": "info", "code": "membrane_role_mismatch",
                           "msg": f"entity {eid} role '{role}' should sit in compartment 'membrane' (given '{comp}')"})
        norm["entities"].append({
            "id": eid,
            "label": str(e.get("label") or eid),
            "role": role,
            "compartment": comp,
            "sources": _norm_sources(e.get("sources")),
            "uncertainty": str(e.get("uncertainty") or ""),
        })

    # relations (top-level + panel items)
    for rel in _as_list(spec.get("relations")) + panel_rels:
        if not isinstance(rel, dict):
            continue
        rid = str(rel.get("id") or f"rel{len(norm['relations']) + 1}")
        kind = str(rel.get("kind") or rel.get("type") or "associates")
        if kind not in RELATION_KINDS:
            issues.append({"level": "error", "code": "unknown_relation_kind",
                           "msg": f"relation {rid} has unknown kind '{kind}'",
                           "hint": "use one of " + ",".join(sorted(RELATION_KINDS))})
            kind = "associates"
        norm["relations"].append({
            "id": rid,
            "source": str(rel.get("source") or ""),
            "target": str(rel.get("target") or ""),
            "kind": kind,
            "label": str(rel.get("label") or ""),
            "sources": _norm_sources(rel.get("sources")),
        })

    # charts referenced from panels that have no top-level definition
    for cid, refs in chart_refs.items():
        if any(ch["id"] == cid for ch in norm["results"]["charts"]):
            continue
        issues.append({"level": "error", "code": "chart_ref_unresolved",
                       "msg": f"panel references chart '{cid}' but no chart definition found"})

    return norm, issues


def _has_causal_word(text):
    t = _norm_text(text)
    for w in ("cause", "causes", "caused", "导致", "引起", "促进", "驱动", "显著提高", "显著降低",
              "上调", "下调", "induces", "drives", "increases", "decreases"):
        if w in t:
            return True
    return False


def detect_causal_overstatement(relations):
    """correlates/associates edges whose label uses causal language."""
    issues = []
    for r in relations:
        if r["kind"] in NON_CAUSAL_KINDS and r["label"] and _has_causal_word(r["label"]):
            issues.append({
                "level": "warning", "code": "causal_overstatement",
                "msg": f"relation {r['id']} is '{r['kind']}' but its label uses causal language",
                "hint": "reword to association, or change kind if causation is evidenced",
            })
    return issues


def collect_numbers(spec):
    """Collect every numeric token the figure would display, with provenance.

    Returns a list of dicts {value, where, sources}.  Each number token is
    re-anchored by the runner (strict number check): against the text material,
    against its own expanded evidence-ledger facts, or against a data table cell.
    """
    nums = []
    def add_text(s, where):
        for m in re.finditer(r"\d+(?:\.\d+)?", str(s)):
            nums.append({"value": m.group(0), "where": where, "sources": []})
    def add_value(v, where, sources=None):
        v = str(v).strip()
        if v and re.search(r"\d", v):
            # keep a whole numeric value like "0.8" (not sub-tokenize)
            m = re.search(r"\d+(?:\.\d+)?", v)
            if m:
                nums.append({"value": m.group(0), "where": where,
                             "sources": list(sources or [])})
    if spec.get("title"):
        add_text(spec["title"], "title")
    for sec in ("question", "conclusion"):
        add_text(spec[sec].get("text"), f"{sec}.text")
        add_text(spec[sec].get("qualification"), f"{sec}.qualification")
    add_text(spec["method"].get("text"), "method.text")
    for st in spec["method"].get("steps", []):
        add_text(st["label"], "method.step")
    for f in spec["results"].get("findings", []):
        add_value(f["value"], "results.finding.value", f.get("sources"))
        add_text(f["label"], "results.finding.label")
        add_text(f["baseline"], "results.finding.baseline")
    for ch in spec["results"].get("charts", []):
        add_text(ch.get("title"), "chart.title")
        if not ch.get("source_file"):  # table-driven chart values are cell-anchored by the runner
            for s in _as_list(ch.get("series")):
                if isinstance(s, dict):
                    for v in _as_list(s.get("values")):
                        add_value(v, "chart.series.value", ch.get("sources"))
        for cat in _as_list(ch.get("categories")):
            add_text(cat, "chart.category")
    for n in spec.get("numbers", []):
        add_value(n["value"], f"number.{str(n.get('context') or '')[:40]}", n["sources"])
    sb = spec.get("scale_bar")
    if isinstance(sb, dict) and sb.get("length") is not None:
        # the scale-bar length is a number on the figure: it must be anchored too
        add_value(sb["length"], "scale_bar.length", sb.get("sources"))
    for e in spec["entities"]:
        add_text(e["label"], f"entity.{e['id']}.label")
    for r in spec["relations"]:
        add_text(r["label"], f"relation.{r['id']}.label")
    # dedupe keeping order
    seen, out = set(), []
    for n in nums:
        key = _norm_text(n["value"])
        if key and key not in seen:
            seen.add(key)
            out.append(n)
    return out


def check_spec(norm, issues=None):
    """Top-level structural/scientific checks on a normalized spec."""
    out = list(issues or [])
    # 1. four elements
    if not norm["question"]["text"]:
        out.append({"level": "error", "code": "missing_question",
                    "msg": "research question is empty", "hint": "state the question from the material"})
    if not norm["method"]["text"] and not norm["method"]["steps"]:
        out.append({"level": "error", "code": "missing_method",
                    "msg": "method is empty", "hint": "state the method/route"})
    if not norm["results"]["findings"] and not norm["results"]["charts"] and not norm["results"]["text"]:
        out.append({"level": "error", "code": "missing_results",
                    "msg": "core results are empty", "hint": "state the supported main findings"})
    if not norm["conclusion"]["text"]:
        out.append({"level": "warning", "code": "missing_conclusion",
                    "msg": "conclusion is empty", "hint": "state the supported conclusion and its limits"})

    # 2. source coverage.  The four elements, every finding and every chart are
    #    content claims: a missing locator there is blocking (the claim cannot be
    #    verified).  Secondary elements (method steps, entities, relations) get an
    #    advisory note so the reviewer sees the gap without the whole deliverable
    #    being read as incomplete.
    def check_sources(label, sources, where, code="missing_source"):
        if not sources:
            out.append({"level": "warning", "code": code,
                        "msg": f"{where} '{label}' has no source locator"})
    check_sources(norm["question"]["text"], norm["question"]["sources"], "question")
    # a section may carry its sources on the section itself or on each item; only
    # a section with neither is a provenance gap
    if (norm["method"]["text"] or norm["method"]["steps"]) and \
            not any(st.get("sources") for st in norm["method"]["steps"]):
        check_sources("method", norm["method"]["sources"], "method")
    if (norm["results"]["text"] or norm["results"]["findings"] or norm["results"]["charts"]) and \
            not (any(f.get("sources") for f in norm["results"]["findings"])
                 or any(ch.get("sources") or ch.get("source") for ch in norm["results"]["charts"])):
        check_sources("results", norm["results"]["sources"], "results")
    if norm["conclusion"]["text"]:
        check_sources("conclusion", norm["conclusion"]["sources"], "conclusion")
    for st in norm["method"]["steps"]:
        check_sources(st["label"], st["sources"], "method step",
                      code="element_source_missing")
    for f in norm["results"]["findings"]:
        check_sources(f["label"], f["sources"], "finding")
    for ch in norm["results"]["charts"]:
        if not ch.get("source") and not ch.get("sources"):
            out.append({"level": "warning", "code": "missing_source",
                        "msg": f"chart '{ch.get('id', '?')}' has no source"})
    for e in norm["entities"]:
        check_sources(e["label"], e["sources"], "entity", code="element_source_missing")
    for r in norm["relations"]:
        check_sources(r["label"], r["sources"], "relation", code="element_source_missing")

    # 3. units / baselines / missing values
    for f in norm["results"]["findings"]:
        if f["value"] is not None and not f["unit"]:
            out.append({"level": "info", "code": "missing_unit",
                        "msg": f"finding '{f['label']}' has a value but no unit"})
        if f["baseline"] and f["value"] is None:
            out.append({"level": "warning", "code": "missing_value",
                        "msg": f"finding '{f['label']}' names a baseline but carries no value",
                        "hint": "recover the number from the material or drop the comparison"})
        if f["baseline"]:
            continue
    # comparison baseline: a "comparison" template expects each finding to name its baseline
    if norm["layout"] in ("comparison", "center"):
        for f in norm["results"]["findings"]:
            if not f["baseline"]:
                out.append({"level": "warning", "code": "unclear_baseline",
                            "msg": f"finding '{f['label']}' has no comparison baseline",
                            "hint": "name the control/reference group"})

    # 4. dangling relations + duplicate ids
    ids = {e["id"] for e in norm["entities"]}
    for r in norm["relations"]:
        if r["source"] not in ids or r["target"] not in ids:
            out.append({"level": "error", "code": "dangling_relation",
                        "msg": f"relation {r['id']} references unknown entity"})
    labels = {}
    for e in norm["entities"]:
        key = _norm_text(e["label"])
        if key in labels and labels[key] != e["id"]:
            out.append({"level": "warning", "code": "ambiguous_entity",
                        "msg": f"entities {labels[key]} and {e['id']} share label '{e['label']}'"})
        labels.setdefault(key, e["id"])

    # 5. causal overstatement
    out.extend(detect_causal_overstatement(norm["relations"]))

    return out
