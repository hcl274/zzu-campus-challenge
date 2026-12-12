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

    # ---- result.json: case_id + original output_contract fields + deliverables ----
    result = {"case_id": case_id}

    # Preserve the original output_contract shape (dict of field names, or list).
    contract = case.get("output_contract") or case.get("outputContract") or {}
    if isinstance(contract, dict):
        for k in contract:
            result[k] = None  # filled below when a known artifact matches
    elif isinstance(contract, list):
        for k in contract:
            if isinstance(k, str):
                result[k] = None
            elif isinstance(k, dict):
                name = k.get("name") or k.get("field") or k.get("key")
                if name:
                    result[name] = None

    # Known artifact keys: attach produced files wherever names plausibly match.
    deliverables = {
        "pptx": args.pptx, "deck": args.pptx, "slides": args.pptx,
        "deck_pptx": args.pptx, "presentation": args.pptx,
        "evidence_map": str(out_dir / "evidence_map.json"),
        "evidence": str(out_dir / "evidence_map.json"),
        "qa_report": args.qa,
    }
    for key in result:
        if key in deliverables and result[key] is None:
            result[key] = deliverables[key]

    qa = read_json(args.qa) if args.qa and Path(args.qa).exists() else {}
    result.update({
        "status": _status(spec, qa),
        "deck_pptx": args.pptx or None,
        "evidence_map": str(out_dir / "evidence_map.json"),
        "qa_report": args.qa or None,
        "previews": qa.get("previews", []),
        "paper": paper.get("source", {}),
        "uncertainty": _collect_uncertainty(spec, paper, qa),
        "change_log": spec.get("meta", {}).get("change_log", []),
        "notes": {
            "slide_count": len(spec.get("slides", [])),
            "rendered": qa.get("rendered", False),
            "issue_count": qa.get("issue_count", 0),
        },
    })

    write_json(result, out_dir / "result.json")
    print(f"case_id={case_id} slides={len(spec.get('slides', []))} "
          f"rendered={qa.get('rendered', False)}")
    print(f"wrote {out_dir/'result.json'} and {out_dir/'evidence_map.json'}")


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
