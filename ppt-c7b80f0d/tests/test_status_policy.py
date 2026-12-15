#!/usr/bin/env python3
"""Unit-level regression for the status policy and the advisory/fail split.

Usage: python3 tests/test_status_policy.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from status_policy import (build_checklist, classify, contract_field_names,  # noqa: E402
                           contract_status_enum, map_status)

FAILS = []


def check(name, cond, detail=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        FAILS.append(name)


def case_with_enum(enum):
    return {"case_id": "t", "output_contract": {"status": {"enum": enum},
                                                "editable_source": {"type": "object"}}}


def main():
    print("1) enum mapping")
    for internal, enum, expected in [
        ("complete", ["complete", "partial", "blocked", "failed"], "complete"),
        ("partial", ["complete", "partial", "blocked", "failed"], "partial"),
        ("blocked", ["complete", "partial", "blocked", "failed"], "blocked"),
        ("failed", ["complete", "partial", "blocked", "failed"], "failed"),
        ("complete", ["success", "partial", "failed", "cannot_determine"], "success"),
        ("blocked", ["success", "partial", "failed", "cannot_determine"], "cannot_determine"),
        ("partial", ["success", "failed"], "failed"),
        ("complete", None, "complete"),
    ]:
        value, rec = map_status(internal, enum)
        check(f"{internal} -> {expected}", value == expected,
              f"got {value} via {rec['method']}")

    print("2) contract shapes")
    check("plain map", contract_status_enum(case_with_enum(["a", "b"])) == ["a", "b"])
    check("fields list", contract_status_enum(
        {"output_contract": {"fields": [{"name": "status", "enum": ["x"]}]}}) == ["x"])
    check("properties", contract_status_enum(
        {"output_contract": {"properties": {"status": {"enum": ["y"]}}}}) == ["y"])
    check("field names from properties", contract_field_names(
        {"output_contract": {"properties": {"status": {}, "deck": {}}}}) == ["status", "deck"])

    print("3) classification")
    qa_ok = {"rendered": True, "issues": [], "fail_count": 0, "review_count": 0}
    qa_advisory = {"rendered": True, "fail_count": 0, "review_count": 2,
                   "issues": [{"type": "font_substitutions", "severity": "review"},
                              {"type": "unchecked", "severity": "review"}]}
    qa_fail = {"rendered": True, "fail_count": 1, "review_count": 0,
               "issues": [{"type": "overflow", "severity": "fail"}]}
    verify_ok = {"issues": [], "fail_count": 0, "review_count": 1,
                 "verified_quotes": 5}

    with tempfile.TemporaryDirectory() as d:
        pptx = Path(d) / "deck.pptx"
        import zipfile
        with zipfile.ZipFile(pptx, "w") as z:   # minimal but structurally valid
            z.writestr("[Content_Types].xml", "<Types/>")
            z.writestr("ppt/presentation.xml", "<p/>")
        pdf = Path(d) / "deck.pdf"
        pdf.write_bytes(b"%PDF-1.4" + b"0" * 100)

        paper_ok = {"source": {"pages": 3}, "figures": [], "tables": [], "pages": []}
        complete = classify(paper=paper_ok, qa=qa_ok, verify=verify_ok, pptx=pptx, pdf=pdf)
        check("complete when all green", complete["internal"] == "complete",
              json.dumps(complete["summary"], ensure_ascii=False))

        advisory = classify(paper=paper_ok, qa=qa_advisory, verify=verify_ok, pptx=pptx, pdf=pdf)
        check("advisory-only stays complete", advisory["internal"] == "complete",
              json.dumps(advisory["summary"], ensure_ascii=False))

        hard = classify(paper=paper_ok, qa=qa_fail, verify=verify_ok, pptx=pptx, pdf=pdf)
        check("fail-level qa -> partial", hard["internal"] == "partial")

        bad_verify = classify(paper=paper_ok, qa=qa_ok,
                              verify={"issues": [{"type": "dangling_ref",
                                                  "severity": "fail"}],
                                      "fail_count": 1, "review_count": 0},
                              pptx=pptx, pdf=pdf)
        check("fail-level verify -> partial", bad_verify["internal"] == "partial")

        no_render = classify(paper=paper_ok, qa={"rendered": False, "issues": [], "fail_count": 0},
                             verify=verify_ok, pptx=pptx, pdf=None)
        check("no renderer -> partial", no_render["internal"] == "partial")

        blocked = classify(paper={"error": "encrypted"}, pptx=None)
        check("encrypted paper, no deck -> blocked", blocked["internal"] == "blocked")

        failed = classify(paper={"pages": []}, pptx=None)
        check("no deck -> failed", failed["internal"] == "failed")

        unmapped = classify(paper=paper_ok, qa=qa_ok, verify=verify_ok, pptx=pptx, pdf=pdf,
                            contract_unmapped=[{"key": "custom"}])
        check("unmapped contract field -> partial", unmapped["internal"] == "partial")

    print("4) checklist")
    rows = build_checklist(paper={"source": {"pages": 3}, "figures": [], "tables": []},
                           qa=qa_advisory, verify=verify_ok, pptx=pptx, pdf=pdf,
                           narrative={"required_roles": ["title", "result"],
                                      "missing_roles": [], "present_roles": ["title", "result"]})
    by_id = {r["id"]: r["status"] for r in rows}
    check("advisory qa does not fail layout_qa", by_id["layout_qa"] == "pass", str(by_id))
    check("narrative pass", by_id["narrative_roles"] == "pass")
    rows2 = build_checklist(paper={"source": {"pages": 3}}, qa=qa_ok, verify=verify_ok,
                            pptx=pptx, pdf=pdf,
                            narrative={"required_roles": ["title", "limitation"],
                                       "missing_roles": ["limitation"], "present_roles": ["title"]})
    check("missing role fails the checklist",
          [r for r in rows2 if r["id"] == "narrative_roles"][0]["status"] == "fail")

    print()
    if FAILS:
        print(f"FAILED: {len(FAILS)} -> {FAILS}")
        return 1
    print("ALL STATUS TESTS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
