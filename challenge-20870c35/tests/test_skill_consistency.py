#!/usr/bin/env python3
"""SKILL.md <-> code consistency tests.

1) Every check code listed in references/check-codes.md must exist in the code
   with the SAME level (a wrong level steers the agent into mis-repairing);
   gap-classified codes must be emitted as warning/error.
2) The full plan.json example in references/plan-format.md must normalize, and
   SKILL.md must stay <= 12KB with a Failure modes section.
3) The first-call init_result.py must exist and produce a contract skeleton.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
SUBMISSION = os.path.join(ROOT, "submission")
sys.path.insert(0, SUBMISSION)

from talkskill import model  # noqa: E402


def code_levels_in_source():
    """code -> set(level) across talkskill/*.py and run.py."""
    found = {}
    files = [os.path.join(SUBMISSION, "run.py")]
    files += [os.path.join(SUBMISSION, "talkskill", f)
              for f in os.listdir(os.path.join(SUBMISSION, "talkskill"))
              if f.endswith(".py")]
    for f in files:
        src = open(f, encoding="utf-8").read()
        for m in re.finditer(r'"level"\s*:\s*"(\w+)"[^}]{0,260}?"code"\s*:\s*"([a-z_0-9]+)"', src, re.S):
            found.setdefault(m.group(2), set()).add(m.group(1))
        for m in re.finditer(r'"code"\s*:\s*"([a-z_0-9]+)"[^}]{0,260}?"level"\s*:\s*"(\w+)"', src, re.S):
            found.setdefault(m.group(1), set()).add(m.group(2))
    return found


def skill_table_codes():
    """code -> level from references/check-codes.md (the full table now lives
    there; SKILL.md keeps only the status model and points at the reference)."""
    path = os.path.join(SUBMISSION, "references", "check-codes.md")
    src = open(path, encoding="utf-8").read()
    out = {}
    level = None
    for line in src.splitlines():
        if line.startswith("## "):
            head = line[3:].lower()
            level = "error" if head.startswith("error") else (
                "warning" if head.startswith("warning") else (
                    "info" if head.startswith("info") else (
                        "gap" if head.startswith("gap") else None)))
            continue
        if level and line.startswith("|") and not line.startswith("|---") and not line.startswith("| 码"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) >= 2:
                for c in cells[0].split("/"):
                    c = c.strip()
                    if re.fullmatch(r"[a-z_0-9]+", c):
                        out[c] = level
    return out


def main():
    failures = []

    def check(name, cond, detail=""):
        print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not cond else ""))
        if not cond:
            failures.append(name)

    # 1) every SKILL table code exists in code with the same level
    src_levels = code_levels_in_source()
    table = skill_table_codes()
    check("skill table parsed non-empty", len(table) >= 15, str(len(table)))
    for code, level in sorted(table.items()):
        actual = src_levels.get(code)
        if actual is None:
            check(f"code {code} exists in code", False, "missing from code")
        elif level == "gap":
            # gap is a classification, not a code level: the code must emit it
            # as a warning or an error.
            if not (actual & {"warning", "error", "gap"}):
                check(f"code {code} gap classification matches code", False,
                      f"code has {sorted(actual)}")
            else:
                check(f"code {code} gap classification", True)
        elif level not in actual:
            check(f"code {code} level {level} matches code", False,
                  f"code has {sorted(actual)}")
        else:
            check(f"code {code} level {level}", True)

    # 2) every error/warning code in the code appears in the table (no blind spots)
    for code, levels in sorted(src_levels.items()):
        if code.startswith("gc_"):
            continue  # gain_check A/B diagnostics are not agent-facing
        if code in ("deck_slide_count_mismatch", "write_outputs_failed", "deck_build_failed"):
            pass
        if code not in table:
            check(f"code {code} listed in SKILL table", False,
                  f"code has {sorted(levels)} but table lacks it")

    # 3) example plan JSON normalizes
    src = open(os.path.join(SUBMISSION, "SKILL.md"), encoding="utf-8").read()
    check("SKILL.md <= 12KB", len(src.encode()) <= 12 * 1024, str(len(src.encode())))
    check("SKILL.md has Failure modes", "## Failure modes" in src)
    check("SKILL.md points to check-codes reference", "references/check-codes.md" in src)
    fmt = open(os.path.join(SUBMISSION, "references", "plan-format.md"), encoding="utf-8").read()
    m = re.search(r"```json\n(\{.*?\})\n```", fmt, re.S)
    if not m:
        check("example json block found", False)
    else:
        raw = json.loads(m.group(1))
        try:
            plan = model.normalize_plan(raw)
            check("example plan normalizes", len(plan["slides"]) >= 3, str(len(plan["slides"])))
            check("example has adversarial qa",
                  {q["kind"] for q in plan["qa"]} >= {"adversarial_confounding", "adversarial_generalization"})
        except Exception as e:  # noqa: BLE001
            check("example plan normalizes", False, str(e))

    # 4) init_result.py exists and writes the contract skeleton
    init = os.path.join(SUBMISSION, "init_result.py")
    check("init_result.py exists", os.path.exists(init))
    check("SKILL instructs init_result first",
          "init_result.py" in src)
    if os.path.exists(init):
        with tempfile.TemporaryDirectory() as tmp:
            inp, out = os.path.join(tmp, "in"), os.path.join(tmp, "out")
            os.makedirs(inp)
            with open(os.path.join(inp, "case.json"), "w", encoding="utf-8") as f:
                json.dump({"case_id": "c1", "output_contract": {"pptx": True, "notes": True}}, f)
            import subprocess
            r = subprocess.run([sys.executable, init, "--input", inp, "--out", out],
                               capture_output=True, text=True, timeout=60)
            check("init_result runs", r.returncode == 0, r.stderr[:120])
            got = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
            check("init_result skeleton contract",
                  got.get("case_id") == "c1" and got.get("output_contract") == {"pptx": None, "notes": None},
                  str(got))

    print()
    if failures:
        print(f"{len(failures)} FAILURES: {failures}")
        sys.exit(1)
    print("skill consistency tests: all passed")


if __name__ == "__main__":
    main()
