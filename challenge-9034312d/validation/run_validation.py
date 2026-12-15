"""Validation harness: skill runner vs naive baseline on the same specs.

Runs the real pipeline (src/runner.py) and the baseline renderer
(baseline.py) over the three structural test cases in ../tests/
real_materials/ (synthetic stand-ins — the official case materials are not
public; these reproduce the same structure: apparatus / technical route /
biological pathway) and writes results.json with the measured diff.

Reproduce with:  python3 run_validation.py   (stdlib only, from this dir)
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "submission", "src")
sys.path.insert(0, SRC)

import runner as skill_runner
import baseline as baseline_mod

CASES = ["spec1_apparatus", "spec2_route", "spec3_pathway"]


def _capability_profile(result, out_dir):
    """Count the skill's concrete, measurable deliverables."""
    issues = (result.get("checks") or {}).get("issues", [])
    gain = result.get("gain_report") or {}
    exports = result.get("exports") or {}
    files = result.get("files") or {}
    evidence = {}
    if os.path.exists(os.path.join(out_dir, "evidence_report.json")):
        with open(os.path.join(out_dir, "evidence_report.json"), encoding="utf-8") as f:
            evidence = json.load(f).get("summary", {})
    return {
        "status": result.get("status"),
        "svg_editable": bool(exports.get("svg", {}).get("valid")),
        "png_valid": bool(exports.get("png", {}).get("valid")),
        "pdf_valid": bool(exports.get("pdf", {}).get("valid")),
        "checks_run": len(issues),
        "errors": sum(1 for i in issues if i.get("level") == "error"),
        "warnings": sum(1 for i in issues if i.get("level") == "warning"),
        "elements_with_sources": sum(
            1 for v in ((result.get("content_map") or {}).get("nodes") or {}).values()
            if v.get("sources")),
        "evidence_verified": evidence.get("verified", 0),
        "evidence_total": evidence.get("total", 0),
        "gain_verdict": gain.get("verdict"),
        "artifact_files": [k for k in ("svg", "png", "pdf", "probe", "evidence_report",
                                       "audit_report", "element_map", "provenance",
                                        "gain_report")
                           if files.get(k)],
    }


def main():
    results = {"checker": "validation.harness.v1", "cases": {},
               "note": "official case materials are not public; these three specs "
                       "reproduce the same figure structures (apparatus / route / "
                       "pathway) with synthetic stand-in content"}
    for name in CASES:
        spec_path = os.path.join(HERE, "cases", name + ".json")
        with open(spec_path, encoding="utf-8") as f:
            spec = json.load(f)
        work = os.path.join(HERE, "work_" + name)
        out = os.path.join(HERE, "out_" + name)
        os.makedirs(work, exist_ok=True)
        # copy the stand-in material files into the work dir exactly like the
        # agent does on the platform, so the evidence checker re-opens them
        for fname in os.listdir(os.path.join(HERE, "cases")):
            if not fname.endswith(".txt"):
                continue
            with open(os.path.join(HERE, "cases", fname), encoding="utf-8") as f:
                text = f.read()
            with open(os.path.join(work, fname), "w", encoding="utf-8") as f:
                f.write(text)
        res = skill_runner.run(spec, name, {"editable_source": "", "exports": "", "status": ""},
                               work, out, kind=spec.get("kind"))
        base_out = os.path.join(HERE, "baseline_" + name)
        b_svg, _b_pos, b_stats = baseline_mod.baseline_render(spec, base_out)
        bstatus = "ok" if b_svg else "no_nodes"
        bfiles = [b_svg] if b_svg else []
        bbytes = b_stats.get("svg_bytes", 0)
        results["cases"][name] = {
            "skill": _capability_profile(res, out),
            "baseline": {"status": bstatus, "files": len(bfiles), "svg_bytes": bbytes,
                         "checks_run": 0, "evidence_verified": 0,
                         "note": "plain boxes + straight lines; no checks, no "
                                 "provenance, no exports"},
        }
    with open(os.path.join(HERE, "results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(json.dumps(results["cases"], ensure_ascii=False, indent=2)[:1500])


if __name__ == "__main__":
    main()
