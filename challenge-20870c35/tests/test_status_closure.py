#!/usr/bin/env python3
"""Status model + closure record tests.

The status must come from the contract and the key checks, not from the raw
warning count; advisory warnings stay warnings. The closure record must cover
the rubric loop (goal/audience/narrative/page/notes/QA/conclusion/evidence/
render/timing) with a per-item status.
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
from talkskill import status as st  # noqa: E402

FIX = os.path.join(HERE, "fixtures")


def setup_case(tmp, plan, contract=None):
    inp, work, out = os.path.join(tmp, "input"), os.path.join(tmp, "work"), os.path.join(tmp, "out")
    os.makedirs(inp); os.makedirs(work); os.makedirs(out)
    case = {
        "case_id": plan.get("case_id", "case-status"),
        "output_contract": contract if contract is not None else {"pptx": True, "notes": True, "evidence": True},
        "materials": ["material.md"],
    }
    with open(os.path.join(inp, "case.json"), "w", encoding="utf-8") as f:
        json.dump(case, f)
    with open(os.path.join(inp, "task.md"), "w", encoding="utf-8") as f:
        f.write("# status test\n")
    shutil.copy(os.path.join(FIX, "material.md"), os.path.join(inp, "material.md"))
    with open(os.path.join(work, "plan.json"), "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False)
    return inp, work, out


def invoke(inp, work, out, plan=True):
    argv = ["--input", inp, "--task", os.path.join(inp, "task.md"),
            "--work", work, "--out", out]
    if plan:
        argv += ["--plan", os.path.join(work, "plan.json")]
    return run.main(argv)


def read(out):
    with open(os.path.join(out, "result.json"), encoding="utf-8") as f:
        return json.load(f)


def main():
    failures = []

    def check(name, cond, detail=""):
        print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not cond else ""))
        if not cond:
            failures.append(name)

    plan = json.load(open(os.path.join(FIX, "plan_committee.json"), encoding="utf-8"))

    # 1) advisory warning does NOT downgrade a complete run
    with tempfile.TemporaryDirectory() as tmp:
        inp, work, out = setup_case(tmp, plan)
        invoke(inp, work, out)
        res = read(out)
        check("success despite advisory warning", res["status"] == "success", res["status"])
        check("advisories listed", len(res.get("advisories", [])) >= 1, str(res.get("advisories")))
        check("no gaps on success path", res.get("gaps") == [], str(res.get("gaps")))
        check("closure has 10 items", len(res.get("closure", {}).get("items", [])) == 10,
              str(len(res.get("closure", {}).get("items", []))))
        check("closure summary consistent",
              res["closure"]["summary"]["total"] == 10
              and res["closure"]["summary"]["pass"] + res["closure"]["summary"]["warn"]
              + res["closure"]["summary"]["fail"] == 10,
              str(res["closure"]["summary"]))
        check("gain report in-run", res.get("gain_report", {}).get("in_run") is True)
        check("gain report file exists", os.path.exists(os.path.join(out, "gain_report.json")))
        check("deliverable has closure section",
              "闭环自检" in open(os.path.join(out, "deliverable.md"), encoding="utf-8").read())

    # 2) autopilot seed is a draft -> partial, never success
    with tempfile.TemporaryDirectory() as tmp:
        inp, work, out = setup_case(tmp, plan)
        os.remove(os.path.join(work, "plan.json"))  # force the autopilot path
        invoke(inp, work, out, plan=False)
        res = read(out)
        check("autopilot -> partial", res["status"] == "partial", res["status"])
        check("autopilot gap recorded",
              any(g["code"] == "autopilot_seed_not_rewritten" for g in res["gaps"]),
              str(res["gaps"]))

    # 3) no Q&A is a real gap -> partial
    with tempfile.TemporaryDirectory() as tmp:
        p2 = json.loads(json.dumps(plan))
        p2["qa"] = []
        inp, work, out = setup_case(tmp, p2)
        invoke(inp, work, out)
        res = read(out)
        check("qa_missing -> partial", res["status"] == "partial", res["status"])
        check("qa_missing gap", any(g["code"] == "qa_missing" for g in res["gaps"]), str(res["gaps"]))

    # 4) unfilled contract field is a gap -> partial
    with tempfile.TemporaryDirectory() as tmp:
        inp, work, out = setup_case(tmp, plan, contract={"pptx": True, "notes": True, "mystery": True})
        invoke(inp, work, out)
        res = read(out)
        check("unfilled contract -> partial", res["status"] == "partial", res["status"])
        check("contract gap recorded",
              any(g["code"] == "contract_field_missing" for g in res["gaps"]), str(res["gaps"]))

    # 4b) contract keys that are result fields (status/sources/uncertainty)
    #     are filled, not counted as missing artifacts.
    with tempfile.TemporaryDirectory() as tmp:
        contract = {"deck": True, "speaker_notes": True, "evidence_map": True,
                    "time_budget": True, "preview": True,
                    "status": ["completed", "partial", "failed"],
                    "sources": True, "uncertainty": True, "change_log": True}
        inp, work, out = setup_case(tmp, plan, contract=contract)
        invoke(inp, work, out)
        res = read(out)
        check("contract special keys filled",
              res["output_contract"]["status"] in ("completed", "partial", "failed")
              and isinstance(res["output_contract"]["sources"], list)
              and isinstance(res["output_contract"]["uncertainty"], list),
              str(res["output_contract"]))
        check("contract artifact keys guessed",
              res["output_contract"]["deck"] == "talk.pptx"
              and res["output_contract"]["speaker_notes"] == "notes.md"
              and res["output_contract"]["evidence_map"] == "evidence.json",
              str(res["output_contract"]))
        check("contract complete -> success", res["status_internal"] == "success", res["status"])

    # 5) status enum mapping from output_contract
    mapped = st.map_status("success", {"status": ["completed", "partial", "failed"]})
    check("status enum mapping", mapped == "completed", mapped)
    check("status enum passthrough", st.map_status("partial", {}) == "partial")

    # 6) classify: advisory vs gap
    cls = st.classify([
        {"level": "warning", "code": "claim_too_long"},
        {"level": "warning", "code": "missing_section"},
        {"level": "info", "code": "suggest_key_numbers"},
    ])
    check("classify gap", [g["code"] for g in cls["gaps"]] == ["missing_section"], str(cls["gaps"]))
    check("classify advisory", [a["code"] for a in cls["advisories"]] == ["claim_too_long"])
    check("classify info", [i["code"] for i in cls["infos"]] == ["suggest_key_numbers"])

    print()
    if failures:
        print(f"{len(failures)} failure(s): {failures}")
        return 1
    print("status/closure tests: all passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
