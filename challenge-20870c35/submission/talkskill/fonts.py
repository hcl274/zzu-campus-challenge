"""Font selection with an honest fallback chain.

The deck must stay editable and must render CJK. If the preferred font is not
installed, LibreOffice silently substitutes one — which can change metrics and
break the overflow estimates. We probe ``fc-list`` once and pick the first
installed candidate; ``TALK_CJK_FONT`` / ``TALK_LATIN_FONT`` override.
"""
from __future__ import annotations

import os
import subprocess

CJK_CANDIDATES = [
    "Noto Sans CJK SC", "Noto Sans CJK", "Source Han Sans SC", "Source Han Sans CN",
    "WenQuanYi Zen Hei", "WenQuanYi Micro Hei", "Microsoft YaHei", "SimHei",
    "Droid Sans Fallback", "Arial Unicode MS",
]
LATIN_CANDIDATES = ["Calibri", "Carlito", "Liberation Sans", "DejaVu Sans", "Arial"]

_DEFAULT_CJK = "Noto Sans CJK SC"
_DEFAULT_LATIN = "Calibri"


def _installed_families(lang=None):
    try:
        args = ["fc-list"]
        if lang:
            args.append(f":lang={lang}")
        args.append("family")
        r = subprocess.run(args, capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            return set()
        fams = set()
        for line in (r.stdout or "").splitlines():
            for part in line.split(","):
                if part.strip():
                    fams.add(part.strip())
        return fams
    except Exception:  # noqa: BLE001
        return set()


def pick_cjk_font():
    env = os.environ.get("TALK_CJK_FONT")
    if env:
        return env
    fams = _installed_families("zh")
    for cand in CJK_CANDIDATES:
        if cand in fams:
            return cand
    for fam in sorted(fams):
        if any(k in fam for k in ("CJK", "Han", "Hei", "Song", "Ming", "Kai", "YaHei", "Droid")):
            return fam
    return _DEFAULT_CJK


def pick_latin_font():
    env = os.environ.get("TALK_LATIN_FONT")
    if env:
        return env
    fams = _installed_families("en")
    for cand in LATIN_CANDIDATES:
        if cand in fams:
            return cand
    return _DEFAULT_LATIN


CJK_FONT = pick_cjk_font()
LATIN_FONT = pick_latin_font()
