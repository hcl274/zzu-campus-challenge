#!/usr/bin/env python3
"""Run the abstract (synthetic) test specs through the pipeline and report.

Positive specs must render cleanly (no errors). Negative specs must trigger
their expected machine check (unsourced / number_not_in_materials /
quote_not_found / direction_corrected). Specs may carry a ``_material_text`` key
that is written to a temporary material file and passed through as the case
material. Real-pathway specs must additionally pass: valid exports, a
deterministic SVG across repeated runs, a proven editability round-trip, and a
draw.io second source.

These specs use abstract / clearly synthetic names and are NOT formal answers —
they only verify the toolchain behaviour.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "submission", "src")
sys.path.insert(0, SRC)

import runner  # noqa: E402

POSITIVE = [
    "spec_linear.json",
    "spec_branch_feedback.json",
    "spec_multicompartment.json",
    "spec_samename.json",
    "spec_unknown_direction.json",
    "spec_complex_labels.json",
    "spec_cn_linear.json",
    "spec_data_encoding.json",
]
# name -> expected issue code that must appear
NEGATIVE = {
    "spec_unsourced.json": "unsourced",
    "spec_fabricated_number.json": "number_not_in_materials",
    "spec_paraphrased_quote.json": "quote_not_found",
    "spec_direction_flip.json": "direction_corrected",
    "spec_cn_flip.json": "direction_corrected",
    "spec_required_miss.json": "coverage_missing",
}
# real canonical pathways (real genes/proteins/compartments; material text supplied)
REAL = {
    "real/jakstat": "real/jakstat/material.txt",
    "real/tgfb": "real/tgfb/material.txt",
    "real/mapk": "real/mapk/material.txt",
    "real/nfkb": "real/nfkb/material.txt",
    "real/pi3k": "real/pi3k/material.txt",
    # paper-style prose cases (iteration-4 audit regression): these must stay
    # clean with zero grey edges and zero wrong direction corrections
    "real/s1_egfr_paper": "real/s1_egfr_paper/material.txt",
    "real/s2_nfkb_paper": "real/s2_nfkb_paper/material.txt",
    "real/s3_wnt_paper": "real/s3_wnt_paper/material.txt",
    "real/s4_receptor_gate": "real/s4_receptor_gate/material.txt",
}


def _run_spec(spec_name, spec):
    work = tempfile.mkdtemp(prefix="zzu_test_work_")
    out = tempfile.mkdtemp(prefix="zzu_test_out_")
    materials = None
    mt = spec.get("_material_text")
    if mt:
        mp = os.path.join(work, "material.txt")
        with open(mp, "w", encoding="utf-8") as f:
            f.write(mt)
        materials = [mp]
    result = runner.run(spec, case_id=spec_name, output_contract={},
                        work_dir=work, out_dir=out, materials=materials)
    return result


def _row(spec_name, result):
    s = result["checks"]["summary"]
    exports = {k: (v.get("valid") if isinstance(v, dict) else v)
               for k, v in result["exports"].items() if k in ("svg", "png", "pdf")}
    return {
        "spec": spec_name,
        "status": result["status"],
        "layout": result["layout_type"],
        "entities": len(result["entities"]),
        "relations": len(result["relations"]),
        "compartments": len(result.get("compartments", [])),
        "checks": s,
        "feedback_loops": len(result["checks"].get("feedback_loops", [])),
        "contradictions": len(result["checks"].get("contradictions", [])),
        "exports": exports,
    }


def main():
    rows = []
    failures = []
    for name in POSITIVE:
        with open(os.path.join(HERE, name), encoding="utf-8") as f:
            spec = json.load(f)
        try:
            res = _run_spec(name, spec)
            rows.append(_row(name, res))
            if res["checks"]["summary"]["errors"]:
                failures.append(f"{name}: unexpected errors")
        except Exception as e:
            rows.append({"spec": name, "error": f"{type(e).__name__}: {e}"})
            failures.append(f"{name}: {e}")
    for name, expected_code in NEGATIVE.items():
        with open(os.path.join(HERE, name), encoding="utf-8") as f:
            spec = json.load(f)
        try:
            res = _run_spec(name, spec)
            codes = {i["code"] for i in res["checks"]["issues"]}
            ok = expected_code in codes
            rows.append(dict(_row(name, res), expected_code=expected_code,
                             expectation_met=ok))
            if not ok:
                failures.append(f"{name}: expected {expected_code}, got {sorted(codes)}")
        except Exception as e:
            rows.append({"spec": name, "error": f"{type(e).__name__}: {e}"})
            failures.append(f"{name}: {e}")
    for name, mat_path in REAL.items():
        spec_path = os.path.join(HERE, name, "spec.json")
        with open(spec_path, encoding="utf-8") as f:
            spec = json.load(f)
        try:
            def _run(out_dir):
                return runner.run(spec, case_id=name.split("/")[-1], output_contract={},
                                  work_dir=tempfile.mkdtemp(prefix="zzu_real_work_"),
                                  out_dir=out_dir,
                                  materials=[os.path.join(HERE, mat_path)])
            out1 = tempfile.mkdtemp(prefix="zzu_real_out_")
            res = _run(out1)
            s = res["checks"]["summary"]
            exports_ok = all(v.get("valid") for k, v in res["exports"].items()
                             if k in ("svg", "png", "pdf") and isinstance(v, dict))
            # determinism: a second run must produce a byte-identical SVG
            out2 = tempfile.mkdtemp(prefix="zzu_real_out2_")
            res2 = _run(out2)
            svg1 = open(os.path.join(out1, "diagram.svg"), "rb").read()
            svg2 = open(os.path.join(out2, "diagram.svg"), "rb").read()
            stable = svg1 == svg2
            # editability round-trip and draw.io second source
            proof = json.load(open(os.path.join(out1, "editability_proof.json"), encoding="utf-8"))
            drawio_ok = os.path.exists(os.path.join(out1, "diagram.drawio"))
            rows.append(dict(_row(name, res), real_material=True,
                             stable=stable, editability=proof.get("status"),
                             drawio=drawio_ok))
            if s["errors"] or not exports_ok:
                failures.append(f"{name}: errors={s['errors']} exports_valid={exports_ok}")
            if not stable:
                failures.append(f"{name}: non-deterministic SVG across runs")
            if proof.get("status") != "proven":
                failures.append(f"{name}: editability proof not proven: {proof.get('status')} {proof.get('note')}")
            if not drawio_ok:
                failures.append(f"{name}: diagram.drawio missing")
        except Exception as e:
            rows.append({"spec": name, "error": f"{type(e).__name__}: {e}"})
            failures.append(f"{name}: {e}")
    # direction-audit corpus (mis-correction = 0 on real-paper sentence patterns)
    import subprocess
    for extra in ("tests/test_audit_corpus.py", "tests/test_features.py"):
        rc = subprocess.call([sys.executable, os.path.join(HERE, "..", extra)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        rows.append({"suite": extra, "ok": rc == 0})
        if rc != 0:
            failures.append(f"{extra}: returned {rc}")
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    if failures:
        print("FAILURES:", failures, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
