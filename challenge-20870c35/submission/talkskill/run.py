#!/usr/bin/env python3
"""Orchestrator: plan.json → validated plan → timing → deck → outputs → result.json.

Usage:
    python3 -m talkskill.run --input /input --task /input/task.md \
        --plan /app/work/plan.json --work /app/work --out /app/output
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time

from . import adapt, autopilot, caseio, checks, deck, material, model, render, result, timing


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
    """Entry point with a last-resort guard: whatever happens, a result.json
    with the contract echo and an honest ``failed`` status must exist."""
    try:
        return _main(argv)
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        return _fatal(argv, e)


def _fatal(argv, exc):
    import traceback

    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--input", default="/input")
    ap.add_argument("--out", default="/app/output")
    a, _unknown = ap.parse_known_args(argv)
    case = caseio.read_case(os.path.join(a.input, "case.json"))
    contract = case.get("output_contract", {}) or {}
    try:
        os.makedirs(a.out, exist_ok=True)
        res = {
            "case_id": case.get("case_id", ""),
            "status": "failed",
            "status_internal": "failed",
            "status_reason": f"fatal error: {type(exc).__name__}: {exc}",
            "fatal_error": {"type": type(exc).__name__, "message": str(exc),
                            "traceback": traceback.format_exc()[-2000:]},
            "output_contract": {str(k): None for k in contract},
            "unfilled_output_contract": [str(k) for k in contract],
            "checks": {"summary": {"errors": 1, "warnings": 0, "info": 0},
                       "issues": [{"level": "error", "code": "fatal_error",
                                   "message": f"{type(exc).__name__}: {exc}"}]},
            "gaps": [{"level": "gap", "code": "fatal_error",
                      "message": f"pipeline crashed: {type(exc).__name__}: {exc}"}],
            "advisories": [],
            "uncertainty": ["the pipeline crashed before the deliverables were written; "
                            "see fatal_error — nothing was fabricated"],
            "files": {},
            "changelog": ["fatal error path: last-resort result.json"],
        }
        with open(os.path.join(a.out, "result.json"), "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
    except Exception:  # noqa: BLE001
        pass
    print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
    return 2


def _main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--task", default="/input/task.md")
    ap.add_argument("--plan", default=None)
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    args = ap.parse_args(argv)

    os.makedirs(args.work, exist_ok=True)
    os.makedirs(args.out, exist_ok=True)
    # Never let a stale artifact from a previous run masquerade as this run's
    # output (the deliverable directory is owned by this pipeline).
    for stale in ("talk.pptx", "talk.pdf"):
        p = os.path.join(args.out, stale)
        if os.path.exists(p):
            try:
                os.remove(p)
            except OSError:
                pass
    for stale_png in glob.glob(os.path.join(args.out, "talk_p*.png")):
        try:
            os.remove(stale_png)
        except OSError:
            pass

    # Phase clock: hard timepoints so a slow run degrades honestly (partial)
    # instead of exhausting the sandbox budget and producing nothing.
    t0 = time.time()
    deadline = float(os.environ.get("TALK_DEADLINE", "900"))
    phase = {"started_at": t0}

    def _mark(name):
        phase[name] = round(time.time() - t0, 2)

    # 1) read the actual case (alias-tolerant) and the material texts
    case_path = os.path.join(args.input, "case.json")
    case = caseio.read_case(case_path)
    issues = []
    mat_texts = material.load_material_texts(args.input, case.get("materials"))
    if not mat_texts or all(v.get("kind") == "missing" for v in mat_texts.values()):
        issues.append({
            "level": "warning",
            "code": "material_missing",
            "message": "no readable material file was found — quotes cannot be verified; "
                       "build only from what is readable and state the limit in uncertainty",
        })
    task_text = ""
    if os.path.exists(args.task):
        with open(args.task, encoding="utf-8") as f:
            task_text = f.read()

    # 2) plan: model-written plan.json wins; a missing or unreadable plan falls
    #    back to the deterministic autopilot seed so a full deliverable always
    #    exists even when the model produces nothing.
    plan_path = args.plan or find_plan(args.work)
    autopilot_used = False
    if not plan_path or not os.path.exists(plan_path):
        issues.append({
            "level": "info",
            "code": "autopilot_plan_used",
            "message": "no plan.json found — built the deterministic autopilot seed plan",
        })
        autopilot_used = True
    if autopilot_used:
        try:
            plan = autopilot.build_autopilot_plan(case, task_text, mat_texts, args.input)
            with open(os.path.join(args.work, "plan.json"), "w", encoding="utf-8") as f:
                json.dump(plan, f, ensure_ascii=False, indent=2)
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"autopilot failed: {e}")
    else:
        try:
            raw = load_json(plan_path)
        except (ValueError, json.JSONDecodeError) as e:
            issues.append({
                "level": "warning",
                "code": "plan_invalid_autopilot_fallback",
                "message": f"plan.json unreadable ({e}) — falling back to the autopilot seed; fix the plan and re-run",
            })
            plan = autopilot.build_autopilot_plan(case, task_text, mat_texts, args.input)
            autopilot_used = True
        else:
            try:
                plan = model.normalize_plan(raw)
            except ValueError as e:
                # Never throw away the model's work wholesale: keep the valid
                # slides, drop only the broken ones.
                rescued = model.rescue_plan(raw)
                if rescued:
                    plan = rescued["plan"]
                    issues.append({
                        "level": "warning",
                        "code": "plan_partially_invalid",
                        "message": (
                            f"plan.json 有 {len(rescued['dropped'])} 页校验失败，已移除并保留其余 "
                            f"{rescued['kept']} 页（{e}）。被移除：{', '.join(rescued['dropped'])}"
                        ),
                    })
                else:
                    issues.append({
                        "level": "warning",
                        "code": "plan_invalid_autopilot_fallback",
                        "message": f"plan.json invalid ({e}) — falling back to the autopilot seed; fix the plan and re-run",
                    })
                    plan = autopilot.build_autopilot_plan(case, task_text, mat_texts, args.input)
                    autopilot_used = True

    # 3) fixed constraints: the case wins; record any plan/case mismatch.
    plan["case_id"] = case.get("case_id") or plan.get("case_id", "")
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
    _mark("case_read")
    try:
        tm = timing.compute_timing(plan)
    except ValueError as e:
        raise RuntimeError(f"timing failed: {e}")
    _mark("timing")

    # 5) structural + evidence + material checks
    issues += checks.run_checks(plan, tm)
    issues += checks.run_material_checks(plan, mat_texts)

    # 6) template / starting-deck resolution
    template = None
    start_deck = None
    tpl = plan["constraints"].get("template")
    if tpl:
        cand = tpl if os.path.isabs(tpl) else os.path.join(args.input, tpl)
        if os.path.exists(cand):
            if "starting_deck" in case.get("_aliases_used", []) or plan.get("edit_map"):
                start_deck = cand
            else:
                template = cand
        else:
            issues.append({
                "level": "error",
                "code": "template_missing",
                "message": f"case specifies template '{tpl}' but file not found at {cand}",
            })

    # 7) deck: build deterministically (or edit the starting deck in place on a
    #    copy), then verify the product
    pptx_path = os.path.join(args.out, "talk.pptx")
    deck_info = {"path": "talk.pptx", "slides": 0, "template_used": None,
                 "deterministic": None, "sha256": None}
    adapt_report = None
    if start_deck:
        adapt_report = adapt.adapt_starting_deck(plan, start_deck, pptx_path, args.work)
        if adapt_report.get("status") == "ok":
            deck_info.update({
                "slides": len(adapt_report.get("modified_slides", []))
                + len(adapt_report.get("appended_slides", []))
                + len(adapt_report.get("kept_slides", [])),
                "template_used": os.path.basename(start_deck),
                "mode": "starting_deck_edit",
                "deterministic": True,
                "deterministic_method": "original_copy",
                "change_log": adapt_report.get("change_log", []),
            })
        else:
            issues.append({
                "level": "warning",
                "code": "starting_deck_unavailable",
                "message": f"starting deck not editable ({adapt_report.get('reason')}); rebuilding from template/blank",
            })
            start_deck = None
    if not start_deck:
        try:
            deck_info = deck.deterministic_build(plan, tm, pptx_path, template)
        except Exception as e:  # noqa: BLE001
            issues.append({"level": "error", "code": "deck_build_failed", "message": str(e)})
    _mark("deck")

    for s_id in (deck_info.get("overflow") or []):
        issues.append({
            "level": "warning",
            "code": "slide_content_overflow",
            "message": f"slide {s_id}: text still overflows at the {deck.FONT_FLOOR}pt floor — shorten the bullets",
        })

    verify = {}
    if os.path.exists(pptx_path):
        verify = deck.verify_deck(pptx_path, plan, flag_empty_placeholders=not start_deck)
        if not verify.get("slide_count_ok") and not start_deck:
            issues.append({"level": "error", "code": "deck_slide_count_mismatch",
                           "message": f"built deck has {verify.get('slide_count')} slides, plan has {len(plan['slides'])}"})
        if not verify.get("no_placeholder_residue"):
            issues.append({"level": "warning", "code": "deck_placeholder_residue",
                           "message": "built deck still contains placeholder text"})
        if not verify.get("notes_complete"):
            issues.append({"level": "warning", "code": "deck_notes_incomplete",
                           "message": "some slides have empty speaker notes"})
        if not verify.get("key_numbers_visible"):
            # The plan-level gate already covers this; deck-level re-check is a
            # safety net, so a mismatch is a warning, not a case failure.
            issues.append({"level": "warning", "code": "deck_key_number_missing",
                           "message": "a declared key number is missing from the visible deck text"})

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
        files["deliverable"] = os.path.basename(result.write_deliverable(plan, tm, args.out, issues))
        with open(os.path.join(args.out, "plan.json"), "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=2)
        files["plan"] = "plan.json"
    except Exception as e:  # noqa: BLE001
        issues.append({"level": "error", "code": "write_outputs_failed", "message": str(e)})

    # 9) render previews (skipped honestly if the deadline is nearly exhausted)
    _mark("outputs")
    render_info = {"pdf": None, "pngs": [], "status": "skipped", "error": None}
    if os.path.exists(pptx_path):
        if time.time() - t0 > deadline - 90:
            render_info["error"] = "deadline guard: rendering skipped to keep the deck deliverable"
            issues.append({
                "level": "warning",
                "code": "phase_deadline_skipped_render",
                "message": "render skipped because the deadline guard fired — the editable PPTX is still delivered",
            })
        else:
            render_info = render.render_previews(pptx_path, args.out)
            if render_info.get("pdf"):
                files["pdf"] = render_info["pdf"]
            if render_info.get("pngs"):
                files["previews"] = render_info["pngs"]
    _mark("render")
    if not render_info.get("pdf") and not any(
        i.get("code") == "phase_deadline_skipped_render" for i in issues
    ):
        issues.append({
            "level": "warning",
            "code": "render_unavailable",
            "message": (
                "no PDF/PNG preview was produced"
                + (f" ({render_info.get('error')})" if render_info.get("error") else "")
                + " — the editable PPTX is still delivered; check soffice/pdftoppm/CJK fonts"
            ),
        })
    pdf_verify = {}
    if render_info.get("pdf"):
        pdf_path = os.path.join(args.out, render_info["pdf"])
        pdf_verify = render.verify_pdf(pdf_path, plan)
        if pdf_verify.get("claims_checked") and pdf_verify.get("claims_found", 0) < pdf_verify["claims_checked"]:
            issues.append({
                "level": "warning",
                "code": "pdf_claims_missing",
                "message": (
                    f"exported PDF contains {pdf_verify['claims_found']}/"
                    f"{pdf_verify['claims_checked']} checked claims — possible font/glyph "
                    "loss or text-box export failure; inspect talk_p*.png"
                ),
            })
        if pdf_verify.get("cjk_rendered") is False:
            issues.append({
                "level": "warning",
                "code": "pdf_cjk_glyphs_missing",
                "message": "exported PDF contains no CJK glyphs — check the east-asian font setting",
            })

    # 9b) In-run A/B control: the same material is handed to a naive planner
    # with no verification gates, and the same checks are run on both plans.
    # This is a self-test control (not the platform's hidden baseline) and it
    # is labelled as such in the report.
    gain_report = None
    try:
        from . import gain_check
        gain_report = gain_check.run_gain_check(args.input, args.out)
        gain_report["in_run"] = True
        gain_report["skill_issue_counts"] = {
            "errors": sum(1 for i in issues if i.get("level") == "error"),
            "warnings": sum(1 for i in issues if i.get("level") == "warning"),
            "info": sum(1 for i in issues if i.get("level") == "info"),
        }
        gain_report["scope"] = ("same input material, same checks: naive planner vs this plan; "
                                "self-test control, not the platform baseline")
        files["gain_report"] = "gain_report.json"
    except Exception as e:  # noqa: BLE001
        issues.append({
            "level": "info",
            "code": "gain_check_skipped",
            "message": f"in-run A/B gain check skipped: {e}",
        })

    # 10) result.json (mirrors output_contract)
    res = result.assemble_result(plan, tm, issues, deck_info, render_info, files, case,
                                 autopilot_used=autopilot_used, gain_report=gain_report)
    res["deck"]["verification"] = verify
    res["render_verification"] = pdf_verify
    res["phase_seconds"] = phase
    res["deadline_seconds"] = deadline
    if autopilot_used:
        res["autopilot"] = {
            "used": True,
            "human_confirm": plan.get("autopilot", {}).get("human_confirm", []),
        }
    res["material"] = {
        k: v.get("kind") for k, v in mat_texts.items()
    } or None
    if adapt_report and adapt_report.get("status") == "ok":
        res["starting_deck"] = {
            "change_log": adapt_report.get("change_log", []),
            "original_preserved": os.path.abspath(start_deck),
        }
    result.write_result(res, args.out)
    # Second pass: the single-file report now carries the status model and the
    # per-item closure record (pass/warn/fail for each rubric-loop item).
    try:
        result.write_deliverable(plan, tm, args.out, issues, extra={
            "status": res["status"],
            "status_reason": res["status_reason"],
            "gaps": res["gaps"],
            "advisories": res["advisories"],
            "closure": res["closure"],
            "gain_report": res.get("gain_report"),
        })
    except Exception as e:  # noqa: BLE001
        issues.append({"level": "warning", "code": "write_outputs_failed",
                       "message": f"deliverable second pass failed: {e}"})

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
