#!/usr/bin/env python3
"""Focused final-round regression; synthetic data only, outside install root."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "submission" / "src"
sys.path.insert(0, str(SRC))
import runner

RESULTS = []


def record(name, **data):
    RESULTS.append({"test": name, "pass": True, **data})
    print("PASS", name, json.dumps(data, ensure_ascii=False))


def write_case(root, spec, files=None, task="Synthetic test only", contract=None):
    root = Path(root)
    inp, work, out = root / "input", root / "work", root / "output"
    inp.mkdir(parents=True)
    for name, text in (files or {}).items():
        (inp / name).write_text(text, encoding="utf-8")
    (root / "case.json").write_text(json.dumps({
        "case_id": "synthetic-regression", "output_contract": contract or {}}), encoding="utf-8")
    (root / "task.md").write_text(task, encoding="utf-8")
    return inp, work, out


def run(spec, root, files, contract=None, task="Synthetic test only"):
    inp, work, out = write_case(root, spec, files, task, contract)
    return runner.run(spec, "synthetic-regression", contract or {}, str(work), str(out), str(inp), task_text=task)


def entity(eid, label, quote):
    return {"id": eid, "label": label, "category": "protein",
            "sources": [{"locator": "material.txt L1", "quote": quote}]}


def relation(rid, src, dst, kind, quote, **extra):
    return {"id": rid, "source": src, "target": dst, "type": kind,
            "sources": [{"locator": "material.txt L1", "quote": quote}], **extra}


def test_pdf_observation_and_feedback(base):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    pdf = Path(base) / "input" / "source.pdf"
    pdf.parent.mkdir(parents=True)
    fig = plt.figure(figsize=(8.5, 11))
    fig.text(.08, .80, "Ligand L is a synthetic ligand.\nLigand L activates Kinase X\n"
             "Kinase X inhibits TF Y\nThe visible T-bar terminates at TF Y.", fontsize=14)
    fig.savefig(pdf)
    plt.close(fig)
    spec = {
        "materials": ["source.pdf"], "layout_type": "flow", "style": {"preset": "nature_single"},
        "entities": [entity("ligand", "Ligand L", "Ligand L is a synthetic ligand."),
                     entity("kinase", "Kinase X", "Ligand L activates Kinase X")],
        "relations": [relation("r1", "ligand", "kinase", "activates", "Ligand L activates Kinase X"),
                      {"id": "r2", "source": "kinase", "target": "ligand", "type": "inhibits",
                       "sources": [{"locator": "source.pdf p1", "observation": "OBS_TBAR"}]}],
        "visual_review": [],
    }
    contract = {"status": {"type": "string", "enum": ["complete", "partial", "blocked", "failed"]},
                "editable_source": "figure.svg", "evidence": [], "verification": [], "uncertainty": []}
    first_root = Path(base) / "first"
    inp, work, out = write_case(first_root, spec, {}, contract=contract)
    shutil.copy2(pdf, inp / "source.pdf")
    first = runner.run(spec, "synthetic-regression", contract,
                       str(Path(base) / "first" / "work"), str(Path(base) / "first" / "out"),
                       str(Path(base) / "first" / "input"), task_text="Synthetic test only")
    assert first["status"] == "partial", first.get("limits")
    assert any(i["code"] == "visual_review_missing" for i in first["checks"]["issues"])
    pages = first["rendered_source_pages"]["source.pdf"]
    assert pages and pages[0]["sha256"]
    spec["visual_review"] = [{"source": "source.pdf", "page": 1, "sha256": pages[0]["sha256"],
                              "findings": ["OBS_TBAR: Kinase X inhibits TF Y; T-bar at TF Y",
                                           "Ligand L activates Kinase X; arrowhead at Kinase X"],
                              "source_relationship_review": "passed", "rendered_preview_review": "passed"}]
    second = runner.run(spec, "synthetic-regression", contract,
                        str(Path(base) / "first" / "work"), str(Path(base) / "first" / "out"),
                        str(Path(base) / "first" / "input"), task_text="Synthetic test only")
    assert second["internal_status"] == "success" and second["status"] == "complete", second.get("limits")
    assert second["output_contract"]["status"] == "complete"
    assert second["source_check_summary"]["anchored"] == 4, second["source_check_summary"]
    assert second["checks"]["feedback_pairs"]
    assert not second["checks"]["contradictions"]
    assert (Path(base) / "first" / "out" / "gain_comparison.png").is_file()
    record("pdf_text_and_visual_observation", status=second["status"],
           anchored=second["source_check_summary"]["anchored"], feedback="retained")


def test_consultative_warning(base):
    spec = {"materials": ["material.txt"], "entities": [entity("a", "Standalone A", "Standalone A is reported.")],
            "relations": [], "visual_review": []}
    result = run(spec, Path(base) / "isolated", {"material.txt": "Standalone A is reported.\n"})
    assert result["status"] == "success", result.get("limits")
    assert any(i["code"] == "isolated_entity" for i in result["warnings"])
    assert result["critical_pass"] and result["all_anchored"]
    record("consultative_warning_does_not_downgrade", status=result["status"],
           warnings=[i["code"] for i in result["warnings"]])


def test_negation(base):
    spec = {"materials": ["material.txt"],
            "entities": [entity("a", "A", "A does not activate B"), entity("b", "B", "A does not activate B")],
            "relations": [relation("r1", "a", "b", "activates", "A does not activate B")]}
    result = run(spec, Path(base) / "negated", {"material.txt": "A does not activate B\n"})
    assert result["status"] == "partial"
    assert any(i["code"] == "negated_relation" for i in result["checks"]["issues"])
    record("negated_predicate_is_blocked", status=result["status"])


def test_fallback_and_missing_spec(base):
    spec = {"materials": ["material.txt"],
            "entities": [entity("a", "A", "A activates B"), entity("b", "B", "A activates B")],
            "relations": [relation("r1", "a", "b", "activates", "A activates B")]}
    root = Path(base) / "fallback"
    inp, work, out = write_case(root, spec, {"material.txt": "A activates B\n"})
    with patch.object(runner.export_mod, "_which", return_value=False):
        result = runner.run(spec, "synthetic-regression", {}, str(work), str(out), str(inp), task_text="Synthetic")
    assert result["status"] == "success", result.get("limits")
    assert any("matplotlib-fallback" in str(a.get("renderer")) for a in result["export_attempts"])
    record("matplotlib_fallback", status=result["status"],
           renderers=[a.get("renderer") for a in result["export_attempts"]])

    empty = Path(base) / "missing"
    inp, work, out = write_case(empty, {}, {}, contract={"status": "partial", "evidence": []})
    proc = subprocess.run([sys.executable, str(SRC / "runner.py"), "--case", str(empty / "case.json"),
                           "--task", str(empty / "task.md"), "--input", str(inp), "--work", str(work),
                           "--out", str(out)], capture_output=True, text=True, timeout=60)
    draft = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert proc.returncode == 0 and draft["status"] == "partial"
    assert draft["case_id"] == "synthetic-regression" and set(draft["output_contract"]) == {"status", "evidence"}
    record("missing_spec_leaves_honest_draft", status=draft["status"], keys=sorted(draft["output_contract"]))


def main():
    base = tempfile.mkdtemp(prefix="schematic_final_regression_")
    try:
        test_pdf_observation_and_feedback(base)
        test_consultative_warning(base)
        test_negation(base)
        test_fallback_and_missing_spec(base)
    finally:
        report = {"synthetic_only": True, "passed": all(x["pass"] for x in RESULTS), "tests": RESULTS}
        print(json.dumps(report, ensure_ascii=False, indent=2))
        shutil.rmtree(base, ignore_errors=True)
    return 0 if all(x["pass"] for x in RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
