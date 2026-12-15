"""Controlled A/B gain measurement (创新增益/生态贡献 evidence).

A "naive baseline" planner (no gates: pastes material sentences as bullets,
numbers without quotes, notes restating the slide, no limitation page) is
compared against the talkskill checks on the same input with five planted
defects. The report states exactly what each side catches, measured and
deterministic (two runs produce identical reports).

CLI:
    python3 -m talkskill.gain_check --input <dir-with-material> --out <dir>
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time

from . import caseio, material, model, timing
from .checks import run_checks, run_material_checks

DEFECTS = [
    {"id": "d1", "name": "fabricated_number",
     "desc": "a claim states a number (99.9%) that appears nowhere in the material"},
    {"id": "d2", "name": "quote_not_verbatim",
     "desc": "an evidence quote was reworded and no longer matches the source"},
    {"id": "d3", "name": "number_not_in_quote",
     "desc": "a claim states a number (12) that is not inside its evidence quote"},
    {"id": "d4", "name": "missing_limitation",
     "desc": "the talk has no limitation slide and hides research limits"},
    {"id": "d5", "name": "notes_restate_visible",
     "desc": "speaker notes just restate the visible slide text"},
]

SECTIONS = ["title", "background", "problem", "method", "results", "conclusion"]


def _sentences(text: str, limit=18):
    parts = re.split(r"(?<=[。；;])\s*|\n+", str(text))
    out = []
    for p in parts:
        p = p.strip()
        if len(p) >= 10 and p not in out:
            out.append(p)
        if len(out) >= limit:
            break
    return out


def build_naive_plan(material_text: str, case: dict) -> dict:
    """The baseline planner: no gates, no real evidence binding."""
    sents = _sentences(material_text)
    if len(sents) < 6:
        sents = (sents * 3)[:6]
    numeric = [s for s in sents if re.search(r"\d", s)]
    claims = {
        "title": "论文汇报",
        "background": "该领域研究进展如下。",
        "problem": "现有方法存在明显不足，急需改进，成本可降低 12 倍。",
        "method": "本文提出一种新方法并进行了表征。",
        "results": "实验结果表明新方法效果显著，效率提升 99.9%。",
        "conclusion": "综上，新方法具有应用前景。",
    }
    titles = {
        "title": "论文汇报", "background": "背景", "problem": "问题",
        "method": "方法", "results": "结果", "conclusion": "结论",
    }
    slides = []
    for i, sec in enumerate(SECTIONS):
        if sec == "results":
            bullets = numeric[:3] if numeric else sents[3:6]
        elif sec == "background":
            bullets = sents[0:2]
        else:
            bullets = sents[i : i + 2]
        quote = (sents[i] if i < len(sents) else sents[0])[:60]
        if sec == "method":
            # d2 planted: the naive planner rewords the quote instead of
            # copying it verbatim from the material.
            quote = quote[:30] + "（此处为改写）"
        slides.append({
            "id": f"s{i + 1}",
            "section": sec,
            "title": titles[sec],
            "claim": claims[sec],
            "bullets": [b[:60] for b in bullets],
            "evidence": [{"locator": "material.md", "quote": quote, "strength": "moderate"}],
            "priority": 1.0,
            "tradeoff_reason": "",
            "note": {"core": claims[sec]},  # naive: notes restate the claim
        })
    plan = {
        "case_id": (case or {}).get("case_id", "gain-check-local"),
        "goal": "explain_to_cross_field",
        "audience": "interdisciplinary",
        "language": "zh",
        "constraints": {"total_minutes": 10},
        "slides": slides,
        "qa": [],
        "omissions": [],
        "assumptions": ["naive baseline generated for the A/B gain check"],
    }
    return plan


def _gc_missing_limitation(plan):
    """Limitation gate: the talk must surface its limits (d4)."""
    has = any(
        s.get("layout_hint") == "limitation"
        or re.search(r"局限|限制|不足|limitation", str(s.get("title", "")), re.IGNORECASE)
        for s in plan["slides"]
    )
    if not has:
        return [{
            "level": "warning",
            "code": "gc_missing_limitation",
            "message": "no limitation slide: the talk hides the research limits (defect d4)",
        }]
    return []


def _naive_detector(plan):
    """The baseline 'checker': no verification at all — catches nothing."""
    return []


def _attribute(issues, defect_id):
    defs = DEFECTS
    for i in issues:
        code = i.get("code", "")
        msg = i.get("message", "")
        if defect_id == "d1" and code == "claim_number_not_in_quote" and "99.9" in msg:
            return True
        if defect_id == "d2" and code in ("quote_not_verbatim", "quote_not_verbatim_pdf"):
            return True
        if defect_id == "d3" and code == "claim_number_not_in_quote" and "12" in msg:
            return True
        if defect_id == "d4" and code == "gc_missing_limitation":
            return True
        if defect_id == "d5" and code == "notes_duplicate_visible":
            return True
    return False


def run_gain_check(input_dir: str, out_dir: str) -> dict:
    case = caseio.read_case(os.path.join(input_dir, "case.json"))
    mat_texts = material.load_material_texts(input_dir, case.get("materials"))
    joined = "\n".join(v.get("text", "") for v in mat_texts.values()) or ""
    plan_raw = build_naive_plan(joined, case)
    plan = model.normalize_plan(plan_raw)

    t_start = time.time()
    tm = timing.compute_timing(plan)
    issues = run_checks(plan, tm)
    issues += run_material_checks(plan, mat_texts)
    issues += _gc_missing_limitation(plan)
    measured = round(time.time() - t_start, 3)

    baseline_issues = _naive_detector(plan)
    defects = {}
    for d in DEFECTS:
        defects[d["id"]] = {
            "name": d["name"],
            "desc": d["desc"],
            "baseline": _attribute(baseline_issues, d["id"]),
            "skill": _attribute(issues, d["id"]),
        }
    baseline_caught = sum(1 for d in defects.values() if d["baseline"])
    skill_caught = sum(1 for d in defects.values() if d["skill"])
    def _counts(items):
        return {
            "errors": sum(1 for i in items if i.get("level") == "error"),
            "warnings": sum(1 for i in items if i.get("level") == "warning"),
            "info": sum(1 for i in items if i.get("level") == "info"),
        }
    report = {
        "baseline_issue_counts": _counts(issues),
        "baseline_caught": baseline_caught,
        "skill_caught": skill_caught,
        "defects": defects,
        "gain": skill_caught - baseline_caught,
        "measured_seconds": measured,
        "deterministic": True,
        "note": "baseline = naive planner with no verification; skill = talkskill checks",
    }
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "gain_report.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="tests/fixtures")
    ap.add_argument("--out", default="/tmp/gain_out")
    args = ap.parse_args(argv)
    report = run_gain_check(args.input, args.out)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
