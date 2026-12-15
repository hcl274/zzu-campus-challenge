#!/usr/bin/env python3
"""Status policy: one honest status, mapped onto the case's own vocabulary.

Two rules drive everything here:

1.  A run is *complete* only when the contract fields are all filled, the
    fail-level checks pass and the required deliverables exist. Advisory
    findings (``severity=review``, renderer-unknown, font substitution) never
    downgrade the status - they go to ``warnings`` / ``uncertainty``.
2.  The reported ``status`` string must be a value the case's
    ``output_contract`` actually declares. When the contract declares an enum
    we map our internal state onto it, never inventing a value and never
    overstating success (see :func:`map_status`).

Importable without side effects; also runnable as a CLI for inspection:

    python3 scripts/status_policy.py --case /input/case.json \
        --qa out/qa_report.json --verify work/verify_report.json --pptx out/deck.pptx
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

INTERNAL_STATES = ("complete", "partial", "blocked", "failed")
_RANK = {"failed": 0, "blocked": 1, "partial": 2, "complete": 3}


def _norm(value):
    return re.sub(r"[^a-z0-9]", "", str(value).lower())



# Synonyms per internal state. Matching is on a normalized form (lowercase,
# non-alphanumerics stripped) so "in-progress", "In Progress" and "in_progress"
# all match.
_SYNONYMS = {
    "complete": ("complete", "completed", "completion", "success", "succeeded",
                 "done", "ok", "passed", "pass", "finished", "ready",
                 "delivered", "full", "successwithwarnings"),
    "partial": ("partial", "incomplete", "partiallycomplete", "inprogress",
                "degraded", "draft", "partialsuccess", "mostlycomplete",
                "partialdeliverable", "incompletebutusable"),
    "blocked": ("blocked", "cannotdetermine", "undetermined", "undeterminable",
                "inputblocked", "notdeterminable", "needsinput", "unavailable",
                "skipped", "notattempted", "cannotbedetermined"),
    "failed": ("failed", "failure", "fail", "error", "errored", "crashed",
               "invalid", "aborted"),
}
_NORM_SYNONYMS = {k: {_norm(v) for v in vs} for k, vs in _SYNONYMS.items()}


def _norm(value):
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


# --------------------------------------------------------------------------- #
# Contract introspection
# --------------------------------------------------------------------------- #
def contract_status_enum(case):
    """Return the status enum declared by the case's output_contract, or None.

    Handles the shapes seen in real case files: a plain field map, a JSON-Schema
    object (``properties`` / ``fields``), a list of field descriptors, and a
    bare list of names.
    """
    if not isinstance(case, dict):
        return None
    contract = case.get("output_contract") or case.get("outputContract")
    descriptor = _field_descriptor(contract, "status")
    enum = None
    if isinstance(descriptor, dict):
        enum = descriptor.get("enum")
    if enum is None and isinstance(case.get("status_enum"), (list, tuple)):
        enum = case["status_enum"]
    if not isinstance(enum, (list, tuple)):
        return None
    values = [str(v) for v in enum if v is not None]
    return values or None


def _field_descriptor(contract, name):
    """Dig out the descriptor of one field from any common contract shape."""
    if not isinstance(contract, (dict, list)):
        return None
    if isinstance(contract, dict):
        props = contract.get("properties")
        if isinstance(props, dict) and name in props:
            return props[name]
        fields = contract.get("fields")
        if isinstance(fields, dict) and name in fields:
            return fields[name]
        if isinstance(fields, list):
            for item in fields:
                if isinstance(item, dict) and (item.get("name") or item.get("key")) == name:
                    return item
                if isinstance(item, str) and item == name:
                    return {}
        if name in contract:
            return contract[name]
        return None
    for item in contract:
        if isinstance(item, str) and item == name:
            return {}
        if isinstance(item, dict) and (item.get("name") or item.get("key")) == name:
            return item
    return None


def contract_field_names(case):
    """Ordered contract field names (same resolution order as the enum lookup)."""
    contract = (case or {}).get("output_contract") or (case or {}).get("outputContract")
    names = []
    if isinstance(contract, dict):
        props = contract.get("properties")
        if isinstance(props, dict):
            names = list(props)
        elif isinstance(contract.get("fields"), dict):
            names = list(contract["fields"])
        elif isinstance(contract.get("fields"), list):
            names = [i if isinstance(i, str) else (i.get("name") or i.get("key"))
                     for i in contract["fields"]]
            names = [n for n in names if n]
        else:
            names = [k for k in contract if not str(k).startswith("$")]
    elif isinstance(contract, list):
        for item in contract:
            if isinstance(item, str):
                names.append(item)
            elif isinstance(item, dict):
                n = item.get("name") or item.get("key") or item.get("field")
                if n:
                    names.append(n)
    seen, out = set(), []
    for n in names:
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


# --------------------------------------------------------------------------- #
# Mapping
# --------------------------------------------------------------------------- #
def map_status(internal, enum):
    """Map an internal state onto the contract's declared enum.

    Returns ``(value, record)``. The record documents exactly how the value was
    chosen so a reviewer can audit it.
    """
    record = {"internal": internal, "enum": list(enum) if enum else None,
              "value": None, "method": None, "note": None}
    if internal not in INTERNAL_STATES:
        internal = "partial"
        record["internal"] = internal
        record["note"] = "unknown internal state; treated as partial"
    if not enum:
        record.update(value=internal, method="no_enum_declared")
        return internal, record

    norm_enum = [(_norm(v), v) for v in enum]
    target = _NORM_SYNONYMS[internal]
    for nv, raw in norm_enum:
        if nv == _norm(internal) or nv in target:
            record.update(value=raw, method="synonym_match")
            return raw, record

    # No declared value means what we mean: report the closest value that does
    # not overstate the outcome (never upgrade a partial run to a success word).
    ranked = []
    for nv, raw in norm_enum:
        rank = None
        for state, syns in _NORM_SYNONYMS.items():
            if nv in syns:
                rank = _RANK[state]
                break
        ranked.append((rank, raw))
    internal_rank = _RANK[internal]
    eligible = [r for r in ranked if r[0] is not None and r[0] <= internal_rank]
    if eligible:
        # highest rank = closest to the truth without overstating it
        best = max(eligible, key=lambda r: r[0])[1]
        record.update(value=best, method="ranked_fallback",
                      note=f"no {internal}-like value in the declared enum; "
                           f"reported the closest non-overstating value")
        return best, record
    unknown = [raw for rank, raw in ranked if rank is None]
    if unknown:
        record.update(value=unknown[0], method="first_unknown_value",
                      note="enum values are not status-like; used the first declared "
                           "value and documented the mapping")
        return unknown[0], record
    record.update(value=enum[0], method="enum_first_value",
                  note="no mappable value; used the first declared value")
    return enum[0], record


# --------------------------------------------------------------------------- #
# Classification
# --------------------------------------------------------------------------- #
def _fail_count(report, type_filter=None):
    issues = (report or {}).get("issues", []) or []
    return sum(1 for i in issues
               if i.get("severity", "fail") == "fail"
               and (type_filter is None or i.get("type") in type_filter))


def _review_count(report):
    issues = (report or {}).get("issues", []) or []
    return sum(1 for i in issues if i.get("severity") == "review")


def _file_ok(path, kind=None):
    """Existence + a cheap integrity probe (a truncated file is not a deliverable)."""
    if not path:
        return False
    p = Path(str(path))
    try:
        if not p.exists() or p.stat().st_size == 0:
            return False
        if kind == "pptx" or p.suffix.lower() == ".pptx":
            import zipfile
            with zipfile.ZipFile(p) as z:
                if "[Content_Types].xml" not in z.namelist():
                    return False
                bad = z.testzip()
                return bad is None
        if kind == "pdf" or p.suffix.lower() == ".pdf":
            with open(p, "rb") as f:
                return f.read(5).startswith(b"%PDF-")
    except Exception:
        return False
    return True


def classify(*, case=None, spec=None, paper=None, qa=None, verify=None, build=None,
             pptx=None, pdf=None, checklist=None, contract_unmapped=None):
    """Decide the internal status from evidence, with explicit reasons.

    ``checklist`` is the list built by :func:`build_checklist`; when it is not
    supplied the equivalent checks are recomputed from the raw reports.
    """
    reasons, blocking = [], []

    def add(check, outcome, detail="", blocks=False):
        reasons.append({"check": check, "outcome": outcome,
                        "detail": detail, "blocking": bool(blocks)})
        if blocks:
            blocking.append(check)

    paper_error = (paper or {}).get("error")
    pptx_ok = _file_ok(pptx, "pptx")
    pdf_ok = _file_ok(pdf, "pdf")
    rendered = bool((qa or {}).get("rendered"))

    if paper_error:
        add("paper_readable", "fail", f"paper.json error={paper_error}", blocks=True)
    elif paper:
        add("paper_readable", "pass", f"{(paper.get('source') or {}).get('pages', '?')} pages indexed")
    else:
        add("paper_readable", "unverified", "paper.json not supplied", blocks=True)

    if pptx_ok:
        add("editable_deck", "pass", f"{Path(str(pptx)).stat().st_size} bytes")
    else:
        add("editable_deck", "fail", "deck.pptx missing or empty", blocks=True)

    if rendered and pdf_ok:
        add("export_render", "pass", f"pdf={Path(str(pdf)).name}")
    elif (qa or {}).get("issues") and any(
            i.get("type") == "render_failed" for i in qa["issues"]):
        add("export_render", "fail", "renderer failed", blocks=True)
    else:
        add("export_render", "unverified",
            "no renderer / no qa_report: PDF preview not produced", blocks=True)

    if contract_unmapped:
        add("contract_fields", "fail",
            f"{len(contract_unmapped)} contract field(s) unmapped: "
            + ", ".join(str(u.get("key")) for u in contract_unmapped), blocks=True)
    else:
        add("contract_fields", "pass", "every declared field has a value")

    if verify is None:
        add("evidence_verification", "unverified",
            "verify_evidence report missing (not run)", blocks=True)
    else:
        vf = _fail_count(verify)
        add("evidence_verification", "pass" if vf == 0 else "fail",
            f"{vf} fail-level issue(s), {_review_count(verify)} review-level", blocks=vf > 0)

    if qa is None:
        add("layout_qa", "unverified", "qa_report missing (not run)", blocks=True)
    else:
        qf = _fail_count(qa)
        add("layout_qa", "pass" if qf == 0 else "fail",
            f"{qf} fail-level issue(s), {_review_count(qa)} review-level", blocks=qf > 0)

    if checklist:
        failed = [c for c in checklist if c.get("status") == "fail"]
        unver = [c for c in checklist if c.get("status") == "unverified"]
        add("rubric_checklist", "pass" if not failed else "fail",
            f"{len(failed)} fail, {len(unver)} unverified of {len(checklist)}",
            blocks=bool(failed))

    if not pptx_ok:
        if paper_error in ("encrypted", "unparseable", "no_parser", "extract_failed"):
            internal = "blocked"
        else:
            internal = "failed"
    elif blocking:
        internal = "partial"
    else:
        internal = "complete"

    return {"internal": internal, "reasons": reasons, "blocking": blocking,
            "summary": {r["check"]: r["outcome"] for r in reasons}}


# --------------------------------------------------------------------------- #
# Rubric-facing checklist
# --------------------------------------------------------------------------- #
CHECKS = (
    # id, label, rubric element
    ("paper_readable", "论文可读且已索引", "主线"),
    ("editable_deck", "可编辑 PPTX 已生成", "页结构"),
    ("export_render", "PDF/PNG 真实渲染", "导出渲染"),
    ("contract_fields", "契约字段逐字回填", "可核验性"),
    ("evidence_verification", "逐页证据核验（fail 级）", "图表引用"),
    ("layout_qa", "版面 QA（fail 级）", "模板约束"),
    ("narrative_roles", "论文主线必需页齐全", "论文主线"),
    ("page_structure", "一页一主张 / 密度", "页结构"),
    ("figure_table_refs", "图表引用无悬空", "图表引用"),
    ("speaker_notes", "讲稿备注存在", "讲解逻辑"),
)


def build_checklist(*, paper=None, qa=None, verify=None, checklist_internal=None,
                    pptx=None, pdf=None, contract_unmapped=None, narrative=None):
    """One pass/fail/unverified row per rubric element, with the evidence used."""
    rows = []

    def row(cid, status, detail):
        rows.append({"id": cid, "label": dict((c[0], c[1]) for c in CHECKS).get(cid, cid),
                     "status": status, "detail": detail,
                     "blocking": status == "fail"})

    if (paper or {}).get("error"):
        row("paper_readable", "fail", f"paper.json error={paper['error']}")
    elif paper:
        row("paper_readable", "pass",
            f"{(paper.get('source') or {}).get('pages', '?')} pages, "
            f"{len(paper.get('figures', []))} figures, {len(paper.get('tables', []))} tables")
    else:
        row("paper_readable", "unverified", "paper.json not supplied")

    pptx_ok = _file_ok(pptx, "pptx")
    row("editable_deck", "pass" if pptx_ok else "fail",
        f"{Path(str(pptx)).name} " +
        (f"{Path(str(pptx)).stat().st_size} bytes" if pptx_ok else "missing"))

    if (qa or {}).get("rendered") and pdf and Path(str(pdf)).exists():
        row("export_render", "pass", f"pdf={Path(str(pdf)).name}, "
                                     f"previews={(qa or {}).get('preview_count', 0)}")
    elif any((i or {}).get("type") == "render_failed" for i in (qa or {}).get("issues", [])):
        row("export_render", "fail", "renderer failed; no PDF/PNG preview")
    else:
        row("export_render", "unverified",
            "renderer unavailable or qa_report missing; PDF preview not produced")

    if contract_unmapped:
        row("contract_fields", "fail",
            "unmapped: " + ", ".join(str(u.get("key")) for u in contract_unmapped))
    else:
        row("contract_fields", "pass", "every output_contract field carries a value")

    def issues_of(report, types):
        return [i for i in (report or {}).get("issues", []) if i.get("type") in types]

    unverified_q = issues_of(verify, {"unverified_quote"})
    no_ev = issues_of(verify, {"no_evidence"})
    if verify is None:
        row("evidence_verification", "unverified", "verify report missing")
    else:
        bad = [i for i in unverified_q + no_ev if i.get("severity") == "fail"]
        row("evidence_verification", "fail" if bad else "pass",
            f"{len(bad)} quote/evidence failure(s); "
            f"{(verify.get('verified_quotes'))} quotes verified")

    qfail = [i for i in (qa or {}).get("issues", []) if i.get("severity") == "fail"]
    if qa is None:
        row("layout_qa", "unverified", "qa_report missing")
    else:
        row("layout_qa", "fail" if qfail else "pass",
            f"{len(qfail)} fail-level layout issue(s)")

    if narrative:
        missing = narrative.get("missing_roles") or []
        row("narrative_roles", "fail" if missing else "pass",
            ("missing roles: " + ", ".join(missing)) if missing
            else "required roles present: " + ", ".join(narrative.get("required_roles", [])))
    else:
        row("narrative_roles", "unverified", "narrative coverage not computed")

    struct = issues_of(verify, {"density", "empty_slide", "slide_limit", "empty_claim"})
    row("page_structure", "fail" if struct else "pass",
        f"{len(struct)} structure issue(s)")

    dangling = issues_of(verify, {"dangling_ref"})
    if dangling:
        row("figure_table_refs", "fail",
            "; ".join(str(i.get("detail")) for i in dangling[:3]))
    elif (narrative or {}).get("refs_unverified"):
        row("figure_table_refs", "unverified",
            "paper index has no figure/table inventory; references checked against page text")
    else:
        row("figure_table_refs", "pass", "no dangling figure/table reference")

    notes_fail = issues_of(qa, {"empty_notes", "no_notes_slide", "notes_leaked"})
    row("speaker_notes", "fail" if notes_fail else "pass",
        f"{len(notes_fail)} notes failure(s)")
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case", default="")
    ap.add_argument("--qa", default="")
    ap.add_argument("--verify", default="")
    ap.add_argument("--pptx", default="")
    ap.add_argument("--pdf", default="")
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)

    def load(p):
        return json.loads(Path(p).read_text(encoding="utf-8")) if p and Path(p).exists() else None

    case, qa, verify = load(args.case), load(args.qa), load(args.verify)
    enum = contract_status_enum(case) if case else None
    info = classify(case=case, qa=qa, verify=verify, pptx=args.pptx, pdf=args.pdf)
    value, record = map_status(info["internal"], enum)
    info.update(status=value, mapping=record, enum=enum)
    print(json.dumps(info, ensure_ascii=False, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(info, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
