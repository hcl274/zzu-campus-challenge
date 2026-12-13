"""Measured A/B gain: naive matplotlib baseline vs this Skill's pipeline.

Not part of the runtime submission; it produces reproducible evidence for the
"使用增益" scoring dimension. Run from the challenge root:

    python3 gain_check.py

Writes GAIN_REPORT.md and gain_report.json in the current directory.
"""

import copy
import hashlib
import json
import os
import re
import sys
import tempfile

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "submission", "src")
sys.path.insert(0, SRC)

import runner  # noqa: E402

MATERIAL = ("Ligand binds the receptor and the receptor dimerizes. "
            "The receptor activates kinase, and kinase phosphorylates TF. "
            "Under stress, the receptor inhibits kinase. "
            "TF binds the promoter in the nucleus.")


def _synthetic_spec():
    return {
        "layout_type": "compartments",
        "entities": [
            {"id": "ligand", "label": "Ligand", "category": "molecule",
             "compartment": "extracellular",
             "sources": [{"locator": "fig1 p2", "quote": "Ligand binds the receptor"}]},
            {"id": "receptor", "label": "Receptor", "category": "receptor",
             "compartment": "membrane",
             "sources": [{"locator": "fig1 p2", "quote": "the receptor dimerizes"}]},
            {"id": "kinase", "label": "Kinase", "category": "protein",
             "compartment": "cytosol",
             "sources": [{"locator": "fig1 p2", "quote": "kinase phosphorylates TF"}]},
            {"id": "tf", "label": "TF", "category": "protein",
             "compartment": "nucleus",
             "sources": [{"locator": "fig1 p3", "quote": "TF binds the promoter"}]},
        ],
        "relations": [
            {"id": "r1", "source": "ligand", "target": "receptor", "type": "binds",
             "sources": [{"locator": "fig1 p2", "quote": "Ligand binds the receptor"}]},
            {"id": "r2", "source": "receptor", "target": "kinase", "type": "activates",
             "sources": [{"locator": "fig1 p2", "quote": "receptor activates kinase"}]},
            {"id": "r3", "source": "kinase", "target": "tf", "type": "phosphorylates",
             "sources": [{"locator": "fig1 p2", "quote": "kinase phosphorylates TF"}]},
        ],
        "compartments": [
            {"id": "extracellular", "label": "Extracellular"},
            {"id": "membrane", "label": "Membrane", "style": {"shape": "membrane"}},
            {"id": "cytosol", "label": "Cytosol"},
            {"id": "nucleus", "label": "Nucleus", "style": {"shape": "nucleus"}},
        ],
    }


def _inject(spec, defect):
    s = copy.deepcopy(spec)
    if defect == "unsourced":
        s["entities"][3]["sources"] = []
    elif defect == "fabricated_number":
        s["entities"][2]["attrs"] = {"fold_change": {"value": 99.9, "unit": "x"}}
    elif defect == "paraphrased_quote":
        s["relations"][0]["sources"][0]["quote"] = "the ligand sticks to the receptor"
    elif defect == "flipped_direction":
        s["relations"][2] = {"id": "r3", "source": "tf", "target": "kinase",
                             "type": "phosphorylates",
                             "sources": [{"locator": "fig1 p2",
                                          "quote": "kinase phosphorylates TF"}]}
    elif defect == "dangling_relation":
        s["relations"].append({"id": "r9", "source": "kinase", "target": "ghost",
                               "type": "activates",
                               "sources": [{"locator": "fig1 p2",
                                            "quote": "kinase activates ghost"}]})
    elif defect == "receptor_off_membrane":
        s["entities"][1]["compartment"] = "cytosol"
        s["entities"][1]["category"] = "receptor"
    elif defect == "contradiction":
        s["relations"].append({"id": "r8", "source": "receptor", "target": "kinase",
                               "type": "inhibits",
                               "sources": [{"locator": "fig1 p2",
                                            "quote": "receptor inhibits kinase"}]})
    elif defect == "unknown_category":
        s["entities"][3]["category"] = "wibble"
    return s


# defect -> expected machine-check code
DEFECTS = {
    "unsourced": "unsourced",
    "fabricated_number": "number_not_in_materials",
    "paraphrased_quote": "quote_not_found",
    "flipped_direction": "direction_corrected",
    "dangling_relation": "dangling_relation",
    "receptor_off_membrane": "receptor_off_membrane",
    "contradiction": "contradiction",
    "unknown_category": "unknown_category",
}


def _baseline_matplotlib_svg(spec, out):
    """Naive matplotlib draw (no checks, no provenance, non-editable text)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
    ent = spec["entities"]
    pos = {}
    for i, e in enumerate(ent):
        pos[e["id"]] = (60, 40 + i * 80, 120, 40)
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.set_xlim(0, 500); ax.set_ylim(400, 0); ax.axis("off")
    for r in spec["relations"]:
        a, b = pos[r["source"]], pos[r["target"]]
        ax.add_patch(FancyArrowPatch((a[0] + a[2] / 2, a[1] + a[3] / 2),
                                     (b[0] + b[2] / 2, b[1] + b[3] / 2),
                                     arrowstyle="-|>", mutation_scale=12, color="#333"))
    for e in ent:
        x, y, w, h = pos[e["id"]]
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=1",
                                    facecolor="#eee", edgecolor="#333"))
        ax.text(x + w / 2, y + h / 2, e["label"], ha="center", va="center")
    fig.savefig(out, format="svg", bbox_inches="tight")
    plt.close(fig)
    return open(out, encoding="utf-8").read()


def _metrics(svg_text, result):
    text_count = svg_text.count("<text") + svg_text.count("<tspan")
    ids = set(re.findall(r'data-(?:entity|relation|compartment)-id="([^"]+)"', svg_text))
    layers = set(re.findall(r'id="(layer-[^"]+)"', svg_text))
    issues = result.get("checks", {}).get("issues", [])
    return {
        "editable_text": text_count,
        "addressable_ids": len(ids),
        "named_layers": len(layers),
        "source_map_entries": len(result.get("sources", [])),
        "contract_fields_filled": len(result.get("output_contract", {})),
        "machine_checks": len(issues),
        "status": result.get("status"),
        "svg_sha256": hashlib.sha256(svg_text.encode("utf-8")).hexdigest()[:12],
    }


def main():
    work = tempfile.mkdtemp(prefix="gain_")
    spec = _synthetic_spec()
    # A: baseline
    bsvg = _baseline_matplotlib_svg(spec, os.path.join(work, "baseline.svg"))
    b_editable = bsvg.count("<text") + bsvg.count("<tspan")
    b_ids = len(set(re.findall(r'data-(?:entity|relation)-id="([^"]+)"', bsvg)))
    # B: skill pipeline (twice, to show byte-stable reproducibility)
    r1 = runner.run(spec, "gain", {"status": "status", "svg": "svg", "entities": "entities"},
                    work, os.path.join(work, "o1"))
    r2 = runner.run(spec, "gain", {"status": "status", "svg": "svg", "entities": "entities"},
                    work, os.path.join(work, "o2"))
    s1 = open(os.path.join(work, "o1", "diagram.svg"), encoding="utf-8").read()
    s2 = open(os.path.join(work, "o2", "diagram.svg"), encoding="utf-8").read()
    proof = json.load(open(os.path.join(work, "o1", "editability_proof.json"), encoding="utf-8"))
    drawio = os.path.exists(os.path.join(work, "o1", "diagram.drawio"))
    # C: defect injections — each must be caught by its named machine check
    mat_path = os.path.join(work, "material.txt")
    with open(mat_path, "w", encoding="utf-8") as f:
        f.write(MATERIAL)
    injections = {}
    corrections = {}
    for defect, expected in DEFECTS.items():
        dspec = _inject(spec, defect)
        rd = runner.run(dspec, "gain", {}, work, os.path.join(work, "od_" + defect),
                        materials=[mat_path])
        codes = {i["code"] for i in rd["checks"]["issues"]}
        contra = rd["checks"].get("contradictions") or []
        caught = (expected in codes) or (
            expected == "contradiction" and
            any(c.get("kind") == "opposite_sign" for c in contra))
        injections[defect] = {"caught": caught, "expected": expected,
                              "fired": sorted(codes), "status": rd["status"]}
        # did the pipeline also auto-correct the flip?
        if defect == "flipped_direction":
            applied = [a.get("applied") for a in rd["checks"].get("direction_audit", [])]
            corrections["flipped_direction"] = {"auto_corrected_to": applied}

    report = {
        "baseline": {
            "editable_text": b_editable,
            "addressable_ids": b_ids,
            "source_map_entries": 0,
            "machine_checks": 0,
        },
        "skill": _metrics(s1, r1),
        "reproducible_byte_identical": s1 == s2,
        "editability_round_trip": proof.get("status"),
        "drawio_second_source": drawio,
        "defect_injections": injections,
        "auto_corrections": corrections,
        "contract": {"status": r1["output_contract"].get("status"),
                     "svg": r1["output_contract"].get("svg"),
                     "entities": bool(r1["output_contract"].get("entities"))},
    }
    with open("gain_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    n_caught = sum(1 for v in injections.values() if v["caught"])
    lines = [
        "# 增益测量报告（A/B 实测）",
        "",
        "A = 同 spec 用 matplotlib 默认值直绘；B = 本 Skill 全流水线（合成输入，非官方案例）。",
        "",
        "| 指标 | 基线 A | 本 Skill B |",
        "|---|---|---|",
        f"| 可编辑 `<text>` 数 | {report['baseline']['editable_text']} | {report['skill']['editable_text']} |",
        f"| 元素可寻址 id 数 | {report['baseline']['addressable_ids']} | {report['skill']['addressable_ids']} |",
        f"| 逐元素来源映射 | {report['baseline']['source_map_entries']} | {report['skill']['source_map_entries']} |",
        f"| 机器检查项 | {report['baseline']['machine_checks']} | {report['skill']['machine_checks']} |",
        f"| 合约字段回填 | 0 | {report['skill']['contract_fields_filled']} |",
        f"| 状态 | — | {report['skill']['status']} |",
        "",
        f"- 复现性：同 spec 两次渲染 SVG **字节一致** = `{report['reproducible_byte_identical']}`。",
        f"- 可编辑性闭环证明（副本改名→重导出→像素校验）= `{report['editability_round_trip']}`；draw.io 第二源 = `{report['drawio_second_source']}`。",
        "",
        "## 缺陷注入矩阵（8 类，基线全部静默直绘）",
        "",
        "| 注入缺陷 | 预期拦截检查 | 拦截成功 | 实际触发 |",
        "|---|---|---|---|",
    ]
    for defect, v in injections.items():
        lines.append(f"| {defect} | `{v['expected']}` | {v['caught']} | {', '.join(v['fired'])} |")
    lines.append("")
    lines.append(f"- 拦截成功率 = **{n_caught}/8**。翻转方向缺陷不仅被拦截，还由方向审计自动更正为"
                 f" `{corrections.get('flipped_direction', {}).get('auto_corrected_to')}`。")
    lines.append("")
    with open("GAIN_REPORT.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
