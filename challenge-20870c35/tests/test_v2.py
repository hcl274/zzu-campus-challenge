#!/usr/bin/env python3
"""Tests for the v2 hardening gates: key_numbers, notes isolation,
adversarial QA, answerability, evidence matrix, generic titles, finite timing."""
from __future__ import annotations

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SUBMISSION = os.path.abspath(os.path.join(HERE, "..", "submission"))
sys.path.insert(0, SUBMISSION)

from talkskill import checks, model, timing  # noqa: E402

SLIDE_BASE = {
    "id": "s2", "section": "problem", "title": "瓶颈：循环与卷积",
    "claim": "主流模型基于复杂循环或卷积网络。",
    "bullets": ["顺序计算慢"],
    "evidence": [{"locator": "material.md", "quote": "The dominant sequence transduction models",
                  "strength": "moderate"}],
    "priority": 1.0,
    "note": {"core": "先解释序列到序列任务的旧架构，再引出注意力。"},
}


def _plan(slides, qa=None, source=None):
    p = {
        "case_id": "v2-local", "goal": "explain_to_cross_field",
        "audience": "interdisciplinary", "language": "zh",
        "constraints": {"total_minutes": 12},
        "slides": [
            {"id": "s1", "section": "title", "title": "标题", "claim": "一句话结论",
             "bullets": [], "evidence": [{"locator": "material.md", "quote": "a", "strength": "moderate"}],
             "priority": 1.0, "note": {"core": "开场一句话。"}},
        ] + slides,
        "qa": qa or [],
        "omissions": [],
    }
    if source is not None:
        p["source"] = source
    return p


def _run(p):
    p = model.normalize_plan(p)
    tm = timing.compute_timing(p)
    return checks.run_checks(p, tm)


def _has(issues, code):
    return [i for i in issues if i["code"] == code]


def main():
    failures = []

    def check(name, cond, detail=""):
        print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not cond else ""))
        if not cond:
            failures.append(name)

    # 1) key_numbers: display not visible -> error; visible -> clean
    s = json.loads(json.dumps(SLIDE_BASE))
    s["claim"] = "该模型精度为 X。"
    s["evidence"][0]["key_numbers"] = [{"display": "28.4 BLEU", "value": 28.4, "unit": "BLEU"}]
    issues = _run(_plan([s]))
    check("key_number_not_visible flagged", bool(_has(issues, "key_number_not_visible")))
    s["claim"] = "该模型达到 28.4 BLEU。"
    issues = _run(_plan([s]))
    check("key number visible is clean", not _has(issues, "key_number_not_visible"))

    # 2) notes isolation: notes restating the claim -> warning
    s = json.loads(json.dumps(SLIDE_BASE))
    s["claim"] = "主流序列转导模型基于复杂的循环或卷积神经网络。"
    s["note"]["core"] = s["claim"] + "。"
    issues = _run(_plan([s]))
    check("notes_duplicate_visible flagged", bool(_has(issues, "notes_duplicate_visible")))

    # 3) adversarial QA: missing -> warning; both kinds -> clean
    q = {"id": "q1", "question": "为什么去掉循环还更好？",
         "answer": "因为自注意力并行计算。",
         "evidence": [{"locator": "material.md", "quote": "Multi-Head Attention"}],
         "slides": ["s2"]}
    issues = _run(_plan([SLIDE_BASE], qa=[q]))
    check("qa_missing_adversarial flagged", bool(_has(issues, "qa_missing_adversarial")))
    q2 = dict(q, id="q2", kind="adversarial_confounding",
              question="对照组基线是否公平？", answer="需要比较相同数据量下的基线。",
              evidence=[{"locator": "material.md", "quote": "Multi-Head Attention"}])
    q3 = dict(q, id="q3", kind="adversarial_generalization",
              question="能否泛化到其它任务？", answer="论文在翻译与句法分析上验证。",
              evidence=[{"locator": "material.md", "quote": "Multi-Head Attention"}])
    issues = _run(_plan([SLIDE_BASE], qa=[q2, q3]))
    check("adversarial QA present is clean", not _has(issues, "qa_missing_adversarial"))

    # 4) not_answerable must state the missing evidence
    qn = dict(q2, id="q4", answerability="not_answerable", answer="无法回答。")
    issues = _run(_plan([SLIDE_BASE], qa=[q2, qn]))
    check("not_answerable without reason flagged", bool(_has(issues, "qa_not_answerable_no_reason")))
    qn["answer"] = "论文未报告该数据，缺少对照证据，无法回答。"
    issues = _run(_plan([SLIDE_BASE], qa=[q2, qn]))
    check("not_answerable with reason is clean", not _has(issues, "qa_not_answerable_no_reason"))

    # 5) QA answer numbers must sit in its own quotes
    qn2 = dict(q2, id="q5", answer="精度为 99.9。",
               evidence=[{"locator": "material.md", "quote": "Multi-Head Attention"}])
    issues = _run(_plan([SLIDE_BASE], qa=[q2, qn2]))
    check("qa_answer_number_not_in_quote flagged", bool(_has(issues, "qa_answer_number_not_in_quote")))

    # 6) evidence matrix: unused source item -> info
    src = {"results": [{"id": "r1", "quote": "orphan result sentence"}]}
    issues = _run(_plan([SLIDE_BASE], qa=[q2, q3], source=src))
    check("source_item_unused flagged", bool(_has(issues, "source_item_unused")))

    # 7) generic title -> warning
    s = json.loads(json.dumps(SLIDE_BASE))
    s["title"] = "方法"
    issues = _run(_plan([s]))
    check("generic_slide_title flagged", bool(_has(issues, "generic_slide_title")))

    # 8) non-finite timing -> run.main returns 2 (JSON NaN sneaks in)
    from talkskill import run
    with tempfile.TemporaryDirectory() as tmp:
        inp, work, out = os.path.join(tmp, "i"), os.path.join(tmp, "w"), os.path.join(tmp, "o")
        os.makedirs(inp); os.makedirs(work); os.makedirs(out)
        with open(os.path.join(inp, "case.json"), "w") as f:
            json.dump({"case_id": "x", "materials": []}, f)
        p = _plan([SLIDE_BASE], qa=[q2, q3])
        p["slides"][1]["note"]["reading_seconds"] = float("nan")
        with open(os.path.join(work, "plan.json"), "w") as f:
            json.dump(p, f)
        rc = run.main(["--input", inp, "--plan", os.path.join(work, "plan.json"),
                       "--work", work, "--out", out])
        check("non-finite timing rejected (rc=2)", rc == 2, f"rc={rc}")

    print()
    if failures:
        print(f"{len(failures)} failure(s): {failures}")
        return 1
    print("all v2 tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
