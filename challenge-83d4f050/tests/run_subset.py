#!/usr/bin/env python3
"""Subset driver for the same suite (dev only): `python3 tests/run_subset.py main|real|extra`.

Splits the monolithic tests/run_tests.py into three calls that each stay well
inside a single command deadline; assertions are identical.
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "submission", "src")
sys.path.insert(0, SRC)

import runner  # noqa: E402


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
    return runner.run(spec, case_id=spec_name, output_contract={},
                      work_dir=work, out_dir=out, materials=materials)


def _row(name, res):
    s = res["checks"]["summary"]
    return {"spec": name, "status": res["status"],
            "errors": s["errors"], "warnings": s["warnings"], "info": s["info"],
            "codes": sorted({i["code"] for i in res["checks"]["issues"]})}


POSITIVE = ["spec_linear.json", "spec_branch_feedback.json", "spec_multicompartment.json",
            "spec_samename.json", "spec_unknown_direction.json", "spec_complex_labels.json",
            "spec_cn_linear.json", "spec_data_encoding.json"]
NEGATIVE = {"spec_unsourced.json": "unsourced",
            "spec_fabricated_number.json": "number_not_in_materials",
            "spec_paraphrased_quote.json": "quote_not_found",
            "spec_direction_flip.json": "direction_corrected",
            "spec_cn_flip.json": "direction_corrected",
            "spec_required_miss.json": "coverage_missing"}
REAL = {"real/jakstat": "real/jakstat/material.txt", "real/tgfb": "real/tgfb/material.txt",
        "real/mapk": "real/mapk/material.txt", "real/nfkb": "real/nfkb/material.txt",
        "real/pi3k": "real/pi3k/material.txt", "real/s1_egfr_paper": "real/s1_egfr_paper/material.txt",
        "real/s2_nfkb_paper": "real/s2_nfkb_paper/material.txt",
        "real/s3_wnt_paper": "real/s3_wnt_paper/material.txt",
        "real/s4_receptor_gate": "real/s4_receptor_gate/material.txt"}


def main(group):
    rows, failures = [], []
    if group in ("main", "pos"):
        for name in POSITIVE:
            spec = json.load(open(os.path.join(HERE, name), encoding="utf-8"))
            res = _run_spec(name, spec)
            rows.append(_row(name, res))
            if res["checks"]["summary"]["errors"]:
                failures.append(f"{name}: unexpected errors {res['checks']['summary']}")
    if group in ("main", "neg"):
        for name, expected in NEGATIVE.items():
            spec = json.load(open(os.path.join(HERE, name), encoding="utf-8"))
            res = _run_spec(name, spec)
            row = _row(name, res)
            row.update(expected_code=expected, expectation_met=expected in row["codes"])
            rows.append(row)
            if not row["expectation_met"]:
                failures.append(f"{name}: expected {expected}, got {row['codes']}")
    elif group.startswith("real"):
        keys = sorted(REAL)
        part = {"real1": keys[0:3], "real2": keys[3:6], "real3": keys[6:9]}.get(group, keys)
        for name in part:
            mat = REAL[name]
            spec = json.load(open(os.path.join(HERE, name, "spec.json"), encoding="utf-8"))
            out1 = tempfile.mkdtemp(prefix="zzu_real_out_")
            res = runner.run(spec, case_id=name.split("/")[-1], output_contract={},
                             work_dir=tempfile.mkdtemp(prefix="zzu_real_work_"),
                             out_dir=out1, materials=[os.path.join(HERE, mat)])
            out2 = tempfile.mkdtemp(prefix="zzu_real_out2_")
            runner.run(spec, case_id=name.split("/")[-1], output_contract={},
                       work_dir=tempfile.mkdtemp(prefix="zzu_real_work_"),
                       out_dir=out2, materials=[os.path.join(HERE, mat)])
            svg1 = open(os.path.join(out1, "diagram.svg"), "rb").read()
            svg2 = open(os.path.join(out2, "diagram.svg"), "rb").read()
            proof = json.load(open(os.path.join(out1, "editability_proof.json"), encoding="utf-8"))
            row = _row(name, res)
            row.update(stable=svg1 == svg2, editability=proof.get("status"),
                       drawio=os.path.exists(os.path.join(out1, "diagram.drawio")),
                       exports={k: v.get("valid") for k, v in res["exports"].items()
                                if k in ("svg", "png", "pdf") and isinstance(v, dict)})
            rows.append(row)
            s = res["checks"]["summary"]
            if s["errors"]:
                failures.append(f"{name}: errors={s['errors']}")
            if not row["stable"]:
                failures.append(f"{name}: non-deterministic SVG")
            if proof.get("status") != "proven":
                failures.append(f"{name}: editability {proof.get('status')}")
            if not row["drawio"]:
                failures.append(f"{name}: drawio missing")
    elif group == "extra":
        for extra in ("tests/test_audit_corpus.py", "tests/test_features.py"):
            rc = subprocess.call([sys.executable, os.path.join(HERE, "..", extra)])
            rows.append({"suite": extra, "ok": rc == 0})
            if rc != 0:
                failures.append(f"{extra}: rc={rc}")
    print(json.dumps({"group": group, "rows": rows, "failures": failures}, ensure_ascii=False, indent=1))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "main"))
