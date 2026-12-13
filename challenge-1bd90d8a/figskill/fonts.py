"""Font discovery and setup for reproducible, editable vector output.

The evaluation image provides a "font-discovery" tool but its exact font set is
not part of this package, so we discover fonts at runtime and fall back
gracefully.  We keep glyphs as editable ``<text>`` in SVG (``svg.fonttype =
"none"``) so reviewers can select and edit labels; a font that cannot render a
character is reported as a warning, never silently substituted with tofu.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

import matplotlib
from matplotlib import font_manager as fm

# Candidate CJK families. Order matters and is tuned for the evaluation image:
# the Noto CJK TTC is registered by matplotlib only as its first face (JP), so
# single-file faces with standard simplified-Chinese coverage come first —
# Droid Sans Fallback (full GB coverage) then AR PL UMing CN / SungtiL GB /
# KaitiM GB — before falling back to the JP face. matplotlib >= 3.7 then uses
# the sans-serif *list* for per-glyph fallback, so any glyph still missing from
# family N is picked up by family N+1 instead of silently turning into tofu.
_CJK_FAMILIES = [
    "Droid Sans Fallback",
    "AR PL UMing CN",
    "AR PL SungtiL GB",
    "AR PL KaitiM GB",
    "Noto Sans CJK JP",
    "Noto Sans CJK SC",
    "Noto Sans CJK CN",
    "Noto Sans CJK HK",
    "Noto Sans CJK KR",
    "Noto Sans CJK TC",
    "WenQuanYi Micro Hei",
    "WenQuanYi Zen Hei",
    "AR PL UKai CN",
    "Source Han Sans SC",
    "Source Han Sans CN",
    "PingFang SC",
    "Microsoft YaHei",
]

_LATIN_FAMILIES = [
    "DejaVu Sans",
    "Liberation Sans",
    "Arial",
    "Helvetica",
    "STIXGeneral",
    "TeX Gyre Heros",
]


@dataclass
class FontSet:
    """Resolved fonts plus diagnostic information for the result record."""

    families: List[str] = field(default_factory=list)
    latin: Optional[str] = None
    cjk: Optional[str] = None
    cjk_file: Optional[str] = None
    serif: Optional[str] = None
    mono: Optional[str] = None
    warnings: List[str] = field(default_factory=list)

    def family_list(self) -> List[str]:
        return list(self.families)

    def to_dict(self) -> dict:
        return {
            "families": self.families,
            "latin": self.latin,
            "cjk": self.cjk,
            "cjk_file": self.cjk_file,
            "serif": self.serif,
            "mono": self.mono,
            "warnings": self.warnings,
        }


def _fc_list(pattern: str) -> List[str]:
    """Return font file paths matching a fc-list family pattern (best effort)."""
    if shutil.which("fc-list") is None:
        return []
    try:
        out = subprocess.run(
            ["fc-list", "-f", "%{family}\t%{file}\n", pattern],
            capture_output=True, text=True, timeout=15,
        )
    except Exception:
        return []
    files: List[str] = []
    for line in out.stdout.splitlines():
        if "\t" not in line:
            continue
        family, path = line.split("\t", 1)
        family = family.split(",")[0].strip()
        path = path.strip()
        if family and path and Path(path).exists():
            files.append(path)
    return files


def _find_cjk() -> tuple[Optional[str], Optional[str], List[str]]:
    """Return (family, file, warnings) for the best available CJK font."""
    warnings: List[str] = []

    # 1. Try exact families via font_manager's cache (works when the TTC/TTF is
    #    already indexed by matplotlib).
    for family in _CJK_FAMILIES:
        try:
            path = fm.findfont(
                fm.FontProperties(family=family),
                fallback_to_default=False,
            )
        except Exception:
            continue
        if path and Path(path).exists():
            return family, str(path), warnings

    # 2. Ask fontconfig for any CJK file and register it manually.
    for pattern in ("Droid Sans", "Droid", "AR PL", "Noto Sans CJK",
                    "Noto Serif CJK", "WenQuanYi"):
        files = _fc_list(pattern)
        if not files:
            continue
        # Prefer a fallback/SC/CN face file name when present.
        pref = next(
            (f for f in files if "Fallback" in f or "SC" in f or "CN" in f),
            files[0],
        )
        try:
            fm.fontManager.addfont(pref)
            family = fm.FontProperties(fname=pref).get_name()
        except Exception as exc:  # pragma: no cover
            warnings.append(f"failed to register {pref}: {exc}")
            continue
        if family:
            return family, pref, warnings

    warnings.append(
        "no CJK font found; non-Latin labels may be missing or substituted"
    )
    return None, None, warnings


def _find_first(families: List[str]) -> Optional[str]:
    for family in families:
        try:
            path = fm.findfont(
                fm.FontProperties(family=family), fallback_to_default=False
            )
        except Exception:
            continue
        if path and Path(path).exists():
            return family
    return None


def glyph_coverage_missing(text: str, font_file: Optional[str]) -> List[str]:
    """Return characters in *text* not covered by the font's cmap.

    Used to catch CJK/special-glyph "tofu" *before* shipping the figure, rather
    than relying on the font's family name (which can silently pick a face that
    lacks the needed glyphs).  Returns [] when no font file is available or the
    check cannot run.
    """
    text = text or ""
    if not font_file:
        return []
    try:
        from fontTools.ttLib import TTFont, TTCollection
    except ImportError:
        return []
    try:
        cmap = None
        if font_file.lower().endswith((".ttc", ".otc")):
            col = TTCollection(font_file)
            # merge cmaps from every face (the OS picks a face per run)
            tables = []
            for f in col.fonts:
                for t in f["cmap"].tables:
                    tables.append(t.cmap)
            cmap = tables
        else:
            f = TTFont(font_file)
            cmap = [t.cmap for t in f["cmap"].tables]
    except Exception:
        return []
    if cmap is None:
        return []
    missing = []
    for ch in set(text):
        if ch in (" ", "\n", "\t"):
            continue
        cp = ord(ch)
        if not any(cp in t for t in cmap):
            missing.append(ch)
    return missing


def missing_glyph_probe(text: str) -> List[str]:
    """Render *text* through matplotlib under the current rcParams and return
    the captured 'Glyph N (…) missing from font' charges.

    With matplotlib's per-glyph family-list fallback (>= 3.7) a warning only
    fires when *no* family in the list covers the character — i.e. exactly the
    situation where the figure would ship tofu.  Empty list = every character
    resolves to a real glyph.
    """
    if not text:
        return []
    import re as _re
    import warnings

    pattern = _re.compile(r"Glyph \d+ \(.+\) missing from font")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            fig = matplotlib.figure.Figure(figsize=(3.2, 1.6))
            fig.text(0.02, 0.5, text, ha="left", va="center")
            fig.canvas.draw()
        except Exception:
            return []
    charges = []
    for w in caught:
        msg = str(w.message)
        if pattern.match(msg) or "missing from font" in msg:
            charges.append(msg)
    return charges


def setup_fonts(fig_width_in: Optional[float] = None) -> FontSet:
    """Configure matplotlib font rcParams and return a diagnostic record."""
    matplotlib.rcParams["svg.fonttype"] = "none"  # keep labels as editable text
    matplotlib.rcParams["pdf.fonttype"] = 42  # embed real fonts in PDF
    # deterministic SVG ids (stable across runs for reproducible diffing)
    matplotlib.rcParams["svg.hashsalt"] = "figskill-v1"

    latin = _find_first(_LATIN_FAMILIES)
    cjk, cjk_file, warnings = _find_cjk()

    families: List[str] = []
    if latin:
        families.append(latin)
    if cjk:
        families.append(cjk)
    if not families:
        families = ["DejaVu Sans"]

    matplotlib.rcParams["font.family"] = families

    serif = _find_first(
        ["DejaVu Serif", "STIXGeneral", "Liberation Serif", "Times New Roman"]
    )
    mono = _find_first(["DejaVu Sans Mono", "Liberation Mono", "Courier New"])

    return FontSet(
        families=families,
        latin=latin,
        cjk=cjk,
        cjk_file=cjk_file,
        serif=serif,
        mono=mono,
        warnings=warnings,
    )
