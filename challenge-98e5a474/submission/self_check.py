#!/usr/bin/env python3
"""Offline self-check for this Skill package.

Runs the three synthetic example specs through src/runner.py and writes
self_check.json. No network access, no platform services. Every example is
labeled synthetic (``"synthetic_example": true``) and is NOT one of the
official hidden cases.

    python3 self_check.py          # -> ./self_check.json (also printed)
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.path.join(HERE, "src", "runner.py")
EXAMPLES = os.path.join(HERE, "examples")


def run_case(name, spec_path, extra_input=None):
    work = tempfile.mkdtemp(prefix="selfcheck_work_")
    out = tempfile.mkdtemp(prefix="selfcheck_out_")
    input_dir = extra_input or tempfile.mkdtemp(prefix="selfcheck_input_")
    cmd = [sys.executable, RUNNER,
           "--spec", spec_path, "--input", input_dir,
           "--work", work, "--out", out]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        result_path = os.path.join(out, "result.json")
        result = json.load(open(result_path, encoding="utf-8")) \
            if os.path.exists(result_path) else None
        return {"case": name, "exit_code": proc.returncode,
                "status": (result or {}).get("status"),
                "case_status": (result or {}).get("case_status"),
                "files": sorted(os.listdir(out)) if result else [],
                "stderr_tail": proc.stderr[-300:] if proc.returncode != 0 else ""}
    except Exception as exc:  # noqa: BLE001 — self-check reports, never hides
        return {"case": name, "exit_code": -1, "status": "error",
                "detail": f"{type(exc).__name__}: {exc}"}


def main():
    rows = []
    mech_in = tempfile.mkdtemp(prefix="selfcheck_mech_input_")
    with open(os.path.join(mech_in, "synthetic-figure03.txt"), "w", encoding="utf-8") as f:
        f.write("Ligand L binds Kinase X\nEC50 = 1.2 nM\n"
                "Kinase X phosphorylates TF Y\nLigand L activates Kinase X\n"
                "Kinase X inhibits TF Y\nTF Y accumulates in the nucleus\n")
    rows.append(run_case("mechanism_synthetic",
                         os.path.join(EXAMPLES, "example_mechanism_spec.json"), extra_input=mech_in))
    chart_in = tempfile.mkdtemp(prefix="selfcheck_chart_input_")
    with open(os.path.join(chart_in, "synthetic-data.csv"), "w", encoding="utf-8") as f:
        f.write("Control,10.0,0.8,3\nTreated,14.0,1.1,3\n"
                "Control,6.5,0.5,3\nTreated,,,\n")
    rows.append(run_case("chart_synthetic",
                         os.path.join(EXAMPLES, "example_chart_spec.json"), extra_input=chart_in))

    # edit case: the example references an external SVG, so the self-check
    # materializes a minimal synthetic source matching the example's ids
    tmp_in = tempfile.mkdtemp(prefix="selfcheck_edit_input_")
    src_svg = os.path.join(tmp_in, "synthetic_source.svg")
    with open(src_svg, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0"?>\n'
                '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="160">'
                '<defs>'
                '<marker id="arrowhead" viewBox="0 0 10 10" refX="9" refY="5" '
                'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                '<path d="M 0 0 L 10 5 L 0 10 z" fill="#555"/></marker>'
                '<marker id="teehead" viewBox="0 0 10 10" refX="9" refY="5" '
                'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                '<path d="M 1 1 L 1 9" stroke="#555" stroke-width="2"/></marker>'
                '</defs>'
                '<g id="node-a"><rect x="10" y="10" width="90" height="40"/>'
                '<text x="20" y="34">Kinase?</text></g>'
                '<g id="node-b" transform="translate(120 30)">'
                '<rect x="0" y="0" width="80" height="40"/>'
                '<text x="10" y="24">B</text></g>'
                '<g id="node-c" transform="translate(260 80)">'
                '<rect x="0" y="0" width="80" height="40"/>'
                '<text x="10" y="24">C</text></g>'
                '<g id="node-d" transform="translate(300 10)">'
                '<rect x="0" y="0" width="80" height="40"/>'
                '<text x="10" y="24">eIF2a</text></g>'
                '<g id="edge-b-c" data-from="node-b" data-to="node-c" '
                'data-type="regulates">'
                '<path d="M 200 50 L 260 100" fill="none" stroke="#555" '
                'marker-end="url(#arrowhead)"/></g>'
                '<text x="20" y="140">eIF2a</text></svg>')
    with open(os.path.join(tmp_in, "material.txt"), "w", encoding="utf-8") as f:
        f.write("synthetic material note\n"
                "the kinase is named Kinase X\n"
                "Kinase X inhibits C\n"
                "the modified form is eIF2a-P\n"
                "node-d is not supported by the material\n")
    edit_spec_path = os.path.join(EXAMPLES, "example_edit_spec.json")
    with open(edit_spec_path, encoding="utf-8") as f:
        edit_spec = json.load(f)
    edit_spec = dict(edit_spec)
    edit_spec["source_svg"] = "synthetic_source.svg"
    edit_spec["materials"] = [{"type": "svg", "path": "synthetic_source.svg"},
                              {"type": "text", "path": "material.txt"}]
    tmp_spec = os.path.join(tmp_in, "edit_spec.json")
    with open(tmp_spec, "w", encoding="utf-8") as f:
        json.dump(edit_spec, f, ensure_ascii=False)
    rows.append(run_case("edit_synthetic", tmp_spec, extra_input=tmp_in))

    passed = all(r.get("status") == "success" for r in rows)
    report = {"skill": "scientific-diagram",
              "synthetic_examples_only": True,
              "passed": passed,
              "cases": rows,
              "expected": {"mechanism_synthetic": "success",
                           "chart_synthetic": "success",
                           "edit_synthetic": "success"}}
    out_path = os.path.join(HERE, "self_check.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({k: v for k, v in report.items() if k != "cases"},
                     ensure_ascii=False, indent=2))
    for r in rows:
        print(f"  {r['case']}: {r.get('status')} (exit {r.get('exit_code')})")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
