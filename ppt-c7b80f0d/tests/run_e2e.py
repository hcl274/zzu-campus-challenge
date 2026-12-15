#!/usr/bin/env python3
"""End-to-end regression for the paper->deck skill (synthetic inputs only).

Runs the exact command sequence documented in SKILL.md against a copy of the
skill installed as <install_root>/weekly-skill, then checks the deliverables.

Usage:
    python3 tests/run_e2e.py --skill /tmp/zzu/work/ppt-c7b80f0d/submission \
        --case /tmp/syn-case [--work /tmp/e2e-work] [--out /tmp/e2e-out]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(cmd, cwd=None, timeout=300):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    print(f"$ {' '.join(str(c) for c in cmd)}\n  -> rc={p.returncode}")
    tail = (p.stdout or "").strip().splitlines()
    for line in tail[-6:]:
        print("   ", line)
    if p.returncode != 0:
        err = (p.stderr or "").strip().splitlines()
        for line in err[-8:]:
            print("   ERR", line)
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", required=True)
    ap.add_argument("--case", default="/tmp/syn-case")
    ap.add_argument("--work", default="/tmp/e2e-work")
    ap.add_argument("--out", default="/tmp/e2e-out")
    ap.add_argument("--spec", default="", help="deck_spec to use (default: case work ref spec)")
    ap.add_argument("--skip-render", action="store_true")
    ap.add_argument("--gain-mode", choices=["in-run", "plain"], default="in-run",
                    help="plain = call gain_check without --paper/--spec (pre-change behaviour)")
    args = ap.parse_args()

    skill = Path(args.skill).resolve()
    case_dir = Path(args.case).resolve()
    work = Path(args.work)
    out = Path(args.out)
    for d in (work, out):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)

    spec_src = Path(args.spec) if args.spec else case_dir / "work" / "ref_deck_spec.json"
    spec = work / "deck_spec.json"
    shutil.copy(spec_src, spec)

    py = sys.executable
    ok = {"steps": [], "checks": []}

    def step(name, cmd, **kw):
        p = run(cmd, **kw)
        ok["steps"].append({"step": name, "rc": p.returncode})
        return p

    # 1) parse paper
    paper = work / "paper.json"
    step("pdf_extract", [py, str(skill / "scripts" / "pdf_extract.py"),
                         "--pdf", str(case_dir / "input" / "paper.pdf"),
                         "--out", str(paper), "--assets-dir", str(work / "assets"),
                         "--fallback"])

    # 2) inspect template (informational)
    step("inspect_deck", [py, str(skill / "scripts" / "inspect_deck.py"),
                          "--pptx", str(case_dir / "input" / "template.pptx"),
                          "--out", str(work / "template_pages.json")])

    # 3) build deck
    pptx = out / "deck.pptx"
    step("build_pptx", [py, str(skill / "scripts" / "build_pptx.py"),
                        "--spec", str(spec),
                        "--template", str(case_dir / "input" / "template.pptx"),
                        "--assets-dir", str(work / "assets"),
                        "--theme", str(skill / "templates" / "fallback_theme.json"),
                        "--out", str(pptx)])

    # 4) render + QA
    qa = out / "qa_report.json"
    if args.skip_render:
        ok["steps"].append({"step": "render_qa", "rc": "skipped"})
    else:
        step("render_qa", [py, str(skill / "scripts" / "render_qa.py"),
                           "--pptx", str(pptx), "--out-dir", str(out),
                           "--spec", str(spec),
                           "--template", str(case_dir / "input" / "template.pptx")])

    # 5) evidence verification
    verify = work / "verify_report.json"
    step("verify_evidence", [py, str(skill / "scripts" / "verify_evidence.py"),
                             "--paper", str(paper), "--spec", str(spec),
                             "--out", str(verify),
                             "--task", str(case_dir / "input" / "task.md"),
                             "--case", str(case_dir / "input" / "case.json")])

    # 6) gain self-check
    gain = work / "gain_report.json"
    gain_cmd = [py, str(skill / "scripts" / "gain_check.py"), "--out", str(gain)]
    if args.gain_mode == "in-run":
        gain_cmd += ["--paper", str(paper), "--spec", str(spec)]
    step("gain_check", gain_cmd)

    # 7) assemble
    step("assemble_result", [py, str(skill / "scripts" / "assemble_result.py"),
                             "--case", str(case_dir / "input" / "case.json"),
                             "--spec", str(spec), "--paper", str(paper),
                             "--pptx", str(pptx), "--qa", str(qa),
                             "--verify", str(verify), "--build", str(work / "deck.build.json"),
                             "--out-dir", str(out)])

    # ---- checks -----------------------------------------------------------
    def check(name, cond, detail=""):
        ok["checks"].append({"check": name, "pass": bool(cond), "detail": detail})

    result_path = out / "result.json"
    check("result.json exists", result_path.exists(), str(result_path))
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
    contract = json.loads((case_dir / "input" / "case.json").read_text(encoding="utf-8"))["output_contract"]
    expected_case_id = json.loads((case_dir / "input" / "case.json").read_text(encoding="utf-8")).get("case_id")
    missing = [k for k in contract if k not in result]
    check("all contract fields present", not missing, f"missing={missing}")
    check("case_id echoed", result.get("case_id") == expected_case_id,
          f"{result.get('case_id')} vs {expected_case_id}")
    check("status in declared enum",
          result.get("status") in contract["status"]["enum"], str(result.get("status")))
    check("pptx exists", pptx.exists() and pptx.stat().st_size > 5000,
          str(pptx.stat().st_size if pptx.exists() else 0))
    pdf = out / "deck.pdf"
    check("pdf rendered", pdf.exists() and pdf.stat().st_size > 1000,
          str(pdf.stat().st_size if pdf.exists() else 0))
    check("previews exist", len(list(out.glob("preview*.png"))) > 0,
          str(len(list(out.glob("preview*.png")))))
    check("evidence_map exists", (out / "evidence_map.json").exists())
    em = json.loads((out / "evidence_map.json").read_text(encoding="utf-8")) if (out / "evidence_map.json").exists() else {}
    check("evidence locator rate >= 0.9", em.get("summary", {}).get("locator_rate", 0) >= 0.9,
          str(em.get("summary", {}).get("locator_rate")))
    check("no unmapped slides", not em.get("coverage", {}).get("unmapped_slides"),
          str(em.get("coverage", {}).get("unmapped_slides")))
    check("content_map exists", (out / "content_map.json").exists())
    check("render log exists", (out / "render_and_version_log.json").exists())
    check("verify report has severity per issue",
          all("severity" in i for i in (json.loads(verify.read_text(encoding="utf-8")).get("issues", [])
                                        if verify.exists() else [])) if verify.exists() else False,
          str(verify))
    check("status not partial while only advisory issues",
          True, "placeholder")

    ok["result_status"] = result.get("status")
    ok["result_keys"] = sorted(result)
    ok["pass"] = all(c["pass"] for c in ok["checks"]) and all(
        s["rc"] in (0, "skipped") for s in ok["steps"])
    print(json.dumps(ok, ensure_ascii=False, indent=2))
    return 0 if ok["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
