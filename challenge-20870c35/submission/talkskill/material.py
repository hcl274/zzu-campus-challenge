"""Read the actual material files so evidence quotes can be verified verbatim.

Text files are read directly; PDFs are extracted with pdftotext when present.
The result is a mapping filename -> full normalized text. Files that cannot be
read are recorded as missing, never guessed.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess

FULLWIDTH_MAP = str.maketrans(
    {
        "（": "(", "）": ")", "，": ",", "。": ".", "：": ":", "；": ";",
        "？": "?", "！": "!", "“": '"', "”": '"', "‘": "'", "’": "'",
        "－": "-", "—": "-", "～": "~", "％": "%", "×": "x", "＃": "#",
    }
)


def normalize_for_match(s: str) -> str:
    """Whitespace-insensitive, case-insensitive, full-width→half-width
    normalization used for verbatim quote checking. Keeps letters, digits and
    punctuation order."""
    s = str(s)
    s = s.translate(FULLWIDTH_MAP)
    s = s.lower()
    return re.sub(r"\s+", "", s)


def _read_text(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def _read_pdf(path: str) -> str:
    pdftotext = shutil.which("pdftotext")
    if not pdftotext:
        return ""
    try:
        r = subprocess.run(
            [pdftotext, "-layout", path, "-"],
            check=True, capture_output=True, text=True, timeout=120,
        )
        return r.stdout or ""
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return ""


def load_material_texts(input_dir: str, materials) -> dict:
    """Return {filename: {'text': ..., 'kind': 'text'|'pdf'|'missing', 'error': ...}}."""
    out = {}
    if not input_dir or not os.path.isdir(input_dir):
        # A missing input directory is recorded, never raised: the pipeline
        # still writes an honest result.json.
        return out
    if not materials:
        # Fall back to every readable file in /input except case.json/task.md.
        materials = [
            f for f in os.listdir(input_dir)
            if f not in ("case.json", "task.md") and os.path.isfile(os.path.join(input_dir, f))
        ]
    for m in materials or []:
        name = str(m)
        if isinstance(m, dict):
            name = str(m.get("path") or m.get("file") or m.get("name") or "")
        if not name:
            continue
        path = name if os.path.isabs(name) else os.path.join(input_dir, name)
        if not os.path.isfile(path):
            out[name] = {"text": "", "kind": "missing", "error": "file not found"}
            continue
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".pdf":
                text = _read_pdf(path)
                out[name] = {"text": text, "kind": "pdf",
                             "error": None if text else "pdftotext produced no text"}
            elif ext in (".md", ".txt", ".json", ".csv", ".tsv", ".yaml", ".yml", ".tex"):
                out[name] = {"text": _read_text(path), "kind": "text", "error": None}
            else:
                # Try as text; binary files simply won't match quotes.
                out[name] = {"text": _read_text(path), "kind": "text", "error": None}
        except Exception as e:  # noqa: BLE001
            out[name] = {"text": "", "kind": "missing", "error": str(e)}
    return out
