# -*- coding: utf-8 -*-
"""Source-preserving local edits for existing SVG / PPTX artwork.

Pure Python standard library (re, zipfile, shutil, os, io).  No pip
dependencies, no XML re-serialisation.

Design contract
---------------
Every edit is a *local* string edit and everything else is kept verbatim:

* SVG  -- the file is read as bytes and only the targeted element's text
  content / fill attribute is rewritten.  The output file equals the input
  file with exactly those substitutions applied; every other byte (line
  endings, indentation, attribute quoting, comments, CDATA, entities,
  namespace prefixes, self-closing tags) is preserved.

* PPTX -- the package is re-written with ``zipfile``.  Only the slide XML
  entries (``ppt/slides/slideN.xml``) that actually contain a hit are
  changed inside their ``<a:t>...</a:t>`` runs and recompressed with zlib;
  every other zip entry keeps its original content bytes (copied with
  ``shutil.copyfileobj``) and its original compression method, so
  ``[Content_Types].xml`` and the ``.rels`` parts stay as-is.

Failure is fail-closed: anything that cannot be found or cannot match is
reported in the returned ``missed`` list and the calling code decides
whether to reject the result.  This module never raises to hide a miss.
"""

import io
import os
import re
import shutil
import zipfile

__all__ = ["edit_svg", "edit_pptx"]


# ---------------------------------------------------------------------------
# XML-ish scanning helpers (string/regex only -- never rebuild the document)
# ---------------------------------------------------------------------------

_TAG_OPEN_RE = re.compile(r"<\s*(?P<end>/?)\s*(?P<name>[A-Za-z_][A-Za-z0-9_.:\-]*)")
_ATTR_RE = re.compile(
    r"(?P<nv>[^\s<>/=\"']+)\s*=\s*(?:(?P<dq>\"[^\"]*\")|(?P<sq>'[^']*'))"
    r"|(?P<bare>[^\s<>/=\"']+)"
)
_ENTITY_RE = re.compile(r"&(#x[0-9A-Fa-f]+|#[0-9]+|[A-Za-z][A-Za-z0-9]*);")
_NAMED_ENTITIES = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}
_SLIDE_XML_RE = re.compile(r"^ppt/slides/slide\d+\.xml$")


def _local(name):
    """Local part of a (possibly namespace-prefixed) tag/attribute name."""
    return name.rsplit(":", 1)[-1]


def _escape_text(value):
    """Escape a string for XML text content (also used to neutralise CDATA)."""
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _escape_attr(value, quote):
    """Escape a string for an XML attribute value delimited by `quote`."""
    value = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    if quote == '"':
        value = value.replace('"', "&quot;")
    elif quote == "'":
        value = value.replace("'", "&apos;")
    return value


def _decode_entities(text):
    """Decode the five predefined XML entities and numeric character refs."""

    def _sub(m):
        body = m.group(1)
        if body[:2] in ("#x", "#X"):
            code = int(body[2:], 16)
        elif body[0] == "#":
            code = int(body[1:])
        else:
            return _NAMED_ENTITIES.get(body, m.group(0))
        try:
            return chr(code)
        except (ValueError, OverflowError):
            return m.group(0)

    return _ENTITY_RE.sub(_sub, text)


def _scan_tag_end(text, pos):
    """Parse attributes from `pos` up to the '>' closing a start tag.

    Returns ``(index_after_tag, self_closing, attrs)`` where each attribute
    record is ``(name, raw_value_or_None, quote_or_None, value_start,
    value_end, attr_start, attr_end)``; value_start/value_end are -1 for
    valueless attributes.  Handles single/double quotes, namespace-prefixed
    names and '>' characters inside quoted values.
    """
    n = len(text)
    attrs = []
    while pos < n:
        ch = text[pos]
        if ch == ">":
            return pos + 1, False, attrs
        if ch == "/":
            if pos + 1 < n and text[pos + 1] == ">":
                return pos + 2, True, attrs
            pos += 1
            continue
        if ch.isspace():
            pos += 1
            continue
        m = _ATTR_RE.match(text, pos)
        if not m:
            gt = text.find(">", pos)
            return ((gt + 1) if gt >= 0 else n), False, attrs
        if m.group("bare") is not None:
            name = m.group("bare")
            attrs.append((name, None, None, -1, -1, m.start(), m.end()))
            pos = m.end()
            continue
        name = m.group("nv")
        p = m.end("nv")
        while p < n and text[p].isspace():
            p += 1
        p += 1  # '='
        while p < n and text[p].isspace():
            p += 1
        if p >= n:
            pos = m.end()
            attrs.append((name, None, None, -1, -1, m.start(), m.end()))
            continue
        quote = text[p]
        vstart = p + 1
        vend = m.end() - 1
        attrs.append((name, text[vstart:vend], quote, vstart, vend, m.start(), m.end()))
        pos = m.end()
    return n, False, attrs


def _scan_tags(text):
    """Yield tag records in document order (comments/CDATA/PIs skipped).

    Each record: ``start`` (index of '<'), ``end`` (index after '>'),
    ``name`` (may carry a prefix), ``is_end``, ``self_closing``, ``attrs``
    (list of attribute records), and ``match``/``parent`` filled in later
    by ``_link_tags``.
    """
    tags = []
    i, n = 0, len(text)
    while i < n:
        lt = text.find("<", i)
        if lt < 0:
            break
        if text.startswith("<!--", lt):
            gt = text.find("-->", lt + 4)
            i = n if gt < 0 else gt + 3
            continue
        if text.startswith("<![CDATA[", lt):
            gt = text.find("]]>", lt + 9)
            i = n if gt < 0 else gt + 3
            continue
        if text.startswith("<?", lt):
            gt = text.find("?>", lt + 2)
            i = n if gt < 0 else gt + 2
            continue
        if text.startswith("<!", lt):
            gt = text.find(">", lt + 2)
            i = n if gt < 0 else gt + 1
            continue
        m = _TAG_OPEN_RE.match(text, lt)
        if not m:
            i = lt + 1
            continue
        name = m.group("name")
        end, self_closing, attrs = _scan_tag_end(text, m.end())
        tags.append({
            "start": lt,
            "end": end,
            "name": name,
            "is_end": bool(m.group("end")),
            "self_closing": self_closing,
            "attrs": attrs,
            "match": None,
            "parent": None,
        })
        i = end
    return tags


def _link_tags(tags):
    """Pair each open tag with its matching end tag and record parents."""
    stack = []
    for t in tags:
        t["match"] = None
        if t["is_end"]:
            for idx in range(len(stack) - 1, -1, -1):
                if stack[idx]["name"] == t["name"]:
                    opened = stack.pop(idx)
                    opened["match"] = t
                    t["match"] = opened
                    t["parent"] = opened["parent"]
                    break
        elif not t["self_closing"]:
            t["parent"] = stack[-1] if stack else None
            stack.append(t)
        else:
            t["parent"] = stack[-1] if stack else None
    return tags


def _element_span(t):
    if t["match"] is not None:
        return t["start"], t["match"]["end"]
    return t["start"], t["end"]


def _first_descendant(tags, t, local_name):
    """First descendant of element `t` whose local tag name matches."""
    span_end = _element_span(t)[1]
    for other in tags:
        if other is t or other["is_end"]:
            continue
        if other["start"] < t["end"] or other["end"] > span_end:
            continue
        if _local(other["name"]) == local_name:
            return other
    return None


def _get_attr(tag, attr_name):
    for a in tag["attrs"]:
        if _local(a[0]) == attr_name:
            return a
    return None


def _find_by_attr(tags, attr_name, locator, element_name=None):
    """First element whose `attr_name` (raw or entity-decoded) equals locator."""
    for t in tags:
        if t["is_end"]:
            continue
        if element_name is not None and _local(t["name"]) != element_name:
            continue
        for (name, raw, _quote, _vs, _ve, _as, _ae) in t["attrs"]:
            if _local(name) == attr_name and raw is not None:
                if raw == locator or _decode_entities(raw) == locator:
                    return t
    return None


def _text_segments(text, start, end):
    """Text nodes inside [start, end): {start, end, decoded, cdata}.

    Plain nodes get their entities decoded; CDATA nodes are kept literal.
    """
    segs = []
    i = start
    while i < end:
        lt = text.find("<", i, end)
        if lt < 0:
            if text[i:end]:
                segs.append({"start": i, "end": end,
                             "decoded": _decode_entities(text[i:end]), "cdata": False})
            break
        if lt > i and text[i:lt]:
            segs.append({"start": i, "end": lt,
                         "decoded": _decode_entities(text[i:lt]), "cdata": False})
        if text.startswith("<![CDATA[", lt):
            close = text.find("]]>", lt + 9, end)
            raw = text[lt + 9:(close if close >= 0 else end)]
            node_end = (close + 3) if close >= 0 else end
            segs.append({"start": lt, "end": node_end, "decoded": raw, "cdata": True})
            i = node_end
            continue
        if text.startswith("<!--", lt):
            close = text.find("-->", lt + 4, end)
            i = end if close < 0 else close + 3
            continue
        if text.startswith("<?", lt):
            close = text.find("?>", lt + 2, end)
            i = end if close < 0 else close + 2
            continue
        if text.startswith("<!", lt):
            close = text.find(">", lt + 2, end)
            i = end if close < 0 else close + 1
            continue
        m = _TAG_OPEN_RE.match(text, lt)
        if not m:
            i = lt + 1
            continue
        t_end, _sc, _attrs = _scan_tag_end(text, m.end())
        i = max(t_end, lt + 1)
    return segs


def _map_pos(segs, pos):
    """Map a position in the flattened decoded text to (segment, offset)."""
    acc = 0
    for s in segs:
        if pos <= acc + len(s["decoded"]):
            return s, pos - acc
        acc += len(s["decoded"])
    last = segs[-1]
    return last, len(last["decoded"])


# ---------------------------------------------------------------------------
# low-level edit operations (all return the new full text)
# ---------------------------------------------------------------------------

def _replace_attr_value(text, attr, value):
    name, _raw, quote, vstart, vend, a_s, a_e = attr
    if vstart < 0:  # valueless attribute -> rewrite the whole attribute
        return text[:a_s] + f'{name}="{_escape_attr(value, chr(34))}"' + text[a_e:]
    return text[:vstart] + _escape_attr(value, quote) + text[vend:]


def _add_attr(text, tag, name, value):
    ins = (tag["end"] - 2) if tag["self_closing"] else (tag["end"] - 1)
    prefix = "" if text[ins - 1].isspace() else " "
    return text[:ins] + f'{prefix}{name}="{_escape_attr(value, chr(34))}"' + text[ins:]


def _set_text(text, target, value):
    """Replace the text content of a <text> element, preserving its start tag.

    If the element contains exactly one <tspan> and no visible text around
    it, only that <tspan>'s content is rewritten (its attributes survive).
    """
    cstart, cend = target["end"], target["match"]["start"]
    esc = _escape_text(value)
    inner = text[cstart:cend]
    inner_tags = _link_tags(_scan_tags(inner))
    tspans = [t for t in inner_tags
              if not t["is_end"] and t["match"] is not None
              and _local(t["name"]) == "tspan"]
    if len(tspans) == 1:
        ts = tspans[0]
        if not inner[:ts["start"]].strip() and not inner[ts["match"]["end"]:].strip():
            new_inner = inner[:ts["end"]] + esc + inner[ts["match"]["start"]:]
            return text[:cstart] + new_inner + text[cend:]
    return text[:cstart] + esc + text[cend:]


def _set_text_content(text, el, value):
    """Wholesale content replacement of a simple element (<a:t> etc.)."""
    return text[:el["end"]] + _escape_text(value) + text[el["match"]["start"]:]


def _strip_in_element(text, el, rx, value):
    """Regex-replace the first match of `rx` in the element's text.

    Returns (new_text, matched).  The matched text node (or the whole
    content when the match crosses several nodes) is the only thing
    rewritten; ']]>' inside CDATA is handled by re-emitting the node as
    escaped plain text.
    """
    cstart, cend = el["end"], el["match"]["start"]
    segs = _text_segments(text, cstart, cend)
    flat = "".join(s["decoded"] for s in segs)
    m = rx.search(flat)
    if not m:
        return text, False
    a, b = m.start(), m.end()
    if not segs:
        return text[:cstart] + _escape_text(value) + text[cend:], True
    seg_a, off_a = _map_pos(segs, a)
    seg_b, off_b = _map_pos(segs, b)
    if seg_a is seg_b:
        s = seg_a
        new_decoded = s["decoded"][:off_a] + value + s["decoded"][off_b:]
        if s["cdata"]:
            if "]]>" in new_decoded:  # cannot stay inside CDATA -> re-emit escaped
                return (text[:s["start"]] + _escape_text(new_decoded)
                        + text[s["end"]:], True)
            # rewrite only the CDATA body, keep the <![CDATA[ ... ]]> wrapper
            return (text[:s["start"] + 9] + new_decoded
                    + text[s["end"] - 3:], True)
        return text[:s["start"]] + _escape_text(new_decoded) + text[s["end"]:], True
    new_decoded = flat[:a] + value + flat[b:]
    return text[:cstart] + _escape_text(new_decoded) + text[cend:], True


# ---------------------------------------------------------------------------
# SVG
# ---------------------------------------------------------------------------

def _svg_candidates(text, tags, locator):
    """Target candidates for a locator, in the documented rule order."""
    out = []
    seen = set()

    def add(tag, rule):
        if tag is not None and id(tag) not in seen:
            seen.add(id(tag))
            out.append((tag, rule))

    add(_find_by_attr(tags, "id", locator), "id")                    # rule 1
    add(_find_by_attr(tags, "data-ga-id", locator), "data-ga-id")    # rule 2
    g = _find_by_attr(tags, "id", locator, element_name="g")
    if g is not None:                                                 # rule 3
        add(_first_descendant(tags, g, "text"), "g-text")
    for t in tags:                                                    # rule 4
        if t["is_end"] or t["match"] is None or _local(t["name"]) != "text":
            continue
        flat = "".join(s["decoded"] for s in _text_segments(text, t["end"], t["match"]["start"]))
        if locator in flat or locator in text[t["end"]:t["match"]["start"]]:
            add(t, "text-contains")
            break
    return out


def _resolve_text_target(tags, tag):
    if _local(tag["name"]) == "text" and tag["match"] is not None:
        return tag
    return _first_descendant(tags, tag, "text")


def _first_descendant_with_attr(tags, t, attr_name):
    span_end = _element_span(t)[1]
    for other in tags:
        if other is t or other["is_end"]:
            continue
        if other["start"] < t["end"] or other["end"] > span_end:
            continue
        if _get_attr(other, attr_name) is not None:
            return other
    return None


def _recolor_svg(text, tags, tag, value):
    """Replace the fill attribute (element level), adding it if absent."""
    own = _get_attr(tag, "fill")
    if own is not None:
        return _replace_attr_value(text, own, value), True, ""
    holder = _first_descendant_with_attr(tags, tag, "fill")
    if holder is not None:
        return _replace_attr_value(text, _get_attr(holder, "fill"), value), True, ""
    if _local(tag["name"]) == "text":
        return _add_attr(text, tag, "fill", value), True, ""
    d = _first_descendant(tags, tag, "text")
    if d is not None and d["match"] is not None:
        dfill = _get_attr(d, "fill")
        if dfill is not None:
            return _replace_attr_value(text, dfill, value), True, ""
        return _add_attr(text, d, "fill", value), True, ""
    return _add_attr(text, tag, "fill", value), True, ""


def _apply_svg_op_at(text, tags, op, tag):
    opname = op.get("op")
    if opname == "recolor":
        return _recolor_svg(text, tags, tag, _op_value(op))
    target = _resolve_text_target(tags, tag)
    if target is None or target["match"] is None:
        return text, False, f"element <{_local(tag['name'])}> has no editable <text>"
    if opname == "set_text":
        return _set_text(text, target, _op_value(op)), True, ""
    pattern = op.get("pattern")
    if pattern is None or pattern == "":
        return _set_text(text, target, _op_value(op)), True, ""
    try:
        rx = re.compile(pattern)
    except re.error as exc:
        return text, False, f"invalid regex {pattern!r}: {exc}"
    new_text, matched = _strip_in_element(text, target, rx, _op_value(op))
    if not matched:
        return text, False, f"pattern {pattern!r} did not match the element text"
    return new_text, True, ""


def _edit_svg_text(text, ops):
    applied = 0
    missed = []
    changed = []
    for op in ops:
        ok, reason = _validate_op(op)
        if not ok:
            missed.append({"op": op, "reason": reason})
            continue
        locator = str(op.get("id"))
        tags = _link_tags(_scan_tags(text))
        candidates = _svg_candidates(text, tags, locator)
        # pattern-guided search: agents locate flawed text by its content
        # rather than by element ids; prefer the text that contains the pattern
        pattern = op.get("pattern")
        if pattern:
            try:
                rx = re.compile(pattern)
            except re.error:
                rx = None
            if rx is not None:
                pref = []
                for t in tags:
                    if t["is_end"] or t["match"] is None or _local(t["name"]) != "text":
                        continue
                    flat = "".join(s["decoded"] for s in
                                   _text_segments(text, t["end"], t["match"]["start"]))
                    if rx.search(flat):
                        pref.append((t, "pattern-contains"))
                candidates = pref + candidates
        last_reason = None
        done = False
        for tag, _rule in candidates:
            new_text, ok, last_reason = _apply_svg_op_at(text, tags, op, tag)
            if ok:
                text = new_text
                done = True
                break
        if done:
            applied += 1
            changed.append(locator)
        else:
            missed.append({"op": op,
                           "reason": last_reason or f"target {locator!r} not found"})
    return text, applied, missed, changed


# ---------------------------------------------------------------------------
# PPTX
# ---------------------------------------------------------------------------

def _pptx_candidates(text, tags, locator):
    out = []
    seen = set()

    def add(tag, rule):
        if tag is not None and id(tag) not in seen:
            seen.add(id(tag))
            out.append((tag, rule))

    add(_find_by_attr(tags, "id", locator), "id")                    # rule 1
    add(_find_by_attr(tags, "data-ga-id", locator), "data-ga-id")    # rule 2
    for t in tags:                                                    # rule 4 (text runs)
        if t["is_end"] or t["match"] is None or _local(t["name"]) != "t":
            continue
        raw = text[t["end"]:t["match"]["start"]]
        if locator in raw or locator in _decode_entities(raw):
            add(t, "run-contains")
            break
    return out


def _first_run_in(tags, t):
    """First <a:t> run inside `t`, walking up the ancestors when needed."""
    if _local(t["name"]) == "t" and t["match"] is not None:
        return t
    cur = t
    while cur is not None:
        d = _first_descendant(tags, cur, "t")
        if d is not None and d["match"] is not None:
            return d
        cur = cur.get("parent")
    return None


def _recolor_pptx(text, tags, tag, value):
    """DrawingML recolour: replace <a:srgbClr val>, else add one next to
    <a:schemeClr>, searching the target and its ancestors."""
    val = value.lstrip("#")
    if _local(tag["name"]) == "srgbClr":
        a = _get_attr(tag, "val")
        if a is None:
            return text, False, "<a:srgbClr> has no val attribute"
        return _replace_attr_value(text, a, val), True, ""
    cur = tag
    while cur is not None:
        span_end = _element_span(cur)[1]
        for other in tags:
            if other is cur or other["is_end"]:
                continue
            if other["start"] < cur["end"] or other["end"] > span_end:
                continue
            if _local(other["name"]) == "srgbClr":
                a = _get_attr(other, "val")
                if a is not None:
                    return _replace_attr_value(text, a, val), True, ""
        for other in tags:
            if other is cur or other["is_end"]:
                continue
            if other["start"] < cur["end"] or other["end"] > span_end:
                continue
            if _local(other["name"]) == "schemeClr":
                new_el = f'<a:srgbClr val="{_escape_attr(val, chr(34))}"/>'
                return text[:other["end"]] + new_el + text[other["end"]:], True, ""
        cur = cur.get("parent")
    return text, False, "no <a:srgbClr>/<a:schemeClr> fill found in or above the target"


def _apply_pptx_op_at(text, tags, op, tag):
    opname = op.get("op")
    if opname in ("set_text", "set_text_strip"):
        run = _first_run_in(tags, tag)
        if run is None:
            return text, False, f"element <{_local(tag['name'])}> has no <a:t> text run"
        if opname == "set_text":
            return _set_text_content(text, run, _op_value(op)), True, ""
        pattern = op.get("pattern")
        if pattern is None or pattern == "":
            return _set_text_content(text, run, _op_value(op)), True, ""
        try:
            rx = re.compile(pattern)
        except re.error as exc:
            return text, False, f"invalid regex {pattern!r}: {exc}"
        new_text, matched = _strip_in_element(text, run, rx, _op_value(op))
        if not matched:
            return text, False, f"pattern {pattern!r} did not match the run text"
        return new_text, True, ""
    return _recolor_pptx(text, tags, tag, _op_value(op))


def _apply_pptx_op(data, op):
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        return data, False, f"slide XML is not valid UTF-8: {exc}", False
    tags = _link_tags(_scan_tags(text))
    candidates = _pptx_candidates(text, tags, str(op.get("id")))
    if not candidates:
        return data, False, f"target {str(op.get('id'))!r} not found in slide", False
    last_reason = ""
    for tag, _rule in candidates:
        new_text, ok, last_reason = _apply_pptx_op_at(text, tags, op, tag)
        if ok:
            return new_text.encode("utf-8"), True, "", True
    return data, False, last_reason, True


def _edit_pptx_slides(slide_map, ops):
    applied = 0
    missed = []
    changed = []
    for op in ops:
        ok, reason = _validate_op(op)
        if not ok:
            missed.append({"op": op, "reason": reason})
            continue
        locator = str(op.get("id"))
        done = False
        located_reason = None
        for name in sorted(slide_map):
            new_data, ok, reason, located = _apply_pptx_op(slide_map[name], op)
            if ok:
                slide_map[name] = new_data
                applied += 1
                changed.append(locator)
                done = True
                break
            if located and located_reason is None:
                located_reason = reason
        if not done:
            missed.append({"op": op,
                           "reason": located_reason
                           or f"target {locator!r} not found in any slide XML"})
    return applied, missed, changed


# ---------------------------------------------------------------------------
# shared plumbing
# ---------------------------------------------------------------------------

def _validate_op(op):
    if not isinstance(op, dict):
        return False, "op is not a dict"
    opname = op.get("op")
    if opname not in ("set_text", "set_text_strip", "recolor"):
        return False, f"unknown op {opname!r}"
    locator = op.get("id")
    if locator is None or locator == "":
        return False, "missing or empty 'id'"
    return True, ""


def _op_value(op):
    value = op.get("value")
    return "" if value is None else str(value)


def _normalize_ops(ops):
    if ops is None:
        return []
    if isinstance(ops, dict):
        return [ops]
    return list(ops)


def _ensure_parent(path):
    parent = os.path.dirname(os.path.abspath(path))
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------

def edit_svg(source_path, ops, out_path):
    """对已有 SVG 做保源局部编辑。

    ops: [
      {"op": "set_text", "id": "<目标元素定位>", "value": "新文本"},
      {"op": "recolor",  "id": "<目标元素定位>", "value": "#3b7dd8"},
      {"op": "set_text_strip", "id": "...", "pattern": "<子串正则,可空>", "value": "..."},
    ]

    id 定位规则（依次尝试）:
      1. 元素属性 id=<id>
      2. 元素属性 data-ga-id=<id>
      3. <g id=<id>>…</g> 子树内第一个 <text> 的 <tspan>/文本内容
      4. <text> 文本内容含 <id> 子串

    set_text: 只替换该 <text> 元素的文本内容（重建 <tspan> 或替换
    <text>…</text> 内容），保留 x/y/font-size/fill 等全部其它属性；
    若元素内恰有一个 <tspan> 且其周围无可见文本，则只重写该 <tspan>
    的内容，<tspan> 自身属性也一并保留。
    set_text_strip: 若元素文本含 pattern（正则），仅替换匹配片段
    （首处），否则未命中；pattern 为空等价于 set_text。
    recolor: 替换元素的 fill 属性值（元素级，若无 fill 属性则加
    fill="value"）；优先定位元素自身已有 fill，其次子树内第一个带
    fill 的后代，再其次给 <text> 后代/定位元素补 fill。

    实现要求：文本级/正则级最小改动，绝不整体重排 XML；文件其余部分
    逐字节保留。

    返回: {"applied": n, "missed": [ {op, reason} ],
           "changed": ["<定位串>", ...],
           "bytes_before": n, "bytes_after": n}
    """
    ops = _normalize_ops(ops)
    with open(source_path, "rb") as f:
        src_bytes = f.read()
    try:
        text = src_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{source_path} is not valid UTF-8: {exc}")
    text, applied, missed, changed = _edit_svg_text(text, ops)
    out_bytes = text.encode("utf-8")
    _ensure_parent(out_path)
    with open(out_path, "wb") as f:
        f.write(out_bytes)
    return {
        "applied": applied,
        "missed": missed,
        "changed": changed,
        "bytes_before": len(src_bytes),
        "bytes_after": len(out_bytes),
    }


def edit_pptx(source_path, ops, out_path):
    """对已有 PPTX 做保源局部编辑（同样 ops 语义，定位在 slideN.xml 文本
    run 内）。

    PPTX 是 zip：用 zipfile 读取，仅对含目标文本的 slide XML 做字符串级
    替换（<a:t>…</a:t> 内），其余 zip 条目逐字节原样复制
    （shutil.copyfileobj）；保持 [Content_Types].xml、rels 原样。

    返回: 同 edit_svg。
    """
    ops = _normalize_ops(ops)
    with open(source_path, "rb") as f:
        src_bytes = f.read()
    try:
        zin = zipfile.ZipFile(io.BytesIO(src_bytes), "r")
    except zipfile.BadZipFile as exc:
        raise ValueError(f"{source_path} is not a valid zip archive: {exc}")
    entries = []
    slide_map = {}
    with zin:
        for info in zin.infolist():
            buf = io.BytesIO()
            with zin.open(info) as src_entry:
                shutil.copyfileobj(src_entry, buf, 1024 * 1024)
            data = buf.getvalue()
            entries.append((info, data))
            if _SLIDE_XML_RE.match(info.filename):
                slide_map[info.filename] = data
    applied, missed, changed = _edit_pptx_slides(slide_map, ops)
    _ensure_parent(out_path)
    with zipfile.ZipFile(out_path, "w",
                         compression=zipfile.ZIP_DEFLATED,
                         allowZip64=True) as zout:
        for info, data in entries:
            name = info.filename
            if name in slide_map:
                data = slide_map[name]
            if info.is_dir() or name.endswith("/"):
                zout.mkdir(name)
                zi = zout.getinfo(name)
                zi.date_time = info.date_time
                zi.external_attr = info.external_attr
                continue
            zinfo = zipfile.ZipInfo(name)
            zinfo.date_time = info.date_time
            zinfo.compress_type = info.compress_type
            zinfo.external_attr = info.external_attr
            zinfo.internal_attr = info.internal_attr
            zinfo.comment = info.comment
            zout.writestr(zinfo, data, compress_type=info.compress_type)
    return {
        "applied": applied,
        "missed": missed,
        "changed": changed,
        "bytes_before": len(src_bytes),
        "bytes_after": os.path.getsize(out_path),
    }
