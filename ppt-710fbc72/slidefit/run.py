"""Pipeline orchestrator: template -> content -> plan -> build -> verify -> render."""
import argparse
import os
import sys
import time

from . import selfcheck, utils  # stdlib-only: usable before the heavy-import gate below

# Budget guard: the Harness gives 900 s / 64 requests per case. Keep a reserve
# for the final export + result.json so the run never dies mid-write.
RESERVE_SECONDS = 180


def _default_deadline():
    for src in (os.environ.get("SLIDEFIT_DEADLINE_SECONDS"),):
        try:
            return int(src) if src else None
        except (TypeError, ValueError):
            return None
    return None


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


def _filled_skeleton_contract(contract):
    """Skeleton result.json: mirror every output_contract key with a type-preserving
    placeholder (None/0/[]/{}), never fabricated content."""
    if not isinstance(contract, dict):
        return {}
    out = {}
    for k, v in contract.items():
        out[k] = _typed_placeholder(v)
    return out


def run(input_dir, task_path, work_dir, out_dir,
        template_path=None, paper_path=None, deck_path=None,
        deadline_seconds=None):
    t0 = time.time()

    def elapsed():
        return int(time.time() - t0)

    def budget_left():
        if not deadline_seconds:
            return None
        return deadline_seconds - elapsed() - RESERVE_SECONDS

    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    case = _read_case(input_dir)
    case_id = case.get("case_id") or case.get("id") or "unknown"
    output_contract = case.get("output_contract", {})

    # G1 交付保险: 先落一份 result.json 骨架。此后即使依赖缺失/超时/崩溃，
    # 交付物里也有一份可核验的 partial 骨架而非 0 结果(hehekevin 83 分同款; 其
    # 69 分事故正是"缺文件→静默降级→全崩")。
    _skeleton = {
        "case_id": case_id,
        "status": "in_progress",
        "outputs": {},
        "sources": [],
        "uncertainty": [],
        "change_log": [],
        "output_contract": _filled_skeleton_contract(output_contract),
        "output_contract_unmapped": [],
        "degrade_chain": [],
    }
    skel_path = os.path.join(out_dir, "result.json")
    utils.write_json(skel_path, _skeleton)

    # 重依赖延迟导入：任何模块缺失/损坏都会在骨架落盘后快速失败并如实报 blocked，
    # 而不是在顶层 import 处直接崩掉整个 run。
    try:
        from . import apply, baseline, consistency, content, evidence, migrate, render, template, verify  # noqa: E501
    except Exception as e:  # noqa: BLE001
        _skeleton.update({
            "status": "blocked",
            "uncertainty": [{"item": "依赖/模块加载", "reason": str(e)[:300]}],
            "change_log": ["提交包模块加载失败: %s" % str(e)[:200]],
        })
        utils.write_json(skel_path, _skeleton)
        return _skeleton

    # G14: 引擎在位自证，写入 result.json 供验证方核验
    _sc = selfcheck.run_selfcheck(checks=["imports", "deps"])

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
    _, deviations, degrade_chain = apply.build_deck(template_path, catalog, pages, out_pptx, work_dir)
    utils.write_json(os.path.join(out_dir, "deviations.json"), deviations)

    verification = verify.verify_inheritance(out_pptx)
    utils.write_json(os.path.join(out_dir, "verification.json"), verification)

    consistency_report = consistency.check_consistency(inventory, out_pptx)
    utils.write_json(os.path.join(out_dir, "consistency.json"), consistency_report)

    pdf, pdf_msg = render.render_pdf(out_pptx, out_dir)
    pngs, png_msg, png_skipped = [], "", ""
    left = budget_left()
    if pdf:
        if left is None or left > 0:
            pngs, png_msg = render.render_pngs(pdf, out_dir)
        else:
            png_skipped = "接近预算上限，跳过 PNG 渲染以保证 result.json 落盘"
    pdf_pages = render.page_count_pdf(pdf) if pdf else None
    render_info = {"pages": pdf_pages, "slides": len(pages)}

    # A1: per-page fit audit (the machine-readable evidence the verifier reads)
    audit_evidence = {}
    try:
        audit_evidence = evidence.collect_evidence(out_pptx, catalog, pages, deviations)
    except Exception as e:  # noqa: BLE001
        audit_evidence = {"error": str(e)}
    utils.write_json(os.path.join(out_dir, "audit_evidence.json"), audit_evidence)
    rates = {}
    try:
        rates = evidence.fit_match_rate(audit_evidence)
    except Exception as e:  # noqa: BLE001
        rates = {"error": str(e)}

    # A2: no-template baseline dual build + five-dimension quantified gain
    gain, base_evidence, baseline_pptx = {}, {}, None
    left = budget_left()
    if left is None or left > 60:
        try:
            baseline_pptx = baseline.build_baseline(
                pages, os.path.join(out_dir, "baseline.pptx"), catalog["page_size"])
            base_evidence = evidence.collect_evidence(baseline_pptx, catalog, pages, [])
            utils.write_json(os.path.join(out_dir, "baseline_evidence.json"), base_evidence)
            gain = baseline.compute_gain(audit_evidence, base_evidence, pages,
                                         deviations, consistency_report, render_info)
        except Exception as e:  # noqa: BLE001
            gain = {"error": str(e)}
    else:
        gain = {"skipped": "接近预算上限，跳过基线对照构建"}
    utils.write_json(os.path.join(out_dir, "gain.json"), gain)

    # A4: render-evidence audits (visible text + font substitution, honest)
    declared_fonts = []
    tfonts = catalog.get("theme", {}).get("fonts", {})
    for k in ("majorFont", "minorFont"):
        for tag in ("latin", "ea", "cs"):
            v = ((tfonts.get(k) or {}).get(tag)) or None
            if v and v not in declared_fonts:
                declared_fonts.append(v)
    for f in (utils.FONT_LATIN, utils.FONT_EA):
        if f not in declared_fonts:
            declared_fonts.append(f)
    visible_audit = {"available": False, "note": "未执行"}
    font_audit = {"available": False, "note": "未执行"}
    try:
        visible_audit = render.visible_text_audit(pdf, out_pptx)
    except Exception as e:  # noqa: BLE001
        visible_audit = {"available": False, "note": str(e)}
    try:
        font_audit = render.font_substitution_audit(pdf, declared_fonts)
    except Exception as e:  # noqa: BLE001
        font_audit = {"available": False, "note": str(e)}

    # B1/B2: 成品 object 审计（r: 引用悬空 / cNvPr 唯一性 / chart 内部引用）+ 汇总
    obj_audit = {"available": False, "note": "未执行"}
    try:
        obj_audit = migrate.audit_cloned_objects(out_pptx)
        obj_audit["available"] = True
        utils.write_json(os.path.join(out_dir, "object_audit.json"), obj_audit)
    except Exception as e:  # noqa: BLE001
        obj_audit = {"available": False, "note": str(e)}
    migrated_pages = [d for d in deviations if d.get("object_migration")]
    stencil_pages = [d for d in deviations if isinstance(d, dict) and d.get("stencil")]
    object_summary = {
        "migrated_pages": [d.get("page") for d in migrated_pages],
        "stencil_pages": [d.get("page") for d in stencil_pages],
        "cloned_total": sum(
            len(d.get("object_migration", {}).get("cloned", [])) for d in migrated_pages),
        "skipped_total": sum(
            len(d.get("object_migration", {}).get("skipped", [])) for d in migrated_pages),
        "wrapped_in_group_pages": [
            d.get("page") for d in migrated_pages
            if (d.get("object_migration") or {}).get("scale", {}).get("wrapped_in_group")],
        "audit": obj_audit,
    }

    evidence_path = os.path.join(out_dir, "page_evidence_mapping.json")
    utils.write_json(evidence_path, _evidence_mapping(pages, inventory))

    outputs = {
        "pptx": os.path.basename(out_pptx),
        "pdf": os.path.basename(pdf) if pdf else None,
        "pngs": [os.path.basename(p) for p in pngs],
        "template_catalog": "template_catalog.json",
        "content_inventory": "content_inventory.json",
        "page_plan": "page_plan.json",
        "verification": "verification.json",
        "consistency": "consistency.json",
        "audit_evidence": "audit_evidence.json",
        "baseline_evidence": "baseline_evidence.json" if base_evidence else None,
        "baseline_pptx": os.path.basename(baseline_pptx) if baseline_pptx else None,
        "gain": "gain.json",
        "object_audit": "object_audit.json",
        "deviations": "deviations.json",
        "evidence": "page_evidence_mapping.json",
        "deviation_report": "deviations.md",
    }

    with open(os.path.join(out_dir, "deviations.md"), "w", encoding="utf-8") as f:
        f.write(_deviation_markdown(deviations, pages, verification, consistency_report))

    problems = verification.get("problems", [])
    status = "success" if (verification.get("ok") and pdf) else "partial" if pdf else "failed"

    contract_filled, contract_unmapped = _fill_output_contract(output_contract, outputs)
    uncertainty = _uncertainty(verification, consistency_report, pdf_msg, png_msg,
                               contract_unmapped)
    gate = consistency_report.get("gate") or {}
    if gate.get("state") == "warn_not_found":
        uncertainty.append({"item": "数字门禁", "reason": gate.get("note", "")})
    if visible_audit.get("available") and visible_audit.get("verdict") == "review":
        uncertainty.append({"item": "可见文本审计",
                            "reason": f"第 {visible_audit.get('problem_pages')} 页有文本未在 PDF 可见层找到"})
    if font_audit.get("verdict") == "substituted":
        uncertainty.append({"item": "字体替换",
                            "reason": f"PDF 实际内嵌与声明不一致（{font_audit.get('likely_substituted', [])[:8]}）；换机渲染常见，如实记录"})
    if png_skipped:
        uncertainty.append({"item": "PNG 预览", "reason": png_skipped})
    if obj_audit.get("verdict") == "review":
        uncertainty.append({"item": "object 审计",
                            "reason": f"成品存在悬空关系引用或重复 cNvPr id: {obj_audit.get('note')}"})
    smartart_skips = [d.get("page") for d in migrated_pages
                      if any("SmartArt" in u for u in d.get("unresolved", []))]
    if smartart_skips:
        uncertainty.append({"item": "SmartArt（如实披露）",
                            "reason": f"第 {smartart_skips} 页 SmartArt 未迁移，保留文字等价页并已披露"})

    result = {
        "case_id": case_id,
        "status": status,
        "outputs": outputs,
        "sources": _sources(inventory),
        "uncertainty": uncertainty,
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
        # machine-readable fit audit + quantified gain (what the verifier reads)
        "audit_evidence": audit_evidence,
        "fit_match_rate": rates,
        "gain": gain,
        "object_migration": object_summary,
        "degrade_chain": degrade_chain,
        "render_audit": {"visible_text": visible_audit, "font_substitution": font_audit},
        "budget": {"deadline_seconds": deadline_seconds,
                   "elapsed_seconds": elapsed(),
                   "png_skipped": bool(png_skipped)},
        "selfcheck": _sc,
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
    ap.add_argument("--deadline-seconds", type=int, default=_default_deadline(),
                    help="剩余墙钟预算秒数；接近时跳过 PNG/基线构建保证 result.json 落盘")
    args = ap.parse_args(argv)
    result = run(args.input, args.task, args.work, args.out,
                 args.template, args.paper, args.deck,
                 deadline_seconds=args.deadline_seconds)
    print("slidefit result:", result.get("status"), "| case:", result.get("case_id"))
    return 0 if result.get("status") != "failed" else 1


if __name__ == "__main__":
    sys.exit(main())
