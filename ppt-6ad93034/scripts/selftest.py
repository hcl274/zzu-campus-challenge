#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
selftest.py — 端到端自测(一条命令): prepare→outline→deliver→verification→gain 全链必须绿,
注入缺陷必须全部被分层校验检出。

用法: python3 selftest.py [--fixtures fixtures] [--json selftest-report.json]
退出码: 0 = 全部通过; 1 = 有缺陷未检出或 good 链失败。

fixtures 定位顺序: --fixtures > <skill>/fixtures > <skill>/../fixtures(提交包布局)。
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def find_fixtures(explicit):
    if explicit:
        return Path(explicit)
    for cand in (ROOT / "fixtures", ROOT.parent / "fixtures", ROOT.parent.parent / "fixtures"):
        if (cand / "template.pptx").exists():
            return cand
    return ROOT / "fixtures"


def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", default=None)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    fix = find_fixtures(a.fixtures)
    if not (fix / "template.pptx").exists():
        print(json.dumps({"status": "fail", "error": "找不到 fixtures: %s" % fix,
                          "hint": "用 --fixtures 指定含 template.pptx 的合成案例目录(开发期资源, 不随安装包分发)"},
                         ensure_ascii=False, indent=2))
        sys.exit(1)
    tpl = fix / "template.pptx"
    case = fix / "caseA" / "case.json"
    task = fix / "caseA" / "task.md"
    materials = fix / "caseA" / "materials"
    paper = materials / "paper.txt"
    ref_outline = fix / "caseA" / "reference-outline.json"
    work = Path(tempfile.mkdtemp(prefix="deck-selftest-"))
    outputs = work / "outputs"
    outputs.mkdir()

    stages = []
    deck = str(HERE / "deck.py")

    def stage(name, ok, detail):
        stages.append({"stage": name, "ok": bool(ok), "detail": detail})

    # 1) prepare: 材料抽取 + 骨架先落盘 + 输入清单
    p = run([sys.executable, deck, "prepare", "--case", str(case), "--task", str(task),
             "--template", str(tpl), "--materials", str(materials),
             "--work", str(work), "--outputs", str(outputs),
             "--json", str(work / "prepare.json")])
    prep = load(work / "prepare.json")
    prep_ok = p.returncode == 0 and (work / "source.txt").exists() \
        and (work / "auto-outline.json").exists() and (outputs / "result.json").exists() \
        and (work / "source_inventory.json").exists()
    stage("prepare", prep_ok,
          "corpus_ok=%s candidates=%s inventory=%s" %
          (prep.get("corpus_ok"), prep.get("candidates"),
           (work / "source_inventory.json").exists()))

    # 2) 模型角色模拟: 就地填充 auto-outline(用参考 outline 的内容)
    outline_path = work / "outline.json"
    n_pages = 0
    if prep_ok:
        auto = load(work / "auto-outline.json")
        ref = load(ref_outline)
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
        n_pages = len(auto["slides"])
        outline_path.write_text(json.dumps(auto, ensure_ascii=False, indent=2), encoding="utf-8")
    stage("write_outline", outline_path.exists(), "%d pages" % n_pages)

    # 3) deliver: build + 分层校验 + 渲染 + result.json 组装
    dl = run([sys.executable, deck, "deliver", "--case", str(case), "--task", str(task),
              "--template", str(tpl), "--materials", str(materials),
              "--outline", str(outline_path), "--work", str(work), "--outputs", str(outputs),
              "--json", str(work / "deliver.json")])
    dr = load(work / "deliver.json")
    stage("deliver", dl.returncode == 0,
          "structural=%d warnings=%d render=%s/%s" % (
              len(dr.get("structural_fail", [])), len(dr.get("warnings", [])),
              dr.get("render", {}).get("renderer"), dr.get("render", {}).get("pages")))

    # 4) result.json 契约与评分面
    rr = load(outputs / "result.json")
    v4 = (rr.get("case_id") and len(rr.get("slides", [])) > 0
          and rr.get("status") in ("complete", "partial")
          and isinstance(rr.get("deck", {}).get("page_plan_summary"), str)
          and len(rr.get("evidence_map", [])) > 0
          and rr.get("render", {}).get("status") in ("ok", "pdf_only_no_png", "no_renderer")
          and (outputs / "deck.v1.json").exists()
          and (outputs / "evidence_map.json").exists())
    stage("result_contract", v4,
          ("case_id+slides[]+deck+evidence_map+render.status+v1快照" if v4 else
           "v4 字段缺失: %s" % [k for k in ("case_id", "slides", "deck", "evidence_map", "render")
                                if not rr.get(k)]))

    # 5) 可核验性记录: 校验汇总(阻断/咨询分列) + 逐页六要素 + 任务约束 + 字体/导出记录
    ver = rr.get("verification") or {}
    files_ok = all((outputs / f).exists() for f in
                   ("page_audit.json", "requirements.json", "verification.json",
                    "font_record.json", "export_record.json"))
    cov = (rr.get("page_audit") or {}).get("coverage") or {}
    cov_ok = bool(cov) and all(v.get("pass") == v.get("total") for v in cov.values())
    ver_ok = (ver.get("overall") == "pass" and ver.get("blocking", {}).get("count") == 0
              and rr.get("status") == "complete" and files_ok and cov_ok)
    stage("verification_record", ver_ok,
          "overall=%s blocking=%s advisory=%s coverage=%s files=%s" % (
              ver.get("overall"), (ver.get("blocking") or {}).get("count"),
              (ver.get("advisory") or {}).get("ids"),
              "all-pass" if cov_ok else cov, files_ok))

    # 6) 同运行内基线对照(gain_report.json + 并排预览)
    g = run([sys.executable, deck, "gain", "--case", str(case), "--task", str(task),
             "--template", str(tpl), "--materials", str(materials),
             "--work", str(work), "--outputs", str(outputs), "--json", str(work / "gain.json")])
    gr = load(work / "gain.json")
    metrics = {m["name"]: m for m in gr.get("metrics", [])}
    gain_ok = (g.returncode == 0 and gr.get("status") == "ok"
               and (outputs / "gain_report.json").exists()
               and metrics.get("evidence_pages", {}).get("skill", 0)
               > metrics.get("evidence_pages", {}).get("baseline", 0)
               and metrics.get("estimated_overflow_pages", {}).get("skill", 1)
               <= metrics.get("estimated_overflow_pages", {}).get("baseline", 0)
               and len(gr.get("side_by_side") or []) > 0)
    stage("gain_report", gain_ok,
          "status=%s metrics=%s pairs=%d" % (
              gr.get("status"),
              {k: (v.get("skill"), v.get("baseline")) for k, v in metrics.items()},
              len(gr.get("side_by_side") or [])))

    # 7) 注入缺陷: 编造数字 / 标签标题 / 证据缺失 / 页过密(deck.py selftest 内部做)
    s = run([sys.executable, deck, "selftest", "--template", str(tpl), "--source", str(paper),
             "--json", str(work / "selftest.json")])
    st = load(work / "selftest.json")
    stage("defect_injection", s.returncode == 0,
          "detected %s/%s" % (st.get("detected"), st.get("total_defects")))

    ok = all(x["ok"] for x in stages)
    out = {"status": "pass" if ok else "fail", "fixtures": str(fix), "stages": stages}
    s_ = json.dumps(out, ensure_ascii=False, indent=2)
    if a.json:
        Path(a.json).write_text(s_, encoding="utf-8")
    print(s_)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
