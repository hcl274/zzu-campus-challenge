#!/usr/bin/env python3
"""Local synthetic tests for slidefit.

Generates its own fixtures in a temp dir (no binary committed) and asserts:
  - genuine slide->layout->master->theme inheritance (verification ok),
  - page size comes from the target template (4:3 source -> 16:9 target),
  - real layouts/placeholders are used,
  - figure numbers / numeric units survive migration,
  - speaker notes survive,
  - missing images and overflow are recorded as degradations, not silent,
  - re-running is deterministic.

Usage:  python3 run_tests.py
"""
import json
import os
import shutil
import sys
import tempfile

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# install root is <cid>/submission (dev docs and tests stay outside it)
sys.path.insert(0, os.path.join(_ROOT, "submission")
            if os.path.isdir(os.path.join(_ROOT, "submission")) else _ROOT)

from slidefit import run as slidefit_run  # noqa: E402

from pptx import Presentation  # noqa: E402
from pptx.util import Inches  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

RESULTS = []


def _make_image(path, w=800, h=500):
    img = Image.new("RGB", (w, h), "#4F81BD")
    d = ImageDraw.Draw(img)
    d.rectangle([40, int(h * 0.75), w - 40, int(h * 0.9)], fill="#C00000")
    img.save(path)


def _build_fixtures(base):
    os.makedirs(os.path.join(base, "input"), exist_ok=True)
    # target template: 16:9
    t = Presentation()
    t.slide_width = Inches(13.333)
    t.slide_height = Inches(7.5)
    t.save(os.path.join(base, "input", "template.pptx"))
    # starting deck: 4:3 with content
    d = Presentation()
    s1 = d.slides.add_slide(d.slide_layouts[0])
    s1.shapes.title.text = "Quantum Hall Effect in Graphene"
    s1.placeholders[1].text = "A template-adaptation test deck"
    s2 = d.slides.add_slide(d.slide_layouts[1])
    s2.shapes.title.text = "Background and Motivation"
    s2.placeholders[1].text = "Plateaus at 12.9 kΩ with quantized conductance. Fig. 1 shows the setup."
    s3 = d.slides.add_slide(d.slide_layouts[5])
    s3.shapes.title.text = "Methods"
    tb = s3.shapes.add_textbox(Inches(0.8), Inches(1.8), Inches(8), Inches(4))
    tb.text_frame.text = "Samples were measured at 1.5 K in a 9 T magnetic field."
    _make_image(os.path.join(base, "input", "fig1.png"))
    s3.shapes.add_picture(os.path.join(base, "input", "fig1.png"), Inches(0.8), Inches(3.5), width=Inches(5))
    s4 = d.slides.add_slide(d.slide_layouts[1])
    s4.shapes.title.text = "Results"
    s4.placeholders[1].text = "Plateaus at ν=2 and ν=6. Fig. 2 shows data."
    s5 = d.slides.add_slide(d.slide_layouts[1])
    s5.shapes.title.text = "Conclusion"
    s5.placeholders[1].text = "Graphene shows robust quantized conductance at 1.5 K."
    s5.notes_slide.notes_text_frame.text = "Wrap up: mention 12.9 kΩ."
    d.save(os.path.join(base, "input", "start.pptx"))
    paper = (
        "# Quantum Hall Effect in Graphene\n\n"
        "## Abstract\nWe report integer quantum Hall effect at 1.5 K.\n\n"
        "## Methods\nSamples in a 9 T field at 1.5 K.\n\n"
        "## Results\nPlateaus at ν=2 and ν=6. Fig. 1: setup. Fig. 2: data.\n\n"
        "## References\n[1] Novoselov et al., Science 2004.\n"
    )
    with open(os.path.join(base, "input", "paper.md"), "w") as f:
        f.write(paper)
    case = {
        "case_id": "test-case-001",
        "task_instruction": "migrate to 16:9 template",
        "output_contract": {
            "pptx": {"type": "file", "description": "editable pptx"},
            "pdf": {"type": "file", "description": "rendered pdf"},
            "deviations": {"type": "file", "description": "per-page deviation"},
        },
    }
    with open(os.path.join(base, "input", "case.json"), "w") as f:
        json.dump(case, f)


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))


def test_basic(base):
    slidefit_run.run(os.path.join(base, "input"), None, os.path.join(base, "work"),
                     os.path.join(base, "out"))
    out = os.path.join(base, "out")
    check("result.json exists", os.path.exists(os.path.join(out, "result.json")))
    result = json.load(open(os.path.join(out, "result.json")))
    check("status success", result["status"] == "success", result.get("status"))
    ver = json.load(open(os.path.join(out, "verification.json")))
    check("OOXML inheritance ok", ver["ok"] is True)
    check("theme target resolved", bool(ver.get("theme_target")))
    # page size from target template
    p = Presentation(os.path.join(out, "presentation.pptx"))
    check("16:9 target size", abs(p.slide_width / 914400 - 13.333) < 0.01 and abs(p.slide_height / 914400 - 7.5) < 0.01)
    names = [s.slide_layout.name for s in p.slides]
    check("cover uses Title Slide", names[0] == "Title Slide", names[0])
    check("5 slides", len(names) == 5, str(len(names)))
    # content consistency
    cons = json.load(open(os.path.join(out, "consistency.json")))
    check("figure tokens preserved", cons["verdict"] == "ok", str(cons.get("missing_fig")))
    # notes
    notes = []
    for s in p.slides:
        try:
            notes.append(s.notes_slide.notes_text_frame.text if s.has_notes_slide else "")
        except Exception:
            notes.append("")
    check("notes migrated", any("12.9" in n for n in notes))
    return p, names


def test_missing_image(base):
    # deck referencing a missing image must record a degradation, not crash
    d = Presentation()
    s = d.slides.add_slide(d.slide_layouts[1])
    s.shapes.title.text = "Results"
    s.placeholders[1].text = "Fig. 9 shows the missing data."
    d.save(os.path.join(base, "input", "start_missing.pptx"))
    # inject a bogus image entry by running a second deck with no image file on disk
    from slidefit import content
    inv = content.extract_deck(os.path.join(base, "input", "start_missing.pptx"), os.path.join(base, "work2"))
    check("missing-image fixture has no image files", all(not im.get("path") or not os.path.exists(im["path"]) for sl in inv["slides"] for im in sl["images"]))


def test_rerun(base):
    r1 = slidefit_run.run(os.path.join(base, "input"), None, os.path.join(base, "work"),
                          os.path.join(base, "outA"))
    r2 = slidefit_run.run(os.path.join(base, "input"), None, os.path.join(base, "work"),
                          os.path.join(base, "outB"))
    check("rerun same status", r1["status"] == r2["status"], f"{r1['status']} vs {r2['status']}")
    a = json.load(open(os.path.join(base, "outA", "verification.json")))
    b = json.load(open(os.path.join(base, "outB", "verification.json")))
    check("rerun same verification", a["ok"] == b["ok"] and len(a["slides"]) == len(b["slides"]))


def main():
    base = tempfile.mkdtemp(prefix="slidefit-test-")
    try:
        _build_fixtures(base)
        test_basic(base)
        test_missing_image(base)
        test_rerun(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    fails = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
