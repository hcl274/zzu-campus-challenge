#!/usr/bin/env python3
"""Synthetic (non-official) test suite for the apparatus-route-diagram Skill.

Every fixture here is an *abstract, synthetic* case — none of them use the
platform's fixed cases, and none are submitted as answers.  They exercise the
failure modes the Skill must handle: dual-branch merge, multi-stage flow,
parallel tasks, edits that keep connections, port conflicts, missing sources,
long labels, canvas overflow, and export failures.
"""

import json
import os
import shutil
import sys
import tempfile
import traceback

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "submission", "src")
sys.path.insert(0, SRC)

import runner  # noqa: E402
import export as export_mod  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("PASS" if cond else "FAIL"), name, ("- " + str(detail) if detail else ""))


def _case(case_id, kind, nodes, edges, contract_fields=("editable_source", "exports",
                                                        "provenance_and_changes", "case_id", "status")):
    return {
        "case_id": case_id, "example": True, "synthetic_data": True,
        "task_instruction": "synthetic test",
        "materials": ["material.md"],
        "output_contract": {k: "" for k in contract_fields},
    }, kind, nodes, edges


def _run(spec, case):
    tmp = tempfile.mkdtemp(prefix="art_")
    work, out = os.path.join(tmp, "work"), os.path.join(tmp, "out")
    case_path = os.path.join(tmp, "case.json")
    with open(case_path, "w", encoding="utf-8") as f:
        json.dump(case, f)
    with open(os.path.join(tmp, "task.md"), "w", encoding="utf-8") as f:
        f.write("synthetic")
    spec_path = os.path.join(tmp, "spec.json")
    with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(spec, f)
    res = runner.run(spec, case["case_id"], case["output_contract"], work, out,
                     kind=spec.get("kind"))
    return res, out


def test_apparatus_basic():
    case, kind, nodes, edges = _case("SYN-app-001", "apparatus", [
        {"id": "feed", "label": "原料罐", "category": "tank",
         "ports": [{"id": "feed.out", "side": "right", "kind": "material"}],
         "sources": [{"locator": "m p1", "quote": "原料罐"}]},
        {"id": "pump1", "label": "进料泵", "category": "pump",
         "ports": [{"id": "pump1.in", "side": "left", "kind": "material"},
                   {"id": "pump1.out", "side": "right", "kind": "material"}],
         "sources": [{"locator": "m p1", "quote": "进料泵"}]},
        {"id": "reactor", "label": "反应器", "category": "reactor",
         "ports": [{"id": "reactor.in", "side": "left", "kind": "material"},
                   {"id": "reactor.cool", "side": "top", "kind": "energy"}],
         "sources": [{"locator": "m p1", "quote": "反应器"}]},
        {"id": "cooler", "label": "冷却器", "category": "cooler",
         "ports": [{"id": "cooler.in", "side": "left", "kind": "energy"}],
         "sources": [{"locator": "m p1", "quote": "冷却器"}]},
    ], [
        {"id": "c1", "source": "feed", "target": "pump1", "type": "material",
         "from_port": "feed.out", "to_port": "pump1.in",
         "sources": [{"locator": "m p1", "quote": "原料经进料泵"}]},
        {"id": "c2", "source": "pump1", "target": "reactor", "type": "material",
         "from_port": "pump1.out", "to_port": "reactor.in",
         "sources": [{"locator": "m p1", "quote": "进入反应器"}]},
        {"id": "c3", "source": "cooler", "target": "reactor", "type": "energy",
         "from_port": "cooler.in", "to_port": "reactor.cool",
         "sources": [{"locator": "m p1", "quote": "冷却器连接反应器"}]},
    ])
    res, out = _run({"kind": kind, "nodes": nodes, "edges": edges}, case)
    check("apparatus_basic_success", res["status"] == "success", res["status"])
    check("apparatus_basic_export", os.path.exists(os.path.join(out, "diagram.png"))
          and os.path.exists(os.path.join(out, "diagram.pdf")))
    check("apparatus_basic_no_errors", res["checks"]["summary"]["errors"] == 0,
          str(res["checks"]["summary"]))


def test_route_branch_merge():
    case, kind, nodes, edges = _case("SYN-route-001", "route", [
        {"id": "s1", "label": "材料准备", "stage": "阶段一", "category": "process",
         "sources": [{"locator": "m p1", "quote": "材料准备"}]},
        {"id": "s2", "label": "样品合成", "stage": "阶段一", "category": "process",
         "sources": [{"locator": "m p1", "quote": "样品合成"}]},
        {"id": "s3", "label": "表征A", "stage": "阶段二", "category": "process",
         "sources": [{"locator": "m p1", "quote": "表征A"}]},
        {"id": "s4", "label": "表征B", "stage": "阶段二", "category": "process",
         "sources": [{"locator": "m p1", "quote": "表征B"}]},
        {"id": "s5", "label": "数据分析", "stage": "阶段三", "category": "process",
         "sources": [{"locator": "m p1", "quote": "数据分析"}]},
        {"id": "s6", "label": "结论", "stage": "阶段三", "category": "end",
         "sources": [{"locator": "m p1", "quote": "结论"}]},
    ], [
        {"id": "e1", "source": "s1", "target": "s2", "type": "precedes",
         "sources": [{"locator": "m p1", "quote": "先材料后合成"}]},
        {"id": "e2", "source": "s2", "target": "s3", "type": "branch",
         "sources": [{"locator": "m p1", "quote": "分A/B"}]},
        {"id": "e3", "source": "s2", "target": "s4", "type": "branch",
         "sources": [{"locator": "m p1", "quote": "分A/B"}]},
        {"id": "e4", "source": "s3", "target": "s5", "type": "merge",
         "sources": [{"locator": "m p1", "quote": "合并"}]},
        {"id": "e5", "source": "s4", "target": "s5", "type": "merge",
         "sources": [{"locator": "m p1", "quote": "合并"}]},
        {"id": "e6", "source": "s5", "target": "s6", "type": "precedes",
         "sources": [{"locator": "m p1", "quote": "得出结论"}]},
    ])
    res, out = _run({"kind": kind, "nodes": nodes, "edges": edges}, case)
    check("route_branch_merge_success", res["status"] == "success", res["status"])
    check("route_has_3_lanes", len(res.get("lanes", [])) == 3, str(res.get("lanes")))


def test_parallel_tasks():
    case, kind, nodes, edges = _case("SYN-par-001", "route", [
        {"id": "a", "label": "任务A", "category": "process",
         "sources": [{"locator": "m p1", "quote": "A"}]},
        {"id": "b", "label": "任务B", "category": "process",
         "sources": [{"locator": "m p1", "quote": "B"}]},
        {"id": "c", "label": "汇总", "category": "process",
         "sources": [{"locator": "m p1", "quote": "C"}]},
    ], [
        {"id": "p1", "source": "a", "target": "b", "type": "parallel",
         "sources": [{"locator": "m p1", "quote": "并行"}]},
        {"id": "p2", "source": "a", "target": "c", "type": "precedes",
         "sources": [{"locator": "m p1", "quote": "A后汇总"}]},
        {"id": "p3", "source": "b", "target": "c", "type": "precedes",
         "sources": [{"locator": "m p1", "quote": "B后汇总"}]},
    ])
    res, out = _run({"kind": kind, "nodes": nodes, "edges": edges}, case)
    check("parallel_success", res["status"] == "success", res["status"])


def test_edit_move_keeps_connections():
    case, kind, nodes, edges = _case("SYN-edit-001", "apparatus", [
        {"id": "a", "label": "A", "category": "tank",
         "ports": [{"id": "a.out", "side": "right", "kind": "material"}],
         "sources": [{"locator": "m p1", "quote": "A"}]},
        {"id": "b", "label": "B", "category": "tank",
         "ports": [{"id": "b.in", "side": "left", "kind": "material"}],
         "sources": [{"locator": "m p1", "quote": "B"}]},
    ], [
        {"id": "c1", "source": "a", "target": "b", "type": "material",
         "from_port": "a.out", "to_port": "b.in",
         "sources": [{"locator": "m p1", "quote": "A到B"}]},
    ])
    spec = {"kind": kind, "nodes": nodes, "edges": edges,
            "edits": [{"op": "move", "id": "b", "dx": 0, "dy": 30}]}
    res, out = _run(spec, case)
    check("edit_move_success", res["status"] == "success", res["status"])
    check("edit_move_diff", res.get("diff") and "node-b" in (res["diff"].get("changed") or []),
          str(res.get("diff")))
    # edited SVG must still contain the edge
    if res["files"].get("svg_edited"):
        with open(os.path.join(out, res["files"]["svg_edited"]), encoding="utf-8") as f:
            txt = f.read()
        check("edit_keeps_edge", "edge-c1" in txt)


def test_port_conflict():
    case, kind, nodes, edges = _case("SYN-portconf-001", "apparatus", [
        {"id": "a", "label": "A", "category": "tank",
         "ports": [{"id": "a.out", "side": "right", "kind": "material"}],
         "sources": [{"locator": "m p1", "quote": "A"}]},
        {"id": "b", "label": "B", "category": "tank",
         "ports": [{"id": "b.in", "side": "left", "kind": "material"}],
         "sources": [{"locator": "m p1", "quote": "B"}]},
    ], [
        {"id": "c1", "source": "a", "target": "b", "type": "material",
         "from_port": "a.NOTEXIST", "to_port": "b.in",
         "sources": [{"locator": "m p1", "quote": "A到B"}]},
    ])
    res, out = _run({"kind": kind, "nodes": nodes, "edges": edges}, case)
    codes = {i.get("code") for i in res["checks"]["issues"]}
    check("port_conflict_flagged", "port_mismatch" in codes or "unknown port" in
          " ".join(str(i.get("msg")) for i in res["checks"]["issues"]), str(codes))


def test_missing_source():
    case, kind, nodes, edges = _case("SYN-nosrc-001", "route", [
        {"id": "a", "label": "A", "category": "process"},  # no sources
    ], [
        {"id": "e1", "source": "a", "target": "a", "type": "precedes"},  # no sources + self-loop
    ])
    res, out = _run({"kind": kind, "nodes": nodes, "edges": edges}, case)
    codes = {i.get("code") for i in res["checks"]["issues"]}
    check("missing_source_flagged", "missing_source" in codes, str(codes))
    check("self_loop_flagged", "self_loop" in codes, str(codes))


def test_long_label():
    case, kind, nodes, edges = _case("SYN-long-001", "route", [
        {"id": "a", "label": "这是一个非常非常非常非常非常非常长的中文标签用来测试文字溢出情况",
         "category": "process", "sources": [{"locator": "m p1", "quote": "long"}]},
        {"id": "b", "label": "B", "category": "process",
         "sources": [{"locator": "m p1", "quote": "B"}]},
    ], [
        {"id": "e1", "source": "a", "target": "b", "type": "precedes",
         "sources": [{"locator": "m p1", "quote": "A到B"}]},
    ])
    res, out = _run({"kind": kind, "nodes": nodes, "edges": edges}, case)
    check("long_label_no_crash", res["status"] in ("success", "partial"), res["status"])
    # a very long label must not produce errors; the canvas grows to fit it
    check("long_label_no_errors", res["checks"]["summary"]["errors"] == 0,
          str(res["checks"]["summary"]))


def test_export_failure():
    # render_png/pdf must return (False, None, note) for a missing SVG
    ok, renderer, note = export_mod.render_png("/nonexistent/never.svg", "/tmp/never.png", None)
    check("export_missing_svg_fails", ok is False and renderer is None)
    check("export_missing_svg_verify", export_mod.verify_png("/tmp/never.png") == {"exists": False})


def test_biological_mechanism():
    case, kind, nodes, edges = _case("SYN-bio-001", "flow", [
        {"id": "lig", "label": "配体", "category": "ligand",
         "sources": [{"locator": "m p1", "quote": "配体"}]},
        {"id": "rec", "label": "受体", "category": "receptor",
         "sources": [{"locator": "m p1", "quote": "受体"}]},
        {"id": "kin", "label": "激酶", "category": "enzyme",
         "sources": [{"locator": "m p1", "quote": "激酶"}]},
    ], [
        {"id": "r1", "source": "lig", "target": "rec", "type": "activates",
         "sources": [{"locator": "m p1", "quote": "配体激活受体"}]},
        {"id": "r2", "source": "rec", "target": "kin", "type": "inhibits",
         "sources": [{"locator": "m p1", "quote": "受体抑制激酶"}]},
    ])
    res, out = _run({"kind": kind, "nodes": nodes, "edges": edges}, case)
    check("bio_success", res["status"] == "success", res["status"])
    check("bio_kind_flow", res["diagram_kind"] == "flow", res["diagram_kind"])
    with open(os.path.join(out, "diagram.svg"), encoding="utf-8") as f:
        svg = f.read()
    check("bio_tee_marker", "teehead" in svg)          # inhibition bar present
    check("bio_arrow_marker", "arrowhead" in svg)      # activation arrow present
    check("bio_model_embed", "model-embed" in svg)     # full model embedded


def test_edit_full_ops():
    """Multi-op source-preserving edit: set_label (CJK/Latin tspans), set_edge
    (visual + semantic), recolor, remove (cascade to attached edges)."""
    spec = {"kind": "apparatus", "style": {"visual_grammar": True},
            "nodes": [
                {"id": "a", "label": "反应器", "category": "reactor",
                 "ports": [{"id": "a.out", "side": "right", "kind": "material", "direction": "out"}],
                 "sources": [{"locator": "m p1", "quote": "反应器"}]},
                {"id": "b", "label": "分离器", "category": "separator",
                 "ports": [{"id": "b.in", "side": "left", "kind": "material", "direction": "in"},
                           {"id": "b.out", "side": "right", "kind": "material", "direction": "out"}],
                 "sources": [{"locator": "m p1", "quote": "分离器"}]},
                {"id": "c", "label": "产物罐", "category": "tank",
                 "ports": [{"id": "c.in", "side": "left", "kind": "material", "direction": "in"}],
                 "sources": [{"locator": "m p1", "quote": "产物罐"}]}],
            "edges": [
                {"id": "e1", "source": "a", "target": "b", "type": "material",
                 "from_port": "a.out", "to_port": "b.in", "sources": [{"locator": "m p1", "quote": "x"}]},
                {"id": "e2", "source": "b", "target": "c", "type": "material",
                 "from_port": "b.out", "to_port": "c.in", "sources": [{"locator": "m p1", "quote": "y"}]}],
            "edits": [
                {"op": "set_label", "id": "a", "label": "固定床 Reactor-2"},
                {"op": "set_edge", "id": "e1", "type": "energy"},
                {"op": "recolor", "id": "b", "fill": "#e8f0fb", "stroke": "#3d6db5"},
                {"op": "remove", "id": "c"}]}
    case = {"case_id": "SYN-edit-full", "example": True, "synthetic_data": True,
            "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}}
    res, out = _run(spec, case)
    edited = open(os.path.join(out, "diagram_edited.svg"), encoding="utf-8").read()
    check("edit_full_success", res["status"] == "success", res["status"])
    check("edit_full_label_rebuilt", "固定床 Reactor-2" in edited and ">反应器<" not in edited)
    check("edit_full_edge_visual", 'data-type="energy"' in edited and 'stroke="#c0392b"' in edited
          and 'stroke-dasharray="6 4"' in edited)
    check("edit_full_marker_def", 'id="arrowhead-c0392b"' in edited)
    check("edit_full_recolor", 'fill="#e8f0fb"' in edited and 'stroke="#3d6db5"' in edited)
    check("edit_full_remove_cascade", 'id="edge-e2"' not in edited)
    check("edit_full_diff", "edge-e2" in res["diff"]["removed"] and "node-c" in res["diff"]["removed"])
    check("edit_full_no_dangling", all(i.get("code") != "dangling_edge" for i in res["checks"]["issues"]))


def test_contract_list_form():
    # output_contract provided as a list of {name, description}
    case = {
        "case_id": "SYN-list-001", "example": True, "synthetic_data": True,
        "materials": ["material.md"],
        "output_contract": [{"name": "editable_source", "description": "svg"},
                            {"name": "exports", "description": "png/pdf"},
                            {"name": "status", "description": "state"}],
    }
    spec = {"kind": "route", "nodes": [
        {"id": "a", "label": "A", "category": "process", "sources": [{"locator": "m p1", "quote": "A"}]},
        {"id": "b", "label": "B", "category": "process", "sources": [{"locator": "m p1", "quote": "B"}]}],
        "edges": [{"id": "e1", "source": "a", "target": "b", "type": "precedes",
                   "sources": [{"locator": "m p1", "quote": "A到B"}]}]}
    res, out = _run(spec, case)
    contract_names = {item["name"] for item in case["output_contract"]}
    check("list_contract_echoed", contract_names.issubset(set(res["output_contract"])),
          str(list(res["output_contract"].keys())))
    check("list_contract_unfilled_empty", res.get("unfilled_output_contract") == [],
          str(res.get("unfilled_output_contract")))
    check("element_map_written", os.path.exists(os.path.join(out, "element_map.json")))
    check("provenance_written", os.path.exists(os.path.join(out, "provenance.json")))


def test_chart_pipeline():
    """Chart kind: bar/line/scatter from sourced tabular data."""
    base = {"kind": "chart",
            "chart": {"type": "bar", "title": "患病率",
                      "x": {"label": "国家", "categories": ["A", "B", "C"],
                            "source": {"locator": "m p2", "quote": "countries"}},
                      "y": {"label": "%", "min": 0, "max": 60,
                            "source": {"locator": "m p2", "quote": "prevalence"}},
                      "series": [{"id": "s1", "label": "患病率", "values": [12.5, 20.0, 33.3],
                                  "source": {"locator": "m p3", "quote": "12.5% and 20% and 33.3%"}}],
                      "source": {"locator": "m p1", "quote": "chart"}}}
    case = {"case_id": "SYN-chart-001", "example": True, "synthetic_data": True,
            "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}}
    res, out = _run(base, case)
    check("chart_bar_success", res["status"] == "success", res["status"])
    check("chart_kind", res["diagram_kind"] == "chart")
    check("chart_exports", os.path.exists(os.path.join(out, "diagram.svg"))
          and os.path.exists(os.path.join(out, "diagram.png")))
    check("chart_render_evidence", res["exports"].get("render_evidence", {}).get("nonbg_ratio") is not None)
    check("chart_verify_pass", res["verify_report"]["status"] == "pass", str(res["verify_report"]["status"]))
    # line chart
    line = json.loads(json.dumps(base))
    line["chart"]["type"] = "line"
    res2, _ = _run(line, {"case_id": "SYN-chart-002", "example": True, "synthetic_data": True,
                          "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}})
    check("chart_line_success", res2["status"] == "success", res2["status"])
    # tampered value not in quote -> partial with numeric_not_in_quote
    bad = json.loads(json.dumps(base))
    bad["chart"]["series"][0]["values"] = [12.5, 99.9, 33.3]
    res3, _ = _run(bad, {"case_id": "SYN-chart-003", "example": True, "synthetic_data": True,
                         "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}})
    codes = {i.get("code") for i in res3["checks"]["issues"]}
    check("chart_tamper_flagged", res3["status"] == "partial" and "numeric_not_in_quote" in codes,
          res3["status"] + " " + str(codes))
    # no series -> failed
    empty = {"kind": "chart", "chart": {"type": "bar"}}
    res4, _ = _run(empty, {"case_id": "SYN-chart-004", "example": True, "synthetic_data": True,
                           "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}})
    check("chart_empty_failed", res4["status"] in ("failed", "partial"), res4["status"])
    # rounding-close values (33.33 vs quote "33.3%") must NOT be flagged
    close = json.loads(json.dumps(base))
    close["chart"]["series"][0]["values"] = [12.5, 20.0, 33.33]
    res5, _ = _run(close, {"case_id": "SYN-chart-005", "example": True, "synthetic_data": True,
                           "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}})
    codes5 = {i.get("code") for i in res5["checks"]["issues"]}
    check("chart_lenient_quote", "numeric_not_in_quote" not in codes5, str(codes5))
    # auto-range (min/max null) must never flag y_out_of_range
    auto = json.loads(json.dumps(base))
    auto["chart"]["y"]["min"] = None
    auto["chart"]["y"]["max"] = None
    auto["chart"]["series"][0]["values"] = [12.5, 20.0, 33.3, 45.0]
    res6, _ = _run(auto, {"case_id": "SYN-chart-006", "example": True, "synthetic_data": True,
                          "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}})
    codes6 = {i.get("code") for i in res6["checks"]["issues"]}
    check("chart_autorange_quiet", "chart_y_out_of_range" not in codes6, str(codes6))
    # kind=chart without a chart object falls back to diagram pipeline
    fallback = {"kind": "chart",
                "nodes": [{"id": "a", "label": "部件A", "category": "unit",
                           "sources": [{"locator": "m", "quote": "A"}]}]}
    res7, _ = _run(fallback, {"case_id": "SYN-chart-007", "example": True, "synthetic_data": True,
                              "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}})
    check("chart_fallback_diagram", res7["diagram_kind"] != "chart", res7["diagram_kind"])


def test_skeleton_and_evidence():
    """Skeleton-first result.json + verify_report + render_evidence + per-element edit_diff."""
    spec = {"kind": "apparatus",
            "nodes": [{"id": "a", "label": "反应器", "category": "reactor",
                       "ports": [{"id": "a.out", "side": "right", "kind": "material", "direction": "out"}],
                       "sources": [{"locator": "m p1", "quote": "反应器"}]},
                      {"id": "b", "label": "分离器", "category": "separator",
                       "ports": [{"id": "b.in", "side": "left", "kind": "material", "direction": "in"}],
                       "sources": [{"locator": "m p1", "quote": "分离器"}]}],
            "edges": [{"id": "e1", "source": "a", "target": "b", "type": "material",
                       "from_port": "a.out", "to_port": "b.in",
                       "sources": [{"locator": "m p1", "quote": "进入"}]}],
            "edits": [{"op": "set_label", "id": "a", "label": "固定床反应器"}]}
    case = {"case_id": "SYN-evid-001", "example": True, "synthetic_data": True, "materials": [],
            "output_contract": {"editable_source": "", "exports": "", "status": "", "provenance_and_changes": ""}}
    res, out = _run(spec, case)
    check("skeleton_case_id", res["case_id"] == "SYN-evid-001")
    check("verify_report_present", res["verify_report"]["status"] == "pass", str(res["verify_report"]["status"]))
    check("render_evidence_present", "nonbg_ratio" in res["exports"].get("render_evidence", {}))
    check("pdf_fonts_embedded_reported",
          res["exports"].get("pdf", {}).get("fonts_embedded") in (True, None),
          str(res["exports"].get("pdf", {}).get("fonts_embedded")))
    ed = res.get("edit_diff") or {}
    check("edit_diff_per_element", ed.get("unchanged_count", 0) >= 1 and ed.get("entries"),
          "unchanged=%s" % ed.get("unchanged_count"))
    # skeleton exists before pipeline (written at start); simulate by checking result.json on disk
    disk = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    check("result_on_disk", disk.get("case_id") == "SYN-evid-001" and "output_contract" in disk)


def test_compartment_flow():
    """Biological flow with compartments: horizontal bands, nodes inside, cross-band edges."""
    spec = {"kind": "flow",
            "nodes": [
                {"id": "r", "label": "受体", "category": "receptor", "compartment": "膜",
                 "sources": [{"locator": "m p1", "quote": "受体"}]},
                {"id": "k", "label": "激酶", "category": "protein", "compartment": "胞质",
                 "sources": [{"locator": "m p1", "quote": "激酶"}]},
                {"id": "g", "label": "靶基因", "category": "gene", "compartment": "核",
                 "sources": [{"locator": "m p1", "quote": "靶基因"}]}],
            "edges": [
                {"id": "e1", "source": "r", "target": "k", "type": "activates",
                 "sources": [{"locator": "m p1", "quote": "激活"}]},
                {"id": "e2", "source": "k", "target": "g", "type": "translocates",
                 "sources": [{"locator": "m p1", "quote": "入核"}]}]}
    case = {"case_id": "SYN-comp-001", "example": True, "synthetic_data": True, "materials": [],
            "output_contract": {"editable_source": "", "exports": "", "status": ""}}
    res, out = _run(spec, case)
    comps = res["canvas"].get("compartments")
    check("comp_bands_3", comps is not None and len(comps) == 3, str(comps))
    svg_text = open(os.path.join(out, "diagram.svg"), encoding="utf-8").read()
    check("comp_svg_groups", svg_text.count("data-compartment-id=") == 3)
    check("comp_success", res["status"] == "success", res["status"])


def test_glyphs_semantics():
    """Equipment glyphs, node shapes, sub-labels, edge head semantics."""
    spec = {"kind": "apparatus", "style": {"visual_grammar": True},
            "nodes": [
                {"id": "a", "label": "固定床反应器(内径10mm)", "category": "reactor", "icon": "reactor",
                 "sub": "1.0 g, 5% Ni/Al2O3", "sources": [{"locator": "m p1", "quote": "反应器"}]},
                {"id": "b", "label": "高压注射泵工作站", "category": "pump", "icon": "pump",
                 "sub": "50 mL/min", "sources": [{"locator": "m p1", "quote": "泵"}]},
                {"id": "c", "label": "小泵", "category": "pump", "icon": "pump",
                 "sources": [{"locator": "m p1", "quote": "泵"}]}],
            "edges": [{"id": "e1", "source": "b", "target": "a", "type": "material",
                       "label": "进料", "sources": [{"locator": "m p1", "quote": "进料"}]},
                      {"id": "e2", "source": "c", "target": "a", "type": "material",
                       "sources": [{"locator": "m p1", "quote": "进料"}]}]}
    res, out = _run(spec, {"case_id": "SYN-glyph-001", "example": True, "synthetic_data": True,
                           "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}})
    svg_text = open(os.path.join(out, "diagram.svg"), encoding="utf-8").read()
    check("glyph_icon_rendered", 'data-icon="reactor"' in svg_text and 'data-icon="pump"' in svg_text)
    check("glyph_icon_skipped_small", 'id="node-c"' in svg_text and 'data-icon=""' in svg_text)
    check("glyph_shape_rendered", 'data-shape="cylinder"' in svg_text)
    # default mode: no visual_grammar -> simple rect boxes (proven look)
    plain = {"kind": "apparatus",
             "nodes": [{"id": "r", "label": "反应器", "category": "reactor",
                        "sources": [{"locator": "m", "quote": "x"}]}],
             "edges": []}
    resP, outP = _run(plain, {"case_id": "SYN-glyph-003", "example": True, "synthetic_data": True,
                              "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}})
    svgP = open(os.path.join(outP, "diagram.svg"), encoding="utf-8").read()
    check("glyph_default_rect", 'data-shape="rect"' in svgP)
    check("glyph_sub_rendered", "1.0 g, 5% Ni/Al2O3" in svg_text)
    check("glyph_edge_label", "进料" in svg_text)
    check("glyph_status", res["status"] == "success", res["status"])
    # bio semantics: inhibit -> bar head, activate -> arrow
    bio = {"kind": "flow",
           "nodes": [{"id": "x", "label": "激酶", "category": "protein",
                      "sources": [{"locator": "m", "quote": "激酶"}]},
                     {"id": "y", "label": "底物", "category": "protein",
                      "sources": [{"locator": "m", "quote": "底物"}]}],
           "edges": [{"id": "e1", "source": "x", "target": "y", "type": "inhibit",
                      "sources": [{"locator": "m", "quote": "抑制"}]}]}
    res2, out2 = _run(bio, {"case_id": "SYN-glyph-002", "example": True, "synthetic_data": True,
                            "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}})
    svg2 = open(os.path.join(out2, "diagram.svg"), encoding="utf-8").read()
    check("glyph_inhibit_tee", "teehead-" in svg2 and "inhibit" in svg2)
    check("glyph_legend_edges", "Edges:" in svg2)


def test_real_materials():
    """Run the pipeline against three real open-access research materials."""
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "real_materials")
    for name, kind in (("spec1_apparatus", "apparatus"),
                       ("spec2_route", "route"),
                       ("spec3_pathway", "flow")):
        spec = json.load(open(os.path.join(base, name + ".json"), encoding="utf-8"))
        case = {"case_id": "REAL-" + name, "example": True, "synthetic_data": False,
                "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}}
        res, out = _run(spec, case)
        check(f"real_{name}_ok", res["status"] in ("success", "partial"), res["status"])
        check(f"real_{name}_exports", os.path.exists(os.path.join(out, "diagram.svg"))
              and os.path.exists(os.path.join(out, "diagram.png")),
              res["files"].get("png"))
        check(f"real_{name}_no_errors", res["checks"]["summary"]["errors"] == 0,
              str(res["checks"]["summary"]))


def test_selfcheck():
    cks = runner.selfcheck()
    check("selfcheck_importable", any(c.get("file") == "src/*.py" and c.get("importable") for c in cks))
    check("selfcheck_frontmatter", any(c.get("file") == "SKILL.md" and c.get("frontmatter") for c in cks))



def test_evidence_audit_probe():
    """Machine source re-verification, task audit and environment probe."""
    work_materials = tempfile.mkdtemp(prefix="art_mat_")
    # a real material file the locator references
    with open(os.path.join(work_materials, "paper.pdf"), "w", encoding="utf-8") as f:
        f.write("The pump feeds the reactor at 50 mL/min. Catalyst Ni/Al2O3.")
    spec = {"kind": "apparatus",
            "nodes": [
                {"id": "p", "label": "泵", "category": "pump",
                 "sources": [{"locator": "paper.pdf p1", "quote": "pump feeds the reactor"}]},
                {"id": "r", "label": "反应器", "category": "reactor",
                 "sources": [{"locator": "paper.pdf p1", "quote": "Ni/Al2O3"}]},
                {"id": "t", "label": "储罐", "category": "tank", "role": "product",
                 "sources": [{"locator": "paper.pdf p1", "quote": "50 mL/min"}]}],
            "edges": [{"id": "e1", "source": "p", "target": "r", "type": "material",
                       "sources": [{"locator": "paper.pdf p1", "quote": "feeds"}]},
                      {"id": "e2", "source": "r", "target": "t", "type": "material",
                       "sources": [{"locator": "paper.pdf p1", "quote": "NOT IN FILE X"}]}]}
    import shutil
    case = {"case_id": "SYN-evid-001", "example": True, "synthetic_data": True,
            "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}}
    tmp = tempfile.mkdtemp(prefix="art_ev_")
    work, out = os.path.join(tmp, "work"), os.path.join(tmp, "out")
    os.makedirs(work, exist_ok=True)
    shutil.copy(os.path.join(work_materials, "paper.pdf"), work)
    res = runner.run(spec, case["case_id"], case["output_contract"], work, out,
                     kind="apparatus")
    er = json.load(open(os.path.join(out, "evidence_report.json"), encoding="utf-8"))
    check("evidence_verified", er["summary"]["verified"] >= 4, str(er["summary"]))
    check("evidence_flagged_bad", er["summary"]["unverified"] >= 1)
    check("evidence_sha256", all(f.get("sha256") for f in er["files"]))
    ar = json.load(open(os.path.join(out, "audit_report.json"), encoding="utf-8"))
    codes = {i.get("code") for i in ar["issues"]}
    check("audit_material_endpoint", "material_endpoint" in codes)
    pr = json.load(open(os.path.join(out, "probe.json"), encoding="utf-8"))
    check("probe_written", "python" in pr and "cjk_fonts" in pr)
    check("status_partial_on_bad_source", res["status"] == "partial", res["status"])


def test_chart_table_binding():
    """Chart reads a real CSV itself; numbers are never retyped by the agent."""
    tmp = tempfile.mkdtemp(prefix="art_tbl_")
    work, out = os.path.join(tmp, "work"), os.path.join(tmp, "out")
    os.makedirs(work, exist_ok=True)
    csv_path = os.path.join(work, "data.csv")
    with open(csv_path, "w", encoding="utf-8") as f:
        f.write("catalyst,yield,sd\nA,61.2,1.1\nB,74.8,2.0\nC,83.5,1.5\n")
    spec = {"kind": "chart", "chart": {
        "type": "bar", "title": "产率",
        "table": {"path": "data.csv"},
        "x": {"label": "催化剂", "source": {"locator": "data.csv", "quote": "catalyst"}},
        "y": {"label": "%", "source": {"locator": "data.csv", "quote": "yield"}},
        "series": [{"id": "s1", "label": "产率", "column": "yield",
                    "error_column": "sd", "source": {"locator": "data.csv", "quote": "61.2 74.8 83.5"}}]}}
    case = {"case_id": "SYN-tbl-001", "example": True, "synthetic_data": True,
            "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}}
    res = runner.run(spec, case["case_id"], case["output_contract"], work, out,
                     kind="chart")
    dm = json.load(open(os.path.join(out, "data_map.json"), encoding="utf-8"))
    check("data_map_real_rows", [m["row"] for m in dm] == [2, 3, 4], str(dm))
    check("data_map_file", all(m.get("file") == "data.csv" for m in dm))
    check("table_meta", res.get("table", {}).get("n_data_rows") == 3)
    svg = open(os.path.join(out, "diagram.svg"), encoding="utf-8").read()
    check("table_values_drawn", "61.2" in svg and "83.5" in svg)


def test_chart_aggregate():
    """Aggregate mean±sd computed by the engine from raw rows."""
    tmp = tempfile.mkdtemp(prefix="art_agg_")
    work, out = os.path.join(tmp, "work"), os.path.join(tmp, "out")
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(work, "d.csv"), "w", encoding="utf-8") as f:
        f.write("group,v\nctrl,1.0\nctrl,3.0\ntreat,5.0\ntreat,7.0\n")
    spec = {"kind": "chart", "chart": {
        "type": "bar", "table": {"path": "d.csv"},
        "aggregate": {"group": "group", "value": "v", "stat": "mean_sd"},
        "x": {"label": "group", "source": {"locator": "d.csv", "quote": "group"}},
        "y": {"label": "v", "source": {"locator": "d.csv", "quote": "v"}},
        "series": [{"id": "s1", "label": "v", "column": "__agg_value",
                    "error_column": "__agg_error",
                    "source": {"locator": "d.csv", "quote": "1.0 3.0 5.0 7.0"}}]}}
    case = {"case_id": "SYN-agg-001", "example": True, "synthetic_data": True,
            "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}}
    res = runner.run(spec, case["case_id"], case["output_contract"], work, out, kind="chart")
    cm = res["content_map"]
    s1 = cm["series"]["s1"]
    check("agg_mean", abs(s1["values"][0] - 2.0) < 1e-6 and abs(s1["values"][1] - 6.0) < 1e-6, s1["values"])
    check("agg_cats", cm["x"]["categories"] == ["ctrl", "treat"], str(cm["x"]["categories"]))


def test_uncertain_edge_and_dashes():
    """Honest uncertain encoding + explicit dash sub-paths."""
    spec = {"kind": "route",
            "nodes": [
                {"id": "a", "label": "步骤一", "category": "process",
                 "sources": [{"locator": "m", "quote": "x"}]},
                {"id": "b", "label": "步骤二", "category": "process",
                 "sources": [{"locator": "m", "quote": "x"}]},
                {"id": "c", "label": "步骤三", "category": "process",
                 "sources": [{"locator": "m", "quote": "x"}]}],
            "edges": [{"id": "e1", "source": "a", "target": "b", "type": "precedes",
                       "sources": [{"locator": "m", "quote": "x"}]},
                      {"id": "e2", "source": "b", "target": "c", "type": "unspecified",
                       "note": "relation unclear in the source",
                       "sources": [{"locator": "m", "quote": "x"}]},
                      {"id": "e3", "source": "c", "target": "a", "type": "feedback",
                       "sources": [{"locator": "m", "quote": "x"}]}]}
    case = {"case_id": "SYN-unc-001", "example": True, "synthetic_data": True,
            "materials": [], "output_contract": {"editable_source": "", "exports": "", "status": ""}}
    res, out = _run(spec, case)
    svg = open(os.path.join(out, "diagram.svg"), encoding="utf-8").read()
    import re as _re
    check("uncertain_badge", '<text' in svg and '?</text>' in svg)
    import re as _re
    edge_d = _re.search(r'id="edge-e3".*?<path d="([^"]+)"', svg, _re.S)
    check("dash_exploded", bool(edge_d) and edge_d.group(1).count("M ") >= 2,
          "explicit sub-paths should replace dasharray on dashed edges")
    check("uncertain_note_kept", 'data-note="relation unclear in the source"' in svg)

def test_official_contract_and_status_model():
    """The official contract shape is a LIST of root field names; every field must
    be mirrored at the root of result.json, and advisory warnings must not
    downgrade the status."""
    contract = ["case_id", "status", "editable_source", "export_artifact",
                "content_map", "compliance_checks", "exceptions"]
    case = {"case_id": "SYN-official-001", "example": True, "synthetic_data": True,
            "materials": [], "output_contract": contract}
    spec = {"kind": "apparatus", "nodes": [
        {"id": "a", "label": "反应器", "category": "reactor",
         "ports": [{"id": "a.out", "side": "right", "kind": "material", "direction": "out"}],
         "sources": [{"locator": "m", "quote": "反应器"}]},
        {"id": "b", "label": "储罐", "category": "tank",
         "ports": [{"id": "b.in", "side": "left", "kind": "material", "direction": "in"}],
         "sources": [{"locator": "m", "quote": "储罐"}]}],
        "edges": [{"id": "e1", "source": "a", "target": "b", "type": "material",
                   "from_port": "a.out", "to_port": "b.in",
                   "sources": [{"locator": "m", "quote": "进入储罐"}]}]}
    res, out = _run(spec, case)
    check("official_contract_root_mirror",
          all(k in res and res[k] is not None for k in contract),
          str([k for k in contract if k not in res]))
    check("official_contract_coverage", res["contract_coverage"]["all_present"],
          str(res["contract_coverage"]))
    check("official_status_success", res["status"] == "success", res["status"])
    check("official_gain_report", "gain_report" in res and res["gain_report"].get("delta") is not None,
          str(res.get("gain_report", {}).get("verdict")))
    check("official_comparison_png", os.path.exists(os.path.join(out, "comparison.png")))

    # advisory layout warning (isolated annotation node) must NOT block success
    spec2 = json.loads(json.dumps(spec))
    spec2["nodes"].append({"id": "note1", "label": "备注", "category": "concept",
                           "sources": [{"locator": "m", "quote": "备注"}]})
    res2, _ = _run(spec2, case)
    codes2 = {i.get("code") for i in res2["checks"]["issues"]}
    check("advisory_warning_not_blocking",
          res2["status"] == "success" and "isolated_node" in codes2,
          "%s %s" % (res2["status"], sorted(str(c) for c in codes2)))
    check("advisory_in_warnings_field", any(w.get("code") == "isolated_node" for w in res2["warnings"]),
          str(res2["warnings"])[:120])

    # content-critical warning (missing source) MUST block success
    spec3 = json.loads(json.dumps(spec))
    spec3["nodes"][1]["sources"] = []
    res3, _ = _run(spec3, case)
    check("critical_warning_blocks",
          res3["status"] == "partial" and "missing_source" in res3["status_blockers"],
          "%s %s" % (res3["status"], res3["status_blockers"]))


def test_draft_edit_mode():
    """A supplied figure is edited in place; untouched elements stay identical."""
    tmp = tempfile.mkdtemp(prefix="art_draft_")
    work, out = os.path.join(tmp, "work"), os.path.join(tmp, "out")
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(work, "fig.svg"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" width="300" height="120">'
                '<g id="legend"><text id="legend-title" x="8" y="16" font-size="10">Legend</text></g>'
                '<g id="node-a"><rect x="20" y="40" width="80" height="30" fill="#eef"/>'
                '<text id="a-label" x="30" y="60" font-size="10">Sample A</text></g>'
                '<g id="node-b"><rect x="200" y="40" width="80" height="30" fill="#efe"/>'
                '<text id="b-label" x="210" y="60" font-size="10">Sample B</text></g>'
                '<path id="arrow-1" d="M100 55 L200 55" stroke="#333"/></svg>')
    with open(os.path.join(work, "m.txt"), "w", encoding="utf-8") as f:
        f.write("Sample A revised flows to Sample B")
    spec = {"draft": {"path": "fig.svg"}, "edits": [
        {"op": "set_text", "id": "a-label", "old": "Sample A", "new": "Sample A revised",
         "source": {"locator": "m.txt", "quote": "Sample A revised"}},
        {"op": "set_attr", "id": "arrow-1", "attr": "marker-end", "value": "url(#arrowhead)",
         "source": {"locator": "m.txt", "quote": "flows to Sample B"}}]}
    case = {"case_id": "SYN-draft-001", "example": True, "synthetic_data": True,
            "materials": [], "output_contract": ["case_id", "status", "editable_source",
                                                 "export_artifact", "content_map",
                                                 "compliance_checks", "exceptions"]}
    res = runner.run(spec, case["case_id"], case["output_contract"], work, out)
    check("draft_status", res["status"] == "success", "%s %s" % (res["status"], res.get("status_blockers")))
    check("draft_contract_mirror", all(k in res for k in case["output_contract"]),
          str([k for k in case["output_contract"] if k not in res]))
    svg = open(os.path.join(out, "diagram.svg"), encoding="utf-8").read()
    check("draft_text_edited", "Sample A revised" in svg and "Sample B" in svg)
    check("draft_untouched", res.get("untouched", {}).get("unchanged", 0) >= 5,
          str(res.get("untouched")))
    check("draft_original_kept", os.path.exists(os.path.join(out, "diagram_original.svg")))
    check("draft_exports", res["exports"]["png"].get("valid") and res["exports"]["pdf"].get("valid"))


def main():
    tests = [test_apparatus_basic, test_route_branch_merge, test_parallel_tasks,
             test_edit_move_keeps_connections, test_port_conflict, test_missing_source,
             test_long_label, test_export_failure, test_biological_mechanism,
             test_contract_list_form, test_edit_full_ops, test_chart_pipeline,
             test_skeleton_and_evidence, test_compartment_flow, test_glyphs_semantics,
             test_real_materials, test_evidence_audit_probe, test_chart_table_binding,
             test_chart_aggregate, test_uncertain_edge_and_dashes, test_selfcheck,
             test_official_contract_and_status_model, test_draft_edit_mode]
    for t in tests:
        try:
            t()
        except Exception:
            FAIL.append(t.__name__)
            print("ERROR", t.__name__)
            traceback.print_exc()
    print("\n=== summary ===")
    print(f"passed {len(PASS)}/{len(PASS) + len(FAIL)}")
    for f in FAIL:
        print("  failed:", f)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
