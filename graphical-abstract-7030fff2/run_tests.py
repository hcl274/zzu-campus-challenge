#!/usr/bin/env python3
"""Full regression matrix for the graphical-abstract skill.

Runs every test case (legacy + real-paper + negative) through the real
submission runner and asserts the expected status.  Also runs a mutation test
on the rendered-chart verification.

Usage: python3 run_tests.py   (from bohrium/ga-dev/)
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.path.join(HERE, "submission", "src", "runner.py")
TESTS = os.path.join(HERE, "tests")
REAL = os.path.join(TESTS, "real")
NEG = os.path.join(TESTS, "negative")

CASES = [
    # (name, spec, input_dir, expected_status)
    ("flow_signal", "spec_flow_signal.json", TESTS, "success"),
    ("center_longtext", "spec_center_longtext.json", TESTS, "partial"),
    ("center_drug", "spec_center_drug.json", TESTS, "success"),
    ("staged", "spec_staged.json", TESTS, "success"),
    ("panel", "spec_panel.json", TESTS, "success"),
    ("edit", "spec_edit.json", TESTS, "success"),
    ("negative_baseline", "spec_negative.json", TESTS, "partial"),
    ("real_nejm", "spec_real.json", TESTS, "success"),
    ("real_mechanism", os.path.join("real", "spec_mechanism.json"), REAL, "success"),
    ("real_table", os.path.join("real", "spec_table.json"), REAL, "success"),
    ("real_table_ci", os.path.join("real", "spec_table_ci.json"), REAL, "success"),
    ("edit_provided", os.path.join("edit_provided", "spec_edit_provided.json"), TESTS, "success"),
    ("pptx_contract", "spec_pptx.json", TESTS, "success"),
    # negative regression fixtures
    ("neg_table_missing", os.path.join("negative", "neg_table_missing.json"), TESTS, "partial"),
    ("neg_table_nonnum", os.path.join("negative", "neg_table_nonnum.json"), TESTS, "partial"),
    ("neg_fact_unresolved", os.path.join("negative", "neg_fact_unresolved.json"), TESTS, "partial"),
    ("neg_fact_notverbatim", os.path.join("negative", "neg_fact_notverbatim.json"), TESTS, "partial"),
    ("neg_unknown_kind", os.path.join("negative", "neg_unknown_kind.json"), TESTS, "partial"),
    ("neg_edit_miss", os.path.join("negative", "neg_edit_miss.json"), TESTS, "partial"),
]


def run_case(name, spec, indir, work, out):
    r = subprocess.run(
        [sys.executable, RUNNER, "--spec", spec, "--input", indir,
         "--work", work, "--out", out],
        capture_output=True, text=True, timeout=300)
    try:
        summary = json.loads(r.stdout)
    except (json.JSONDecodeError, IndexError):
        return {"status": "ERROR", "detail": r.stdout[-300:] + r.stderr[-300:]}
    return summary


def main():
    results = []
    for name, spec, indir, expect in CASES:
        work, out = f"/tmp/ga_t_{name}_w", f"/tmp/ga_t_{name}"
        subprocess.run(["rm", "-rf", work, out], capture_output=True)
        s = run_case(name, os.path.join(HERE, "tests", spec), indir, work, out)
        got = s.get("status")
        ok = got == expect
        results.append((name, got, expect, ok, s))
        mark = "✓" if ok else "✗"
        print(f"{mark} {name:22s} -> {got:8s} (期望 {expect})"
              + ("" if ok else f"  {json.dumps(s.get('detail', s), ensure_ascii=False)[:200]}"))

    # mutation test: corrupt a rendered chart value; the verifier must catch it
    print("\n-- mutation test: rendered-chart verification --")
    sys.path.insert(0, os.path.join(HERE, "submission", "src"))
    try:
        import runner as R
        svg_path = "/tmp/ga_t_real_table/graphical_abstract.svg"
        norm = R.read_json(f"/tmp/ga_t_real_table_w/spec.json")
        svg_text = open(svg_path, encoding="utf-8").read()
        issues0, _ = R.verify_rendered_charts(svg_text, norm)
        mutated = svg_text.replace('data-value="85.81"', 'data-value="85.0"')
        issues1, _ = R.verify_rendered_charts(mutated, norm)
        mismatch_codes = {i["code"] for i in issues1}
        ok_mut = ("chart_value_mismatch" in mismatch_codes) and not any(
            i["code"] == "chart_value_mismatch" for i in issues0)
        results.append(("mutation_chart", "mismatch caught" if ok_mut else "MISSED", "mismatch caught", ok_mut, {}))
        print(("✓" if ok_mut else "✗") + f" mutation_chart: corrupted data-value detected={ok_mut}")
    except Exception as e:
        results.append(("mutation_chart", f"ERROR {e}", "mismatch caught", False, {}))
        print(f"✗ mutation_chart: {e}")

    # source-preserving edit: unmodified bytes must be identical after the edit
    print("\n-- byte-preservation test: provided-figure edit --")
    try:
        orig = open(os.path.join(TESTS, "edit_provided", "input_figure.svg"),
                    encoding="utf-8").read()
        edited = open("/tmp/ga_t_edit_provided/edited_input_figure.svg", encoding="utf-8").read()
        expected = (orig.replace("增殖率 42%", "增殖率 18%")
                    .replace('<g id="panel-result">\n    <rect x="420" y="20" width="360" height="200" fill="#eef3fb"',
                             '<g id="panel-result">\n    <rect x="420" y="20" width="360" height="200" fill="#f6e7b4"'))
        ok_edit = (edited == expected) and ("增殖率 18%" in edited)
        results.append(("edit_provided_bytes", "byte-identical outside targets" if ok_edit else "MISMATCH",
                        "byte-identical outside targets", ok_edit, {}))
        print(("✓" if ok_edit else "✗") + f" edit_provided_bytes: unmodified content preserved={ok_edit}")
    except Exception as e:
        results.append(("edit_provided_bytes", f"ERROR {e}", "byte-identical outside targets", False, {}))
        print(f"✗ edit_provided_bytes: {e}")

    n_ok = sum(1 for r in results if r[3])
    print(f"\n{'-'*60}\n通过 {n_ok}/{len(results)}")
    return 0 if n_ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
