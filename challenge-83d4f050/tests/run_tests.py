#!/usr/bin/env python3
"""Run the abstract (synthetic) test specs through the pipeline and report.

These specs use abstract / clearly synthetic names (Stimulus A, Kinase B, ...)
and are NOT formal answers — they only verify the toolchain behaviour.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "submission", "src")
sys.path.insert(0, SRC)

import runner  # noqa: E402

SPECS = [
    "spec_linear.json",
    "spec_branch_feedback.json",
    "spec_multicompartment.json",
    "spec_samename.json",
    "spec_unknown_direction.json",
    "spec_complex_labels.json",
]


def run_one(spec_name):
    with open(os.path.join(HERE, spec_name), encoding="utf-8") as f:
        spec = json.load(f)
    work = tempfile.mkdtemp(prefix="zzu_test_work_")
    out = tempfile.mkdtemp(prefix="zzu_test_out_")
    result = runner.run(spec, case_id=spec_name, output_contract={},
                        work_dir=work, out_dir=out)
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
    for s in SPECS:
        try:
            rows.append(run_one(s))
        except Exception as e:
            rows.append({"spec": s, "error": f"{type(e).__name__}: {e}"})
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    # assert no hard errors on the synthetic suite
    bad = [r for r in rows if "error" in r or r.get("checks", {}).get("errors", 0) > 0]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
