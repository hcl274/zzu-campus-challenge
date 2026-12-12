#!/usr/bin/env python3
"""Local smoke tests for talkskill.

Run from the tests/ directory:
    python3 run_tests.py
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SUBMISSION = os.path.abspath(os.path.join(HERE, "..", "submission"))
sys.path.insert(0, SUBMISSION)

from talkskill import run  # noqa: E402

FIX = os.path.join(HERE, "fixtures")


def load_plan(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return json.load(f)


def setup_case(tmp, plan):
    inp = os.path.join(tmp, "input")
    work = os.path.join(tmp, "work")
    out = os.path.join(tmp, "output")
    os.makedirs(inp); os.makedirs(work); os.makedirs(out)
    case = {
        "case_id": plan.get("case_id", "case-local"),
        "output_contract": {"pptx": True, "notes": True, "evidence": True},
        "materials": ["material.md"],
    }
    with open(os.path.join(inp, "case.json"), "w", encoding="utf-8") as f:
        json.dump(case, f)
    with open(os.path.join(inp, "task.md"), "w", encoding="utf-8") as f:
        f.write("# 本地测试任务\n按听众与时长组织学术汇报。\n")
    shutil.copy(os.path.join(FIX, "material.md"), os.path.join(inp, "material.md"))
    with open(os.path.join(work, "plan.json"), "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False)
    return inp, work, out


def invoke(inp, work, out):
    return run.main(["--input", inp, "--task", os.path.join(inp, "task.md"),
                     "--plan", os.path.join(work, "plan.json"),
                     "--work", work, "--out", out])


def read_result(out):
    with open(os.path.join(out, "result.json"), encoding="utf-8") as f:
        return json.load(f)


def has_issue(res, code):
    return any(i["code"] == code for i in res["checks"]["issues"])


def main():
    failures = []

    def check(name, cond, detail=""):
        print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not cond else ""))
        if not cond:
            failures.append(name)

    # 1) interdisciplinary: success end-to-end
    with tempfile.TemporaryDirectory() as tmp:
        plan = load_plan("plan_interdisciplinary.json")
        inp, work, out = setup_case(tmp, plan)
        rc = invoke(inp, work, out)
        res = read_result(out)
        check("interdisciplinary rc==0", rc == 0, f"rc={rc}")
        check("interdisciplinary no errors", res["checks"]["summary"]["errors"] == 0, str(res["checks"]["summary"]))
        check("interdisciplinary pptx exists", os.path.exists(os.path.join(out, "talk.pptx")))
        check("interdisciplinary notes exists", os.path.exists(os.path.join(out, "notes.md")))
        check("interdisciplinary evidence exists", os.path.exists(os.path.join(out, "evidence.json")))
        check("interdisciplinary timing exists", os.path.exists(os.path.join(out, "timing.json")))
        check("interdisciplinary qa exists", os.path.exists(os.path.join(out, "qa.md")))
        check("interdisciplinary tradeoffs exists", os.path.exists(os.path.join(out, "tradeoffs.md")))
        check("interdisciplinary renders pdf", os.path.exists(os.path.join(out, "talk.pdf")))
        check("interdisciplinary echoes case_id", res["case_id"] == "local-interdisciplinary", res["case_id"])
        check("interdisciplinary echoes output_contract",
              res.get("output_contract") == {"pptx": "talk.pptx", "notes": "notes.md", "evidence": "evidence.json"},
              str(res.get("output_contract")))
        if os.path.exists(os.path.join(out, "talk.pptx")):
            from pptx import Presentation
            prs = Presentation(os.path.join(out, "talk.pptx"))
            check("interdisciplinary slide count", len(prs.slides) == len(plan["slides"]), f"{len(prs.slides)} vs {len(plan['slides'])}")
            check("interdisciplinary has notes", any(s.has_notes_slide for s in prs.slides))

    # 2) committee: success end-to-end (no Q&A)
    with tempfile.TemporaryDirectory() as tmp:
        plan = load_plan("plan_committee.json")
        inp, work, out = setup_case(tmp, plan)
        rc = invoke(inp, work, out)
        res = read_result(out)
        check("committee rc==0", rc == 0, f"rc={rc}")
        check("committee no errors", res["checks"]["summary"]["errors"] == 0)
        check("committee qa_included=false", res["timing"]["qa_included"] is False)

    # 3) claim number missing from quote -> warning
    with tempfile.TemporaryDirectory() as tmp:
        plan = load_plan("plan_committee.json")
        plan["slides"][4]["claim"] = "半波电位 E1/2 = 0.95 V，比对照组高 60 mV。"  # s5
        inp, work, out = setup_case(tmp, plan)
        rc = invoke(inp, work, out)
        res = read_result(out)
        check("warning claim_number_not_in_quote", has_issue(res, "claim_number_not_in_quote"))

    # 4) missing results section -> warning
    with tempfile.TemporaryDirectory() as tmp:
        plan = load_plan("plan_committee.json")
        kept = [s for s in plan["slides"] if s["section"] != "results"]
        kept_ids = {s["id"] for s in kept}
        plan["slides"] = kept
        plan["qa"] = [q for q in plan["qa"] if set(q.get("slides", [])) <= kept_ids]
        inp, work, out = setup_case(tmp, plan)
        rc = invoke(inp, work, out)
        res = read_result(out)
        check("warning missing_section", has_issue(res, "missing_section"))

    # 5) missing template -> error, failed status
    with tempfile.TemporaryDirectory() as tmp:
        plan = load_plan("plan_committee.json")
        plan["constraints"]["template"] = "nope.pptx"
        inp, work, out = setup_case(tmp, plan)
        rc = invoke(inp, work, out)
        res = read_result(out)
        check("error template_missing", has_issue(res, "template_missing"))
        check("template_missing -> failed", res["status"] == "failed")
        check("template_missing -> rc!=0", rc != 0)

    # 6b) fixed page budget exceeded -> error
    with tempfile.TemporaryDirectory() as tmp:
        plan = load_plan("plan_committee.json")
        plan["constraints"]["max_slides"] = 4
        inp, work, out = setup_case(tmp, plan)
        rc = invoke(inp, work, out)
        res = read_result(out)
        check("error slide_count_over_limit", has_issue(res, "slide_count_over_limit"))
        check("slide_count_over_limit -> failed", res["status"] == "failed")

    # 6) over budget with low-priority slides -> cut to backup
    with tempfile.TemporaryDirectory() as tmp:
        plan = load_plan("plan_committee.json")
        plan["constraints"]["total_minutes"] = 1  # tiny budget
        inp, work, out = setup_case(tmp, plan)
        rc = invoke(inp, work, out)
        res = read_result(out)
        check("over budget detected", res["timing"]["over_budget"] is True)
        check("must slides kept", all(s in res["timing"]["overtime_plan"]["kept"] for s in
              [x["id"] for x in plan["slides"] if x["priority"] == 1.0]))

    print()
    if failures:
        print(f"{len(failures)} failure(s): {failures}")
        return 1
    print("all local tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
