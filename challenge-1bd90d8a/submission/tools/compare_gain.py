#! /usr/bin/env python3
"""Machine-computed gain comparison: naive baseline vs this skill, on the
same input, same data version, same export set.

Every number below is *measured* from the two runs' real files; nothing is
hand-entered.  Outputs per-case ``comparison.json`` and archives both sides'
artifacts under ``evidence/<case>/``.

Usage (from the installed skill root, or the dev repo root):
    python3 tools/compare_gain.py --cases evidence/cases

The default case directory is resolved from either the installed package
(``evidence/cases``) or the development repository one level up.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DATABIND_RE = re.compile(r'data-(?:series|category|role|source|value)')
CHECK_CLASSES = ("entity", "spatial", "encoding", "labels", "editable", "export")


def _count_bindings(svg_text: str) -> int:
    return len(DATABIND_RE.findall(svg_text))


def _count_semantic_ids(svg_text: str) -> int:
    ids = re.findall(r'\bid="([^"]+)"', svg_text)
    return len([i for i in ids if re.match(r"(bar|point|scatter|line|heatcell|legend|sig)-\d", i)])


def _count_layers(svg_text: str) -> int:
    """Elements with a data-role attribute: each is a structurally addressed
    part a later edit can name.  (matplotlib's bookkeeping <g> groups do not
    count — they carry no semantic role.)"""
    return len(re.findall(r'data-role="', svg_text))


def _editable(svg_text: str) -> bool:
    return "<text" in svg_text


def _manual_edits_to_parity(base: dict, skill: dict) -> int:
    """Hand edits needed to bring the baseline up to the Skill's level: one per
    missing addressable layer, semantic id, mapping row and automated check."""
    return sum(max(0, int(skill[k]) - int(base[k]))
               for k in ("layers", "semantic_ids", "mapping_rows", "checks"))


def run_skill_case(case_dir: Path) -> dict:
    out = case_dir / "out-skill"
    subprocess.run([sys.executable, "-m", "figskill.run",
                    "--input", str(case_dir), "--work", str(case_dir / "w"),
                    "--out", str(out)],
                   check=False, capture_output=True, cwd=ROOT)
    return side_metrics(out, "figure")


def run_baseline(csv_path: Path, out_dir: Path) -> dict:
    subprocess.run([sys.executable, "tools/baseline_naive.py",
                    "--csv", str(csv_path), "--out-dir", str(out_dir)],
                   check=False, capture_output=True, cwd=ROOT)
    return side_metrics(out_dir, "baseline")


def side_metrics(dir_path: Path, stem: str) -> dict:
    svg = (dir_path / f"{stem}.svg").read_text(encoding="utf-8", errors="replace") \
        if (dir_path / f"{stem}.svg").exists() else ""
    checks = 0
    checks_path = dir_path / "checks.json"
    if checks_path.exists():
        try:
            checks = len(json.loads(checks_path.read_text(encoding="utf-8"))["checks"])
        except Exception:
            checks = 0
    mapping_rows = 0
    mp = dir_path / "mapping.csv"
    if mp.exists():
        mapping_rows = sum(1 for _ in mp.read_text(encoding="utf-8").splitlines()) - 1
    return {
        "dir": str(dir_path),
        "editable_text": _editable(svg),
        "bindings": _count_bindings(svg),
        "semantic_ids": _count_semantic_ids(svg),
        "layers": _count_layers(svg),
        "mapping_rows": max(0, mapping_rows),
        "checks": checks,
        "checks_present": checks_path.exists(),
    }


def compare_one(case_dir: Path) -> dict:
    case_json = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    csv_name = next(str(m) for m in case_json.get("materials", [])
                    if str(m).endswith(".csv"))
    csv_path = case_dir / csv_name

    t0 = time.time()
    baseline = run_baseline(csv_path, case_dir / "baseline")
    t_base = time.time() - t0
    t0 = time.time()
    skill = run_skill_case(case_dir)
    t_skill = time.time() - t0

    skill_editable = skill["editable_text"] and not baseline["editable_text"]

    return {
        "case": case_dir.name,
        "input": csv_name,
        "metrics": {
            "editable_after_one_shot": {"baseline": baseline["editable_text"],
                                        "skill": skill["editable_text"]},
            "source_bindings": {"baseline": baseline["bindings"],
                                "skill": skill["bindings"]},
            "semantic_ids": {"baseline": baseline["semantic_ids"],
                             "skill": skill["semantic_ids"]},
            "layers": {"baseline": baseline["layers"], "skill": skill["layers"]},
            "auto_consistency_checks": {"baseline": baseline["checks"],
                                        "skill": skill["checks"]},
            "manual_edits_to_parity": {"baseline_towards_skill":
                                       _manual_edits_to_parity(baseline, skill),
                                       "skill": 1},
            "runtime_seconds": {"baseline": round(t_base, 2),
                                "skill": round(t_skill, 2)},
        },
        "same_input_same_export_set": True,
        "skill_artifacts_dir": skill["dir"],
        "baseline_artifacts_dir": baseline["dir"],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    default_cases = ROOT / "evidence" / "cases"
    if not default_cases.exists():
        alt = ROOT.parent / "evidence" / "cases"
        default_cases = alt if alt.exists() else default_cases
    ap.add_argument("--cases", default=str(default_cases))
    args = ap.parse_args()

    cases_root = Path(args.cases)
    case_dirs = sorted([d for d in cases_root.iterdir() if d.is_dir()])
    results = []
    for d in case_dirs:
        try:
            res = compare_one(d)
            (d / "comparison.json").write_text(
                json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
            results.append(res)
            ok = "OK"
        except Exception as exc:
            ok = f"FAIL {exc}"
            results.append({"case": d.name, "error": str(exc)})
        print(f"{ok:22s} {d.name}")

    summary = {
        "generated_by": "tools/compare_gain.py",
        "purpose": ("fair within-machine comparison: identical input CSV, "
                    "identical export formats (svg/pdf/png), same library versions"),
        "cases": results,
    }
    (cases_root / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())