#!/usr/bin/env python3
"""Dump a starting deck's per-slide content so the agent can plan edits.

In ``mode=edit`` the agent must classify every original slide as keep / edit /
drop before writing deck_spec. This tool is the agent's "eyes": it lists, for
each slide, its layout, every shape (placeholder idx/type, shape name, text), the
speaker notes, and the image count — without modifying the file.

Usage:
    python3 scripts/inspect_deck.py --pptx starting_deck.pptx --out work/starting_pages.json

Output is a JSON list of pages (1-based index == ``existing`` in deck_spec).
"""
from __future__ import annotations

import argparse
from pathlib import Path

from common import write_json


def _ph_type_name(ph):
    try:
        return str(ph.placeholder_format.type).split(".")[-1].lower()
    except Exception:
        return None


def inspect(pptx):
    from pptx import Presentation
    prs = Presentation(str(pptx))
    pages = []
    for i, slide in enumerate(prs.slides):
        shapes = []
        for sh in slide.shapes:
            entry = {"name": sh.name, "shape_type": str(sh.shape_type)}
            if sh.has_text_frame:
                entry["text"] = sh.text_frame.text
            if sh.has_table:
                entry["table"] = {"rows": len(sh.table.rows), "cols": len(sh.table.columns)}
            try:
                if sh.is_placeholder:
                    entry["ph_type"] = _ph_type_name(sh)
                    entry["ph_idx"] = sh.placeholder_format.idx
            except Exception:
                pass
            shapes.append(entry)
        notes = ""
        try:
            if slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame.text
        except Exception:
            pass
        pages.append({
            "index": i + 1,
            "layout": slide.slide_layout.name,
            "shapes": shapes,
            "notes": notes,
            "image_count": sum(1 for sh in slide.shapes
                               if str(sh.shape_type) in ("PICTURE (13)", "PICTURE")),
            "title_hint": (slide.shapes.title.text if slide.shapes.title else ""),
        })
    return {"slide_count": len(pages), "pages": pages}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--out", default="work/starting_pages.json")
    args = ap.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    result = inspect(args.pptx)
    write_json(result, out)
    n = result["slide_count"]
    print(f"inspected {n} slides -> {out}")
    for p in result["pages"]:
        title = p["title_hint"] or (p["shapes"][0].get("text", "")[:40] if p["shapes"] else "")
        print(f"  [{p['index']:>2}] {p['layout']:<28} | {title[:50]}")


if __name__ == "__main__":
    main()
