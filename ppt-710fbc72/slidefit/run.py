"""Pipeline orchestrator: template -> content -> plan -> build -> verify -> render."""
import argparse
import os
import sys

from . import apply, consistency, content, render, template, utils, verify


def _read_case(input_dir):
    p = os.path.join(input_dir, "case.json")
    if os.path.exists(p):
        return utils.read_json(p)
    return {}


def _fill_output_contract(contract, outputs):
    """Mirror every original output_contract field; map file-like keys to artifacts.

    Returns (filled, unmapped). Unknown keys get a type-preserving placeholder
    (never fabricated content) and are listed in `unmapped` so the caller can
    put them into uncertainty.
    """
    if not isinstance(contract, dict):
        return contract, []
    out, unmapped = {}, []
    for k, v in contract.items():
        if isinstance(v, dict):
            desc = (str(v.get("description", "")) + " " + str(v.get("type", "")) + " " + k).lower()
        else:
            desc = (str(v) + " " + k).lower()
        if "pptx" in desc or "deck" in desc or "presentation" in desc or "editable" in desc:
            out[k] = outputs.get("pptx")
        elif "pdf" in desc:
            out[k] = outputs.get("pdf")
        elif "png" in desc or "preview" in desc:
            out[k] = outputs.get("pngs")
        elif "deviation" in desc or "偏差" in desc:
            out[k] = outputs.get("deviations")
        elif "evidence" in desc or "mapping" in desc or "证据" in desc or "映射" in desc:
            out[k] = outputs.get("evidence")
        elif "notes" in desc or "讲稿" in desc:
            out[k] = outputs.get("pptx")  # notes live inside the pptx notes slides
        else:
            out[k] = _typed_placeholder(v)
            unmapped.append(k)
    return out, unmapped


def _typed_placeholder(spec):
    """Preserve the declared type when a contract key cannot be mapped."""
    t = (spec or {}).get("type", "") if isinstance(spec, dict) else ""
    t = str(t).lower()
    if t in ("int", "integer"):
        return 0
    if t in ("float", "number"):
        return 0.0
    if t in ("bool", "boolean"):
        return False
    if t == "array" or t == "list":
        return []
    if t == "object" or t == "dict":
        return {}
    return None


def run(input_dir, task_path, work_dir, out_dir,
        template_path=None, paper_path=None, deck_path=None):
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    case = _read_case(input_dir)
    case_id = case.get("case_id") or case.get("id") or "unknown"
    output_contract = case.get("output_contract", {})

    if template_path is None:
        discovered = utils.discover_inputs(input_dir)
        template_path = template_path or discovered["template"]
        paper_path = paper_path or discovered["paper"]
        deck_path = deck_path or discovered["deck"]

    if not template_path or not os.path.exists(template_path):
        return _fail(out_dir, case_id, output_contract,
                     f"目标模板未找到: {template_path}。模板是真实母版继承的前提，必须提供 .pptx/.potx。")

    catalog = template.inspect_template(template_path)
    utils.write_json(os.path.join(out_dir, "template_catalog.json"), catalog)

    inventory = content.build_inventory(paper_path, deck_path, work_dir)
    utils.write_json(os.path.join(out_dir, "content_inventory.json"), inventory)

    task_text = ""
    if task_path and os.path.exists(task_path):
        try:
            task_text = open(task_path, encoding="utf-8", errors="replace").read()
        except Exception:
            task_text = ""

    pages = apply.plan_pages(inventory, catalog, task_text)
    utils.write_json(os.path.join(out_dir, "page_plan.json"), pages)

    out_pptx = os.path.join(out_dir, "presentation.pptx")
    _, deviations = apply.build_deck(template_path, catalog, pages, out_pptx, work_dir)
    utils.write_json(os.path.join(out_dir, "deviations.json"), deviations)

    verification = verify.verify_inheritance(out_pptx)
    utils.write_json(os.path.join(out_dir, "verification.json"), verification)

    consistency_report = consistency.check_consistency(inventory, out_pptx)
    utils.write_json(os.path.join(out_dir, "consistency.json"), consistency_report)

    pdf, pdf_msg = render.render_pdf(out_pptx, out_dir)
    pngs, png_msg = ([], "")
    if pdf:
        pngs, png_msg = render.render_pngs(pdf, out_dir)
    pdf_pages = render.page_count_pdf(pdf) if pdf else None

    evidence = os.path.join(out_dir, "page_evidence_mapping.json")
    utils.write_json(evidence, _evidence_mapping(pages, inventory))

    outputs = {
        "pptx": os.path.basename(out_pptx),
        "pdf": os.path.basename(pdf) if pdf else None,
        "pngs": [os.path.basename(p) for p in pngs],
        "template_catalog": "template_catalog.json",
        "content_inventory": "content_inventory.json",
        "page_plan": "page_plan.json",
        "verification": "verification.json",
        "consistency": "consistency.json",
        "deviations": "deviations.json",
        "evidence": "page_evidence_mapping.json",
        "deviation_report": "deviations.md",
    }

    with open(os.path.join(out_dir, "deviations.md"), "w", encoding="utf-8") as f:
        f.write(_deviation_markdown(deviations, pages, verification, consistency_report))

    problems = verification.get("problems", [])
    status = "success" if (verification.get("ok") and pdf) else "partial" if pdf else "failed"

    contract_filled, contract_unmapped = _fill_output_contract(output_contract, outputs)
    result = {
        "case_id": case_id,
        "status": status,
        "outputs": outputs,
        "sources": _sources(inventory),
        "uncertainty": _uncertainty(verification, consistency_report, pdf_msg, png_msg, contract_unmapped),
        "change_log": [],
        "output_contract": contract_filled,
        "output_contract_unmapped": contract_unmapped,
        "render": {"pdf": bool(pdf), "pdf_pages": pdf_pages, "png_count": len(pngs),
                   "pdf_message": pdf_msg, "png_message": png_msg},
        "verification_summary": {"ok": verification.get("ok"),
                                 "slides": len(verification.get("slides", [])),
                                 "theme_target": verification.get("theme_target"),
                                 "theme_fingerprint": verification.get("theme_fingerprint"),
                                 "slide_number_field": verification.get("slide_number_field"),
                                 "problems": problems},
        "consistency": consistency_report,
    }
    utils.write_json(os.path.join(out_dir, "result.json"), result)
    return result


def _fail(out_dir, case_id, output_contract, reason):
    result = {
        "case_id": case_id, "status": "failed",
        "outputs": {}, "sources": [], "uncertainty": [{"item": "input", "reason": reason}],
        "change_log": [], "output_contract": output_contract, "error": reason,
    }
    utils.write_json(os.path.join(out_dir, "result.json"), result)
    return result


def _sources(inventory):
    srcs = []
    paper = inventory.get("paper") or {}
    if paper.get("path"):
        srcs.append({"element": "论文", "location": paper["path"], "note": paper.get("title", "")})
    deck = inventory.get("deck") or {}
    if deck.get("path"):
        srcs.append({"element": "起始演示稿", "location": deck["path"],
                     "note": f"{len(deck.get('slides', []))} 页"})
    return srcs


def _uncertainty(verification, consistency_report, pdf_msg, png_msg, contract_unmapped=None):
    items = []
    if not verification.get("ok"):
        items.append({"item": "母版/版式继承", "reason": "; ".join(verification.get("problems", []))[:400]})
    if consistency_report.get("missing_fig"):
        items.append({"item": "图号", "reason": f"输出缺失: {consistency_report['missing_fig'][:10]}"})
    if consistency_report.get("ungrounded_numbers"):
        items.append({"item": "未溯源数字", "reason": f"输出中未在来源逐字出现: {consistency_report['ungrounded_numbers'][:12]}"})
    if contract_unmapped:
        items.append({"item": "契约字段", "reason": f"未能映射的 output_contract 字段已留占位: {contract_unmapped}"})
    if pdf_msg != "ok":
        items.append({"item": "PDF 渲染", "reason": pdf_msg})
    if png_msg and png_msg != "ok":
        items.append({"item": "PNG 预览", "reason": png_msg})
    return items


def _evidence_mapping(pages, inventory):
    return [{
        "page": i + 1,
        "role": p["role"],
        "source": p.get("source"),
        "target_layout": p.get("layout_name"),
        "claims": p.get("body", [])[:6],
    } for i, p in enumerate(pages)]


def _deviation_markdown(deviations, pages, verification, consistency_report):
    lines = ["# 逐页偏差记录", ""]
    for d in deviations:
        lines.append(f"## 第 {d['page']} 页 — {d['role']}（目标版式：{d['target_layout']}）")
        lines.append(f"- 来源：{d.get('source')}")
        lines.append(f"- 占位符映射：{'; '.join(d['placeholder_map']) or '无'}")
        if d["font_changes"]:
            lines.append(f"- 字体/字号调整：{'; '.join(d['font_changes'])}")
        if d["degradations"]:
            lines.append(f"- 降级处理：{'; '.join(d['degradations'])}")
        if d["content_changes"]:
            lines.append(f"- 内容变化：{'; '.join(d['content_changes'])}")
        if d["unresolved"]:
            lines.append(f"- 未解决问题：{'; '.join(d['unresolved'])}")
        if d["review"]:
            lines.append(f"- 人工复核建议：{'; '.join(d['review'])}")
        lines.append("")
    lines.append("## 校验汇总")
    lines.append(f"- 母版/版式/主题继承：{'通过' if verification.get('ok') else '存在问题'}")
    if verification.get("theme_target"):
        lines.append(f"- 主题文件：{verification['theme_target']}")
    lines.append(f"- 图号缺失：{consistency_report.get('missing_fig') or '无'}")
    lines.append(f"- 数值单位缺失：{consistency_report.get('missing_num_unit') or '无'}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="slidefit")
    ap.add_argument("--input", default="/input")
    ap.add_argument("--task", default="/input/task.md")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--template", default=None)
    ap.add_argument("--paper", default=None)
    ap.add_argument("--deck", default=None)
    args = ap.parse_args(argv)
    result = run(args.input, args.task, args.work, args.out,
                 args.template, args.paper, args.deck)
    print("slidefit result:", result.get("status"), "| case:", result.get("case_id"))
    return 0 if result.get("status") != "failed" else 1


if __name__ == "__main__":
    sys.exit(main())
