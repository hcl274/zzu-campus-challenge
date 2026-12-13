"""Real font metrics (matplotlib FT2Font) + shared geometry primitives.

Replaces the old "CJK 1.0 em / Latin 0.6 em" width heuristics used by
layout.py / validate.py with genuine per-glyph advance widths measured
through matplotlib's bundled FreeType wrapper (:class:`FT2Font`).

Implementation notes
--------------------
* matplotlib is imported lazily (inside functions), so importing this
  module stays cheap and does not force backend initialisation.
* Fonts are probed once, on first use, and cached:
  - Latin text: ``font_path`` when given, otherwise DejaVu Sans; for
    ``italic=True`` the DejaVu Sans Oblique variant is used when the
    caller did not pin a path.
  - CJK runs: the first usable candidate from the ordered list
    (Noto Sans CJK SC/JP/TC, Noto Serif CJK, WenQuanYi Zen/Micro Hei,
    AR PL UMing/KaitiM/SungtiL, Droid Sans Fallback, ...) that is
    registered in ``matplotlib.font_manager`` AND actually contains the
    U+4E2D ("中") glyph.  ``findfont`` is deliberately *not* used for
    probing because it silently falls back to DejaVu Sans for unknown
    families.
* Each maximal run of CJK / non-CJK characters is measured with its own
  font and the segment widths are summed.
* Widths are cached with ``functools.lru_cache`` keyed on
  (text, size_px, italic, font_path); FT2Font objects are cached by path
  and only ``set_size``/``set_text`` are called per measurement.

FT2Font unit conversion (verified against matplotlib's own renderer on
matplotlib 3.10.9 at dpi=72, where 1 pt == 1 px):
* new API (mpl >= 3.9/3.10): ``ft.set_size(size, 72)`` then
  ``width_px = ft.get_width_height()[0] / 64`` (26.6 subpixels); this
  matches ``Text.get_window_extent().width`` to <0.001 px.
* legacy API (older mpl): ``ft.set_size(size)`` then
  ``width_px = sum(ft.get_widths()) * size / ft.units_per_EM``.
Both branches are kept for compatibility; the contract formula
``sum(ft.get_widths()) * size / ft.units_per_EM`` is used verbatim
whenever ``get_widths`` exists.

Fallback
--------
When no CJK font can be found, or a font fails to load/measure, the old
deterministic heuristic is used (CJK 1.0 x size, Latin 0.6 x size,
Latin x 1.08 when italic, space 0.3 x size) and a one-time warning is
printed to stderr.
"""

import re
import sys
from functools import lru_cache

__all__ = [
    "text_width",
    "cjk_width",
    "text_bbox",
    "liang_barsky",
    "seg_hits_rect",
    "bbox_intersect_ratio",
    "font_info",
]

# CJK / full-width character classes.  Mirrors layout._CJK plus the
# halfwidth/fullwidth forms block U+FF00-U+FFEF.
_CJK_RE = re.compile(
    r"[\u2e80-\u9fff\u3040-\u30ff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef]"
)

# Ordered CJK candidates; the first one present in font_manager wins.
_CJK_CANDIDATES = (
    "Noto Sans CJK SC", "Noto Sans CJK JP", "Noto Sans CJK TC",
    "Noto Serif CJK SC", "Noto Serif CJK JP", "Noto Serif CJK TC",
    "WenQuanYi Zen Hei", "WenQuanYi Micro Hei",
    "AR PL UMing CN", "AR PL KaitiM GB", "AR PL SungtiL GB",
    "Droid Sans Fallback",
    "Microsoft YaHei", "SimHei", "PingFang SC",
)

_DEFAULT_LATIN = "DejaVu Sans"
_CJK_PROBE_CHAR = 0x4E2D  # U+4E2D 中

# --- lazily filled font state -------------------------------------------
_probed = False
_latin_path = None   # default Latin font path (DejaVu Sans regular)
_italic_path = None  # DejaVu Sans Oblique, when available
_cjk_path = None     # best available CJK font path (None = not found)
_cjk_found = False
_font_cache = {}     # path -> FT2Font
_warned = False      # heuristic warning printed at most once per process


def _warn_once(msg):
    """Print one stderr warning per process about heuristic fallback."""
    global _warned
    if _warned:
        return
    _warned = True
    print("fontmetrics: falling back to heuristic widths (%s)" % msg,
          file=sys.stderr)


def _font(path):
    """Load (and cache) the FT2Font for *path*; None on failure."""
    if not path:
        return None
    ft = _font_cache.get(path)
    if ft is not None:
        return ft
    try:
        from matplotlib.ft2font import FT2Font
        ft = FT2Font(path)
    except Exception as exc:  # pragma: no cover - platform dependent
        _warn_once("cannot load font %r: %s" % (path, exc))
        return None
    _font_cache[path] = ft
    return ft


def _probe():
    """Probe available fonts once (lazy, cached)."""
    global _probed, _latin_path, _italic_path, _cjk_path, _cjk_found
    if _probed:
        return
    _probed = True

    from matplotlib import font_manager as fm
    from matplotlib.ft2font import FT2Font

    # default Latin font and its oblique variant (italic synthesis).
    try:
        _latin_path = fm.findfont(_DEFAULT_LATIN)
    except Exception:
        _latin_path = None
    try:
        props = fm.FontProperties(family=_DEFAULT_LATIN, style="italic")
        _italic_path = fm.findfont(props)
    except Exception:
        _italic_path = None

    # CJK: never trust findfont here (it silently falls back to DejaVu
    # Sans for unknown families); scan the font manager registry instead
    # and verify that the file actually contains a CJK glyph.
    try:
        ttflist = fm.fontManager.ttflist
    except Exception:
        ttflist = []
    for cand in _CJK_CANDIDATES:
        matches = [f for f in ttflist if f.name.lower() == cand.lower()]
        if not matches:
            continue
        # Prefer Regular/Medium face files (ttc collections register every
        # face under the same name and 'normal' style).
        def _rank(f):
            fn = f.fname.lower()
            if "regular" in fn:
                return 0
            if "medium" in fn:
                return 1
            if f.style.lower() in ("regular", "book", "normal", "light"):
                return 2
            return 3

        matches.sort(key=lambda f: (_rank(f), f.fname))
        path = matches[0].fname
        try:
            ft = FT2Font(path)
            if ft.get_char_index(_CJK_PROBE_CHAR) != 0:
                _cjk_path = path
                _cjk_found = True
                break
        except Exception:
            continue


def _measure(ft, seg, size_px):
    """Advance width of *seg* in px at *size_px* using the cached font."""
    import warnings
    try:
        ft.set_size(size_px, 72)  # dpi=72 -> 1 pt == 1 px
    except TypeError:  # legacy matplotlib: set_size(size) only
        ft.set_size(size_px)
    # Missing glyphs fall back to .notdef advances inside FT2Font and
    # emit one UserWarning per call; we detect missing glyphs ourselves,
    # so silence that noise here.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        ft.set_text(seg)
        if hasattr(ft, "get_widths"):
            # contract formula; font units -> px at the requested size
            return sum(ft.get_widths()) * size_px / ft.units_per_EM
        # matplotlib >= 3.9: 26.6-subpixel string extent; /64 -> px.
        # Verified against the Agg renderer at dpi=72 (agreement < 0.001 px).
        width_266, _height_266 = ft.get_width_height()
        return width_266 / 64.0


def _missing_chars(ft, seg):
    """Set of chars in *seg* that have no glyph in *ft* (spaces ignored)."""
    return {c for c in seg if not c.isspace()
            and ft.get_char_index(ord(c)) == 0}


def _segments(text):
    """Split *text* into maximal (kind, run) pairs: 'cjk' or 'latin'."""
    out = []
    for ch in text:
        kind = "cjk" if _CJK_RE.match(ch) else "latin"
        if out and out[-1][0] == kind:
            out[-1][1].append(ch)
        else:
            out.append([kind, [ch]])
    return [(k, "".join(buf)) for k, buf in out]


def _heuristic_width(text, size_px, italic):
    """Deterministic fallback: CJK 1.0em, Latin 0.6em (x1.08 italic),
    space 0.3em."""
    lat = 0.6 * size_px * (1.08 if italic else 1.0)
    w = 0.0
    for ch in text:
        if _CJK_RE.match(ch):
            w += size_px
        elif ch == " ":
            w += 0.3 * size_px
        else:
            w += lat
    return w


def _measure_with_fallback(primary, alt, seg, size_px, italic):
    """Measure *seg* run-by-run: chars present in *primary* use it, chars
    present only in *alt* use *alt*, the rest use the heuristic."""
    w = 0.0
    cur_kind = None
    cur = []

    def flush():
        nonlocal w
        if not cur:
            return
        s = "".join(cur)
        if cur_kind == "primary":
            w += _measure(primary, s, size_px)
        elif cur_kind == "alt":
            w += _measure(alt, s, size_px)
        else:
            _warn_once("no available font covers %r" % s)
            w += _heuristic_width(s, size_px, italic)

    for ch in seg:
        if ch.isspace() or primary.get_char_index(ord(ch)) != 0:
            k = "primary"
        elif alt.get_char_index(ord(ch)) != 0:
            k = "alt"
        else:
            k = "heur"
        if k != cur_kind:
            flush()
            cur = []
            cur_kind = k
        cur.append(ch)
    flush()
    return w


def _line_width(line, size_px, italic, font_path):
    """Measure a single-line string (no newlines), segment by segment."""
    latin_ft = None
    if font_path:
        latin_ft = _font(font_path)
        if latin_ft is None:
            _warn_once("explicit font_path failed to load")
    if latin_ft is None:
        if italic and _italic_path:
            latin_ft = _font(_italic_path)
        if latin_ft is None:
            latin_ft = _font(_latin_path)
    cjk_ft = _font(_cjk_path)

    total = 0.0
    for kind, seg in _segments(line):
        if kind == "cjk":
            if cjk_ft is not None and not _missing_chars(cjk_ft, seg):
                try:
                    total += _measure(cjk_ft, seg, size_px)
                except Exception as exc:
                    _warn_once("CJK measurement failed for %r: %s" % (seg, exc))
                    total += size_px * len(seg)
            else:
                # CJK font absent, or it lacks this exotic CJK run:
                # try the Latin font, then the heuristic (1 em / char).
                if cjk_ft is None:
                    _warn_once("no CJK font available in this environment")
                if latin_ft is not None and not _missing_chars(latin_ft, seg):
                    try:
                        total += _measure(latin_ft, seg, size_px)
                    except Exception:
                        total += size_px * len(seg)
                else:
                    _warn_once("no available font covers %r" % seg)
                    total += size_px * len(seg)
            continue

        # Latin segment
        if latin_ft is None:
            _warn_once("no usable Latin font")
            total += _heuristic_width(seg, size_px, italic)
            continue
        try:
            missing = _missing_chars(latin_ft, seg)
            if missing and cjk_ft is not None:
                # Re-measure with per-char font fallback (a pinned Latin
                # font may not cover every script; .notdef advances are
                # not real widths).
                total += _measure_with_fallback(latin_ft, cjk_ft, seg,
                                                size_px, italic)
            elif missing:
                _warn_once("no available font covers %r" % seg)
                total += _heuristic_width(seg, size_px, italic)
            else:
                total += _measure(latin_ft, seg, size_px)
        except Exception as exc:
            _warn_once("Latin measurement failed for %r: %s" % (seg, exc))
            total += _heuristic_width(seg, size_px, italic)
    return total


@lru_cache(maxsize=8192)
def text_width(text: str, size_px: float, italic: bool = False,
               font_path: str | None = None) -> float:
    """Real measurement of *text* width in px at *size_px*.

    Uses matplotlib font_manager + FT2Font.  The default font is
    DejaVu Sans; CJK runs are measured with the best CJK font found in
    the sandbox (Noto Sans CJK / WenQuanYi / AR PL / Droid Sans
    Fallback).  Each maximal font-contiguous segment is measured
    separately and the segment widths are summed, so mixed
    Chinese/Latin text uses the right advance width per glyph.  Fonts
    are initialised lazily and results are lru_cached.

    For multi-line input the width is the maximum line width
    (advance widths of a single rendered line are what collision /
    wrap checks need).

    Fallback: if no CJK font exists or measurement fails, the
    deterministic heuristic (CJK 1.0 x size, Latin 0.6 x size,
    italic Latin x 1.08) is used and a one-time warning is printed to
    stderr.
    """
    text = str(text)
    size_px = float(size_px)
    if not text or size_px <= 0:
        return 0.0
    _probe()
    return max((_line_width(line, size_px, italic, font_path)
                for line in text.split("\n")), default=0.0)


def cjk_width(size_px: float) -> float:
    """Measured width of a single CJK character (≈ size, real metric)."""
    return text_width("中", size_px)


def text_bbox(x: float, y: float, text: str, size_px: float,
              anchor: str = "start") -> tuple:
    """Return (x0, y0, x1, y1) for *text* anchored at (x, y).

    anchor ∈ {start, middle, end}: x0 = x - w*a with a = 0 / 0.5 / 1,
    w = text_width(text, size_px).  Vertical convention matches the
    existing validate.py usage: y0 = y - 0.85*size, y1 = y + 0.15*size.
    """
    if anchor not in ("start", "middle", "end"):
        raise ValueError("anchor must be one of {start, middle, end}, got %r"
                         % (anchor,))
    w = text_width(text, size_px)
    a = {"start": 0.0, "middle": 0.5, "end": 1.0}[anchor]
    x0 = x - w * a
    y0 = y - 0.85 * size_px
    y1 = y + 0.15 * size_px
    return (x0, y0, x0 + w, y1)


def liang_barsky(seg, rect) -> bool:
    """Liang-Barsky clip test: does segment seg=((x0,y0),(x1,y1))
    intersect the AABB rect=(x0,y0,x1,y1)?  Boundary contact counts.
    Degenerate (zero-length) segments are tested as points; an empty or
    inverted rect is always False."""
    (x0, y0), (x1, y1) = seg
    rx0, ry0, rx1, ry1 = rect
    if rx0 > rx1 or ry0 > ry1:
        return False
    dx = x1 - x0
    dy = y1 - y0
    p = (-dx, dx, -dy, dy)
    q = (x0 - rx0, rx1 - x0, y0 - ry0, ry1 - y0)
    u1, u2 = 0.0, 1.0
    for pi, qi in zip(p, q):
        if pi == 0:
            if qi < 0:  # parallel and outside
                return False
        else:
            r = qi / pi
            if pi < 0:
                u1 = max(u1, r)
            else:
                u2 = min(u2, r)
            if u1 > u2:
                return False
    return True


def seg_hits_rect(seg, rect, inset: float = 0.0) -> bool:
    """True if *seg* intersects *rect* shrunk inward by *inset* on every
    side (used for edge-vs-text collision with a safety margin)."""
    rx0, ry0, rx1, ry1 = rect
    rx0 += inset
    ry0 += inset
    rx1 -= inset
    ry1 -= inset
    if rx0 > rx1 or ry0 > ry1:  # shrunk away entirely
        return False
    return liang_barsky(seg, (rx0, ry0, rx1, ry1))


def bbox_intersect_ratio(a, b) -> float:
    """Intersection area / min(area(a), area(b)) for AABBs a,b given as
    (x0, y0, x1, y1).  Returns 0 when either area is <= 0."""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    area_a = max(0.0, ax1 - ax0) * max(0.0, ay1 - ay0)
    area_b = max(0.0, bx1 - bx0) * max(0.0, by1 - by0)
    if area_a <= 0 or area_b <= 0:
        return 0.0
    iw = min(ax1, bx1) - max(ax0, bx0)
    ih = min(ay1, by1) - max(ay0, by0)
    if iw <= 0 or ih <= 0:
        return 0.0
    return (iw * ih) / min(area_a, area_b)


def font_info() -> dict:
    """Diagnostic snapshot of the font environment (lazy probe)."""
    _probe()
    cjk_present = []
    try:
        from matplotlib import font_manager as fm
        pat = re.compile(r"(noto sans cjk|wenquanyi|wqy|ar pl|"
                         r"droid sans fallback)", re.I)
        seen = set()
        for f in fm.fontManager.ttflist:
            if pat.search(f.name) and f.fname not in seen:
                seen.add(f.fname)
                cjk_present.append((f.name, f.fname))
    except Exception:
        cjk_present = []
    return {
        "latin_path": _latin_path,
        "italic_path": _italic_path,
        "cjk_path": _cjk_path,
        "cjk_found": _cjk_found,
        "cjk_candidates_present": cjk_present,
        "heuristic_used": _warned,
    }
