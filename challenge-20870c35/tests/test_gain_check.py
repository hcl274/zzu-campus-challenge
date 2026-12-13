#!/usr/bin/env python3
"""Tests for talkskill.gain_check (controlled A/B gain measurement)."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SUBMISSION = os.path.abspath(os.path.join(HERE, "..", "submission"))
sys.path.insert(0, SUBMISSION)

from talkskill import gain_check  # noqa: E402


def _input_dir(tmp):
    inp = os.path.join(tmp, "input")
    os.makedirs(inp)
    with open(os.path.join(inp, "case.json"), "w", encoding="utf-8") as f:
        json.dump({"case_id": "gain-local", "materials": ["material.md"]}, f)
    shutil.copy(os.path.join(HERE, "fixtures", "material.md"), os.path.join(inp, "material.md"))
    return inp


def main():
    failures = []

    def check(name, cond, detail=""):
        print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not cond else ""))
        if not cond:
            failures.append(name)

    with tempfile.TemporaryDirectory() as tmp:
        inp = _input_dir(tmp)
        out = os.path.join(tmp, "gain_out")

        # 1) baseline catches nothing, the skill catches all 5 planted defects
        report = gain_check.run_gain_check(inp, out)
        check("baseline caught 0/5", report["baseline_caught"] == 0, str(report["baseline_caught"]))
        check("skill caught 5/5", report["skill_caught"] == 5,
              f"{report['skill_caught']}, defects={json.dumps(report['defects'], ensure_ascii=False)}")
        for d in ("d1", "d2", "d3", "d4", "d5"):
            check(f"{d} caught by skill", report["defects"][d]["skill"] is True,
                  str(report["defects"][d]))
            check(f"{d} missed by baseline", report["defects"][d]["baseline"] is False,
                  str(report["defects"][d]))

        # 2) report file written and complete
        check("gain_report.json written", os.path.exists(os.path.join(out, "gain_report.json")))
        if os.path.exists(os.path.join(out, "gain_report.json")):
            on_disk = json.load(open(os.path.join(out, "gain_report.json"), encoding="utf-8"))
            check("report fields complete",
                  all(k in on_disk for k in ("baseline_caught", "skill_caught", "defects", "gain", "measured_seconds")))
            check("gain computed correctly", on_disk["gain"] == on_disk["skill_caught"] - on_disk["baseline_caught"])

        # 3) deterministic: two runs give identical decisions (timing is
        #    measured, so only the decision fields are compared)
        report2 = gain_check.run_gain_check(inp, out)
        decisions = lambda r: {k: v for k, v in r.items() if k != "measured_seconds"}  # noqa: E731
        check("deterministic across runs", decisions(report) == decisions(report2))

        # 4) naive plan is structurally valid for normalize_plan
        from talkskill import model
        naive = model.normalize_plan(
            gain_check.build_naive_plan(open(os.path.join(inp, "material.md"), encoding="utf-8").read(), {})
        )
        check("naive plan has 6 slides", len(naive["slides"]) == 6, str(len(naive["slides"])))

    print()
    if failures:
        print(f"{len(failures)} failure(s): {failures}")
        return 1
    print("all gain_check tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
