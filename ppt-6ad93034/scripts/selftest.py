#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
selftest.py — 端到端自测(一条命令): good 链必须全绿, 注入缺陷必须全部被 verify 检出。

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
    paper = fix / "caseA" / "materials" / "paper.txt"
    outline = fix / "caseA" / "reference-outline.json"
    work = Path(tempfile.mkdtemp(prefix="deck-selftest-"))

    stages = []

    # 1) good 链: build -> verify -> render
    b = run([sys.executable, str(HERE / "deck.py"), "build", str(tpl), str(outline),
             str(work / "good.pptx"), "--work", str(work)])
    stages.append({"stage": "build_good", "ok": b.returncode == 0,
                   "detail": (b.stderr or b.stdout)[-200:] if b.returncode else ""})

    v = run([sys.executable, str(HERE / "deck.py"), "verify", str(work / "good.pptx"),
             "--source", str(paper), "--outline", str(outline),
             "--json", str(work / "verify-good.json")])
    stages.append({"stage": "verify_good", "ok": v.returncode == 0,
                   "detail": (v.stderr or "")[-200:] if v.returncode else "all numbers grounded"})

    r = run([sys.executable, str(HERE / "deck.py"), "render", str(work / "good.pptx"),
             str(work / "render"), "--json", str(work / "render.json")])
    render_ok = r.returncode == 0 and (work / "render.json").exists()
    if render_ok:
        rep = json.loads((work / "render.json").read_text(encoding="utf-8"))
        render_ok = rep.get("error") is None
    stages.append({"stage": "render_good", "ok": render_ok, "detail": "" if render_ok else "render failed"})

    # 2) 注入缺陷: 编造数字 / 标签标题 / 证据缺失(deck.py selftest 内部做)
    s = run([sys.executable, str(HERE / "deck.py"), "selftest",
             "--template", str(tpl), "--source", str(paper),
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
