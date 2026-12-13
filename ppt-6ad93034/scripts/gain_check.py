#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gain_check.py — 在 synthetic fixture 上度量 skill 相对「朴素段落搬运」代理的结构性增益。

诚实声明(写进输出 JSON, 也写在这里):
- fixture 是自建的 synthetic case(非官方 case), 不接触平台白板/官方评分。
- baseline 是确定性代理(按段落整段搬运), 不是真实模型对照。
- 只报告「结构可测」的指标; 页面质量/返工等不在此度量。
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def skill_metrics(fixture_dir, work):
    """v3 链: prepare → 填充 outline → deliver, 取结构指标。"""
    outputs = work / "outputs"
    outputs.mkdir(exist_ok=True)
    deck = str(HERE / "deck.py")
    p = run([sys.executable, deck, "prepare",
             "--case", str(fixture_dir / "caseA" / "case.json"),
             "--task", str(fixture_dir / "caseA" / "task.md"),
             "--template", str(fixture_dir / "template.pptx"),
             "--materials", str(fixture_dir / "caseA" / "materials"),
             "--work", str(work), "--outputs", str(outputs),
             "--json", str(work / "prepare.json")])
    if p.returncode:
        return {"error": p.stderr[-800:]}
    auto = json.loads((work / "auto-outline.json").read_text(encoding="utf-8"))
    ref = json.loads((fixture_dir / "caseA" / "reference-outline.json").read_text(encoding="utf-8"))
    used = set()
    for s in auto["slides"]:
        r = next((x for x in ref["slides"] if x["role"] == s["role"] and id(x) not in used), None)
        if r is None:
            continue
        used.add(id(r))
        s["claim"] = r.get("claim", "")
        s["bullets"] = r.get("bullets", [])
        s["notes"] = r.get("notes", "")
        s["evidence"] = r.get("evidence", s.get("evidence", []))
        for k in ("chart", "figure", "image", "table"):
            if k in r:
                s[k] = r[k]
    (work / "outline.json").write_text(json.dumps(auto, ensure_ascii=False, indent=2), encoding="utf-8")
    dl = run([sys.executable, deck, "deliver",
              "--case", str(fixture_dir / "caseA" / "case.json"),
              "--task", str(fixture_dir / "caseA" / "task.md"),
              "--template", str(fixture_dir / "template.pptx"),
              "--outline", str(work / "outline.json"),
              "--work", str(work), "--outputs", str(outputs),
              "--json", str(work / "deliver.json")])
    if dl.returncode:
        dr = json.loads((work / "deliver.json").read_text(encoding="utf-8")) if (work / "deliver.json").exists() else {}
        return {"error": "deliver structural fail", "structural": dr.get("structural_fail", [])}
    dr = json.loads((work / "deliver.json").read_text(encoding="utf-8"))
    rr = json.loads((outputs / "result.json").read_text(encoding="utf-8"))
    slides = len(rr.get("slides", []))
    fabricated = [c for c in rr.get("checks", []) if c["id"] == "fabricated_number"]
    constraint = (6, 10)
    return {
        "slides": slides,
        "slides_over_constraint": 0 if constraint[0] <= slides <= constraint[1] else slides,
        "fabricated_numbers": len(fabricated),
        "render_error": dr.get("render", {}).get("error"),
        "structural_fails": len(dr.get("structural_fail", [])),
        "evidence_pages": sum(1 for s in rr.get("slides", []) if s.get("evidence")),
        "verify_status": dr.get("status"),
        "result_contract_preserved": bool(rr.get("case_id")) and bool(rr.get("output_contract_fields")),
    }


def proxy_metrics(fixture_dir, work):
    paper = (fixture_dir / "caseA" / "materials" / "paper.txt").read_text(encoding="utf-8")
    # 朴素代理: 每个非空段落一张页(整段搬运) —— 题目点名的失败模式
    paras = [p for p in re.split(r"\n\s*\n", paper) if p.strip() and not p.strip().startswith(("Title:", "Venue:"))]
    n = len(paras)
    constraint = (6, 10)
    return {
        "slides": n,
        "slides_over_constraint": 0 if constraint[0] <= n <= constraint[1] else n,
        "fabricated_numbers": "n/a (代理不产出证据映射)",
        "render_error": "n/a",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", default=str(ROOT / "fixtures"))
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    fix = Path(a.fixtures)
    work = Path(tempfile.mkdtemp(prefix="gain-check-"))
    skill = skill_metrics(fix, work)
    proxy = proxy_metrics(fix, work)
    out = {
        "fixture": str(fix),
        "official_score": None,
        "baseline": {"kind": "deterministic-proxy", "caveat": "按段落整段搬运, 非真实模型对照"},
        "constraint_slides": [6, 10],
        "skill": skill,
        "proxy": proxy,
        "discriminating_metrics": [
            {"name": "slides_over_constraint", "skill": skill.get("slides_over_constraint"),
             "proxy": proxy.get("slides_over_constraint"),
             "discriminates": skill.get("slides_over_constraint", 1) < proxy.get("slides_over_constraint", 0)},
            {"name": "fabricated_numbers", "skill": skill.get("fabricated_numbers"),
             "proxy": proxy.get("fabricated_numbers"), "discriminates": False},
        ],
        "not_claimed": ["页面质量提升", "返工轮次减少", "真实 base-agent 对照", "官方评分"],
    }
    s = json.dumps(out, ensure_ascii=False, indent=2)
    if a.json:
        Path(a.json).write_text(s, encoding="utf-8")
    print(s)


if __name__ == "__main__":
    main()
