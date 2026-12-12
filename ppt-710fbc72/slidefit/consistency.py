"""Scientific-content consistency check between source and built deck."""
import re

from . import utils

_NUM_UNIT = re.compile(
    r"\d+(?:\.\d+)?\s*(?:%|kPa|MPa|Pa|nm|µm|μm|mm|cm|m|°C|℃|K|mol|mM|µM|μM|nM|s|min|h|g|mg|kg|mL|L|Hz|GHz|MHz|V|A|W|eV|pH)"
)
_FIG = re.compile(r"(?i)\b(?:fig(?:ure)?\.?|图|表|table\.?)\s*\d+[a-z]?")
_NUM = re.compile(r"\d+(?:\.\d+)?")


def _tokens(text):
    text = text or ""
    return {
        "num_unit": sorted(set(m.group(0) for m in _NUM_UNIT.finditer(text))),
        "fig": sorted(set(m.group(0) for m in _FIG.finditer(text))),
        "numbers": sorted(set(m.group(0) for m in _NUM.finditer(text))),
    }


def _source_text(inventory):
    parts = []
    paper = inventory.get("paper") or {}
    parts.append(paper.get("title", ""))
    parts.append(paper.get("abstract", ""))
    for s in paper.get("sections", []):
        parts.append(s.get("heading", ""))
        parts.append(s.get("text", ""))
    deck = inventory.get("deck") or {}
    for s in deck.get("slides", []):
        parts.append(s.get("title", ""))
        parts.extend(s.get("body", []))
        parts.append(s.get("notes", ""))
    return " ".join(parts)


def _deck_text(pptx_path):
    from pptx import Presentation
    prs = Presentation(pptx_path)
    parts = []
    for slide in prs.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                parts.append(shape.text_frame.text)
        try:
            if slide.has_notes_slide:
                parts.append(slide.notes_slide.notes_text_frame.text)
        except Exception:
            pass
    return " ".join(parts)


def check_consistency(inventory, pptx_path):
    """Compare protected tokens (numbers/units, figure/table ids) source vs deck."""
    src = _tokens(_source_text(inventory))
    out = _tokens(_deck_text(pptx_path))
    missing_fig = [x for x in src["fig"] if x not in out["fig"]]
    missing_num_unit = [x for x in src["num_unit"] if x not in out["num_unit"]]
    # numbers in output but not in source (potential fabrication; best-effort,
    # includes slide numbers/boilerplate so treat as "review" not "error")
    new_numbers = [x for x in out["numbers"] if x not in src["numbers"]][:40]
    return {
        "source_fig_tokens": len(src["fig"]),
        "output_fig_tokens": len(out["fig"]),
        "missing_fig": missing_fig,
        "missing_num_unit": missing_num_unit[:60],
        "new_numbers_in_output": new_numbers,
        "verdict": "ok" if not missing_fig and not missing_num_unit else "review",
    }
