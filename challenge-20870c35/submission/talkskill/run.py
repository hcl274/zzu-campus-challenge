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

from . import checks, deck, model, render, result, timing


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

    case = {}
    case_path = os.path.join(args.input, "case.json")
    if os.path.exists(case_path):
        try:
            case = load_json(case_path)
        except Exception as e:
            print(f"[warn] cannot read case.json: {e}", file=sys.stderr)

    plan_path = args.plan or find_plan(args.work)
    if not plan_path or not os.path.exists(plan_path):
        print(
            "error: plan.json not found. Write the semantic plan to "
            f"{os.path.join(args.work, 'plan.json')} first.",
            file=sys.stderr,
        )
        return 2

    try:
        raw = load_json(plan_path)
        plan = model.normalize_plan(raw)
    except ValueError as e:
        print(f"error: plan.json invalid: {e}", file=sys.stderr)
        return 2

    # Echo the case's fixed constraints into the plan so they are never lost.
    if isinstance(case, dict):
        plan["case_id"] = plan.get("case_id") or case.get("case_id", "")

    # 1) timing
    tm = timing.compute_timing(plan)

    # 2) checks
    issues = checks.run_checks(plan, tm)

    # 3) template resolution
    template = None
    tpl = plan["constraints"].get("template")
    if tpl:
        cand = tpl if os.path.isabs(tpl) else os.path.join(args.input, tpl)
        if os.path.exists(cand):
            template = cand
        else:
            issues.append(
                {
                    "level": "error",
                    "code": "template_missing",
                    "message": f"case specifies template '{tpl}' but file not found at {cand}",
                }
            )

    # 4) deck
    pptx_path = os.path.join(args.out, "talk.pptx")
    deck_info = {"path": "talk.pptx", "slides": 0, "template_used": None}
    try:
        deck_info = deck.build_pptx(plan, tm, pptx_path, template)
    except Exception as e:
        issues.append(
            {"level": "error", "code": "deck_build_failed", "message": str(e)}
        )

    # 5) text outputs
    files = {}
    files["pptx"] = "talk.pptx" if os.path.exists(pptx_path) else None
    try:
        files["notes"] = os.path.basename(result.write_notes(plan, tm, args.out))
        files["qa"] = os.path.basename(result.write_qa(plan, args.out))
        files["evidence"] = os.path.basename(result.write_evidence(plan, args.out))
        tj, tc = result.write_timing(plan, tm, args.out)
        files["timing_json"] = os.path.basename(tj)
        files["timing_csv"] = os.path.basename(tc)
        files["tradeoffs"] = os.path.basename(result.write_tradeoffs(plan, tm, args.out))
        # audit copy of the normalized plan
        with open(os.path.join(args.out, "plan.json"), "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=2)
        files["plan"] = "plan.json"
    except Exception as e:
        issues.append(
            {"level": "error", "code": "write_outputs_failed", "message": str(e)}
        )

    # 6) render previews
    render_info = {"pdf": None, "pngs": [], "status": "skipped", "error": None}
    if os.path.exists(pptx_path):
        render_info = render.render_previews(pptx_path, args.out)
        if render_info.get("pdf"):
            files["pdf"] = render_info["pdf"]
        if render_info.get("pngs"):
            files["previews"] = render_info["pngs"]

    # 7) result.json
    res = result.assemble_result(plan, tm, issues, deck_info, render_info, files, case)
    result.write_result(res, args.out)

    summary = res["checks"]["summary"]
    print(json.dumps(
        {
            "case_id": res["case_id"],
            "status": res["status"],
            "slides": deck_info.get("slides", 0),
            "estimated_content_seconds": tm["estimated_content_seconds"],
            "over_budget": tm["over_budget"],
            "checks": summary,
            "render": render_info["status"],
        },
        ensure_ascii=False,
    ))
    return 1 if summary["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
