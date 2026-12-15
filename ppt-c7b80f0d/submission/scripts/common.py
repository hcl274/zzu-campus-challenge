"""Shared helpers for the paper-to-PPT pipeline.

Harbor runtime contract: input under /input, work under /app/work, final artifacts
under /app/output. Every script also accepts explicit paths, so the identical code
runs locally for development and testing.
"""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from pathlib import Path

# --------------------------------------------------------------------------- #
# JSON I/O
# --------------------------------------------------------------------------- #
def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(obj, path):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return str(p)


def read_text(path, default=""):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return default


# --------------------------------------------------------------------------- #
# Text utilities
# --------------------------------------------------------------------------- #
def norm(s):
    if s is None:
        return ""
    return " ".join(str(s).split())


def has_cjk(s):
    return any(
        "\u4e00" <= c <= "\u9fff" or "\u3400" <= c <= "\u4dbf"
        or "\uf900" <= c <= "\ufaff" or "\u3040" <= c <= "\u30ff"
        for c in (s or "")
    )


# --------------------------------------------------------------------------- #
# Rough text-fit estimation (used before rendering; rendering QA is authoritative)
# --------------------------------------------------------------------------- #
def est_chars_per_line(font_size_pt, box_width_in):
    # Conservative average glyph advance for mixed CJK/Latin body text.
    advance_in = (font_size_pt / 72.0) * 0.95
    return max(1, int(box_width_in / advance_in))


def est_lines(text, font_size_pt, box_width_in):
    total = 0
    for para in str(text).split("\n"):
        n = len(para)
        if n == 0:
            total += 1
            continue
        per_line = est_chars_per_line(font_size_pt, box_width_in)
        total += (n + per_line - 1) // per_line
    return total


def est_height_in(lines, font_size_pt, line_spacing=1.25):
    return lines * font_size_pt / 72.0 * line_spacing


# --------------------------------------------------------------------------- #
# CJK typeface (python-pptx sets only the latin typeface via run.font.name)
# --------------------------------------------------------------------------- #
def set_run_font(run, latin=None, east_asian=None):
    """Set latin and East-Asian typefaces on a pptx run.

    python-pptx's ``run.font.name`` writes ``a:latin`` only; East-Asian text needs
    ``a:ea``, otherwise PowerPoint/LibreOffice substitute fonts and layout drifts.
    Also tags the run ``lang="zh-CN"`` so CJK line-breaking kinsoku rules apply
    (otherwise PowerPoint wraps CJK by Latin rules and a lone "。" or "、" can land
    at a line head).
    """
    from pptx.oxml.ns import qn

    if latin:
        run.font.name = latin
    if east_asian:
        rPr = run._r.get_or_add_rPr()
        ea = rPr.find(qn("a:ea"))
        if ea is None:
            ea = rPr.makeelement(qn("a:ea"), {})
            rPr.append(ea)
        ea.set("typeface", east_asian)
        if has_cjk(east_asian) or "CJK" in (east_asian or "") or "Noto" in (east_asian or ""):
            lang = rPr.find(qn("a:lang"))
            if lang is None:
                lang = rPr.makeelement(qn("a:lang"), {})
                rPr.insert(0, lang)
            lang.set("lang", "zh-CN")
    return run


def strip_trailing_punct(text):
    """Strip trailing full stops / ellipses that otherwise wrap to their own line."""
    import re
    return re.sub(r"[。．.…，,、;；:：]\s*$", "", str(text).rstrip())


def set_para_font(paragraph, latin=None, east_asian=None, size=None, bold=None, color=None):
    for run in paragraph.runs:
        set_run_font(run, latin, east_asian)
        if size is not None:
            run.font.size = size
        if bold is not None:
            run.font.bold = bold
        if color is not None:
            run.font.color.rgb = color
    return paragraph


# --------------------------------------------------------------------------- #
# Path resolution
# --------------------------------------------------------------------------- #
def default_dirs():
    return {"input": "/input", "work": "/app/work", "output": "/app/output"}


def find_file(name, roots):
    """Locate a file by name under any of `roots` (shallow recursive)."""
    for r in roots:
        if not r or not Path(r).exists():
            continue
        direct = Path(r) / name
        if direct.exists():
            return str(direct)
        for cand in Path(r).rglob(name):
            return str(cand)
    return None


def ensure_dir(path):
    Path(path).mkdir(parents=True, exist_ok=True)
    return str(path)
