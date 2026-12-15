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
# the runtime package lives in submission/ (the installed skill root)
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "submission"))  # runtime package first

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


def test_checkpoint_classes_and_hard_gate():
    case = {
        "case_id": "SYN-classes-013", "synthetic_data": True,
        "task_instruction": "柱状图，SD 误差线，显著性。",
        "materials": [
            {"filename": "d.csv",
             "text": "分组,指标 (AU),SD,n\nA,10,1.2,5\nB,6,0.9,5\nC,14,1.5,5\n"},
            {"name": "notes", "text": "与A相比，C 显著升高（p < 0.05）。"},
        ],
        "chart_type": "bar", "output_contract": _contract(),
    }
    s = _run("checkpoint_classes", case)
    assert s["checks_fail"] == 0, s["checks"]

    # every check is classified and has a severity
    checks_doc = json.loads((OUT / "checkpoint_classes" / "out" / "checks.json").read_text())
    for c in checks_doc["checks"]:
        assert c.get("class") in ("entity", "spatial", "encoding", "labels",
                                  "editable", "export"), c["check"]
        assert c.get("severity") in ("hard", "soft"), c["check"]
    assert any(c["check"] == "statistics_reported" for c in checks_doc["checks"])

    # result.json aggregates the six rubric classes and gates the status
    result = json.loads((OUT / "checkpoint_classes" / "out" / "result.json").read_text())
    audit = result["checkpoint_audit"]
    assert [k["class"] for k in audit["checkpoint_classes"]] == \
        ["entity", "spatial", "encoding", "labels", "editable", "export"]
    total = sum(k["pass"] + k["fail"] + k["warn"] + k["unverified"]
                for k in audit["checkpoint_classes"])
    assert total == len(checks_doc["checks"])
    assert audit["hard_fail"] == 0
    assert result["status"] == "complete"
    return s


def test_line_point_binding():
    case = {
        "case_id": "SYN-linebind-014", "synthetic_data": True,
        "task_instruction": "Dose-response line, numeric x, SEM.",
        "materials": [
            {"filename": "d.csv",
             "text": "Concentration (uM),Inhibition (%),SEM\n"
                     "0.1,8.2,1.1\n0.3,15.6,1.4\n1.0,32.1,2.0\n3.0,58.7,2.8\n10,81.4,3.1\n30,94.2,2.6\n"},
        ],
        "chart_type": "line", "output_contract": _contract(),
    }
    s = _run("line_point_binding", case)
    assert s["checks_fail"] == 0, s["checks"]
    assert s["checks"]["point_geometry_reconstructs_value"] == "pass"
    # every data point must exist as a bound vector primitive in the SVG
    synth = s["svg_enriched"].get("primitives_synthesized", 0)
    assert synth >= 6, synth
    svg = (OUT / "line_point_binding" / "out" / "figure.svg").read_text()
    assert 'id="point-0-0"' in svg and 'data-category="0.1"' in svg
    assert 'data-source=' in svg and 'data-value=' in svg
    return s


def test_edit_mode_roundtrip():
    # 1: draw a figure with the chart pipeline
    src_case = {
        "case_id": "SYN-editsrc-014", "synthetic_data": True,
        "task_instruction": "Bar chart.",
        "materials": [{"filename": "d.csv",
                       "text": "Group,Expr (a.u.),SD,n\nWT,12.4,1.1,6\nKO,7.8,0.9,6\n"}],
        "chart_type": "bar", "output_contract": _contract(),
    }
    _run("edit_source", src_case)
    svg_text = (OUT / "edit_source" / "out" / "figure.svg").read_text(encoding="utf-8")

    # 2: feed that SVG back as the material of an edit case
    edit_case = {
        "case_id": "SYN-edit-014", "synthetic_data": True,
        "task_instruction": "把图例中的 WT 改为 野生型；把 KO 的颜色改为 红色。",
        "materials": [{"filename": "figure.svg", "text": svg_text}],
        "chart_type": "edit", "output_contract": _contract(),
    }
    s = _run("edit_case", edit_case)
    assert s["status"] == "complete", s
    out_dir = OUT / "edit_case" / "out"
    edited = (out_dir / "edited.svg").read_text(encoding="utf-8")
    assert "野生型" in edited
    rec = json.loads((out_dir / "edit_record.json").read_text(encoding="utf-8"))
    assert rec["untouched_verified"] is True
    applied = json.loads((out_dir / "result.json").read_text(encoding="utf-8"))[
        "edits_applied"]
    assert len([e for e in applied if e["status"] == "applied"]) >= 2, applied
    return s


def test_pdf_table_material():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    base = _write_case(OUT, "pdf_table")
    case = {
        "case_id": "SYN-pdf-015", "synthetic_data": True,
        "task_instruction": "从 PDF 表格提取数据并绘制柱状图。",
        "materials": ["data.pdf"],
        "chart_type": "bar", "output_contract": _contract(),
    }
    (base / "case.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    # generate a real vector PDF that contains a data table (matplotlib table)
    fig, ax = plt.subplots(figsize=(4, 2))
    ax.axis("off")
    ax.table(cellText=[["A", "10.0"], ["B", "15.0"], ["C", "7.5"]],
             colLabels=["Group", "Value"], loc="center")
    fig.savefig(base / "data.pdf", format="pdf")
    plt.close(fig)

    s = run_pipeline(str(base / "case.json"), str(base / "work"), str(base / "out"))
    if s.get("checks"):
        assert s["checks_fail"] == 0, s["checks"]
    result = json.loads((base / "out" / "result.json").read_text(encoding="utf-8"))
    pdf_rows = [src for src in result["sources"]
                if str(src.get("name", "")).startswith("data.pdf#")]
    assert pdf_rows, "PDF data table recovery must be listed in sources"
    assert any(src["role"] == "data" for src in pdf_rows)
    assert pdf_rows[0]["columns"] == ["Group", "Value"]
    return s


def test_in_cell_error_strings():
    case = {
        "case_id": "SYN-inccell-017", "synthetic_data": True,
        "task_instruction": "Mean ± SD kept inside value cells; some ND; one median (Q1–Q3) column.",
        "materials": [
            {"filename": "d.csv",
             "text": "Group,A (mg/kg),B (pg/mL),C Median (Q1–Q3)\n"
                     "X,1.24 ± 0.11,3.42 × 10^5 ± 1.7 × 10^4,0.71 (0.25–1.29)\n"
                     "Y,2.08 ± 0.19,ND,1.01 (0.55–2.37)\n"},
        ],
        "chart_type": "bar", "output_contract": _contract(),
    }
    s = _run("in_cell_errors", case)
    assert s["checks_fail"] == 0, s["checks"]
    assert s["checks"]["value_matches_source"] == "pass"
    assert s["checks"]["error_bars_match_source"] == "pass"
    result = json.loads((OUT / "in_cell_errors" / "out" / "result.json").read_text())
    assert result["summary"]["elements"] == 6  # 5 plotted + 1 ND isolated
    return s


def test_pptx_export_and_cjk():
    case = {
        "case_id": "SYN-pptxcjk-018", "synthetic_data": True,
        "task_instruction": "绘制中文分组柱状图并交付可编辑演示文稿导出。",
        "materials": [
            {"filename": "d.csv",
             "text": "组别,浓度 (μmol/L),SD\n对照组,1.24,0.11\n处理组,3.42,0.45\n"},
        ],
        "chart_type": "bar", "output_contract": _contract(),
    }
    s = _run("pptx_cjk", case)
    assert s["checks_fail"] == 0, s["checks"]
    assert s["checks"]["label_glyphs_renderable"] == "pass"
    assert s["checks"]["pptx_valid_and_editable"] == "pass"
    d = json.loads((OUT / "pptx_cjk" / "out" / "result.json").read_text())
    assert any(str(v).endswith("figure.pptx") for v in (d.get("outputs") or {}).values()), d.get("outputs")
    return s


def test_y_range_constraint_clips_honestly():
    case = {
        "case_id": "SYN-yrng-019", "synthetic_data": True,
        "task_instruction": "柱状图，y轴范围为0–100。",
        "materials": [
            {"filename": "d.csv", "text": "组,活性 (U/mg)\nA,45\nB,60\nC,150\n"},
        ],
        "chart_type": "bar", "output_contract": _contract(),
    }
    s = _run("y_range", case)
    assert s["checks_fail"] == 0, s["checks"]
    assert s["checks"]["data_within_axes"] == "warn"  # capped value flagged
    assert s["checks"]["bar_geometry_reconstructs_value"] == "pass"
    return s


def test_stats_raw_replicates():
    case = {
        "case_id": "SYN-stats-016", "synthetic_data": True,
        "task_instruction": "柱状图。附带原始重复数据。",
        "materials": [
            {"filename": "d.csv",
             "text": "Group,Value,SD,n\nControl,10.0,1.5,5\nTreat,14.2,2.0,5\n"},
            {"filename": "raw.csv",
             "text": "Group,Value\n"
                     "Control,9.1\nControl,9.8\nControl,10.4\nControl,12.1\nControl,10.6\n"
                     "Treat,12.9\nTreat,14.1\nTreat,15.0\nTreat,11.8\nTreat,13.7\n"},
        ],
        "chart_type": "bar", "output_contract": _contract(),
    }
    s = _run("stats_raw", case)
    assert s["checks_fail"] == 0, s["checks"]
    assert s["checks"]["statistics_reported"] == "pass"
    stats = json.loads((OUT / "stats_raw" / "out" / "statistics.json").read_text())
    assert stats["control"] == "Control"
    assert stats["group_ns"] == {"Control": 5, "Treat": 5}
    cmp0 = stats["comparisons"][0]
    # auto test selection: Welch t for overlapping samples, MWU for separation
    assert cmp0["test"] in ("welch", "mwu"), cmp0
    if cmp0["test"] == "welch":
        assert {"t", "df", "p", "n1", "n2", "mean1", "mean2"} <= set(cmp0), cmp0
    else:
        assert {"u", "p"} <= set(cmp0), cmp0
    caption = (OUT / "stats_raw" / "out" / "caption.txt").read_text(encoding="utf-8")
    assert "Statistics:" in caption
    # the caption must quote a real computed result, never an invented p
    assert ("t(" in caption or "Mann" in caption) and "p =" in caption
    return s


def test_contract_gap_degrades_status():
    """A contract field with no value must block `complete` and be named."""
    contract = _contract()
    contract["reviewer_notes"] = ""      # the pipeline cannot fill this field
    case = {
        "case_id": "SYN-contract-021", "synthetic_data": True,
        "task_instruction": "Bar chart with SD error bars.",
        "materials": [{"filename": "d.csv",
                       "text": "Group,Value,SD\nA,10,1.0\nB,6,0.8\nC,14,1.2\n"}],
        "chart_type": "bar", "output_contract": contract,
    }
    s = _run("contract_gap", case)
    assert s["checks_fail"] == 0, s["checks"]
    result = json.loads((OUT / "contract_gap" / "out" / "result.json").read_text())
    assert result["status"] == "incomplete", result["status"]
    assert any("reviewer_notes" in r for r in result["status_reason"]), result["status_reason"]
    assert result["case_status"] == "incomplete"
    return s


def test_bidirectional_mapping_index():
    """mapping.csv (mark -> cell) and cell_index.json (cell -> marks) agree."""
    case = {
        "case_id": "SYN-bimap-022", "synthetic_data": True,
        "task_instruction": "Grouped bar chart with SD error bars.",
        "materials": [{"filename": "d.csv",
                       "text": "Group,A,B\nWT,10,7\nKO,6,11\nOE,14,9\n"}],
        "chart_type": "bar", "output_contract": _contract(),
    }
    s = _run("bimap", case)
    assert s["checks_fail"] == 0, s["checks"]
    assert s["checks"]["bidirectional_mapping_resolvable"] == "pass"
    out = OUT / "bimap" / "out"
    idx = json.loads((out / "cell_index.json").read_text(encoding="utf-8"))
    assert idx["counts"]["cells_indexed"] > 0
    assert idx["counts"]["marks_without_cell"] == 0
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert result["bidirectional_mapping"]["marks_without_cell"] == []
    assert (out / "spec.json").exists() and (out / "chart_data.csv").exists()
    return s


def test_gain_report_measured():
    """The in-run baseline comparison is measured from real files on both sides."""
    case = {
        "case_id": "SYN-gain-023", "synthetic_data": True,
        "task_instruction": "Bar chart with SD error bars.",
        "materials": [{"filename": "d.csv",
                       "text": "Group,Value,SD\nA,10,1.0\nB,6,0.8\nC,14,1.2\n"}],
        "chart_type": "bar", "output_contract": _contract(),
    }
    s = _run("gain", case)
    out = OUT / "gain" / "out"
    g = json.loads((out / "gain_report.json").read_text(encoding="utf-8"))
    assert g["status"] == "measured" and g["self_test"] is True
    m = g["metrics"]
    assert m["editable_text_after_one_shot"] == {"baseline": False, "skill": True}
    assert m["source_bindings"]["skill"] > 0 and m["source_bindings"]["baseline"] == 0
    assert m["element_to_cell_mapping_rows"]["skill"] > 0
    assert m["automated_consistency_checks"]["skill"] > 0
    assert m["manual_edits_to_parity"]["baseline_towards_skill"] > 0
    assert (out / "baseline" / "baseline.png").exists()
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert result["gain_evidence"]["status"] == "measured"
    return s


def test_deliverable_gate_rejects_broken_files(tmp=None):
    """A truncated export is reported instead of being called complete."""
    import tempfile
    from figskill.result import _artifact_gate
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        (d / "figure.svg").write_text("<svg xmlns=\"http://www.w3.org/2000/svg\"><text>x</text></svg>",
                                      encoding="utf-8")
        (d / "figure.pdf").write_bytes(b"%PDF-1.4 truncated")
        from PIL import Image
        Image.new("RGB", (40, 30), "white").save(d / "figure.png")
        gate = _artifact_gate(d, {"svg": str(d / "figure.svg"),
                                  "pdf": str(d / "figure.pdf"),
                                  "png": str(d / "figure.png")})
        assert gate["problems"], gate
        assert any("figure.pdf" in p for p in gate["problems"])
        assert gate["files"]["svg"]["openable"] and gate["files"]["png"]["openable"]
        assert not gate["files"]["pdf"]["openable"]
    return True


def test_early_skeleton_and_failure_result():
    """--init writes an honest placeholder; a broken run still leaves result.json."""
    from figskill import run as runmod
    base = OUT / "skeleton"
    base.mkdir(parents=True, exist_ok=True)
    case = {
        "case_id": "SYN-skel-024", "synthetic_data": True,
        "task_instruction": "Bar chart.",
        "materials": [{"filename": "d.csv", "text": "Group,Value\nA,1\nB,2\n"}],
        "chart_type": "bar", "output_contract": _contract(),
    }
    (base / "case.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    out = base / "out"
    rc = runmod.main(["--input", str(base), "--out", str(out), "--init"])
    assert rc == 0
    skel = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert skel["status"] == "incomplete" and skel["stage"] == "skeleton"
    assert skel["case_id"] == "SYN-skel-024"
    assert set(skel) >= set(case["output_contract"])

    # a run that cannot even read the case must still leave a result.json
    out2 = base / "out-fail"
    rc = runmod.main(["--input", str(base / "missing.json"), "--out", str(out2)])
    assert rc == 1
    failed = json.loads((out2 / "result.json").read_text(encoding="utf-8"))
    assert failed["status"] == "failed"
    return True


def main() -> int:
    shutil.rmtree(OUT, ignore_errors=True)
    tests = [
        test_basic_bar, test_zeros_and_nulls, test_negatives, test_magnitude_log,
        test_multi_series, test_long_labels_cjk, test_ci_error_and_missing_significance,
        test_restyle_preserves_data, test_vector_heatmap, test_numeric_x_line,
        test_censored_and_missing, test_chinese_significance,
        test_checkpoint_classes_and_hard_gate, test_line_point_binding,
        test_edit_mode_roundtrip, test_pdf_table_material,
        test_stats_raw_replicates, test_in_cell_error_strings,
        test_pptx_export_and_cjk, test_y_range_constraint_clips_honestly,
        test_contract_gap_degrades_status, test_bidirectional_mapping_index,
        test_gain_report_measured, test_deliverable_gate_rejects_broken_files,
        test_early_skeleton_and_failure_result,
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
