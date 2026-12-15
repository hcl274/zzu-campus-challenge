#!/usr/bin/env python3
"""Copy install root and run all bundled examples through the documented command."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
E2E = Path("/tmp/e2e-challenge-98e5a474")
if E2E.exists():
    assert str(E2E) == "/tmp/e2e-challenge-98e5a474"
    shutil.rmtree(E2E)
INSTALL = E2E / "weekly-skill"
shutil.copytree(ROOT / "submission", INSTALL)

MATERIAL = """Ligand L binds Kinase X
EC50 = 1.2 nM
Kinase X phosphorylates TF Y
Ligand L activates Kinase X
Kinase X inhibits TF Y
TF Y accumulates in the nucleus
the kinase is named Kinase X
Kinase X inhibits C
the modified form is eIF2a-P
node-d is not supported by the material
"""
SVG = '''<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" width="400" height="160"><defs>
<marker id="arrowhead" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#555"/></marker>
<marker id="teehead" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 1 1 L 1 9" stroke="#555" stroke-width="2"/></marker></defs>
<g id="node-a"><rect x="10" y="10" width="90" height="40"/><text x="20" y="34">Kinase?</text></g>
<g id="node-b" transform="translate(120 30)"><rect x="0" y="0" width="80" height="40"/><text x="10" y="24">B</text></g>
<g id="node-c" transform="translate(260 80)"><rect x="0" y="0" width="80" height="40"/><text x="10" y="24">C</text></g>
<g id="node-d" transform="translate(300 10)"><rect x="0" y="0" width="80" height="40"/><text x="10" y="24">eIF2a</text></g>
<g id="edge-b-c" data-from="node-b" data-to="node-c" data-type="regulates"><path d="M 200 50 L 260 100" fill="none" stroke="#555" marker-end="url(#arrowhead)"/></g>
<text x="20" y="140">eIF2a</text></svg>'''
CONTRACT = {"status": {"type": "string", "enum": ["complete", "partial", "blocked", "failed"]},
            "editable_source": "figure.svg", "exports": [], "evidence": [],
            "verification": [], "change_log": [], "uncertainty": []}

rows = []
for mode in ("mechanism", "chart", "edit"):
    base = E2E / mode
    inp, work, out = base / "input", base / "work", base / "output"
    inp.mkdir(parents=True)
    materials = ["material.txt"]
    (inp / "material.txt").write_text(MATERIAL, encoding="utf-8")
    if mode == "chart":
        materials = ["synthetic-data.csv"]
        (inp / "synthetic-data.csv").write_text(
            "Control,10.0,0.8,3\nTreated,14.0,1.1,3\nControl,6.5,0.5,3\nTreated,,,\n", encoding="utf-8")
    if mode == "edit":
        materials = ["source.svg", "material.txt"]
        (inp / "source.svg").write_text(SVG, encoding="utf-8")
    (base / "case.json").write_text(json.dumps({"case_id": "e2e-" + mode,
                                                "materials": materials, "output_contract": CONTRACT}), encoding="utf-8")
    (base / "task.md").write_text("Synthetic E2E. Deliver editable SVG, PNG at 300 dpi and PDF.", encoding="utf-8")
    spec = json.loads((INSTALL / "examples" / f"example_{mode}_spec.json").read_text(encoding="utf-8"))
    spec["materials"] = materials
    if mode == "edit":
        spec["source_svg"] = "source.svg"
    cmd = [sys.executable, str(INSTALL / "src" / "runner.py"), "--case", str(base / "case.json"),
           "--task", str(base / "task.md"), "--input", str(inp), "--work", str(work), "--out", str(out)]
    if mode == "mechanism":
        early = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        draft = json.loads((out / "result.json").read_text(encoding="utf-8"))
        assert early.returncode == 0 and draft["status"] == "partial"
    (work).mkdir(parents=True, exist_ok=True)
    (work / "spec.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert proc.returncode == 0, proc.stderr
    assert result["internal_status"] == "success" and result["status"] == "complete", result.get("limits")
    assert result["output_contract"]["status"] == "complete"
    for name in ("figure.svg", "figure.png", "figure.pdf", "result.json", "gain_report.json", "gain_comparison.png"):
        assert (out / name).is_file() and (out / name).stat().st_size > 0, name
    rows.append({"case": "e2e-" + mode, "status": result["status"],
                 "internal_status": result["internal_status"],
                 "case_status": result["case_status"],
                 "contract_status": result["output_contract"]["status"],
                 "png_dpi": result["exports"].get("png_dpi"),
                 "contract_verdict": result["contract_check"]["verdict"],
                 "artifacts": sorted(p.name for p in out.iterdir() if p.is_file())})
print(json.dumps({"install_root": str(INSTALL), "passed": True, "cases": rows}, ensure_ascii=False, indent=2))
