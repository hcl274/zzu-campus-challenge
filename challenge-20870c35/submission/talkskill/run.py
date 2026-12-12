#!/usr/bin/env python3
"""Orchestrator: plan.json → validated plan → timing → deck → outputs → result.json.

Usage:
    python3 -m talkskill.run --input /input --task /input/task.md \
        --plan /app/work/plan.json --work /app/work --out /app/output
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import caseio, checks, deck, material, model, render, result, timing


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def find_plan(work_dir):
    for cand in ("plan.json", "talk_plan.json"):
        p = os.path.join(work_dir, cand)
        if os.path.exists(p):
            return p
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--task", default="/input/task.md")
    ap.add_argument("--plan", default=None)
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    args = ap.parse_args(argv)

    os.makedirs(args.work, exist_ok=True)
    os.makedirs(args.out, exist_ok=True)

    # 1) read the actual case (alias-tolerant)
    case_path = os.path.join(args.input, "case.json")
    case = caseio.read_case(case_path)
    issues = []

    # 2) plan
    plan_path = args.plan or find_plan(args.work)
    if not plan_path or not os.path.exists(plan_path):
        print(
            f"error: plan.json not found. Write it to {os.path.join(args.work, 'plan.json')}.",
            file=sys.stderr,
        )
        return 2
    try:
        raw = load_json(plan_path)
        plan = model.normalize_plan(raw)
    except ValueError as e:
        print(f"error: plan.json invalid: {e}", file=sys.stderr)
        return 2

    # 3) fixed constraints: the case wins; record any plan/case mismatch.
    plan["case_id"] = plan.get("case_id") or case.get("case_id", "")
    if isinstance(case, dict) and case.get("constraints"):
        for key in ("total_minutes", "qa_included", "qa_minutes", "max_slides"):
            cv = case["constraints"].get(key)
            if cv is not None and plan["constraints"].get(key) != cv:
                issues.append({
                    "level": "warning",
                    "code": "constraint_mismatch",
                    "message": (
                        f"plan.constraints.{key}={plan['constraints'].get(key)} overridden "
                        f"by case value {cv}"
                    ),
                })
                plan["constraints"][key] = cv
        if case["constraints"].get("template"):
            plan["constraints"]["template"] = case["constraints"]["template"]
    if case.get("audience"):
        plan["audience"] = case["audience"]
    if case.get("goal"):
        plan["goal"] = case["goal"]
    if case.get("language"):
        plan["language"] = case["language"]
    plan["_case_aliases_used"] = case.get("_aliases_used", [])

    # 4) timing
    tm = timing.compute_timing(plan)

    # 5) structural + evidence + material checks
    issues += checks.run_checks(plan, tm)
    mat_texts = material.load_material_texts(args.input, case.get("materials"))
    issues += checks.run_material_checks(plan, mat_texts)

    # 6) template resolution
    template = None
    tpl = plan["constraints"].get("template")
    if tpl:
        cand = tpl if os.path.isabs(tpl) else os.path.join(args.input, tpl)
        if os.path.exists(cand):
            template = cand
        else:
            issues.append({
                "level": "error",
                "code": "template_missing",
                "message": f"case specifies template '{tpl}' but file not found at {cand}",
            })

    # 7) deck: build deterministically, then verify the product
    pptx_path = os.path.join(args.out, "talk.pptx")
    deck_info = {"path": "talk.pptx", "slides": 0, "template_used": None,
                 "deterministic": None, "sha256": None}
    try:
        deck_info = deck.deterministic_build(plan, tm, pptx_path, template)
    except Exception as e:  # noqa: BLE001
        issues.append({"level": "error", "code": "deck_build_failed", "message": str(e)})

    verify = {}
    if os.path.exists(pptx_path):
        verify = deck.verify_deck(pptx_path, plan)
        if not verify.get("slide_count_ok"):
            issues.append({"level": "error", "code": "deck_slide_count_mismatch",
                           "message": f"built deck has {verify.get('slide_count')} slides, plan has {len(plan['slides'])}"})
        if not verify.get("no_placeholder_residue"):
            issues.append({"level": "warning", "code": "deck_placeholder_residue",
                           "message": "built deck still contains placeholder text"})
        if not verify.get("notes_complete"):
            issues.append({"level": "warning", "code": "deck_notes_incomplete",
                           "message": "some slides have empty speaker notes"})

    # 8) text outputs
    files = {"pptx": "talk.pptx" if os.path.exists(pptx_path) else None}
    try:
        files["notes"] = os.path.basename(result.write_notes(plan, tm, args.out))
        files["qa"] = os.path.basename(result.write_qa(plan, args.out))
        files["evidence"] = os.path.basename(result.write_evidence(plan, args.out))
        tj, tc = result.write_timing(plan, tm, args.out)
        files["timing_json"] = os.path.basename(tj)
        files["timing_csv"] = os.path.basename(tc)
        files["tradeoffs"] = os.path.basename(result.write_tradeoffs(plan, tm, args.out))
        with open(os.path.join(args.out, "plan.json"), "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=2)
        files["plan"] = "plan.json"
    except Exception as e:  # noqa: BLE001
        issues.append({"level": "error", "code": "write_outputs_failed", "message": str(e)})

    # 9) render previews
    render_info = {"pdf": None, "pngs": [], "status": "skipped", "error": None}
    if os.path.exists(pptx_path):
        render_info = render.render_previews(pptx_path, args.out)
        if render_info.get("pdf"):
            files["pdf"] = render_info["pdf"]
        if render_info.get("pngs"):
            files["previews"] = render_info["pngs"]

    # 10) result.json (mirrors output_contract)
    res = result.assemble_result(plan, tm, issues, deck_info, render_info, files, case)
    res["deck"]["verification"] = verify
    res["material"] = {
        k: v.get("kind") for k, v in mat_texts.items()
    } or None
    result.write_result(res, args.out)

    summary = res["checks"]["summary"]
    print(json.dumps({
        "case_id": res["case_id"],
        "status": res["status"],
        "slides": deck_info.get("slides", 0),
        "deterministic": deck_info.get("deterministic"),
        "estimated_content_seconds": tm["estimated_content_seconds"],
        "over_budget": tm["over_budget"],
        "checks": summary,
        "render": render_info["status"],
    }, ensure_ascii=False))
    return 1 if summary["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
