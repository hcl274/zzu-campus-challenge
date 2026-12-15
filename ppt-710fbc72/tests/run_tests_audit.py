#!/usr/bin/env python3
"""Round-5 tests: rubric-aligned evidence, status model and reproducibility.

Covers what the previous suites do not:
  - template integrity (master/layout/theme parts really reused, tamper detected)
  - export audit (pptx <-> PDF page count / visible text / images)
  - page-role coverage from cover to conclusion
  - quote-level page evidence (verbatim / fuzzy / unmatched classification)
  - content diff (kept / moved_to_notes / rewritten / dropped)
  - status model (advisory findings never downgrade; blocked vs failed)
  - output_contract status-enum mapping + scalar placeholder policy
  - run manifest (input hashes, rerun command) and the absolute-path entry point

Usage:  python3 run_tests_audit.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SUB = os.path.join(_ROOT, "submission") if os.path.isdir(os.path.join(_ROOT, "submission")) else _ROOT
sys.path.insert(0, _SUB)

from slidefit import audit, run as slidefit_run  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.util import Inches  # noqa: E402

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))


def _template(base, w=13.333, h=7.5):
    p = Presentation()
    p.slide_width = Inches(w)
    p.slide_height = Inches(h)
    p.save(os.path.join(base, "template.pptx"))


def _deck(base, slides):
    d = Presentation()
    for (title, body, notes) in slides:
        s = d.slides.add_slide(d.slide_layouts[1])
        s.shapes.title.text = title
        s.placeholders[1].text = body
        if notes:
            s.notes_slide.notes_text_frame.text = notes
    d.save(os.path.join(base, "start.pptx"))


def _case(base, cid="audit-case", contract=None):
    contract = contract or {"pptx": {"type": "file", "description": "editable pptx"},
                            "pdf": {"type": "file", "description": "rendered pdf"}}
    with open(os.path.join(base, "case.json"), "w") as f:
        json.dump({"case_id": cid, "task_instruction": "migrate",
                   "output_contract": contract}, f)


def _paper(base):
    txt = ("# 石墨烯量子霍尔效应\n\n## Abstract\n我们在 1.5 K 与 9 T 下观测到整数量子霍尔平台。\n\n"
           "## Methods\n样品在 9 T 磁场中测量，温度 1.5 K。\n\n"
           "## Results\n电导量子化为 12.9 kΩ。Fig. 1 给出测量装置。\n\n"
           "## Conclusion\n平台稳定，误差小于 0.1%。\n")
    with open(os.path.join(base, "paper.md"), "w", encoding="utf-8") as f:
        f.write(txt)


def _run(base, **kw):
    return slidefit_run.run(os.path.join(base, "input") if os.path.isdir(
        os.path.join(base, "input")) else base, None,
        os.path.join(base, "work"), os.path.join(base, "out"), **kw)


# --------------------------------------------------------------------------
def test_integrity(base):
    """Master/layout/theme parts of the target template survive untouched."""
    _template(base)
    _deck(base, [("结果", "电导量子化为 12.9 kΩ。", "")])
    _case(base)
    r = _run(base)
    integ = json.load(open(os.path.join(base, "out", "template_integrity.json")))
    check("integrity available", integ.get("available") is True, str(integ)[:120])
    check("integrity ok", integ.get("ok") is True, str(integ.get("changed")))
    check("integrity counts all parts", integ.get("total", 0) >= 10, str(integ.get("total")))
    check("integrity in result", (r.get("template_integrity") or {}).get("ok") is True)
    # tamper: rewrite one layout part of the OUTPUT only -> must be reported
    out = os.path.join(base, "out", "presentation.pptx")
    tmp = out + ".tmp"
    with zipfile.ZipFile(out) as z:
        names, data, infos = z.namelist(), {}, {}
        for n in names:
            data[n] = z.read(n)
            infos[n] = z.getinfo(n)
    lay = "ppt/slideLayouts/slideLayout1.xml"
    data[lay] = data[lay].replace(b"</p:sldLayout>", b"<!--x--></p:sldLayout>")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zo:
        for n in names:
            zo.writestr(infos[n], data[n])
    os.replace(tmp, out)
    bad = audit.template_integrity(os.path.join(base, "template.pptx"), out)
    check("integrity detects tampering", bad.get("ok") is False and lay in (bad.get("changed") or []),
          str(bad.get("changed")))
    check("integrity lists changed part", (bad.get("changed") or []) != [])


def test_export_audit(base):
    """pptx <-> PDF: page count, visible text, image presence."""
    _template(base)
    _deck(base, [("结果", "电导量子化为 12.9 kΩ，误差 0.1%。", "")])
    _case(base)
    r = _run(base)
    ex = json.load(open(os.path.join(base, "out", "export_audit.json")))
    check("export available", ex.get("available") is True, str(ex)[:100])
    check("export page count ok", ex["checks"]["pdf_page_count_matches_slides"]["ok"] is True,
          str(ex["checks"]["pdf_page_count_matches_slides"]))
    check("export text visible", ex["checks"]["text_visible_in_pdf"]["ok"] is True,
          str(ex["checks"]["text_visible_in_pdf"]))
    check("export verdict ok", ex.get("verdict") == "ok", str(ex.get("failed_pages")))
    check("export in result", (r.get("export_audit") or {}).get("verdict") == "ok")
    # no PDF -> unknown, never a crash
    none = audit.export_audit(os.path.join(base, "out", "presentation.pptx"), None, [])
    check("export without pdf is honest", none.get("available") is True and
          none["checks"]["pdf_page_count_matches_slides"]["status"] == "unknown")


def test_coverage(base):
    _template(base)
    _deck(base, [("封面", "张三", ""), ("背景与动机", "研究背景。", ""),
                 ("方法", "样品制备。", ""), ("结果", "12.9 kΩ。", ""),
                 ("结论", "平台稳定。", "")])
    _case(base)
    r = _run(base)
    cov = json.load(open(os.path.join(base, "out", "coverage.json")))
    check("coverage ok with full deck", cov.get("ok") is True, str(cov.get("missing_required_roles")))
    check("coverage histogram", cov["role_histogram"].get("cover") == 1, str(cov["role_histogram"]))
    check("coverage six elements", len(cov.get("six_elements") or []) == 6)
    check("coverage in result", (r.get("coverage") or {}).get("ok") is True)
    thin = audit.coverage_report([{"role": "results"}])
    check("coverage flags missing roles",
          set(thin["missing_required_roles"]) == {"cover", "background", "methods", "conclusion"},
          str(thin["missing_required_roles"]))


def test_quote_evidence(base):
    _template(base)
    _deck(base, [("结果", "电导量子化为 12.9 kΩ，误差小于 0.1%。", "")])
    _case(base)
    r = _run(base)
    q = json.load(open(os.path.join(base, "out", "page_evidence_mapping.json")))
    check("page map has claims", bool(q[0]["claims"]), str(q)[:120])
    cl = q[0]["claims"][0]
    check("claim is verbatim", cl["match"] == "verbatim", str(cl))
    check("claim has locator", bool(cl["locator"]), str(cl))
    check("claim quote nonempty", bool(cl["quote"]))
    # classification unit checks
    loc = [("论文 §Results p.2", "电导量子化为 12.9 kΩ。Fig. 1 给出测量装置。")]
    check("quote verbatim classified",
          audit._best_quote("电导量子化为 12.9 kΩ", loc)[0] == "verbatim")
    check("quote unmatched classified",
          audit._best_quote("完全不存在的一句话内容", loc)[0] == "unmatched")


def test_content_diff(base):
    _template(base)
    _deck(base, [("结果", "第一条要点内容。", "第二条备注内容。")])
    _case(base)
    _run(base)
    d = json.load(open(os.path.join(base, "out", "content_diff.json")))
    check("diff available", d.get("available") is True)
    check("diff kept source text", d.get("kept", 0) >= 1, str(d))
    check("diff no rewrite", d.get("rewritten") == 0 and d.get("dropped") == 0, str(d))


def test_status_model(base):
    """Advisory findings never downgrade; missing template is blocked."""
    _template(base)
    _deck(base, [("结果", "12.9 kΩ。", "")])
    _case(base, "adv-case", {"pptx": {"type": "file", "description": "editable pptx"},
                             "opaque": {"type": "string", "description": "opaque"}})
    r = _run(base)
    check("advisory does not downgrade", r["status"] == "success", r["status"] + r["status_reason"])
    check("advisory warning recorded (font/coverage)",
          any(w["item"] in ("字体替换", "页类型覆盖") for w in r["warnings"]), str(r["warnings"])[:200])
    # unit: a warn-state number gate is advisory by policy
    w = slidefit_run._warnings({"gate": {"state": "warn_not_found", "ungrounded_count": 2,
                                         "ungrounded": ["9.9"]}}, {}, {}, {}, {}, {}, "", "", {})
    check("warn_not_found becomes advisory warning",
          any(x["item"] == "未溯源数字" for x in w), str(w))
    check("scalar unmapped is advisory only",
          any(w["item"].startswith("契约字段") for w in r["warnings"]) and
          r["output_contract"]["opaque"] == "", str(r["output_contract"]))
    check("status label complete", r["status_label"] == "complete", r["status_label"])
    # missing template -> blocked (precondition), not a crash
    os.makedirs(os.path.join(base, "empty"), exist_ok=True)
    _case_path = os.path.join(base, "empty")
    with open(os.path.join(_case_path, "case.json"), "w") as f:
        json.dump({"case_id": "no-template", "output_contract": {}}, f)
    rb = slidefit_run.run(_case_path, None, os.path.join(base, "w2"),
                          os.path.join(base, "out2"))
    check("missing template blocked", rb["status"] == "blocked", str(rb["status"]))
    check("blocked writes result.json",
          json.load(open(os.path.join(base, "out2", "result.json")))["case_id"] == "no-template")


def test_contract_status_enum(base):
    """If output_contract declares a status enum, map onto it."""
    _template(base)
    _deck(base, [("结果", "12.9 kΩ。", "")])
    _case(base, "enum-case", {
        "pptx": {"type": "file", "description": "editable pptx"},
        "status": {"type": "string", "enum": ["complete", "partial", "failed"]}})
    r = _run(base)
    check("enum status mapped", r["output_contract"]["status"] == "complete",
          str(r["output_contract"]))
    check("mapping recorded", (r.get("status_mapping") or {}).get("value") == "complete",
          str(r.get("status_mapping")))
    check("internal status unchanged", r["status"] == "success")


def test_manifest_and_entrypoint(base):
    _template(base)
    _deck(base, [("结果", "12.9 kΩ。", "")])
    _paper(base)
    os.makedirs(os.path.join(base, "input"), exist_ok=True)
    for f in ("template.pptx", "start.pptx", "paper.md"):
        shutil.copy(os.path.join(base, f), os.path.join(base, "input", f))
    _case(base)
    r = _run(base)
    man = json.load(open(os.path.join(base, "out", "run_manifest.json")))
    check("manifest inputs hashed",
          all(i.get("sha256") for i in man["inputs"] if i.get("exists")), str(man["inputs"])[:200])
    check("manifest outputs hashed", bool(man["outputs"]), str(man["outputs"])[:120])
    check("manifest rerun command", "slidefit.run" in (man.get("command") or ""), str(man.get("command")))
    check("rerun command in result", bool((r.get("rerun") or {}).get("command")))
    # absolute-path entry point from an unrelated cwd
    env = dict(os.environ, PYTHONPATH=_SUB)
    p = subprocess.run([sys.executable, os.path.join(_SUB, "run.py"), "--selfcheck"],
                       capture_output=True, text=True, cwd=tempfile.gettempdir(), env=env)
    check("entrypoint selfcheck from other cwd", p.returncode == 0 and '"ok": true' in p.stdout,
          (p.stdout + p.stderr)[:200])
    p2 = subprocess.run([sys.executable, os.path.join(_SUB, "run.py"),
                         "--input", os.path.join(base, "input"),
                         "--work", os.path.join(base, "w3"),
                         "--out", os.path.join(base, "out3")],
                        capture_output=True, text=True, cwd=tempfile.gettempdir(), env=env)
    check("entrypoint pipeline from other cwd", p2.returncode == 0 and
          os.path.exists(os.path.join(base, "out3", "result.json")), (p2.stdout + p2.stderr)[:200])


def main():
    base = tempfile.mkdtemp(prefix="slidefit-audit-")
    try:
        for fn in (test_integrity, test_export_audit, test_coverage,
                   test_quote_evidence, test_content_diff, test_status_model,
                   test_contract_status_enum, test_manifest_and_entrypoint):
            sub = os.path.join(base, fn.__name__)
            os.makedirs(sub, exist_ok=True)
            try:
                fn(sub)
            except Exception as e:  # noqa: BLE001
                check(fn.__name__ + " raised", False, repr(e)[:200])
    finally:
        shutil.rmtree(base, ignore_errors=True)
    fails = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
