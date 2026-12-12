"""Self-contained local tests with explicitly synthetic data.

These fixtures are NOT official cases and contain no experimental results.
They exercise the edge cases a reviewer cares about.  Run from the repo root:

    python3 tests/run_tests.py

Each test runs the real pipeline end-to-end and asserts the relevant audit
check passes.  Outputs land under /tmp/figskill-tests.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from figskill.run import run_pipeline  # noqa: E402

OUT = Path("/tmp/figskill-tests")


def _write_case(d: dict, name: str) -> Path:
    d = Path(d) if isinstance(d, str) else Path(d)
    (d / name).mkdir(parents=True, exist_ok=True)
    return d / name


def _run(name: str, case: dict, expect_fail_keys=()) -> dict:
    base = _write_case(OUT, name)
    (base / "case.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    for mat in case.get("materials", []):
        if isinstance(mat, dict) and "filename" in mat and "text" in mat:
            (base / mat["filename"]).write_text(mat["text"], encoding="utf-8")
    s = run_pipeline(str(base / "case.json"), str(base / "work"), str(base / "out"))
    return s


def _contract() -> dict:
    return {
        "editable_source": "", "exports": "", "provenance_and_changes": "",
        "case_id": "", "compliance_checks": "", "content_map": "",
        "exceptions": "", "export_artifact": "", "status": "",
    }


def test_basic_bar():
    case = {
        "case_id": "SYN-bar-001", "synthetic_data": True,
        "task_instruction": "Bar chart with SD error bars and significance.",
        "materials": [
            {"filename": "d.csv", "text": "Group,Value,SD,n\nWT,12.4,1.1,6\nKO,7.8,0.9,6\nOE,18.1,1.4,6\n"},
            {"name": "notes", "text": "KO vs WT p<0.01. OE vs WT p<0.01."},
        ],
        "chart_type": "bar", "output_contract": _contract(),
    }
    s = _run("basic_bar", case)
    assert s["checks_fail"] == 0, s["checks"]
    assert s["checks"]["significance_source_valid"] == "pass"
    return s


def test_zeros_and_nulls():
    case = {
        "case_id": "SYN-null-002", "synthetic_data": True,
        "task_instruction": "Bar chart tolerating zero values and one missing cell.",
        "materials": [
            {"filename": "d.csv", "text": "Group,Value,SD\nA,0,0\nB,,0.5\nC,3.2,0.4\nD,1.1,0.2\n"},
        ],
        "chart_type": "bar", "output_contract": _contract(),
    }
    s = _run("zeros_nulls", case)
    assert s["checks_fail"] == 0, s["checks"]
    assert s["checks"]["null_and_negative_handled"] == "pass"
    return s


def test_negatives():
    case = {
        "case_id": "SYN-neg-003", "synthetic_data": True,
        "task_instruction": "Bar chart of signed fold changes (negative values).",
        "materials": [
            {"filename": "d.csv", "text": "Gene,log2FC,SD\nG1,-2.1,0.3\nG2,-0.4,0.2\nG3,1.8,0.3\n"},
        ],
        "chart_type": "bar", "output_contract": _contract(),
    }
    s = _run("negatives", case)
    assert s["checks_fail"] == 0, s["checks"]
    return s


def test_magnitude_log():
    case = {
        "case_id": "SYN-log-004", "synthetic_data": True,
        "task_instruction": "Compare concentrations spanning four orders of magnitude.",
        "materials": [
            {"filename": "d.csv", "text": "Sample,Concentration (ng/mL)\nS1,10\nS2,250\nS3,8000\nS4,150000\n"},
        ],
        "chart_type": "bar", "output_contract": _contract(),
    }
    s = _run("magnitude_log", case)
    assert s["checks_fail"] == 0, s["checks"]
    # log scale should have been auto-selected
    r = json.loads((OUT / "magnitude_log" / "out" / "result.json").read_text())
    assert r["axes"]["yscale"] == "log", r["axes"]
    return s


def test_multi_series():
    case = {
        "case_id": "SYN-multi-005", "synthetic_data": True,
        "task_instruction": "Grouped bar chart with two series and SEM.",
        "materials": [
            {"filename": "d.csv",
             "text": "Time,TNF,TNF_SEM,IL6,IL6_SEM\n0h,10,1.0,20,2.0\n6h,18,1.5,15,1.2\n12h,25,2.0,12,1.0\n"},
        ],
        "chart_type": "bar", "output_contract": _contract(),
    }
    s = _run("multi_series", case)
    assert s["checks_fail"] == 0, s["checks"]
    assert s["checks"]["legend_series_correspond"] == "pass"
    return s


def test_long_labels_cjk():
    case = {
        "case_id": "SYN-cjk-006", "synthetic_data": True,
        "task_instruction": "Bar chart with long CJK and special-character labels.",
        "materials": [
            {"filename": "d.csv",
             "text": "Group,荧光强度 (a.u.),SD\n对照组长名称,12.5,1.0\n处理组长名称A,15.2,1.3\n处理组长名称B,9.8,0.8\n"},
        ],
        "chart_type": "bar", "output_contract": _contract(),
    }
    s = _run("long_labels_cjk", case)
    assert s["checks_fail"] == 0, s["checks"]
    assert s["checks"]["labels_rendered_as_text"] in ("pass", "warn")
    return s


def test_ci_error_and_missing_significance():
    case = {
        "case_id": "SYN-ci-007", "synthetic_data": True,
        "task_instruction": "Line chart with 95% CI; no significance claim provided.",
        "materials": [
            {"filename": "d.csv",
             "text": "Day,Mean,CI95\n0,10,1.2\n1,14,1.4\n2,13,1.3\n3,20,1.6\n"},
            {"name": "notes", "text": "Values are mean with 95% confidence interval."},
        ],
        "chart_type": "line", "output_contract": _contract(),
    }
    s = _run("ci_error", case)
    assert s["checks_fail"] == 0, s["checks"]
    assert s["checks"]["significance_source_valid"] in ("pass", "unverified")
    return s


def test_restyle_preserves_data():
    case = {
        "case_id": "SYN-restyle-008", "synthetic_data": True,
        "task_instruction": "Bar chart that will be restyled.",
        "materials": [
            {"filename": "d.csv", "text": "Group,Value,SD\nA,10,1\nB,14,1.2\nC,9,0.8\n"},
        ],
        "chart_type": "bar", "output_contract": _contract(),
    }
    base = _write_case(OUT, "restyle")
    (base / "case.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    (base / "d.csv").write_text("Group,Value,SD\nA,10,1\nB,14,1.2\nC,9,0.8\n", encoding="utf-8")

    first = run_pipeline(str(base / "case.json"), str(base / "work"), str(base / "out_nature"))
    assert first["checks_fail"] == 0

    second = run_pipeline(str(base / "case.json"), str(base / "work2"), str(base / "out_compact"),
                          style="compact", restyle_from=str(base / "out_nature"))
    assert second["checks_fail"] == 0

    # data must be identical
    m1 = json.loads((base / "out_nature" / "mapping.json").read_text())
    m2 = json.loads((base / "out_compact" / "mapping.json").read_text())
    v1 = {m["mark_id"]: m["value"] for m in m1 if m["role"] == "bar"}
    v2 = {m["mark_id"]: m["value"] for m in m2 if m["role"] == "bar"}
    assert v1 == v2, (v1, v2)
    return second


def test_vector_heatmap():
    case = {
        "case_id": "SYN-heat-009", "synthetic_data": True,
        "task_instruction": "Heatmap of expression across samples; keep the SVG vector.",
        "materials": [
            {"filename": "m.csv",
             "text": "Sample,G1,G2,G3\nS1,1.0,2.0,0.5\nS2,2.5,1.0,3.0\nS3,0.2,4.0,2.0\n"},
        ],
        "chart_type": "heatmap", "output_contract": _contract(),
    }
    s = _run("vector_heatmap", case)
    assert s["checks_fail"] == 0, s["checks"]
    assert s["checks"]["svg_no_raster"] == "pass"
    svg = (OUT / "vector_heatmap" / "out" / "figure.svg").read_text()
    assert "<image" not in svg
    return s


def test_numeric_x_line():
    case = {
        "case_id": "SYN-dose-010", "synthetic_data": True,
        "task_instruction": "Dose-response inhibition curve; numeric x, SEM.",
        "materials": [
            {"filename": "d.csv",
             "text": "Concentration (uM),Inhibition (%),Inhibition SEM\n"
                     "0.1,8.2,1.1\n0.3,15.6,1.4\n1,32.1,2.0\n3,58.7,2.8\n"
                     "10,81.4,3.1\n30,94.2,2.6\n"},
        ],
        "chart_type": "line", "output_contract": _contract(),
    }
    s = _run("numeric_x_line", case)
    assert s["checks_fail"] == 0, s["checks"]
    # the x axis must be numeric (points at true values), not categorical index
    assert s["checks"]["category_matches_source"] == "pass"
    # category values must be the actual concentrations, not 0..5
    rows = (OUT / "numeric_x_line" / "out" / "mapping.csv").read_text().splitlines()
    cats = [r.split(",")[3] for r in rows[1:]]
    assert set(cats) == {"0.1", "0.3", "1.0", "3.0", "10.0", "30.0"}, cats
    return s


def test_censored_and_missing():
    case = {
        "case_id": "SYN-censor-011", "synthetic_data": True,
        "task_instruction": "Concentration bar chart with below-detection and N.D.",
        "materials": [
            {"filename": "m.csv",
             "text": "Group,Conc (ng/mL),Conc SD,n\n"
                     "Ctrl,<0.01,0,6\nA,12.4,1.1,6\nB,N.D.,0,6\nC,25.7,2.3,6\n"},
        ],
        "chart_type": "bar", "output_contract": _contract(),
    }
    s = _run("censored_and_missing", case)
    assert s["checks_fail"] == 0, s["checks"]
    assert s["checks"]["value_matches_source"] == "pass"
    assert s["checks"]["category_matches_source"] == "pass"
    # N.D. row must be dropped (not drawn as 0); <0.01 kept as its bound
    rows = (OUT / "censored_and_missing" / "out" / "mapping.csv").read_text().splitlines()
    vals = [r.split(",")[4] for r in rows[1:]]
    assert "0.0" not in vals, "N.D. must not become 0"
    assert "0.01" in vals, "<0.01 bound should be plotted"
    return s


def test_chinese_significance():
    case = {
        "case_id": "SYN-cjk-sig-012", "synthetic_data": True,
        "task_instruction": "炎症因子柱状图，含中文显著性。",
        "materials": [
            {"filename": "d.csv",
             "text": "分组,TNF-α (pg/mL),TNF-α SD,n\n"
                     "对照组,32.5,4.1,8\n低剂量组,58.3,6.2,8\n高剂量组,112.8,9.7,8\n"},
            {"filename": "n.md",
             "text": "与对照组相比，低剂量组 TNF-α 显著升高（p < 0.05）；"
                     "高剂量组 TNF-α 显著升高（p < 0.01）。\n"},
        ],
        "chart_type": "bar", "output_contract": _contract(),
    }
    s = _run("chinese_significance", case)
    assert s["checks_fail"] == 0, s["checks"]
    assert s["checks"]["significance_source_valid"] == "pass"
    svg = (OUT / "chinese_significance" / "out" / "figure.svg").read_text()
    assert "*" in svg and "**" in svg, "both * and ** markers must render"
    return s


def main() -> int:
    shutil.rmtree(OUT, ignore_errors=True)
    tests = [
        test_basic_bar, test_zeros_and_nulls, test_negatives, test_magnitude_log,
        test_multi_series, test_long_labels_cjk, test_ci_error_and_missing_significance,
        test_restyle_preserves_data, test_vector_heatmap, test_numeric_x_line,
        test_censored_and_missing, test_chinese_significance,
    ]
    results = []
    for t in tests:
        try:
            s = t()
            results.append((t.__name__, "PASS", ""))
        except AssertionError as e:
            results.append((t.__name__, "FAIL", str(e)[:300]))
        except Exception as e:
            results.append((t.__name__, "ERROR", repr(e)[:300]))
    for name, status, detail in results:
        print(f"{status:5s} {name}" + (f"  -> {detail}" if detail else ""))
    n_fail = sum(1 for _, s, _ in results if s != "PASS")
    print(f"\n{len(results)-n_fail}/{len(results)} passed")
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
