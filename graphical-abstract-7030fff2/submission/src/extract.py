"""Normalize the agent's spec.json and detect scientific-consistency issues.

The agent writes the science; this module turns it into a fixed internal shape
and flags anything that would misrepresent the source material (missing four
elements, causal overstatement, unanchored numbers, missing units/baselines,
dangling relations, ambiguous entities).
"""

import re

from model import NON_CAUSAL_KINDS, RELATION_KINDS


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
            q = s.get("quote") or s.get("text") or ""
            loc = s.get("locator") or s.get("location") or s.get("where") or ""
            out.append({"quote": str(q), "locator": str(loc)})
    return out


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

    norm = {
        "title": spec.get("title") or "",
        "layout": spec.get("layout") or "flow",
        "style": style,
        "canvas": canvas,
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
            "charts": [f for f in _as_list(r.get("charts")) if isinstance(f, dict)],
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
        "edits": _as_list(spec.get("edits")),
        "materials": _as_list(spec.get("materials")),
    }

    # entities
    for e in _as_list(spec.get("entities")):
        if not isinstance(e, dict):
            continue
        eid = str(e.get("id") or "")
        if not eid:
            issues.append({"level": "error", "code": "entity_no_id",
                           "msg": "entity without id", "hint": "assign a stable id"})
            continue
        norm["entities"].append({
            "id": eid,
            "label": str(e.get("label") or eid),
            "role": str(e.get("role") or e.get("type") or ""),
            "sources": _norm_sources(e.get("sources")),
            "uncertainty": str(e.get("uncertainty") or ""),
        })

    # relations
    for rel in _as_list(spec.get("relations")):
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

    Returns a list of dicts {value, where}.  Each number token is re-anchored
    verbatim into the source material by the runner (strict number check).
    """
    nums = []
    def add_text(s, where):
        for m in re.finditer(r"\d+(?:\.\d+)?", str(s)):
            nums.append({"value": m.group(0), "where": where})
    def add_value(v, where):
        v = str(v).strip()
        if v and re.search(r"\d", v):
            # keep a whole numeric value like "0.8" (not sub-tokenize)
            m = re.search(r"\d+(?:\.\d+)?", v)
            if m:
                nums.append({"value": m.group(0), "where": where})
    if spec.get("title"):
        add_text(spec["title"], "title")
    for sec in ("question", "conclusion"):
        add_text(spec[sec].get("text"), f"{sec}.text")
        add_text(spec[sec].get("qualification"), f"{sec}.qualification")
    add_text(spec["method"].get("text"), "method.text")
    for st in spec["method"].get("steps", []):
        add_text(st["label"], "method.step")
    for f in spec["results"].get("findings", []):
        add_value(f["value"], "results.finding.value")
        add_text(f["label"], "results.finding.label")
        add_text(f["baseline"], "results.finding.baseline")
    for ch in spec["results"].get("charts", []):
        add_text(ch.get("title"), "chart.title")
        for s in _as_list(ch.get("series")):
            if isinstance(s, dict):
                for v in _as_list(s.get("values")):
                    add_value(v, "chart.series.value")
        for cat in _as_list(ch.get("categories")):
            add_text(cat, "chart.category")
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

    # 2. source coverage
    def check_sources(label, sources, where):
        if not sources:
            out.append({"level": "warning", "code": "missing_source",
                        "msg": f"{where} '{label}' has no source locator"})
    check_sources(norm["question"]["text"], norm["question"]["sources"], "question")
    for f in norm["results"]["findings"]:
        check_sources(f["label"], f["sources"], "finding")
    for ch in norm["results"]["charts"]:
        if not ch.get("source") and not ch.get("sources"):
            out.append({"level": "warning", "code": "missing_source",
                        "msg": f"chart '{ch.get('id', '?')}' has no source"})
    for e in norm["entities"]:
        check_sources(e["label"], e["sources"], "entity")
    for r in norm["relations"]:
        check_sources(r["label"], r["sources"], "relation")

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
