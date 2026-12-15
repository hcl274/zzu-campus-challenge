#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
selftest.py — 端到端自测(一条命令): prepare→outline→deliver 全链必须绿,
注入缺陷必须全部被分层校验检出。

用法: python3 selftest.py [--fixtures fixtures] [--json selftest-report.json]
退出码: 0 = 全部通过; 1 = 有缺陷未检出或 good 链失败。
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", default=str(ROOT / "fixtures"))
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    fix = Path(a.fixtures)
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

    # 1) prepare: 材料抽取 + 骨架先落盘
    p = run([sys.executable, deck, "prepare", "--case", str(case), "--task", str(task),
             "--template", str(tpl), "--materials", str(materials),
             "--work", str(work), "--outputs", str(outputs),
             "--json", str(work / "prepare.json")])
    prep_ok = p.returncode == 0 and (work / "source.txt").exists() \
        and (work / "auto-outline.json").exists() and (outputs / "result.json").exists()
    prep = json.loads((work / "prepare.json").read_text(encoding="utf-8")) if (work / "prepare.json").exists() else {}
    stages.append({"stage": "prepare", "ok": prep_ok,
                   "detail": "corpus_ok=%s candidates=%s skeleton=%s" %
                             (prep.get("corpus_ok"), prep.get("candidates"), prep.get("result_skeleton"))})

    # 2) 模型角色模拟: 就地填充 auto-outline(用参考 outline 的内容)
    outline_path = work / "outline.json"
    if prep_ok:
        auto = json.loads((work / "auto-outline.json").read_text(encoding="utf-8"))
        ref = json.loads(ref_outline.read_text(encoding="utf-8"))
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
        outline_path.write_text(json.dumps(auto, ensure_ascii=False, indent=2), encoding="utf-8")
    stages.append({"stage": "write_outline", "ok": outline_path.exists(),
                   "detail": "%d pages" % (len(auto["slides"]) if prep_ok else 0)})

    # 3) deliver: build + 分层校验 + 渲染 + result.json 组装
    dl = run([sys.executable, deck, "deliver", "--case", str(case), "--task", str(task),
              "--template", str(tpl), "--outline", str(outline_path),
              "--work", str(work), "--outputs", str(outputs),
              "--json", str(work / "deliver.json")])
    deliver_ok = dl.returncode == 0
    detail = ""
    if (work / "deliver.json").exists():
        dr = json.loads((work / "deliver.json").read_text(encoding="utf-8"))
        detail = "structural=%d warnings=%d render=%s/%s" % (
            len(dr.get("structural_fail", [])), len(dr.get("warnings", [])),
            dr.get("render", {}).get("renderer"), dr.get("render", {}).get("pages"))
    # result.json 契约与 v4 评分面检查
    result_ok = False
    rdetail = "contract broken"
    if (outputs / "result.json").exists():
        rr = json.loads((outputs / "result.json").read_text(encoding="utf-8"))
        v4 = (rr.get("case_id")
              and len(rr.get("slides", [])) > 0
              and rr.get("status") in ("complete", "partial")
              and isinstance(rr.get("deck", {}).get("page_plan_summary"), str)
              and len(rr.get("evidence_map", [])) > 0
              and rr.get("render", {}).get("status") in ("ok", "pdf_only_no_png", "no_renderer")
              and (outputs / "deck.v1.json").exists()
              and (outputs / "evidence_map.json").exists())
        result_ok = bool(v4)
        rdetail = ("case_id+slides[]+deck+evidence_map+render.status+v1快照"
                   if result_ok else
                   "v4 字段缺失: %s" % [k for k in ("case_id", "slides", "deck", "evidence_map", "render")
                                        if not rr.get(k)])
    stages.append({"stage": "deliver", "ok": deliver_ok, "detail": detail})
    stages.append({"stage": "result_contract", "ok": result_ok, "detail": rdetail})

    # 5) v5 契约: 工单识别 + 非阻断交付(exit 0) + 契约字段双写
    wo_dir = work / "wo"
    (wo_dir / "artifacts").mkdir(parents=True)
    (wo_dir / "case.json").write_text(json.dumps({
        "case_id": "selftest-wo-1",
        "task_instruction": "按工单修改起点 deck",
        "output_contract": {"case_id": "string", "status": "string", "editable_source": "string",
                            "export_artifact": "string", "content_map": "object",
                            "page_evidence_map": "object", "render_and_version_log": "object",
                            "compliance_checks": "object", "exceptions": "array"},
        "constraints": {"audience": "答辩"}}), encoding="utf-8")
    (wo_dir / "task.md").write_text("按 artifacts/slide-workorder.json 修改第 2、4 页。", encoding="utf-8")
    (wo_dir / "artifacts" / "slide-workorder.json").write_text(json.dumps({
        "mode": "edit", "case_id": "selftest-wo-1",
        "slides": [1, 3],
        "changes": [{"op": "set_text", "target": {"page": 1}, "requirement": "改标题"},
                    {"op": "set_notes", "target": {"page": 3}, "requirement": "改备注"}]}), encoding="utf-8")
    wo_out = work / "outputs-wo"
    wo_out.mkdir()
    pw = run([sys.executable, deck, "prepare", "--case", str(wo_dir / "case.json"),
              "--task", str(wo_dir / "task.md"), "--template", str(tpl),
              "--materials", str(materials), "--work", str(work / "wow"),
              "--outputs", str(wo_out), "--json", str(work / "prepare-wo.json")])
    wo_ok = False
    wo_detail = "prepare failed"
    if (work / "prepare-wo.json").exists():
        pr = json.loads((work / "prepare-wo.json").read_text(encoding="utf-8"))
        ao = json.loads((work / "wow" / "auto-outline.json").read_text(encoding="utf-8"))
        wo_ok = (pw.returncode == 0 and pr.get("workorder", {}).get("mode") == "edit"
                 and len(ao.get("edited_slides", [])) > 0)
        wo_detail = "mode=%s edited_slides=%s" % (pr.get("workorder", {}).get("mode"),
                                                  ao.get("edited_slides"))
    stages.append({"stage": "workorder_detect", "ok": wo_ok, "detail": wo_detail})

    # 非阻断交付: 向 outline 注入编造数字 → deliver 必须 exit 0 且 result.json 合法 + 双写
    if outline_path.exists():
        inj = json.loads(outline_path.read_text(encoding="utf-8"))
        inj["slides"][0]["bullets"] = ["编造数字 123.45 不得阻断交付"]
        outline_path.write_text(json.dumps(inj, ensure_ascii=False, indent=2), encoding="utf-8")
    nb_out = work / "outputs-nb"
    nb_out.mkdir()
    dnb = run([sys.executable, deck, "deliver", "--case", str(case), "--task", str(task),
               "--template", str(tpl), "--outline", str(outline_path),
               "--work", str(work / "nb"), "--outputs", str(nb_out),
               "--json", str(work / "deliver-nb.json")])
    nb_ok = False
    nb_detail = "deliver failed"
    if (nb_out / "result.json").exists():
        rr = json.loads((nb_out / "result.json").read_text(encoding="utf-8"))
        mirror = rr.get("output_contract") if isinstance(rr.get("output_contract"), dict) else {}
        mirror_ok = bool(mirror) and all(mirror.get(k) == rr.get(k) for k in mirror
                                         if k not in ("exceptions", "compliance_checks")
                                         and rr.get(k) is not None)
        nb_ok = (dnb.returncode == 0 and rr.get("status") in ("complete", "partial")
                 and mirror_ok)
        nb_detail = "exit=%d status=%s 双写=%d键" % (dnb.returncode, rr.get("status"), len(mirror))
    stages.append({"stage": "nonblocking_deliver", "ok": nb_ok, "detail": nb_detail})

    # 4) 注入缺陷: 编造数字 / 标签标题 / 证据缺失 / 页过密(deck.py selftest 内部做)
    s = run([sys.executable, deck, "selftest", "--template", str(tpl), "--source", str(paper),
             "--json", str(work / "selftest.json")])
    st = json.loads((work / "selftest.json").read_text(encoding="utf-8")) if (work / "selftest.json").exists() else {}
    stages.append({"stage": "defect_injection", "ok": s.returncode == 0,
                   "detail": "detected %s/%s" % (st.get("detected"), st.get("total_defects"))})

    ok = all(x["ok"] for x in stages)
    out = {"status": "pass" if ok else "fail", "stages": stages}
    s_ = json.dumps(out, ensure_ascii=False, indent=2)
    if a.json:
        Path(a.json).write_text(s_, encoding="utf-8")
    print(s_)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
