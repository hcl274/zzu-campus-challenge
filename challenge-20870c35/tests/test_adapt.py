#!/usr/bin/env python3
"""Tests for talkskill.adapt (starting-deck preservative editing)."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SUBMISSION = os.path.abspath(os.path.join(HERE, "..", "submission"))
sys.path.insert(0, SUBMISSION)

from talkskill import adapt  # noqa: E402


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _make_starting_deck(path, n=3):
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation()
    for i in range(n):
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = f"Original Title {i + 1}"
        slide.placeholders[1].text = f"Original body {i + 1}"
    prs.save(path)


def _plan():
    return {
        "slides": [
            {"id": "s1", "section": "title", "title": "New Title 1", "claim": "New claim 1",
             "bullets": ["bullet a"], "note": {"core": "notes 1"}},
            {"id": "s2", "section": "problem", "title": "New Title 2", "claim": "New claim 2",
             "bullets": ["bullet b"], "note": {"core": "notes 2"}},
            {"id": "s3", "section": "results", "title": "New Title 3", "claim": "New claim 3",
             "bullets": ["bullet c"], "note": {"core": "notes 3"}},
        ],
        "edit_map": [{"source": 1, "plan_slide": "s1"}, {"source": 2, "plan_slide": "s2"}],
    }


def main():
    failures = []

    def check(name, cond, detail=""):
        print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not cond else ""))
        if not cond:
            failures.append(name)

    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "starting.pptx")
        out = os.path.join(tmp, "adapted.pptx")
        work = os.path.join(tmp, "work")
        _make_starting_deck(src, n=3)
        before = _sha256(src)

        report = adapt.adapt_starting_deck(_plan(), src, out, work)

        # 1) the original file is untouched
        check("original untouched", _sha256(src) == before)

        # 2) report ok + output exists + keeps the unmapped original slide
        check("adapt ok", report["status"] == "ok", str(report.get("status")))
        check("output exists", os.path.exists(out))
        from pptx import Presentation
        prs = Presentation(out)
        texts = []
        for slide in prs.slides:
            for shape in slide.shapes:
                if shape.has_text_frame:
                    texts.append(shape.text_frame.text)
        joined = "\n".join(texts)
        check("mapped slides rewritten", "New Title 1" in joined and "New Title 2" in joined)
        check("appended slide present", "New Title 3" in joined)
        check("unmapped original kept verbatim", "Original Title 3" in joined)

        # 3) change_log completeness
        log = report["change_log"]
        actions = {e["edit_action"] for e in log}
        check("change_log has keep/modify/append",
              {"keep", "modify", "append"} <= actions, str(actions))
        check("change_log source numbers right",
              any(e["edit_action"] == "modify" and e["source_slide_number"] == 1 for e in log))
        check("change_log.json written", os.path.exists(os.path.join(work, "change_log.json")))

        # 4) missing starting deck -> unavailable, no exception
        missing = adapt.adapt_starting_deck(_plan(), os.path.join(tmp, "nope.pptx"), out, work)
        check("missing deck -> unavailable", missing["status"] == "unavailable")

    print()
    if failures:
        print(f"{len(failures)} failure(s): {failures}")
        return 1
    print("all adapt tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
