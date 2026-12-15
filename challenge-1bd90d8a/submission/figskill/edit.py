#!/usr/bin/env python3
"""figskill.edit — source-preserving, verifiable edits on existing SVG artwork.
canonical_element_bytes/apply_edits/parse_edit_spec/run_edit_pipeline; CLI:
python3 -m figskill.edit --svg in.svg --out outdir [--task "把 WT 改为 野生型"] [--spec spec.json].
Each element gets a parent-index path (/svg[0]/g[1]/path[3]) and canonical
bytes (sorted attrs, namespace-normalised, one element, children excluded);
paths are SHA-256-hashed pre/post edit and only explicitly edited targets may
drift, else untouched_verified=false. Text edits are exact normalised matches
only (no fuzzy replace); non-matches -> not_applied/"no_exact_match". Prolog/
declarations survive verbatim. Preview: cairosvg/pdftocairo/rsvg-convert/
inkscape/soffice + pdftoppm, best-effort only. Stdlib only.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
__all__ = ["canonical_element_bytes", "apply_edits", "parse_edit_spec", "run_edit_pipeline"]
_SVG_NS = "http://www.w3.org/2000/svg"
_XLINK_NS = "http://www.w3.org/1999/xlink"
_XML_NS = "http://www.w3.org/XML/1998/namespace"
_XHTML_NS = "http://www.w3.org/1999/xhtml"
_NS_ALIASES = {_SVG_NS: "svg", _XLINK_NS: "xlink", _XML_NS: "xml", _XHTML_NS: "xhtml"}
_CN_COLORS = {"红": "#d62728", "蓝": "#1f77b4", "绿": "#2ca02c", "橙": "#ff7f0e",
              "紫": "#9467bd", "灰": "#7f7f7f"}
_EN_COLORS = {"red": "#d62728", "blue": "#1f77b4", "green": "#2ca02c",
              "orange": "#ff7f0e", "purple": "#9467bd", "gray": "#7f7f7f",
              "grey": "#7f7f7f"}
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{3,8}$")
_QUOTE_PAIRS = (("「", "」"), ("『", "』"), ("“", "”"), ('"', '"'), ("'", "'"))
_WS_RE = re.compile(r"\s+")
_COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")
_PI_RE = re.compile(r"<\?[^?]*\?>")
_XMLNS_RE = re.compile(r'xmlns(?::(?P<p>[A-Za-z_][\w.\-]*))?="(?P<u>[^"]*)"')
_CLAUSE_SPLIT_RE = re.compile(r"[,，;；。\n]+")
_CN_COLOR_RE = re.compile(r"^(?:请)?(?:把|将)?\s*(?P<x>.+?)\s*的?颜色\s*"
                          r"(?:改为|改成|变为|变成|设为|设成|调为|调成|换成|换为)"
                          r"\s*(?P<y>\S+)$")
_CN_RENAME_RE = re.compile(r"^(?:请)?(?:把|将)?\s*(?P<x>.+?)\s*"
                           r"(?:改为|改成|更名为|替换为)\s*(?P<y>.+)$")
_EN_COLOR_RE = re.compile(r"^(?:please\s+)?set\s+(?P<x>.+?)\s+color\s+(?:to|as)"
                          r"\s*(?P<y>.+)$", re.IGNORECASE)
_EN_RENAME_RE = re.compile(r"^(?:please\s+)?rename\s+(?P<x>.+?)\s+(?:to|as)"
                           r"\s+(?P<y>.+)$", re.IGNORECASE)
_PDF_DATE_RE = re.compile(r"D:(\d{14})(?=[^)]*\))")
_PDF_ID_RE = re.compile(r"(/ID\s*\[\s*<)([0-9A-Fa-f]+)(>\s*<)([0-9A-Fa-f]+)(>\s*\])")
_LOC_PREFIX_RE = re.compile(
    r"^(?:图例|坐标轴|横轴|纵轴|x轴|y轴|标题|图注|图表|标签|图示|图中)"
    r"(?:中|里|上|内|的)?的?\s*", re.IGNORECASE)


def _strip_location(x: str) -> str:
    """Strip leading location phrases ('图例中的', '纵轴标签中的'...) and the
    trailing 字样/文字 filler, keeping the actual target token."""
    prev = None
    x = (x or "").strip()
    while prev != x:
        prev = x
        x = _LOC_PREFIX_RE.sub("", x).strip()
    x = re.sub(r"(?:字样|文字|标签)$", "", x).strip()
    return x
_PDF_CKSUM_RE = re.compile(r"(/DocChecksum\s*/)([0-9A-Fa-f]+)")
def _display_name(name):
    if not name.startswith("{"):
        return name
    uri, _, local = name[1:].partition("}")
    alias = _NS_ALIASES.get(uri)
    return (alias + ":" + local) if alias else name
def _escape_text(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
def _quote_attr(value):
    return '"%s"' % _escape_text(value).replace('"', "&quot;")
def canonical_element_bytes(elem) -> bytes:
    """Deterministic single-element canonical bytes for hashing/proof."""
    if not isinstance(elem.tag, str):
        kind = "comment" if elem.tag is ET.Comment else "pi"
        return ("<%s>%s</%s>" % (kind, elem.text or "", kind)).encode("utf-8")
    parts = ["<", _display_name(elem.tag)]
    parts.extend(" %s=%s" % (_display_name(k), _quote_attr(elem.attrib[k]))
                 for k in sorted(elem.attrib))
    parts.append(">" + _escape_text(elem.text or "") + "</%s>" % _display_name(elem.tag))
    return "".join(parts).encode("utf-8")
def _sha256(data):
    return hashlib.sha256(data).hexdigest()
def _local_name(elem):
    tag = elem.tag
    if isinstance(tag, str):
        return tag.split("}", 1)[1] if tag.startswith("{") else tag
    return "comment" if tag is ET.Comment else "pi"
def _split_prolog(text):
    """Cut the verbatim prolog (BOM/ws/XML decl/doctype/comments/PIs) off."""
    prolog, pos = [], 0
    if text.startswith("\ufeff"):
        prolog.append("\ufeff")
        pos = 1
    while pos < len(text):
        if text[pos].isspace():
            match = _WS_RE.match(text, pos)
        elif text.startswith("<!--", pos):
            match = _COMMENT_RE.match(text, pos)
        elif text.startswith("<?", pos):
            match = _PI_RE.match(text, pos)
        elif text.startswith("<!DOCTYPE", pos) or text.startswith("<!doctype", pos):
            gt = text.find(">", pos)
            if gt < 0:
                break
            lb = text.find("[", pos)
            j = text.find("]>", pos) if 0 <= lb < gt else -1
            prolog.append(text[pos:j + 2 if j >= 0 else gt + 1])
            pos = j + 2 if j >= 0 else gt + 1
            continue
        else:
            break
        if match is None:
            break
        prolog.append(match.group(0))
        pos = match.end()
    return "".join(prolog), text[pos:]
def _register_namespaces(text, root):
    """Rebind original xmlns prefixes so serialisation keeps them."""
    root_uri = root.tag[1:].split("}", 1)[0] if isinstance(root.tag, str) and root.tag.startswith("{") else ""
    pairs = []
    for i, match in enumerate(_XMLNS_RE.finditer(text)):
        if i >= 64:
            break
        uri, prefix = match.group("u").strip(), match.group("p")
        if uri and (prefix and prefix != "xml" or not prefix and uri == root_uri):
            pairs.append((prefix or "", uri))
    if root_uri:
        pairs.append(("", root_uri))
    for prefix, uri in pairs:
        try:
            ET.register_namespace(prefix, uri)
        except ValueError:
            pass
def _parse_svg(svg_text):
    """Return (prolog, root); raises on malformed input (callers catch)."""
    prolog, body = _split_prolog(svg_text)
    body = body.strip()
    if not body:
        raise ValueError("no root element in SVG text")
    root = ET.fromstring(body)
    _register_namespaces(svg_text, root)
    return prolog, root
def _build_paths(root):
    """Parent-index path of every element, e.g. /svg[0]/g[1]/path[3]."""
    paths = {root: "/%s[0]" % _local_name(root)}
    for parent in root.iter():
        counts, base = {}, paths[parent]
        for child in list(parent):
            name = _local_name(child)
            counts[name] = counts.get(name, 0) + 1
            paths[child] = "%s/%s[%d]" % (base, name, counts[name] - 1)
    return paths
def _existing_texts(svg_text):
    """Normalised element texts present in the SVG, or None if unreadable."""
    try:
        _, root = _parse_svg(svg_text or "")
    except Exception:
        return None
    return {e.text.strip() for e in root.iter()
            if isinstance(e.tag, str) and (e.text or "").strip()}
def _svg_series_present(root):
    return any(isinstance(e.tag, str) and "data-series" in e.attrib for e in root.iter())
def _fmt_num(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return str(int(number)) if number == int(number) else repr(number)
def _unquote(value):
    value = (value or "").strip()
    while len(value) >= 2:
        for left, right in _QUOTE_PAIRS:
            if value.startswith(left) and value.endswith(right):
                value = value[len(left):len(value) - len(right)].strip()
                break
        else:
            break
    return value.strip()
def _lookup_color(word):
    word = (word or "").strip()
    if _HEX_COLOR_RE.match(word):
        return word.upper()
    base = word.rstrip("色")
    if base in _CN_COLORS:
        return _CN_COLORS[base]
    return _EN_COLORS.get(word.lower())
_PALETTES = {
    "蓝橙": ["#0072B5", "#D55E00"],
    "蓝红": ["#0072B5", "#D62728"],
    "红蓝": ["#D62728", "#0072B5"],
    "蓝绿": ["#0072B5", "#009E73", "#56B4E9"],
    "青绿": ["#009E73", "#0072B5", "#56B4E9"],
    "黑白": ["#000000", "#7F7F7F"],
    "灰": ["#4D4D4D", "#B3B3B3", "#D9D9D9"],
    "蓝": ["#0072B5", "#56B4E9", "#000000"],
    "绿": ["#009E73", "#55A868", "#117733"],
    "橙": ["#D55E00", "#E69F00", "#CC79A7"],
    "红": ["#D62728", "#E69F00", "#CC79A7"],
    "紫": ["#7B3294", "#9E4A9E", "#C2A5CF"],
}
def _lookup_palette(word):
    """Recognize named palettes inside color clauses ('科学期刊蓝橙配色').
    Longest key wins so '蓝橙' is not shadowed by '蓝'."""
    word = (word or "").strip()
    for key in sorted(_PALETTES, key=len, reverse=True):
        if key in word:
            return _PALETTES[key]
    return None
_QUOTED_RE = re.compile(r'[\u201c"\u2018\']([^\u201d"\u2019\']{1,80})[\u201d"\u2019\']')


def _salvage_quoted(left, existing):
    """Recover a quoted source label from an over-long rename operand.

    The Chinese rename regex is greedy, so an instruction such as
    ``把 y 轴标签 "TF (AU)" 改成 "Relative TF (a.u.)"`` captures the whole
    prefix as the match text.  When -- and only when -- a quoted span inside
    that operand exactly equals an existing text node, use it; otherwise the
    edit is still dropped rather than guessed.
    """
    if existing is None:
        return None
    for cand in reversed(_QUOTED_RE.findall(left or "")):
        cand = cand.strip()
        if cand and cand in existing:
            return cand
    return None


def _looks_like_palette(word):
    """'蓝绿色系' / '暖色配色' / '灰度色调' name a palette rather than a label."""
    w = (word or "").strip()
    return any(w.endswith(suf) for suf in ("\u8272\u7cfb", "\u914d\u8272",
                                           "\u8272\u8c03", "\u989c\u8272"))


def _parse_clause(clause, existing, edits, notes):
    """Interpret one clause; returns True when the clause was understood."""
    match = _CN_COLOR_RE.match(clause) or _EN_COLOR_RE.match(clause)
    if match:
        series = _strip_location(_unquote(match.group("x")))
        color = _lookup_color(match.group("y"))
        if series and color:
            edits.append({"op": "set_fill", "series": series, "color": color})
        elif series:
            palette = _lookup_palette(match.group("y"))
            if palette:
                edits.append({"op": "set_palette", "palette": palette,
                              "note": "palette clause %r" % clause})
            else:
                notes.append("color clause %r: unknown color or empty target" % clause)
        else:
            notes.append("color clause %r: unknown color or empty target" % clause)
        return True
    match = _CN_RENAME_RE.match(clause) or _EN_RENAME_RE.match(clause)
    if match:
        left = _strip_location(_unquote(match.group("x")))
        right_raw = match.group("y").strip()
        right = _unquote(right_raw)
        if not left or not right:
            notes.append("rename clause %r: empty operand" % clause)
            return True
        color = _lookup_color(right) if right == right_raw else None
        if color:  # bare color word as replacement -> color change instead
            edits.append({"op": "set_fill", "series": left, "color": color})
        elif existing is not None and left not in existing:
            salvaged = _salvage_quoted(left, existing)
            if salvaged:
                # the clause quoted the real label ("把 y 轴标签 \"TF (AU)\" 改成 ...");
                # recover that exact text instead of the whole instruction
                notes.append("rename clause %r: quoted source text %r recovered"
                             % (clause, salvaged))
                edits.append({"op": "replace_all_text", "match": salvaged,
                              "replacement": right})
            elif _looks_like_palette(right):
                # '把系列配色改为蓝绿色系' — the replacement names a palette,
                # so the clause is a recolour request, not a text rename
                palette = _lookup_palette(right)
                if palette:
                    notes.append("rename clause %r: replacement names a palette, "
                                 "recoloring the series instead" % clause)
                    edits.append({"op": "set_palette", "palette": palette,
                                  "note": "palette clause %r" % clause})
                else:
                    notes.append("dropped rename %r -> %r: exact text %r not present "
                                 "in SVG and %r is not a known palette"
                                 % (left, right, left, right))
            else:
                notes.append("dropped rename %r -> %r: exact text %r not present in SVG"
                             % (left, right, left))
        else:
            edits.append({"op": "replace_all_text", "match": left, "replacement": right})
        return True
    return False
def parse_edit_spec(task_text, svg_text):
    """Natural-language task -> executable edit spec (conservative): rename
    edits kept only while the exact text exists; unquoted color replacement
    becomes set_fill; unclear clauses are dropped as notes."""
    notes, edits = [], []
    if not task_text or not task_text.strip():
        return {"edits": [], "notes": ["empty task text"]}
    existing = _existing_texts(svg_text)
    if existing is None:
        notes.append("svg_text cannot be parsed; rename edits kept without existence check")
    unparsed = 0
    for raw in _CLAUSE_SPLIT_RE.split(task_text):
        clause = raw.strip()
        if not clause:
            continue
        if not _parse_clause(clause, existing, edits, notes):
            notes.append("unrecognized clause: %r" % clause)
            unparsed += 1
    if unparsed:
        notes.append("%d clause(s) could not be interpreted" % unparsed)
    return {"edits": edits, "notes": notes}
def _entry(op, match, hits, reason):
    return {"op": op, "match": match, "target_paths": sorted(hits),
            "status": "applied" if hits else "not_applied", "reason": reason}
def _apply_text(order, paths, match, replacement, all_scope):
    """Exact normalised-text replacement; returns (hit_paths, reason)."""
    if not match:
        return [], "empty_match"
    hits = []
    for elem in order:
        text = elem.text if isinstance(elem.tag, str) else None
        if not text or text.strip() != match:  # exact normalised match only
            continue
        elem.text = text.replace(match, replacement, 1)
        hits.append(paths[elem])
        if not all_scope:
            break
    return hits, "" if hits else "no_exact_match"
def _apply_fill(order, paths, series, color):
    """Set fill: data-series=<series> first, then data-category=<series>
    (e.g. colouring one bar of a single-series chart)."""
    if not series or not color:
        return [], "missing_series_or_color"
    hits = []
    for elem in order:
        if isinstance(elem.tag, str) and elem.attrib.get("data-series") == series:
            elem.attrib["fill"] = color
            hits.append(paths[elem])
    if hits:
        return hits, ""
    for elem in order:
        if isinstance(elem.tag, str) and elem.attrib.get("data-category") == series:
            elem.attrib["fill"] = color
            hits.append(paths[elem])
    return hits, "" if hits else None
def _fill_reason(series, has_series, notes):
    if has_series:
        return "no_matching_data_series_or_category"
    note = ("set_fill(%s) not applied: the SVG carries neither data-series "
            "nor data-category attributes" % series)
    if note not in notes:
        notes.append(note)
    return "no_data_series_in_svg"
def _apply_palette(order, paths, palette):
    """Recolor every data-series/data-category element, cycling the palette
    over distinct names in document order."""
    if not palette:
        return [], "empty_palette"
    distinct = []
    for elem in order:
        if not isinstance(elem.tag, str):
            continue
        for key in ("data-series", "data-category"):
            v = elem.attrib.get(key)
            if v and (key, v) not in distinct:
                distinct.append((key, v))
    if not distinct:
        return [], None
    palette = [str(c) for c in palette]
    mapping = {pair: palette[i % len(palette)] for i, pair in enumerate(distinct)}
    hits = []
    for elem in order:
        if not isinstance(elem.tag, str):
            continue
        for key in ("data-series", "data-category"):
            v = elem.attrib.get(key)
            if v and (key, v) in mapping:
                elem.attrib["fill"] = mapping[(key, v)]
                hits.append(paths[elem])
                break
    return hits, "" if hits else None
    """Set font-size (pt -> px at 1:1) on data-role=<role> elements."""
    hits = []
    value = "%spx" % _fmt_num(size)
    for elem in order:
        if isinstance(elem.tag, str) and role in (elem.attrib.get("data-role") or "").split():
            elem.attrib["font-size"] = value
            hits.append(paths[elem])
    return hits, "" if hits else "no_data_role_label"
def apply_edits(svg_text, spec, out_dir):
    """Apply edit spec to SVG text; write edited.svg + edit_record.json."""
    if not isinstance(svg_text, str):
        return {"error": "bad_input", "detail": "svg_text must be a str"}
    out_dir = Path(out_dir)
    if isinstance(spec, str):
        spec = parse_edit_spec(spec, svg_text)
    edit_list = spec.get("edits") if isinstance(spec, dict) else None
    if not isinstance(edit_list, list):
        return {"error": "bad_spec", "detail": "spec must be a dict with a list 'edits'",
                "output_dir": str(out_dir)}
    try:
        prolog, root = _parse_svg(svg_text)
    except Exception as exc:
        return {"error": "svg_parse_failed", "detail": "%s: %s" % (type(exc).__name__, exc),
                "svg_head": svg_text[:160], "output_dir": str(out_dir)}
    paths = _build_paths(root)
    order = list(root.iter())
    before, before_bytes = {}, bytearray()
    for elem in order:
        piece = canonical_element_bytes(elem)
        before_bytes.extend(piece)
        before[paths[elem]] = _sha256(piece)
    before_sha256 = _sha256(bytes(before_bytes))
    has_series = _svg_series_present(root)
    target_paths = set()
    edits_applied = []
    spec_notes = spec.get("notes")
    notes = list(spec_notes) if isinstance(spec_notes, list) else []
    for edit in edit_list:
        if not isinstance(edit, dict):
            edits_applied.append(_entry(None, "", [], "malformed_edit_entry"))
            continue
        op = edit.get("op")
        if op in ("replace_text", "replace_all_text"):
            match = str(edit["match"]) if edit.get("match") is not None else ""
            replacement = str(edit["replacement"]) if edit.get("replacement") is not None else ""
            all_scope = op == "replace_all_text" or edit.get("scope") == "all"
            hits, reason = _apply_text(order, paths, match, replacement, all_scope)
            target_paths.update(hits)
            edits_applied.append(_entry(op, match, hits, reason))
        elif op == "set_fill":
            series = str(edit["series"]) if edit.get("series") is not None else ""
            color = str(edit["color"]) if edit.get("color") is not None else ""
            hits, reason = _apply_fill(order, paths, series, color)
            if not hits and reason != "missing_series_or_color":
                reason = _fill_reason(series, has_series, notes)
            target_paths.update(hits)
            edits_applied.append(_entry(op, series, hits, reason))
        elif op == "set_palette":
            palette = edit.get("palette") or []
            hits, reason = _apply_palette(order, paths, palette)
            if not hits and reason is None:
                reason = "no_data_series_in_svg"
            target_paths.update(hits)
            edits_applied.append(_entry(op, ",".join(palette), hits, reason))
        elif op == "set_font_size":
            role = str(edit.get("role") or "label")
            size = edit.get("size_pt")
            if size is None:
                hits, reason = [], "missing_size_pt"
            else:
                hits, reason = _apply_font(order, paths, role, size)
            target_paths.update(hits)
            edits_applied.append(_entry(op, str(size) if size is not None else "", hits, reason))
        else:
            edits_applied.append(_entry(op, "", [], "unknown_op"))
    changed_paths, after_bytes = [], bytearray()
    _, orig_root = _parse_svg(svg_text)
    pre_paths = _build_paths(orig_root)
    orig_elems = {pre_paths.get(e): canonical_element_bytes(e)
                  for e in orig_root.iter() if pre_paths.get(e)}
    changed_elements = []
    for elem in order:
        piece = canonical_element_bytes(elem)
        after_bytes.extend(piece)
        path = paths[elem]
        if before.get(path) != _sha256(piece):
            changed_paths.append(path)
            changed_elements.append((path, piece))
    changed_paths = sorted(set(changed_paths))
    untouched_verified = bool(set(changed_paths) <= target_paths)
    untouched_count = len(before) - len(changed_paths)

    # source-preserving edit proof: on every CHANGED element the geometry must
    # stay byte-for-byte identical (only text content or style/fill/font-size
    # may change).  Any drift of coordinates/paths is an unauthorized change.
    geom_attrs = ("d", "x", "x1", "x2", "y", "y1", "y2", "cx", "cy", "r", "rx",
                  "ry", "width", "height", "points", "viewBox", "transform",
                  "pathLength", "matrix", "gradientTransform")
    _attr_re = re.compile(r'([A-Za-z_:][\w:.-]*)\s*=\s*(".*?"|\'.*?\')', re.S)
    geom_drift = []
    for path, new_piece in changed_elements:
        old_piece = orig_elems.get(path)
        if old_piece is None:
            geom_drift.append(f"{path}: old element not recoverable")
            continue
        new_attrs = dict(_attr_re.findall(new_piece.decode("utf-8", "replace")))
        old_attrs = dict(_attr_re.findall(old_piece.decode("utf-8", "replace")))
        for a in geom_attrs:
            if new_attrs.get(a) != old_attrs.get(a):
                geom_drift.append(f"{path}: attribute '{a}' changed")
    preserved_fraction = round((len(before) - len(changed_paths)) / max(len(before), 1), 6)
    body = ET.tostring(root, encoding="unicode")
    edited = prolog + body
    if svg_text.endswith("\n") and not edited.endswith("\n"):
        edited += "\n"
    out_dir.mkdir(parents=True, exist_ok=True)
    svg_path = out_dir / "edited.svg"
    svg_path.write_text(edited, encoding="utf-8")
    record = {
        "before_sha256": before_sha256, "after_sha256": _sha256(bytes(after_bytes)),
        "edits_applied": edits_applied, "untouched_verified": untouched_verified,
        "untouched_count": untouched_count, "changed_paths": changed_paths,
        "preserved_fraction": preserved_fraction,
        "geometry_invariant": not geom_drift,
        "unauthorized_changes": geom_drift[:20],
        "renderer_used": "none", "input_notes": notes,
    }
    _render_preview(edited, svg_path, out_dir, record)
    (out_dir / "edit_record.json").write_text(
        json.dumps(record, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8")
    return record
def _run_tool(command, env):
    try:
        proc = subprocess.run(command, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE)
        return proc.returncode == 0
    except OSError:
        return False


def _normalize_pdf(path):
    """Zero run-variant PDF metadata, length-preserving -> deterministic bytes."""
    try:
        text = path.read_bytes().decode("latin-1")
        text = _PDF_DATE_RE.sub("D:00000000000000", text)
        text = _PDF_ID_RE.sub(lambda m: m.group(1) + "0" * len(m.group(2)) + m.group(3)
                              + "0" * len(m.group(4)) + m.group(5), text)
        text = _PDF_CKSUM_RE.sub(lambda m: m.group(1) + "0" * len(m.group(2)), text)
        path.write_bytes(text.encode("latin-1"))
    except OSError:
        pass
def _render_preview(edited_svg, edited_svg_path, out_dir, record):
    """Best-effort preview: cairosvg -> pdftocairo -> rsvg-convert ->
    inkscape -> soffice for PDF, then pdftoppm -png -r 150 for PNG."""
    out_dir = Path(out_dir)
    pdf_path = out_dir / "edited.pdf"
    png_path = out_dir / "edited.png"
    for stale in (pdf_path, png_path):
        try:
            stale.unlink()
        except OSError:
            pass
    env = dict(os.environ)
    env["SOURCE_DATE_EPOCH"] = "0"  # deterministic renderer output
    env.setdefault("LC_ALL", "C")
    pdf_maker = None
    try:
        import cairosvg
        cairosvg.svg2pdf(bytestring=edited_svg.encode("utf-8"), write_to=str(pdf_path))
        if pdf_path.exists() and pdf_path.stat().st_size > 0:
            pdf_maker = "cairosvg"
    except Exception:
        pass
    if pdf_maker is None:
        candidates = (
            ("pdftocairo", ["pdftocairo", "-svg2pdf", str(edited_svg_path), str(pdf_path)]),
            ("rsvg-convert", ["rsvg-convert", "-f", "pdf", "-o", str(pdf_path), str(edited_svg_path)]),
            ("inkscape", ["inkscape", "--export-type=pdf",
                          "--export-filename=%s" % pdf_path, str(edited_svg_path)]),
            ("inkscape", ["inkscape", str(edited_svg_path), "--export-pdf=%s" % pdf_path]),
            # a private profile dir avoids LibreOffice's user-profile lock when
            # two cases run back to back (the usual cause of a silent no-op)
            ("soffice", ["soffice",
                         "-env:UserInstallation=file:///tmp/lo-figskill-%d" % os.getpid(),
                         "--headless", "--convert-to", "pdf", "--outdir", str(out_dir),
                         str(edited_svg_path)]),
        )
        for tool, command in candidates:
            if shutil.which(tool) is None:
                continue
            if _run_tool(command, env) and pdf_path.exists() and pdf_path.stat().st_size > 0:
                pdf_maker = tool
                break
    png_made = False
    if pdf_maker is not None:
        _normalize_pdf(pdf_path)
        if shutil.which("pdftoppm") is not None:
            png_made = _run_tool(
                ["pdftoppm", "-png", "-r", "150", "-singlefile",
                 str(pdf_path), str(out_dir / "edited")], env) and png_path.exists()
    if pdf_maker is None:
        record["input_notes"].append(
            "preview unavailable: no renderer found (cairosvg, pdftocairo, "
            "rsvg-convert, inkscape, soffice)")
    record["renderer_used"] = (pdf_maker or "none") + ("+pdftoppm" if png_made else "")
def run_edit_pipeline(svg_path, spec_or_task, out_dir):
    """Read SVG -> resolve spec (dict spec or task text) -> apply -> export
    edit_record; the single entry point shared by the CLI."""
    svg_path = Path(svg_path)
    out_dir = Path(out_dir)
    try:
        svg_text = svg_path.read_text(encoding="utf-8")
    except OSError as exc:
        return {"error": "read_failed", "detail": str(exc),
                "path": str(svg_path), "output_dir": str(out_dir)}
    if isinstance(spec_or_task, dict):
        spec = spec_or_task
    elif isinstance(spec_or_task, str):
        spec = parse_edit_spec(spec_or_task, svg_text)
    else:
        return {"error": "bad_spec_or_task", "detail": "spec_or_task must be dict or str",
                "path": str(svg_path), "output_dir": str(out_dir)}
    return apply_edits(svg_text, spec, out_dir)
def _main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python3 -m figskill.edit",
        description="Precision edits on an existing SVG with a verifiable audit record.")
    parser.add_argument("--svg", required=True, help="input SVG file")
    parser.add_argument("--out", required=True, help="output directory")
    parser.add_argument("--task", default=None, help="natural-language edit task")
    parser.add_argument("--spec", default=None, help="JSON edit spec file (overrides --task)")
    args = parser.parse_args(argv)
    def fail(message):
        print(json.dumps(message, ensure_ascii=False, sort_keys=True), file=sys.stderr)
        return 1
    svg_path = Path(args.svg)
    try:
        svg_text = svg_path.read_text(encoding="utf-8")
    except OSError as exc:
        return fail({"error": "read_failed", "detail": str(exc), "path": str(svg_path)})
    if args.spec:
        try:
            spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return fail({"error": "spec_read_failed", "detail": str(exc), "path": args.spec})
    elif args.task is not None:
        spec = parse_edit_spec(args.task, svg_text)
    else:
        spec = parse_edit_spec("", svg_text)
    record = run_edit_pipeline(str(svg_path), spec, Path(args.out))
    print(json.dumps(record, ensure_ascii=False, sort_keys=True))
    return 1 if record.get("error") else 0

if __name__ == "__main__":
    raise SystemExit(_main())
