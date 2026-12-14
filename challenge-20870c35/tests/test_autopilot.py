#!/usr/bin/env python3
"""Autopilot fallback tests for talkskill.

Covers the model-zero-output guarantee:
1) no plan.json at all -> deterministic seed plan + full deliverable, rc 0;
2) corrupted plan.json -> fallback warning + seed plan, rc 0;
3) sloppy model plan (long claims, missing key_numbers) -> warnings, not errors.
"""
from __future__ import annotations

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


def setup_case(tmp):
    inp = os.path.join(tmp, "input")
    work = os.path.join(tmp, "work")
    out = os.path.join(tmp, "output")
    os.makedirs(inp); os.makedirs(work); os.makedirs(out)
    case = {
        "case_id": "case-autopilot",
        "output_contract": {"pptx": True, "notes": True, "evidence": True},
        "materials": ["material.md"],
    }
    with open(os.path.join(inp, "case.json"), "w", encoding="utf-8") as f:
        json.dump(case, f)
    with open(os.path.join(inp, "task.md"), "w", encoding="utf-8") as f:
        f.write("# 本地测试任务\n按听众与时长组织学术汇报。\n")
    shutil.copy(os.path.join(FIX, "material.md"), os.path.join(inp, "material.md"))
    return inp, work, out


def invoke(inp, work, out, plan=None):
    args = ["--input", inp, "--task", os.path.join(inp, "task.md"),
            "--work", work, "--out", out]
    if plan is not None:
        args += ["--plan", os.path.join(work, "plan.json")]
    return run.main(args)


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

    # 1) no plan.json -> autopilot seed
    with tempfile.TemporaryDirectory() as tmp:
        inp, work, out = setup_case(tmp)
        rc = invoke(inp, work, out, plan=None)
        res = read_result(out)
        check("no-plan rc==0", rc == 0, f"rc={rc}")
        check("no-plan zero errors", res["checks"]["summary"]["errors"] == 0, str(res["checks"]["summary"]))
        check("no-plan autopilot info", has_issue(res, "autopilot_plan_used"))
        check("no-plan autopilot flag", res.get("autopilot", {}).get("used") is True, str(res.get("autopilot")))
        check("no-plan seed plan saved", os.path.exists(os.path.join(tmp, "work", "plan.json")))
        check("no-plan pptx exists", os.path.exists(os.path.join(out, "talk.pptx")))
        check("no-plan pdf exists", os.path.exists(os.path.join(out, "talk.pdf")))
        check("no-plan deliverable exists", os.path.exists(os.path.join(out, "deliverable.md")))
        check("no-plan status ok", res["status"] in ("success", "partial"), res["status"])
        seed = json.load(open(os.path.join(tmp, "work", "plan.json"), encoding="utf-8"))
        check("no-plan seed has slides", len(seed["slides"]) >= 4, str(len(seed.get("slides", []))))
        check("no-plan seed deterministic",
              res.get("deck", {}).get("deterministic") is True,
              str(res.get("deck", {}).get("deterministic")))

    # 2) corrupted plan.json -> fallback warning, still succeeds
    with tempfile.TemporaryDirectory() as tmp:
        inp, work, out = setup_case(tmp)
        with open(os.path.join(work, "plan.json"), "w", encoding="utf-8") as f:
            f.write('{"slides": [{"id": "s1", ')
        rc = invoke(inp, work, out, plan=True)
        res = read_result(out)
        check("bad-plan rc==0", rc == 0, f"rc={rc}")
        check("bad-plan zero errors", res["checks"]["summary"]["errors"] == 0, str(res["checks"]["summary"]))
        check("bad-plan fallback warning", has_issue(res, "plan_invalid_autopilot_fallback"),
              str([i["code"] for i in res["checks"]["issues"]]))
        check("bad-plan pptx exists", os.path.exists(os.path.join(out, "talk.pptx")))

    # 3) sloppy model plan -> warnings, not errors, still complete
    with tempfile.TemporaryDirectory() as tmp:
        inp, work, out = setup_case(tmp)
        plan = load_plan("plan_committee.json")
        # model forgot key_numbers and left an over-long claim
        for s in plan["slides"]:
            s.pop("key_numbers", None)
        plan["slides"][4]["claim"] = "半波电位 E1/2 = 0.91 V，且此催化剂在所有电压区间内均表现出极为优异的氧还原性能并全面超越现有文献水平"
        with open(os.path.join(work, "plan.json"), "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False)
        rc = invoke(inp, work, out, plan=True)
        res = read_result(out)
        check("sloppy rc==0", rc == 0, f"rc={rc}")
        check("sloppy zero errors", res["checks"]["summary"]["errors"] == 0, str(res["checks"]["summary"]))
        check("sloppy claim_too_long warning", has_issue(res, "claim_too_long"))
        check("sloppy pptx exists", os.path.exists(os.path.join(out, "talk.pptx")))
        check("sloppy status partial", res["status"] in ("partial", "success"), res["status"])

    # 4) partially invalid plan (one broken slide) -> rescue, keep the rest
    with tempfile.TemporaryDirectory() as tmp:
        inp, work, out = setup_case(tmp)
        plan = load_plan("plan_committee.json")
        # break ONE slide: unknown section must fail validation
        plan["slides"][6]["section"] = "bogus_section"
        with open(os.path.join(work, "plan.json"), "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False)
        rc = invoke(inp, work, out, plan=True)
        res = read_result(out)
        check("rescue rc==0", rc == 0, f"rc={rc}")
        check("rescue keeps valid slides", len(res["deck"]) > 0
              and os.path.exists(os.path.join(out, "talk.pptx")))
        check("rescue partial warning", has_issue(res, "plan_partially_invalid"),
              str([i["code"] for i in res["checks"]["issues"]]))
        check("rescue NOT full fallback", not has_issue(res, "plan_invalid_autopilot_fallback"))
        seed = json.load(open(os.path.join(out, "plan.json"), encoding="utf-8"))
        check("rescue dropped exactly one slide",
              len(seed["slides"]) == len(plan["slides"]) - 1,
              f"{len(seed['slides'])} vs {len(plan['slides'])}")
        check("rescue zero errors", res["checks"]["summary"]["errors"] == 0,
              str(res["checks"]["summary"]))

    print()
    if failures:
        print(f"{len(failures)} FAILURES: {failures}")
        sys.exit(1)
    print("autopilot tests: all passed")


if __name__ == "__main__":
    main()
