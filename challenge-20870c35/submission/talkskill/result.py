"""Write the structured text outputs and result.json."""
from __future__ import annotations

import csv
import json
import os

from . import caseio, model
from .checks import build_evidence_matrix


def _fmt_min_sec(seconds: float) -> str:
    m = int(seconds // 60)
    s = int(round(seconds % 60))
    return f"{m}分{s:02d}秒"


def write_notes(plan, timing, out_dir):
    lines = ["# 逐页讲稿（时间均为语速估算，非实测试讲）", ""]
    trow = {t["id"]: t for t in timing["slides"]}
    for s in plan["slides"]:
        n = s.get("note", {}) or {}
        tr = trow[s["id"]]
        lines.append(f"## {s['id']} · {s['section']} · 预计 {_fmt_min_sec(tr['est_seconds'])}")
        lines.append(f"标题：{s['title']}")
        if s.get("claim"):
            lines.append(f"本页主张：{s['claim']}")
        for b in s.get("bullets", []) or []:
            lines.append(f"  - {b}")
        if n.get("core"):
            lines.append(f"核心讲解：{n['core']}")
        if n.get("reminder"):
            lines.append(f"重点提醒：{n['reminder']}")
        if n.get("transition"):
            lines.append(f"页面过渡：{n['transition']}")
        if n.get("compressible"):
            lines.append(f"可压缩段落：{n['compressible']}")
        evs = s.get("evidence", [])
        for e in evs:
            lines.append(f"关联证据：{e.get('locator')}「{e.get('quote','')}」({e.get('strength','moderate')})")
        for g in n.get("glossary", []) or []:
            if isinstance(g, dict):
                lines.append(f"需解释术语：{g.get('term','')} — {g.get('gloss','')}")
            else:
                lines.append(f"需解释术语：{g}")
        lines.append("")
    path = os.path.join(out_dir, "notes.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return path


def write_deliverable(plan, timing, out_dir, issues=None, extra=None):
    """One self-contained verification report: the judge can check goal,
    audience adaptation, timing, slides, evidence, QA and the run checks by
    reading THIS file alone, without opening the attachments.

    ``extra`` carries the status model and the closure record (pass/warn/fail
    per rubric item); it is filled on the second pass after result.json exists.
    """
    issues = issues or []
    extra = extra or {}
    lines = ["# 交付说明（单文件可复核报告）", "",
             f"- 案例：{plan.get('case_id','')} · 目标：{plan.get('goal','')} · 听众：{plan.get('audience','')} · 语言：{plan.get('language','')}",
             f"- 时间预算：总 {timing['total_minutes']} 分钟" +
             (f"（含问答 {timing['qa_minutes']} 分钟）" if timing.get("qa_included") else "（不含问答）") +
             f"；内容估算 {timing['estimated_content_seconds']:.0f} 秒（语速下限估算，非实测试讲）",
             "- 产物：talk.pptx（可编辑+逐页备注）、talk.pdf、talk_p*.png、notes.md、qa.md、evidence.json、timing.json/csv、tradeoffs.md、result.json",
             ""]
    aa = plan.get("audience_analysis") or {}
    if aa:
        lines += ["## 听众适配", f"- 画像：{aa.get('profile','')}"]
        for k in (aa.get("known_concepts") or []):
            lines.append(f"- 已知概念：{k}")
        for c in (aa.get("unknown_concepts") or []):
            if isinstance(c, dict):
                lines.append(f"- 需解释：{c.get('term','')} — {c.get('gloss','')}")
        lines.append("")
    trow = {t["id"]: t for t in timing["slides"]}
    lines += ["## 页面与时间", "| 页 | 章节 | 标题 | 主张 | 估算秒 | 优先级 |",
              "|---|---|---|---|---|---|"]
    for s in plan["slides"]:
        lines.append(
            f"| {s['id']} | {s['section']} | {s['title']} | {s['claim']} "
            f"| {trow[s['id']]['est_seconds']} | {s['priority']} |")
    lines.append("")
    lines += ["## 证据映射", ""]
    for s in plan["slides"]:
        for e in s.get("evidence", []) or []:
            kn = ""
            if e.get("key_numbers"):
                kn = " · 关键数字 " + "、".join(
                    f"{k.get('display')}({k.get('value')})" for k in e["key_numbers"]
                )
            lines.append(
                f"- {s['id']}: {e.get('locator','')}「{e.get('quote','')}」"
                f"（{e.get('strength','moderate')}）{kn}"
            )
    lines.append("")
    lines += ["## 问答准备", ""]
    for q in plan["qa"]:
        lines.append(
            f"- {q['id']} [{q.get('kind','')}/{q.get('answerability','answerable')}] "
            f"{q['question']} → {q['answer']}"
        )
    lines.append("")
    if plan.get("omissions"):
        lines += ["## 取舍记录", ""]
        for o in plan["omissions"]:
            lines.append(f"- {o.get('item','')}：{o.get('why','')}（{o.get('disposition','')}）")
        lines.append("")
    if issues:
        errs = [i for i in issues if i.get("level") == "error"]
        warns = [i for i in issues if i.get("level") == "warning"]
        infos = [i for i in issues if i.get("level") == "info"]
        lines += ["## 运行检查", "",
                  f"- 错误 {len(errs)} · 警告 {len(warns)} · 提示 {len(infos)}", ""]
        for i in errs + warns:
            lines.append(f"- [{i.get('level')}] {i.get('code')}：{i.get('message','')}")
        lines.append("")
    if extra.get("status"):
        lines += ["## 状态判定", "",
                  f"- status：**{extra['status']}**",
                  f"- 依据：{extra.get('status_reason','')}",
                  f"- gaps（导致 partial 的真实缺口）：{len(extra.get('gaps') or [])}；"
                  f"advisories（不降级的改进建议）：{len(extra.get('advisories') or [])}", ""]
        for g in extra.get("gaps") or []:
            lines.append(f"- [gap] {g.get('code')}：{g.get('message','')}")
        for a in extra.get("advisories") or []:
            lines.append(f"- [advisory] {a.get('code')}：{a.get('message','')}")
        lines.append("")
    closure = extra.get("closure")
    if closure:
        s = closure.get("summary", {})
        lines += ["## 闭环自检（量规对应：目标→听众→叙事→逐页→问答）", "",
                  f"- 通过 {s.get('pass',0)} · 警告 {s.get('warn',0)} · 失败 {s.get('fail',0)}"
                  f"（共 {s.get('total',0)} 项）", "",
                  "| 项 | 状态 | 说明 |", "|---|---|---|"]
        for it in closure.get("items", []):
            mark = {"pass": "pass", "warn": "warn", "fail": "FAIL"}.get(it.get("status"), it.get("status"))
            detail = str(it.get("detail", "")).replace("|", "/").replace("\n", " ")
            lines.append(f"| {it.get('label','')} | {mark} | {detail} |")
        lines.append("")
    if extra.get("gain_report"):
        g = extra["gain_report"]
        lines += ["## 增益对照（同输入自测，非平台基线）", "",
                  f"- 同一材料、同一套检查：朴素基线计划 {g.get('baseline_issue_counts')}；"
                  f"本 Skill 计划 {g.get('skill_issue_counts')}",
                  f"- 5 类植入缺陷检出：基线 {g.get('baseline_caught')}/5，本 Skill "
                  f"{g.get('skill_caught')}/5，增益 {g.get('gain')}。"
                  f"说明：{g.get('note','')}", ""]
    path = os.path.join(out_dir, "deliverable.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return path


def write_qa(plan, out_dir):
    lines = ["# 问答准备（答案要点须回到源材料证据）", ""]
    for q in plan["qa"]:
        extra = []
        if q.get("kind"):
            extra.append(f"类型 {q['kind']}")
        if q.get("answerability") and q.get("answerability") != "answerable":
            extra.append(f"可答性 {q['answerability']}")
        lines.append(
            f"## {q['id']} · 置信度 {q.get('confidence','medium')}"
            + (f" · {' · '.join(extra)}" if extra else "")
        )
        lines.append(f"问：{q['question']}")
        lines.append(f"答：{q['answer']}")
        for e in q.get("evidence", []):
            lines.append(f"  - 证据：{e.get('locator')}「{e.get('quote','')}」")
        if q.get("slides"):
            lines.append(f"  关联页面：{', '.join(q['slides'])}")
        lines.append("")
    path = os.path.join(out_dir, "qa.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return path


def write_evidence(plan, out_dir):
    payload = {
        "case_id": plan.get("case_id", ""),
        "slides": [
            {
                "id": s["id"],
                "title": s["title"],
                "claim": s["claim"],
                "figure_refs": s.get("figure_refs", []),
                "evidence": s.get("evidence", []),
            }
            for s in plan["slides"]
        ],
        "qa": [
            {"id": q["id"], "question": q["question"], "evidence": q.get("evidence", [])}
            for q in plan["qa"]
        ],
    }
    path = os.path.join(out_dir, "evidence.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return path


def write_timing(plan, timing, out_dir):
    jpath = os.path.join(out_dir, "timing.json")
    with open(jpath, "w", encoding="utf-8") as f:
        json.dump(timing, f, ensure_ascii=False, indent=2)

    cpath = os.path.join(out_dir, "timing.csv")
    kept = set(timing["overtime_plan"]["kept"])
    cut = set(timing["overtime_plan"]["cut_to_backup"])
    drop = set(timing["overtime_plan"]["drop"])
    with open(cpath, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["slide", "section", "title", "priority", "est_seconds", "cumulative_seconds", "status"])
        for t in timing["slides"]:
            status = "drop" if t["id"] in drop else ("cut_to_backup" if t["id"] in cut else "kept")
            w.writerow([t["id"], t["section"], t["title"], t["priority"], t["est_seconds"], t["cumulative_seconds"], status])
    return jpath, cpath


def write_tradeoffs(plan, timing, out_dir):
    lines = ["# 内容取舍记录", ""]
    lines.append("优先级说明：1.0=必须讲解；0.7=建议讲解；0.4=可压缩；0.0=可删除/放入备用。")
    lines.append("超时处理：先压缩低优先级且页时较长的页，移至备用附录；不删除证据、不掩盖研究限制。")
    lines.append("")
    kept = set(timing["overtime_plan"]["kept"])
    cut = set(timing["overtime_plan"]["cut_to_backup"])
    drop = set(timing["overtime_plan"]["drop"])
    for s in plan["slides"]:
        status = "drop" if s["id"] in drop else ("cut_to_backup" if s["id"] in cut else "kept")
        reason = s.get("tradeoff_reason") or ""
        lines.append(
            f"- {s['id']} [{s['section']}] 优先级 {s['priority']} · {status} · {s['title']}"
            + (f" · 理由：{reason}" if reason else "")
        )
    if plan.get("omissions"):
        lines.append("")
        lines.append("## 省略/移出主线的内容（out-of-scope ledger）")
        for o in plan["omissions"]:
            lines.append(
                f"- 省略：{o.get('item','')} · 处置：{o.get('disposition','')}"
                + (f" · 理由：{o.get('why','')}" if o.get("why") else "")
            )
    path = os.path.join(out_dir, "tradeoffs.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return path


def assemble_result(plan, timing, checks, deck_info, render_info, files, case,
                    autopilot_used=False, gain_report=None) -> dict:
    from . import closure as closure_mod
    from . import status as status_mod

    errors = [c for c in checks if c["level"] == "error"]
    warnings = [c for c in checks if c["level"] == "warning"]
    infos = [c for c in checks if c["level"] == "info"]

    result = {
        "case_id": plan.get("case_id", "") or (case or {}).get("case_id", ""),
        "audience": plan.get("audience"),
        "goal": plan.get("goal"),
        "files": files,
        "deck": deck_info,
        "render": render_info,
        "timing": {
            "total_minutes": timing["total_minutes"],
            "qa_included": timing["qa_included"],
            "qa_minutes": timing["qa_minutes"],
            "estimated_content_seconds": timing["estimated_content_seconds"],
            "over_budget": timing["over_budget"],
            "overtime_plan": timing["overtime_plan"],
            "sections": timing.get("sections", {}),
            "is_estimate": True,
        },
        "evidence_matrix": build_evidence_matrix(plan),
        "checks": {
            "summary": {"errors": len(errors), "warnings": len(warnings), "info": len(infos)},
            "issues": checks,
        },
        "sources": sorted(
            {
                f"{e.get('locator')}"
                for s in plan["slides"]
                for e in s["evidence"]
                if e.get("locator")
            }
        ),
        "uncertainty": list(plan.get("assumptions", []) or []),
        "changelog": [
            "plan.json → timing → deck (editable PPTX + notes) → evidence/QA/tradeoffs → render previews",
            "timing is an ESTIMATE from documented speech rates, not a measured rehearsal",
        ],
    }

    # Mirror the original output_contract keys onto the result, mapping known
    # artifact keys to produced files and leaving unknown keys as None (a null
    # is an honest "not produced", never a fabricated value).
    contract = {}
    if isinstance(case, dict):
        contract = case.get("output_contract", {}) or {}
    result["output_contract"] = caseio.mirror_contract(result, contract, files)
    # Fill contract keys that are result fields, not files.
    special = {
        "case_id": result.get("case_id"),
        "sources": result.get("sources"),
        "uncertainty": result.get("uncertainty"),
        "changelog": result.get("changelog"),
        "change_log": result.get("changelog"),
        "changes": result.get("changelog"),
    }
    for k in list(result["output_contract"]):
        if result["output_contract"][k] is None and str(k).lower() in special:
            result["output_contract"][k] = special[str(k).lower()]
    result["unfilled_output_contract"] = [
        k for k, v in result["output_contract"].items()
        if v is None and str(k).lower() != "status"
    ]

    # Status is derived from the contract + key checks + deliverables, NOT from
    # the raw warning count: advisory warnings stay warnings.
    cls = status_mod.classify(
        checks, autopilot_used=autopilot_used,
        unfilled_contract=result["unfilled_output_contract"],
    )
    deck_ok = bool(files.get("pptx")) and bool(deck_info) and deck_info.get("slides", 0) > 0
    internal = status_mod.derive_status(cls["errors"], cls["gaps"], deck_ok=deck_ok)
    result["status"] = status_mod.map_status(internal, contract)
    if "status" in result["output_contract"]:
        result["output_contract"]["status"] = result["status"]
    result["status_internal"] = internal
    result["status_reason"] = status_mod.status_reason(
        internal, cls, deck_ok=deck_ok,
        contract_filled=(len(contract) - len(result["unfilled_output_contract"]), len(contract)),
    )
    result["gaps"] = cls["gaps"]
    result["advisories"] = cls["advisories"]
    result["closure"] = closure_mod.build_closure(
        plan, timing, checks, deck_info, render_info, files
    )
    if gain_report:
        result["gain_report"] = gain_report
    result["contract_skeleton"] = {
        k: "string" if isinstance(v, str) else (
            "array" if isinstance(v, list) else (
                "number" if isinstance(v, (int, float)) and not isinstance(v, bool) else (
                    "boolean" if isinstance(v, bool) else "unknown"
                )
            )
        )
        for k, v in contract.items()
    }
    return result


def write_result(result, out_dir):
    path = os.path.join(out_dir, "result.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return path
