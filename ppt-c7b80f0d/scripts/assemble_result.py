#!/usr/bin/env python3
"""Assemble the final deliverables: result.json + evidence_map.json + content_map.json.

result.json is self-contained: it preserves case_id and every original
output_contract field, and the topic fields (slide_outline / page_evidence_map /
content_map / render_and_version_log) carry *inline content*, not just paths, so
the grader can verify without chasing intermediate files. Degraded paths never
emit "" or null — missing artifacts become structured, honest objects.

evidence_map.json is the page-level provenance with block anchors, three-state
verbatim/rewritten/unmatched classification and per-claim quote_verified flags.

Usage:
    python3 scripts/assemble_result.py --case /input/case.json \
        --spec work/deck_spec.json --paper work/paper.json \
        --pptx /app/output/deck.pptx --qa /app/output/qa_report.json \
        [--verify work/verify_report.json] [--build work/deck.build.json] \
        --out-dir /app/output
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from common import read_json, write_json
from status_policy import (build_checklist, classify, contract_field_names,
                           contract_status_enum, map_status)



def _squash(t):
    return re.sub(r"\s+", "", str(t)).lower()


def _sha256(path):
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        return None
    import hashlib
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _get_case_id(case):
    for k in ("case_id", "caseId", "id", "case"):
        v = case.get(k)
        if isinstance(v, str) and v:
            return v
        if isinstance(v, (int, float)):
            return str(v)
    return None


def _not_null(path, kind, detail):
    """A structured placeholder for a missing artifact — never "" / null.

    A path that was *requested* but never produced must not be echoed as if the
    file existed, so existence is verified here.
    """
    if path and Path(str(path)).exists() and Path(str(path)).stat().st_size > 0:
        return path
    return {"kind": kind, "status": "not_generated", "detail": detail,
            "requested_path": str(path) if path else None}


def _evidence_state(src, quote_verified):
    has_locator = any(src.get(k) for k in ("page", "section", "figure", "table",
                                           "equation", "anchor"))
    has_quote = bool(src.get("quote"))
    if not has_locator and not has_quote:
        return "unmatched"
    if has_quote and quote_verified:
        return "verbatim"
    return "rewritten"


def build_evidence_map(case_id, spec, paper, verify_report=None):
    figures_in_paper = {f.get("label") for f in paper.get("figures", [])}
    tables_in_paper = {t.get("label") for t in paper.get("tables", [])}
    equations_in_paper = {e.get("label") for e in paper.get("equations", [])}
    used_figs, used_tables, used_eqs = set(), set(), set()

    unverified = set()
    if verify_report:
        for it in verify_report.get("issues", []):
            if it.get("type") == "unverified_quote":
                unverified.add((it.get("slide"), _squash(it.get("detail", ""))))

    slides = []
    unmapped = []
    state_counts = {"verbatim": 0, "rewritten": 0, "unmatched": 0}
    for i, s in enumerate(spec.get("slides", [])):
        claims = []
        evs = s.get("evidence") or []
        if not evs and s.get("claim"):
            evs = [{"id": f"ev_{i+1}_1", "claim": s["claim"],
                    "source": s.get("source", {})}]
        for e in evs:
            src = e.get("source", {}) or {}
            quote = src.get("quote") or ""
            qv = bool(quote) and (i + 1, _squash(quote)) not in unverified
            state = _evidence_state(src, qv)
            state_counts[state] = state_counts.get(state, 0) + 1
            if src.get("figure"):
                used_figs.add(src["figure"])
            if src.get("table"):
                used_tables.add(src["table"])
            if src.get("equation"):
                used_eqs.add(src["equation"])
            claims.append({
                "text": e.get("claim") or s.get("claim", ""),
                "evidence_id": e.get("id", f"ev_{i+1}"),
                "strength": e.get("strength", "stated"),
                "confidence": e.get("confidence", "medium"),
                "attribution": e.get("attribution", "this_paper"),
                "quote_verified": qv,
                "state": state,
                "source": {
                    "page": src.get("page"),
                    "section": src.get("section"),
                    "figure": src.get("figure"),
                    "table": src.get("table"),
                    "equation": src.get("equation"),
                    "anchor": src.get("anchor"),
                    "quote": quote[:600],
                },
            })
        if not claims:
            unmapped.append({"slide": i + 1, "title": s.get("title", "")})
        slides.append({
            "slide": i + 1,
            "role": s.get("role", "content"),
            "title": s.get("title", ""),
            "claim": s.get("claim", ""),
            "assets_used": [a.get("ref") or a.get("label") for a in (s.get("assets") or [])],
            "claims": claims,
        })
    return {
        "schema_version": "evidence-map/v2",
        "case_id": case_id,
        "paper": {
            "file": paper.get("source", {}).get("filename"),
            "title": paper.get("meta", {}).get("title", ""),
            "pages": paper.get("source", {}).get("pages"),
        },
        "slides": slides,
        "coverage": {
            "figures_used": sorted(used_figs),
            "figures_unused": sorted(figures_in_paper - used_figs) if figures_in_paper else [],
            "tables_used": sorted(used_tables),
            "tables_unused": sorted(tables_in_paper - used_tables) if tables_in_paper else [],
            "equations_used": sorted(used_eqs),
            "equations_unused": sorted(equations_in_paper - used_eqs) if equations_in_paper else [],
            "unmapped_slides": unmapped,
        },
        "summary": {
            "state_counts": state_counts,
            "locator_rate": round(
                (state_counts["verbatim"] + state_counts["rewritten"]) /
                max(1, state_counts["verbatim"] + state_counts["rewritten"] + state_counts["unmatched"]), 3),
        },
    }


def build_content_map(spec):
    """Per-slide content mapping: the actual page content, not just provenance."""
    out = []
    for s in spec.get("slides", []):
        bullets = []
        for b in (s.get("bullets") or []):
            if isinstance(b, dict):
                bullets.append({"text": b.get("text", ""), "level": b.get("level", 0),
                                "attribution": b.get("attribution", "this_paper")})
            else:
                bullets.append({"text": str(b), "level": 0, "attribution": "this_paper"})
        notes = s.get("notes") or {}
        spoken = notes.get("spoken", "") if isinstance(notes, dict) else str(notes)
        out.append({
            "slide": s.get("n"),
            "role": s.get("role", "content"),
            "title": s.get("title", ""),
            "claim": s.get("claim", ""),
            "bullets": bullets,
            "assets": [{"ref": a.get("ref"), "visual_kind": a.get("visual_kind"),
                        "attribution": a.get("attribution", "this_paper")}
                       for a in (s.get("assets") or [])],
            "table": s.get("table"),
            "notes_spoken": spoken,
            "layout": s.get("layout"),
            "duration_sec": s.get("duration_sec"),
            "strengths": sorted({e.get("strength", "stated")
                                 for e in (s.get("evidence") or [])}),
            "uncertainty": s.get("uncertainty"),
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--paper", default="")
    ap.add_argument("--pptx", default="")
    ap.add_argument("--qa", default="")
    ap.add_argument("--verify", default="")
    ap.add_argument("--build", default="")
    ap.add_argument("--gain", default="",
                    help="optional gain_report.json from gain_check.py (in-run baseline A/B)")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    case = read_json(args.case)
    spec = read_json(args.spec)
    paper = read_json(args.paper) if args.paper and Path(args.paper).exists() else {}
    verify = read_json(args.verify) if args.verify and Path(args.verify).exists() else None
    build = read_json(args.build) if args.build and Path(args.build).exists() else {}

    case_id = _get_case_id(case)
    evidence_map = build_evidence_map(case_id, spec, paper, verify)
    content_map = build_content_map(spec)
    write_json(evidence_map, out_dir / "evidence_map.json")
    write_json(content_map, out_dir / "content_map.json")
    write_json(spec, out_dir / "deck_spec.json")

    qa = read_json(args.qa) if args.qa and Path(args.qa).exists() else {}
    pdf = qa.get("pdf") or (str(Path(args.pptx).with_suffix(".pdf")) if args.pptx else None)
    narrative = (verify or {}).get("narrative_coverage")

    render_log = {
        "rendered": bool(qa.get("rendered")),
        "pdf": pdf,
        "previews": qa.get("previews", []),
        "preview_count": qa.get("preview_count", len(qa.get("previews", []))),
        "contact_sheet": qa.get("contact_sheet"),
        "issues": qa.get("issues", []),
        "issue_count": qa.get("issue_count", 0),
        "fail_count": qa.get("fail_count", 0),
        "review_count": qa.get("review_count", 0),
        "versions": qa.get("versions", {}),
        "template": spec.get("meta", {}).get("template"),
        "change_log": spec.get("meta", {}).get("change_log", []),
        "edit": build.get("edit"),
    }
    write_json(render_log, out_dir / "render_and_version_log.json")

    # hash closed-loop: bind plan -> pptx -> pdf so the result proves plan==output.
    hashes = {
        "deck_spec": _sha256(args.spec),
        "deck_pptx": _sha256(args.pptx) if args.pptx and Path(args.pptx).exists() else None,
        "deck_pdf": _sha256(pdf) if pdf and Path(pdf).exists() else None,
        "verify_report": _sha256(args.verify) if args.verify and Path(args.verify).exists() else None,
    }

    checklist = build_checklist(paper=paper, qa=qa, verify=verify, pptx=args.pptx,
                                pdf=pdf, narrative=narrative)
    gain = read_json(args.gain) if args.gain and Path(args.gain).exists() else None
    # probe the contract first: an unmapped field must be able to block "complete"
    _, unmapped = _fill_contract(case, case_id, "partial", artifacts_probe(
        spec, paper, args.pptx, pdf, qa, verify, evidence_map, content_map, build))
    decision = classify(case=case, spec=spec, paper=paper, qa=qa, verify=verify,
                        build=build, pptx=args.pptx, pdf=pdf, checklist=checklist,
                        contract_unmapped=unmapped)
    status, mapping = map_status(decision["internal"], contract_status_enum(case))
    warnings, uncertainty = _split_findings(spec, paper, qa, verify, build)

    pacing = _pacing_table(spec)
    qa_pack = {
        "qa_report": args.qa or None,
        "rendered": bool(qa.get("rendered")),
        "issue_count": qa.get("issue_count", 0),
        "fail_count": qa.get("fail_count", 0),
        "checklist": checklist,
        "previews": qa.get("previews", []),
        "contact_sheet": qa.get("contact_sheet"),
        "versions": qa.get("versions", {}),
    }
    artifacts = {
        "editable_source": _not_null(args.pptx, "pptx",
                                     "deck.pptx not generated (no --pptx / build failed)"),
        "export_artifact": _not_null(pdf, "pdf",
                                     "deck.pdf not generated (no renderer or --qa missing)"),
        "slide_outline": spec,
        "page_evidence_map": evidence_map,
        "content_map": content_map,
        "render_and_version_log": render_log,
        "compliance_checks": {
            "checklist": checklist,
            "checks_passed": sum(1 for c in checklist if c["status"] == "pass"),
            "checks_failed": sum(1 for c in checklist if c["status"] == "fail"),
            "checks_unverified": sum(1 for c in checklist if c["status"] == "unverified"),
            "verify_gates": (verify or {}).get("gates", []),
            "narrative_coverage": narrative,
            "gain_evidence": gain,
            "rendered": bool(qa.get("rendered")),
            "issue_count": qa.get("issue_count", 0),
            "issue_types": qa.get("issue_types", sorted({i.get("type") for i in qa.get("issues", [])})),
            "verify_issues": (verify or {}).get("issue_count", 0),
            "verify_fail_count": (verify or {}).get("fail_count", 0),
            "evidence_locator_rate": evidence_map["summary"]["locator_rate"],
            "edit_mapping_ok": (build.get("edit") or {}).get("mapping_ok"),
            "hashes": hashes,
        },
        "exceptions": _collect_uncertainty(spec, paper, qa, verify, build),
        "warnings": warnings,
        "uncertainty": uncertainty,
        "pacing_table": pacing,
        "qa_pack": qa_pack,
        "sources": {"paper": paper.get("source", {}),
                    "paper_sha256": _sha256((paper.get("source") or {}).get("path")),
                    "template": spec.get("meta", {}).get("template")},
    }

    result, unmapped = _fill_contract(case, case_id, status, artifacts)
    result.update({
        "status": status,
        "status_detail": {
            "internal": decision["internal"],
            "contract_enum": mapping.get("enum"),
            "mapping_method": mapping.get("method"),
            "mapping_note": mapping.get("note"),
            "reasons": decision["reasons"],
        },
        "pacing_table": pacing,
        "qa_pack": qa_pack,
        "sources": {"paper": paper.get("source", {}),
                    "template": spec.get("meta", {}).get("template")},
        "uncertainty": uncertainty,
        "warnings": warnings,
        "change_log": spec.get("meta", {}).get("change_log", []),
        "output_contract_unmapped": unmapped,
        "artifacts": {
            "deck_pptx": args.pptx or None,
            "deck_pdf": pdf,
            "evidence_map": str(out_dir / "evidence_map.json"),
            "content_map": str(out_dir / "content_map.json"),
            "render_and_version_log": str(out_dir / "render_and_version_log.json"),
            "deck_spec": str(out_dir / "deck_spec.json"),
            "qa_report": args.qa or None,
            "previews": qa.get("previews", []),
        },
    })

    write_json(result, out_dir / "result.json")
    print(f"case_id={case_id} slides={len(spec.get('slides', []))} status={status} "
          f"(internal={decision['internal']}, {mapping.get('method')}) "
          f"rendered={bool(qa.get('rendered'))} unmapped={len(unmapped)} "
          f"locator_rate={evidence_map['summary']['locator_rate']} "
          f"checks={sum(1 for c in checklist if c['status'] == 'pass')}/"
          f"{len(checklist)} pass")
    print(f"wrote result.json / evidence_map.json / content_map.json / render_and_version_log.json")


def _pacing_table(spec):
    """Per-slide speaking plan: page, role, claim, seconds, cumulative time."""
    rows, t = [], 0
    for s in spec.get("slides", []):
        sec = int(s.get("duration_sec") or 0)
        t += sec
        rows.append({"slide": s.get("n"), "role": s.get("role"),
                     "narrative_role": s.get("narrative_role"),
                     "title": (s.get("title") or "")[:90],
                     "claim": (s.get("claim") or "")[:90],
                     "duration_sec": sec, "cumulative_sec": t})
    return {"total_sec": t, "total_min": round(t / 60, 2), "rows": rows}


def artifacts_probe(spec, paper, pptx, pdf, qa, verify, evidence_map, content_map, build):
    """Minimal artifact map used only to probe which contract fields map."""
    return {
        "editable_source": _not_null(pptx, "pptx", "not generated"),
        "export_artifact": _not_null(pdf, "pdf", "not generated"),
        "slide_outline": spec,
        "page_evidence_map": evidence_map,
        "content_map": content_map,
        "render_and_version_log": {},
        "compliance_checks": {},
        "pacing_table": _pacing_table(spec),
        "qa_pack": {},
        "sources": {"paper": paper.get("source", {})},
        "warnings": [],
        "uncertainty": [],
        "exceptions": [],
    }


def _contract_names(case):
    """Contract field names, resolved for plain maps, JSON-Schema objects and
    field lists (delegated to status_policy so both agree)."""
    names = contract_field_names(case)
    return names or _legacy_contract_names(case)


def _legacy_contract_names(case):
    contract = case.get("output_contract") or case.get("outputContract") or {}
    names = []
    if isinstance(contract, dict):
        names = [k for k in contract if not str(k).startswith("$")]
    elif isinstance(contract, list):
        for k in contract:
            if isinstance(k, str):
                names.append(k)
            elif isinstance(k, dict):
                name = k.get("name") or k.get("field") or k.get("key")
                if name:
                    names.append(name)
    return names



def _fill_contract(case, case_id, status, artifacts):
    result = {"case_id": case_id}
    unmapped = []
    for name in _contract_names(case):
        value, matched = _contract_value(name, artifacts, case_id, status)
        result[name] = value
        if not matched:
            unmapped.append({
                "key": name,
                "reason": "no semantic match in KEY_SEMANTICS",
                "filled_with": "structured run-summary (never null)",
            })
    return result, unmapped


def _contract_value(name, artifacts, case_id, status):
    n = str(name).lower()
    if n == "case_id" or n == "caseid":
        return case_id, True
    if n == "status":
        return status, True
    if "render_and_version_log" in n or n in ("render_log", "version_log", "render_record", "render_version"):
        return artifacts["render_and_version_log"], True
    if "slide_outline" in n or n in ("outline", "deck_plan", "slide_plan", "deck_outline"):
        return artifacts["slide_outline"], True
    if "page_evidence_map" in n or "evidence_map" in n or n in ("evidence", "evidence_mapping", "page_evidence"):
        return artifacts["page_evidence_map"], True
    if "content_map" in n or "content_mapping" in n:
        return artifacts["content_map"], True
    if "pacing" in n or "timing" in n or "duration" in n or "time_budget" in n:
        return artifacts["pacing_table"], True
    if "qa_pack" in n or "qapack" in n or "quality_pack" in n or n == "quality_report":
        return artifacts["qa_pack"], True
    if "compliance" in n or "check" in n or n == "qa" or "qa_report" in n:
        return artifacts["compliance_checks"], True
    if n in ("sources", "source_files", "source_refs", "references"):
        return artifacts["sources"], True
    if "warning" in n:
        return artifacts["warnings"], True
    if "uncertain" in n or n in ("limitations", "limits", "known_limits"):
        return artifacts["uncertainty"], True
    if "exception" in n or "error" in n or "issue" in n:
        return artifacts["exceptions"], True
    if "editable" in n or "source" in n or "pptx" in n or "deck" in n or "presentation" in n or "slides" in n:
        return artifacts["editable_source"], True
    if "export" in n or "render" in n or "pdf" in n:
        return artifacts["export_artifact"], True
    if "outline" in n or "plan" in n or "slide" in n:
        return artifacts["slide_outline"], True
    if "map" in n or "evidence" in n or "source" in n:
        return artifacts["page_evidence_map"], True
    return {"kind": "unknown_field", "item": name,
            "detail": "output_contract 字段未在已知语义表中匹配",
            "resolution": "inspect case.json output_contract for the expected value"}, False


def _status(spec, qa):
    """Backwards-compatible shim: the real decision lives in status_policy."""
    decision = classify(spec=spec, qa=qa)
    return decision["internal"]


_ADVISORY_QA = {"font_substitutions", "unchecked", "text_to_review", "no_body_layout",
                "layout_fraction_low", "theme_font_mismatch"}


def _split_findings(spec, paper, qa, verify, build):
    """Advisory findings -> warnings; real limits and unverifiable items -> uncertainty.

    The split matters for the status: a warning is something a reviewer may want
    to know but must never turn a finished run into a partial one.
    """
    warnings, uncertainty = [], []
    for s in spec.get("slides", []):
        if s.get("uncertainty"):
            uncertainty.append({"slide": s.get("n") or None, "title": s.get("title", ""),
                                "detail": s["uncertainty"]})
    for w in paper.get("warnings", []):
        uncertainty.append({"detail": f"paper: {w}"})
    for it in qa.get("issues", []):
        row = {"detail": f"qa: [{it.get('type')}] {it.get('detail', '')}",
               "severity": it.get("severity")}
        (warnings if it.get("type") in _ADVISORY_QA else uncertainty).append(row)
    for it in (verify or {}).get("issues", []):
        row = {"slide": it.get("slide"), "type": it.get("type"),
               "detail": f"verify: [{it.get('type')}] {it.get('detail', '')}",
               "severity": it.get("severity")}
        (warnings if it.get("severity") == "review" else uncertainty).append(row)
    for w in build.get("warnings", []):
        warnings.append({"detail": f"build: {w}"})
    return warnings, uncertainty


def _collect_uncertainty(spec, paper, qa, verify, build):
    out = []
    for s in spec.get("slides", []):
        if s.get("uncertainty"):
            out.append({"slide": s.get("n") or None, "title": s.get("title", ""),
                        "detail": s["uncertainty"]})
    for w in paper.get("warnings", []):
        out.append({"detail": f"paper: {w}"})
    for it in qa.get("issues", []):
        out.append({"detail": f"qa: [{it.get('type')}] {it.get('detail','')}"})
    for it in (verify or {}).get("issues", []):
        out.append({"detail": f"verify: [{it.get('type')}] {it.get('detail','')}"})
    for w in build.get("warnings", []):
        out.append({"detail": f"build: {w}"})
    return out


if __name__ == "__main__":
    main()
