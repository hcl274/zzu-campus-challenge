#!/usr/bin/env python3
"""Assemble the final deliverables: result.json + evidence_map.json.

result.json preserves case_id and every original output_contract field from the
case, and adds the produced artifact paths, status, uncertainty and change log.
evidence_map.json is the machine-readable page-level provenance: every slide's
claims are linked to paper page / section / figure / table / equation / quote.

Usage:
    python3 scripts/assemble_result.py --case /input/case.json \
        --spec work/deck_spec.json --paper work/paper.json \
        --pptx /app/output/deck.pptx --qa /app/output/qa_report.json \
        --out-dir /app/output
"""
from __future__ import annotations

import argparse
from pathlib import Path

from common import read_json, write_json


def _get_case_id(case):
    for k in ("case_id", "caseId", "id", "case"):
        v = case.get(k)
        if isinstance(v, str) and v:
            return v
        if isinstance(v, (int, float)):
            return str(v)
    return None


def _first(case, *keys):
    for k in keys:
        v = case.get(k)
        if v is not None and v != "":
            return v
    return None


def build_evidence_map(case_id, spec, paper):
    figures_in_paper = {f.get("label") for f in paper.get("figures", [])}
    tables_in_paper = {t.get("label") for t in paper.get("tables", [])}
    used_figs, used_tables = set(), set()
    slides = []
    unmapped = []
    for i, s in enumerate(spec.get("slides", [])):
        claims = []
        evs = s.get("evidence") or []
        if not evs and s.get("claim"):
            evs = [{"id": f"ev_{i+1}_1", "claim": s["claim"],
                    "source": s.get("source", {})}]
        for e in evs:
            src = e.get("source", {}) or {}
            if src.get("figure"):
                used_figs.add(src["figure"])
            if src.get("table"):
                used_tables.add(src["table"])
            claims.append({
                "text": e.get("claim") or s.get("claim", ""),
                "evidence_id": e.get("id", f"ev_{i+1}"),
                "strength": e.get("strength", "stated"),
                "confidence": e.get("confidence", "medium"),
                "source": {
                    "page": src.get("page"),
                    "section": src.get("section"),
                    "figure": src.get("figure"),
                    "table": src.get("table"),
                    "equation": src.get("equation"),
                    "quote": (src.get("quote") or "")[:600],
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
    unused_figs = sorted(figures_in_paper - used_figs) if figures_in_paper else []
    unused_tables = sorted(tables_in_paper - used_tables) if tables_in_paper else []
    return {
        "schema_version": "evidence-map/v1",
        "case_id": case_id,
        "paper": {
            "file": paper.get("source", {}).get("filename"),
            "title": paper.get("meta", {}).get("title", ""),
            "pages": paper.get("source", {}).get("pages"),
        },
        "slides": slides,
        "coverage": {
            "figures_used": sorted(used_figs),
            "figures_unused": unused_figs,
            "tables_used": sorted(used_tables),
            "tables_unused": unused_tables,
            "unmapped_slides": unmapped,
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--paper", default="")
    ap.add_argument("--pptx", default="")
    ap.add_argument("--qa", default="")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    case = read_json(args.case)
    spec = read_json(args.spec)
    paper = read_json(args.paper) if args.paper and Path(args.paper).exists() else {}

    case_id = _get_case_id(case)
    evidence_map = build_evidence_map(case_id, spec, paper)
    write_json(evidence_map, out_dir / "evidence_map.json")

    # ---- result.json: case_id + 逐字回填 output_contract 字段（非 null） ----
    qa = read_json(args.qa) if args.qa and Path(args.qa).exists() else {}
    status = _status(spec, qa)
    pdf = qa.get("pdf") or (str(Path(args.pptx).with_suffix(".pdf")) if args.pptx else None)

    artifacts = {
        "editable_source": args.pptx,
        "export_artifact": pdf,
        "slide_outline": args.spec,
        "page_evidence_map": str(out_dir / "evidence_map.json"),
        "content_map": str(out_dir / "evidence_map.json"),
        "render_and_version_log": str(out_dir / "qa_report.json"),
        "compliance_checks": {
            "rendered": qa.get("rendered", False),
            "issue_count": qa.get("issue_count", 0),
            "issues": qa.get("issues", []),
        },
        "exceptions": _collect_uncertainty(spec, paper, qa),
    }

    result = _fill_contract(case, case_id, status, artifacts)
    result.update({
        "sources": {"paper": paper.get("source", {}),
                    "template": spec.get("meta", {}).get("template")},
        "uncertainty": artifacts["exceptions"],
        "change_log": spec.get("meta", {}).get("change_log", []),
        "artifacts": {
            "deck_pptx": args.pptx or None,
            "deck_pdf": pdf,
            "evidence_map": str(out_dir / "evidence_map.json"),
            "qa_report": args.qa or None,
            "previews": qa.get("previews", []),
        },
    })

    write_json(result, out_dir / "result.json")
    print(f"case_id={case_id} slides={len(spec.get('slides', []))} "
          f"rendered={qa.get('rendered', False)} contract_fields={len([k for k in result if k not in ('case_id','status','sources','uncertainty','change_log','artifacts')])}")
    print(f"wrote {out_dir/'result.json'} and {out_dir/'evidence_map.json'}")


def _fill_contract(case, case_id, status, artifacts):
    """Echo every output_contract field under its original name, never null."""
    result = {"case_id": case_id}
    contract = case.get("output_contract") or case.get("outputContract") or {}
    names = []
    if isinstance(contract, dict):
        names = list(contract.keys())
    elif isinstance(contract, list):
        for k in contract:
            if isinstance(k, str):
                names.append(k)
            elif isinstance(k, dict):
                name = k.get("name") or k.get("field") or k.get("key")
                if name:
                    names.append(name)
    for name in names:
        result[name] = _contract_value(name, artifacts, case_id, status)
    return result


def _contract_value(name, artifacts, case_id, status):
    n = str(name).lower()
    if n == "case_id" or n == "caseid":
        return case_id
    if n == "status":
        return status
    if "render_and_version_log" in n or n in ("render_log", "version_log", "render_record", "render_version"):
        return artifacts["render_and_version_log"]
    if "slide_outline" in n or n in ("outline", "deck_plan", "slide_plan", "deck_outline"):
        return artifacts["slide_outline"]
    if "page_evidence_map" in n or "evidence_map" in n or n in ("evidence", "evidence_mapping", "page_evidence"):
        return artifacts["page_evidence_map"]
    if "content_map" in n or "content_mapping" in n:
        return artifacts["content_map"]
    if "compliance" in n or "check" in n or n == "qa" or "qa_report" in n:
        return artifacts["compliance_checks"]
    if "exception" in n or "error" in n or "issue" in n or "uncertain" in n or "warning" in n:
        return artifacts["exceptions"]
    if "editable" in n or "source" in n or "pptx" in n or "deck" in n or "presentation" in n or "slides" in n:
        return artifacts["editable_source"]
    if "export" in n or "render" in n or "pdf" in n:
        return artifacts["export_artifact"]
    if "outline" in n or "plan" in n or "slide" in n:
        return artifacts["slide_outline"]
    if "map" in n or "evidence" in n or "source" in n:
        return artifacts["page_evidence_map"]
    # unknown field: structured, never null
    return {"kind": "unknown_field", "item": name,
            "detail": "output_contract 字段未在已知语义表中匹配",
            "resolution": "inspect case.json output_contract for the expected value"}


def _status(spec, qa):
    if qa.get("rendered") is False:
        return "partial"
    if qa.get("issue_count", 0):
        return "partial"
    return "complete"


def _collect_uncertainty(spec, paper, qa):
    out = []
    for s in spec.get("slides", []):
        if s.get("uncertainty"):
            out.append({"slide": s.get("n") or None, "title": s.get("title", ""),
                        "detail": s["uncertainty"]})
    for w in paper.get("warnings", []):
        out.append({"detail": f"paper: {w}"})
    for it in qa.get("issues", []):
        out.append({"detail": f"qa: [{it.get('type')}] {it.get('detail','')}"})
    return out


if __name__ == "__main__":
    main()
