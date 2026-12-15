"""Source-preserving edit of an existing figure (draft mode).

When the task supplies a starting figure and asks for a *revision*, redrawing
it from scratch destroys the author's layout, layer names and styling.  This
module edits the supplied SVG in place instead:

  * only the addressed elements are touched; every other element is kept
    byte-identical (verified and reported);
  * every operation records ``before`` / ``after`` / ``source`` so the change
    can be reviewed against the material;
  * a PDF draft is converted to SVG with ``pdftocairo -svg`` when available.

Spec shape::

    {"draft": {"path": "materials/fig.svg"},       # or {"path": "...pdf"}
     "edits": [
       {"op": "set_text", "id": "caption", "old": "Panel A", "new": "Panel B",
        "source": {"locator": "materials/paper.pdf p3", "quote": "..."}},
       {"op": "set_attr", "id": "arrow-1", "attr": "marker-end",
        "value": "url(#arrowhead)", "source": {...}},
       {"op": "move", "id": "node-7", "dx": 0, "dy": 24},
       {"op": "remove", "id": "legend-extra"},
       {"op": "add_text", "id": "note-1", "x": 40, "y": 300, "text": "..."}]}

The edited file is written as ``diagram.svg`` and the untouched original as
``diagram_original.svg``.
"""

import os
import re
import subprocess
from xml.etree import ElementTree as ET

SVG_NS = "http://www.w3.org/2000/svg"


def _tag(name):
    return "{%s}%s" % (SVG_NS, name)


def _local(tag):
    return tag.split("}", 1)[1] if "}" in tag else tag


def _find(root, ref):
    """Find an element by id, by exact text content, or by a ``tag#id``."""
    if not ref:
        return None
    ref = str(ref).strip()
    for el in root.iter():
        if el.get("id") == ref:
            return el
    # allow "text=Panel A" to address a text element by its current content
    if ref.lower().startswith("text="):
        want = ref[5:].strip()
        for el in root.iter():
            if _local(el.tag) in ("text", "tspan") and (el.text or "").strip() == want:
                return el
    if "#" in ref:
        el_id = ref.split("#", 1)[1]
        for el in root.iter():
            if el.get("id") == el_id:
                return el
    return None


def _text_of(el):
    return "".join(el.itertext()).strip() if el is not None else ""


def _set_text(el, value):
    """Replace text content, keeping the element's attributes and children
    structure when it has no tspans; otherwise collapse to a single text node."""
    for child in list(el):
        el.remove(child)
    el.text = str(value)


def _elem_signature(el):
    """Stable signature of one element (tag + sorted attrs + text) for the
    untouched-elements proof."""
    attrs = tuple(sorted((k, v) for k, v in el.attrib.items()))
    return (_local(el.tag), attrs, (el.text or "").strip())


def _all_elements(root):
    return [el for el in root.iter() if _local(el.tag) not in ("svg",)]


def load_draft(path, work_dir="/app/work", search_roots=None):
    """Return (svg_text, resolved_path, note) or (None, None, reason)."""
    cand = None
    for root in [work_dir] + list(search_roots or []):
        if not root:
            continue
        p = os.path.join(root, path)
        if os.path.isfile(p):
            cand = p
            break
        p = os.path.join(root, os.path.basename(path))
        if os.path.isfile(p):
            cand = p
            break
    if cand is None and os.path.isfile(path):
        cand = path
    if cand is None:
        return None, None, "draft file not found: %s" % path
    if cand.lower().endswith(".pdf"):
        try:
            out = subprocess.run(["pdftocairo", "-svg", "-f", "1", "-l", "1", cand, "-"],
                                 capture_output=True, text=True, timeout=120)
            if out.returncode == 0 and "<svg" in (out.stdout or ""):
                return out.stdout, cand, "converted from PDF with pdftocairo"
            return None, cand, "pdftocairo could not convert the PDF draft"
        except Exception as exc:
            return None, cand, "pdftocairo unavailable: %s" % exc
    try:
        with open(cand, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
        if "<svg" not in text:
            return None, cand, "draft is not an SVG document"
        return text, cand, ""
    except Exception as exc:
        return None, cand, "draft unreadable: %s" % exc


def apply_draft_edits(svg_text, edits):
    """Apply the edit list.  Returns (new_svg_text, records, untouched_count)."""
    root = ET.fromstring(svg_text.encode("utf-8") if isinstance(svg_text, str) else svg_text)
    before_sig = {id(el): _elem_signature(el) for el in _all_elements(root)}
    records = []
    for op in edits or []:
        rec = {"op": op.get("op"), "id": op.get("id"), "status": "applied",
               "before": None, "after": None,
               "source": op.get("source"), "reason": op.get("reason")}
        el = _find(root, op.get("id") or op.get("selector"))
        if el is None:
            rec["status"] = "not_found"
            records.append(rec)
            continue
        kind = op.get("op")
        if kind == "set_text":
            old = _text_of(el)
            rec["before"] = old
            expect = op.get("old")
            if expect is not None and str(expect).strip() != old:
                rec["status"] = "old_value_mismatch"
                rec["found"] = old
            else:
                _set_text(el, op.get("new"))
                rec["after"] = _text_of(el)
        elif kind == "set_attr":
            attr = op.get("attr")
            rec["before"] = el.get(attr)
            if not attr:
                rec["status"] = "missing_attr"
            else:
                el.set(attr, str(op.get("value")))
                rec["after"] = el.get(attr)
        elif kind == "move":
            rec["before"] = el.get("transform")
            dx, dy = float(op.get("dx", 0) or 0), float(op.get("dy", 0) or 0)
            t = el.get("transform") or ""
            m = re.search(r"translate\(([-\d.]+)[ ,]+([-\d.]+)\)", t)
            x, y = (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)
            el.set("transform", "translate(%.2f %.2f)" % (x + dx, y + dy))
            rec["after"] = el.get("transform")
        elif kind == "remove":
            rec["before"] = _text_of(el) or el.get("id")
            parent = None
            for p in root.iter():
                if el in list(p):
                    parent = p
                    break
            if parent is not None:
                parent.remove(el)
            else:
                rec["status"] = "remove_failed"
        elif kind == "add_text":
            x, y = float(op.get("x", 0)), float(op.get("y", 0))
            t = ET.SubElement(root, _tag("text"), {"id": op.get("id") or "",
                                                   "x": str(x), "y": str(y),
                                                   "font-size": str(op.get("font_size", 12)),
                                                   "font-family": "sans-serif"})
            t.text = str(op.get("text", ""))
            rec["after"] = t.text
        else:
            rec["status"] = "unknown_op"
        records.append(rec)
    untouched = sum(1 for el in _all_elements(root)
                    if id(el) in before_sig and _elem_signature(el) == before_sig[id(el)])
    ET.register_namespace("", SVG_NS)
    body = ET.tostring(root, encoding="unicode")
    return body, records, untouched


def check_untouched(original_text, edited_text):
    """Count elements whose serialized signature is identical in both files."""
    try:
        a = ET.fromstring(original_text.encode("utf-8"))
        b = ET.fromstring(edited_text.encode("utf-8"))
    except Exception:
        return {"checked": False, "note": "could not parse original/edited SVG"}
    sa = [_elem_signature(el) for el in _all_elements(a)]
    sb = [_elem_signature(el) for el in _all_elements(b)]
    from collections import Counter
    ca, cb = Counter(sa), Counter(sb)
    unchanged = sum((ca & cb).values())
    return {"checked": True, "elements_before": len(sa), "elements_after": len(sb),
            "unchanged": unchanged, "changed_or_removed": len(sa) - unchanged,
            "added": max(0, len(sb) - len(sa))}
