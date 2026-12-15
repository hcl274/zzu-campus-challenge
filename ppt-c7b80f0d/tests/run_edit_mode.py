#!/usr/bin/env python3
"""Regression for `meta.mode="edit"`: keep / rewrite / drop / add on a starting deck.

Builds a 3-page starting deck, then an edit spec that preserves one page, rewrites
one, drops one and appends one, and checks the delivered deck + key-token gate.

Usage: python3 tests/run_edit_mode.py --skill /tmp/.../submission
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

START_SPEC = {
    "meta": {"mode": "replace", "max_slides": 3, "template": "template.pptx"},
    "slides": [
        {"n": 1, "role": "title", "title": "Starting deck title page",
         "evidence": [{"id": "s1", "source": {"page": 1, "section": "Abstract"}}]},
        {"n": 2, "role": "content", "narrative_role": "result",
         "title": "Osmotic stress raises permeability by 40% (p=0.003)",
         "claim": "Osmotic stress raises permeability by 40%",
         "bullets": ["Osmotic stress raises permeability by 40% (p=0.003)", "n=12 paired cells"],
         "evidence": [{"id": "s2", "source": {"page": 2, "section": "Results",
                                              "figure": "Fig. 1",
                                              "quote": "Osmotic stress raises permeability by 40% (p=0.003)"}}]},
        {"n": 3, "role": "content", "title": "Heat stress has no measurable effect (p=0.41)",
         "claim": "Heat stress has no measurable effect (p=0.41)",
         "bullets": ["Heat stress has no measurable effect (p=0.41)"],
         "evidence": [{"id": "s3", "source": {"page": 2, "section": "Results",
                                              "table": "Table 1",
                                              "quote": "Heat stress has no measurable effect (p=0.41)"}}]},
    ],
}

EDIT_SPEC = {
    "meta": {"mode": "edit", "max_slides": 4, "template": "template.pptx",
             "drop_slides": [3],
             "change_log": ["edit: keep p1, rewrite p2, drop p3, add conclusion"]},
    "slides": [
        {"n": 1, "role": "title", "existing": 1, "preserved": True,
         "title": "Starting deck title page",
         "evidence": [{"id": "s1", "source": {"page": 1, "section": "Abstract"}}]},
        {"n": 2, "role": "content", "narrative_role": "result", "existing": 2,
         "title": "Osmotic stress raises permeability by 40% (p=0.003)",
         "claim": "Osmotic stress raises permeability by 40%",
         "bullets": ["Osmotic stress raises permeability by 40% (p=0.003)",
                     "n=12 paired cells"],
         "evidence": [{"id": "s2", "source": {"page": 2, "section": "Results",
                                              "figure": "Fig. 1",
                                              "quote": "Osmotic stress raises permeability by 40% (p=0.003)"}}]},
        {"n": 3, "role": "closing", "narrative_role": "conclusion",
         "title": "Conclusion: a paired protocol resolves the conflict",
         "claim": "The paired-stressor protocol resolves the earlier conflict",
         "bullets": ["Osmotic stress raises permeability by 40%"],
         "evidence": [{"id": "s4", "source": {"page": 3, "section": "Conclusion",
                                              "quote": "Osmotic stress raises permeability by 40%; thermal stress does not."}}]},
    ],
}


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    print("$", " ".join(str(c) for c in cmd[-4:]), "->", p.returncode)
    if p.returncode != 0:
        print((p.stderr or p.stdout)[-800:])
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", required=True)
    ap.add_argument("--case", default="/tmp/syn-case")
    ap.add_argument("--work", default="/tmp/edit-work")
    ap.add_argument("--out", default="/tmp/edit-out")
    args = ap.parse_args()
    skill, case = Path(args.skill), Path(args.case)
    work, out = Path(args.work), Path(args.out)
    for d in (work, out):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    py = sys.executable
    (work / "start_spec.json").write_text(json.dumps(START_SPEC, ensure_ascii=False), encoding="utf-8")
    (work / "edit_spec.json").write_text(json.dumps(EDIT_SPEC, ensure_ascii=False), encoding="utf-8")
    template = str(case / "input" / "template.pptx")
    theme = str(skill / "templates" / "fallback_theme.json")

    run([py, str(skill / "scripts" / "build_pptx.py"), "--spec", str(work / "start_spec.json"),
         "--template", template, "--theme", theme, "--out", str(work / "starting.pptx")])
    run([py, str(skill / "scripts" / "inspect_deck.py"), "--pptx", str(work / "starting.pptx"),
         "--out", str(work / "starting_pages.json")])
    run([py, str(skill / "scripts" / "build_pptx.py"), "--spec", str(work / "edit_spec.json"),
         "--template", str(work / "starting.pptx"), "--theme", theme,
         "--out", str(out / "deck.pptx")])
    run([py, str(skill / "scripts" / "verify_evidence.py"), "--paper",
         str(Path("/tmp/e2e-sub-work/paper.json")), "--spec", str(work / "edit_spec.json"),
         "--out", str(work / "verify_report.json"), "--starting-deck", str(work / "starting.pptx"),
         "--case", str(case / "input" / "case.json")])
    build_path = out / "deck.build.json"
    if not build_path.exists():
        build_path = work / "deck.build.json"
    build = json.loads(build_path.read_text(encoding="utf-8")) if build_path.exists() else {}
    verify = json.loads((work / "verify_report.json").read_text(encoding="utf-8"))
    from pptx import Presentation
    prs = Presentation(str(out / "deck.pptx"))
    titles = []
    for s in prs.slides:
        titles.append(" ".join(sh.text_frame.text for sh in s.shapes if sh.has_text_frame)[:40])

    ok = {
        "slides": len(prs.slides._sldIdLst),
        "titles": titles,
        "mapping_ok": (build.get("edit") or {}).get("mapping_ok"),
        "untouched_verified": (build.get("edit") or {}).get("untouched_verified"),
        "dropped": (build.get("edit") or {}).get("dropped"),
        "key_token_lost": [i for i in verify.get("issues", []) if i.get("type") == "key_token_lost"],
        "fail_count": verify.get("fail_count"),
        "review_count": verify.get("review_count"),
    }
    print(json.dumps(ok, ensure_ascii=False, indent=2))
    good = (ok["slides"] == 3 and ok["mapping_ok"] is True
            and not ok["key_token_lost"] and ok["fail_count"] == 0)
    print("EDIT-MODE", "PASS" if good else "FAIL")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
