"""Deterministic layout for a one-page graphical abstract.

The agent supplies the science (spec.json); this module turns it into fixed
geometry: a title band, an optional entity/relation mechanism strip, and the
four panels (question / method / result / conclusion) in a reading-order
template.  The same spec always yields the same geometry.
"""

import math
import re

import model


# --------------------------------------------------------------------------
# text metrics (deterministic approximation; CJK-aware)
# --------------------------------------------------------------------------
def char_w(ch, fs):
    """Per-character advance-width fallback table (CJK-aware, deterministic)."""
    o = ord(ch)
    if ch == " ":
        return fs * 0.30
    if ch in ".,:;!?'\"()[]{}|/-_+=<>~^·•":
        return fs * 0.42
    if ch in "mwMW@":
        return fs * 0.84  # wide Latin glyphs
    if 0x2E80 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF or 0x3040 <= o <= 0x30FF:
        return fs * 1.0  # CJK full-width
    if o >= 0xAC00 and o <= 0xD7AF:
        return fs * 1.0  # Hangul
    if ch.isdigit():
        return fs * 0.56
    if ch.isupper():
        return fs * 0.66
    return fs * 0.55


def text_w(text, fs):
    """Real font-advance width via fontmetrics (FT2Font); falls back to the
    deterministic approximation table when font measurement is unavailable."""
    try:
        import fontmetrics
        return fontmetrics.text_width(str(text), float(fs))
    except Exception:
        return sum(char_w(c, fs) for c in str(text))


_CJK = "\u2e80-\u9fff\u3040-\u30ff\uac00-\ud7af\uf900-\ufaff"


def wrap(text, fs, max_w):
    """Word-aware greedy wrap: CJK breaks per character, Latin words / numbers
    stay whole; explicit newlines preserved."""
    lines = []
    for para in str(text).split("\n"):
        if not para.strip():
            lines.append("")
            continue
        units = re.findall(rf"[{_CJK}]|[^\s{_CJK}]+|\s+", para)
        cur = ""
        for u in units:
            if u.isspace():
                if cur and not cur.endswith(" "):
                    cur += " "
                continue
            nxt = cur + u
            if cur and text_w(nxt, fs) > max_w:
                lines.append(cur.rstrip())
                cur = u
            else:
                cur = nxt
        lines.append(cur.rstrip())
    return lines


def line_h(fs):
    return fs * 1.38


# --------------------------------------------------------------------------
# panel content assembly
# --------------------------------------------------------------------------
def build_panels(norm, style):
    fs_body = float(style["body_size"])
    fs_small = float(style["small_size"])

    def panel(role, heading, body_text, items=None, charts=None, sources=None, extra=None):
        return {
            "role": role, "heading": heading, "body_text": body_text or "",
            "items": items or [], "charts": charts or [],
            "sources": sources or [], "extra": extra or "",
        }

    q = norm["question"]
    m = norm["method"]
    r = norm["results"]
    c = norm["conclusion"]

    panels = [
        panel("question", q["heading"], q["text"], sources=q["sources"]),
        panel("method", m["heading"], m["text"], items=m["steps"], sources=m["sources"]),
    ]

    findings = [{"label": f["label"], "value": f["value"], "unit": f["unit"],
                 "baseline": f["baseline"], "sources": f["sources"]}
                for f in r["findings"]]
    panels.append(panel("result", r["heading"], r["text"], items=findings,
                        charts=r["charts"], sources=r["sources"]))
    panels.append(panel("conclusion", c["heading"], c["text"],
                        sources=c["sources"], extra=c["qualification"]))
    return panels


def _panel_body_lines(panel, style, width):
    fs_body = float(style["body_size"])
    fs_small = float(style["small_size"])
    pad = float(style["padding"])
    avail = max(20, width - 2 * pad)
    lines = wrap(panel["body_text"], fs_body, avail) if panel["body_text"] else []
    for it in panel["items"]:
        label = str(it.get("label") or "")
        if it.get("value") is not None:
            label += f"  {it['value']}"
        unit = str(it.get("unit") or "")
        if unit:
            label += unit if unit in ("%", "°", "‰", "℃", "°C") else f" {unit}"
        if it.get("baseline"):
            label += f"  (对照: {it['baseline']})"
        lines += wrap("• " + label, fs_small, avail)
    extra = panel.get("extra")
    if extra:
        lines += wrap("限定: " + extra, fs_small, avail)
    return lines, fs_body, fs_small


def _estimate_panel_height(panel, style, width):
    """Estimate the height needed for a panel's text + charts."""
    lines, fs_body, fs_small = _panel_body_lines(panel, style, width)
    h = float(style["padding"]) * 2
    h += line_h(float(style["heading_size"])) + 6
    for ln in lines:
        h += line_h(fs_small if ln.startswith(("•", "限定:")) else fs_body)
    for ch in panel["charts"]:
        h += _chart_height(ch, width - 2 * float(style["padding"]), fs_small)
    return h


def _chart_height(ch, avail_w, fs_small=13.0):
    """Chart box height including wrapped title, legend, x labels, plot area
    and the value labels printed above bars."""
    title = str(ch.get("title") or "")
    n_lines = 1
    if title:
        n_lines = min(2, len(wrap(title, fs_small, max(40.0, avail_w - 26))) or 1)
    t_h = fs_small * 1.45 * n_lines + 8
    legend_h = fs_small * 1.7 + 6
    xlabel_h = fs_small * 1.5 + 4
    pts = ch.get("table_points") or []
    ncat = max(len(ch.get("categories") or []), len(pts), 1)
    kind = (ch.get("kind") or ch.get("type") or "bar")
    if kind == "bar":
        body = 80 + 26 * min(ncat, 9)
    else:
        body = 120
    body += fs_small * 1.1  # value labels above bars/points
    return t_h + legend_h + xlabel_h + body


# --------------------------------------------------------------------------
# templates
# --------------------------------------------------------------------------
def _grid_rects(n, W, H, pad, gap, cols, rows):
    """Split the content area into a cols x rows grid of equal cells."""
    aw = W - 2 * pad - (cols - 1) * gap
    ah = H - 2 * pad - (rows - 1) * gap
    cw = aw / cols
    ch = ah / rows
    rects = []
    for i in range(n):
        r, c = divmod(i, cols)
        rects.append((pad + c * (cw + gap), pad + r * (ch + gap), cw, ch))
    return rects


def layout_abstract(norm, style, canvas):
    W = float(canvas["width"])
    H = float(canvas["height"])
    pad = float(style["padding"])
    gap = float(style["panel_gap"])
    title_h = line_h(float(style["title_size"])) + 14
    mech_h = 0.0
    mech_rect = None
    footer_h = float(style["caption_size"]) * 1.3 + 22.0

    layout = norm["layout"]
    if layout not in model.TEMPLATES:
        layout = "flow"

    panels = build_panels(norm, style)

    # optional mechanism strip consumes a band of its own (except 'center')
    entities = norm["entities"]
    relations = norm["relations"]
    has_mech = bool(entities)

    # In 'center', charts live in the central visual area, not inside the
    # result panel (the corner panels stay compact text blocks).
    center_charts = []
    if layout == "center":
        for p in panels:
            if p["role"] == "result":
                center_charts = list(p["charts"])
                p["charts"] = []

    # reserve height for mechanism band (adaptive to entity count + compartments)
    content_top = pad + title_h
    if has_mech and layout != "center":
        fs = float(style["body_size"])
        mech_bands = mechanism_bands(entities, W - 2 * pad - 16, fs, norm.get("compartments"))
        mech_h = mechanism_height(mech_bands, fs)
        content_top += mech_h + gap

    content_H = H - content_top - pad - footer_h
    chart_rects = []

    def _alloc_rows(needs, n):
        """Distribute content_H among n stacked panels proportional to needs."""
        avail = content_H - (n - 1) * gap
        total = sum(needs) or 1.0
        if avail >= total:
            extra = (avail - total) / n
            return [x + extra for x in needs]
        scale = avail / total
        return [x * scale for x in needs]

    if layout == "flow":
        # Unequal columns: the core result is the dominant element (rubric:
        # 版式与视觉层级), the other three stay subordinate.  Weights are fixed
        # so the same spec still renders byte-identically.
        weights = {"question": 0.92, "method": 1.0, "result": 1.24, "conclusion": 0.94}
        base = W - 2 * pad - 3 * gap
        wsum = sum(weights.get(p["role"], 1.0) for p in panels)
        widths = [base * weights.get(p["role"], 1.0) / wsum for p in panels]
        xs, x = [], pad
        for w in widths:
            xs.append(x)
            x += w + gap
        needs = [_estimate_panel_height(p, style, w) for p, w in zip(panels, widths)]
        ph = min(content_H, max(needs) + 2 * pad)
        y0 = content_top + (content_H - ph) / 2
        rects = [(xs[i], y0, widths[i], ph) for i in range(4)]
    elif layout == "staged":
        w = W - 2 * pad
        needs = [_estimate_panel_height(p, style, w) for p in panels]
        hs = _alloc_rows(needs, 4)
        y = content_top
        rects = []
        for r, h in enumerate(hs):
            rects.append((pad, y, w, h))
            y += h + gap
    elif layout == "panel":
        rects = _grid_rects(4, W, content_H, pad, gap, 2, 2)
        rects = [(x, y + content_top, w, h) for (x, y, w, h) in rects]
    else:  # center
        # Q top-left, M bottom-left, R top-right, C bottom-right around a center visual
        mw = min(W * 0.46, 560)
        mh = min(content_H * 0.62, 400)
        cx = (W - mw) / 2
        cy = content_top + (content_H - mh) / 2
        rects = [
            (pad, content_top, W * 0.36, cy - content_top - gap / 2),          # Q
            (pad, cy + mh + gap / 2, W * 0.36, content_top + content_H - cy - mh - gap / 2),  # M
            (W - pad - W * 0.36, content_top, W * 0.36, cy - content_top - gap / 2),          # R
            (W - pad - W * 0.36, cy + mh + gap / 2, W * 0.36, content_top + content_H - cy - mh - gap / 2),  # C
        ]
        center_rect = (cx, cy, mw, mh)
        # split the center area among mechanism and charts
        center_slots = []
        if has_mech:
            center_slots.append(("mech", None))
        center_slots += [("chart", ch) for ch in center_charts]
        n = len(center_slots)
        if n:
            item_h = (mh - (n - 1) * gap) / n
            for i, (kind, ch) in enumerate(center_slots):
                center_slots[i] = (kind, ch, (cx, cy + i * (item_h + gap), mw, item_h))
        mech_rect = next((r for k, _, r in center_slots if k == "mech"), None)
        chart_rects = [(ch, r) for k, ch, r in center_slots if k == "chart"]

    # order panels: Q, M, R, C regardless of template
    panel_rects = {p["role"]: rects[i] for i, p in enumerate(panels)}

    # grow canvas height (once, up to a cap) if any panel cannot fit its content,
    # so the figure adapts instead of silently overflowing; re-run deterministically.
    grow = 0.0
    for p in panels:
        x, y, w, h = panel_rects[p["role"]]
        grow = max(grow, _estimate_panel_height(p, style, w) - h)
    if grow > 2.0 and canvas["height"] + grow <= 2600.0:
        canvas["height"] = int(canvas["height"] + grow + pad)
        return layout_abstract(norm, style, canvas)

    # mechanism band geometry (non-center templates)
    if has_mech and layout != "center":
        mech_rect = (pad, pad + title_h, W - 2 * pad, mech_h)

    # position entities inside the mechanism band
    mech_scene = layout_mechanism(entities, relations, mech_rect, style,
                                  norm.get("compartments")) if mech_rect else None

    scene = {
        "canvas": canvas,
        "title": {"x": pad, "y": pad, "w": W - 2 * pad, "h": title_h,
                  "text": norm["title"]},
        "mechanism": mech_scene,
        "center_charts": chart_rects,
        "panels": [],
        "footer": {"x": pad, "y": H - pad - footer_h + 6, "w": W - 2 * pad, "h": footer_h - 6},
    }

    for p in panels:
        x, y, w, h = panel_rects[p["role"]]
        lines, fs_body, fs_small = _panel_body_lines(p, style, w)
        scene["panels"].append({
            "role": p["role"], "heading": p["heading"], "body_text": p["body_text"],
            "items": p["items"], "charts": p["charts"], "sources": p["sources"],
            "extra": p["extra"],
            "x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "h": round(h, 1),
            "lines": lines, "fs_body": fs_body, "fs_small": fs_small,
            "reading_order": {"question": 1, "method": 2, "result": 3, "conclusion": 4}[p["role"]],
        })
    scene["layout"] = layout
    return scene


# --------------------------------------------------------------------------
# mechanism (entities + relations) layout with compartment bands
# --------------------------------------------------------------------------
def _pack_rows(entities, avail_w, fs, pad=8.0):
    """Greedy row packing of entity boxes; returns list of rows (entity, w)."""
    rows, cur, cur_w = [], [], 0.0
    for e in entities:
        lw = text_w(e["label"], fs) + 2 * pad
        if cur and cur_w + lw + 16.0 > avail_w:
            rows.append(cur)
            cur, cur_w = [], 0.0
        cur.append((e, lw))
        cur_w += lw + (16.0 if len(cur) > 1 else 0.0)
    if cur:
        rows.append(cur)
    return rows


def _band_style_for(entity, compartments):
    """Resolve the band style ('membrane'/'dashed'/None) for an entity."""
    cid = entity.get("compartment") or ""
    for c in compartments or []:
        if c["id"] == cid:
            return c
    return None


def mechanism_bands(entities, avail_w, fs, compartments=None):
    """Group entities into compartment bands (top-down by declared order).

    Returns a list of band dicts: {id, label, style, rows:[[(entity, w), ...]]}.
    Entities without a declared compartment (or with an unknown one) go into a
    leading dashed 'not specified' band only when at least one other entity IS
    compartmented; otherwise a single unlabeled band reproduces the legacy grid.
    """
    compartmented = [e for e in entities if (e.get("compartment") or "") and
                     any(c["id"] == e["compartment"] for c in compartments or [])]
    if not compartmented:
        return [{"id": None, "label": "", "style": None,
                 "rows": _pack_rows(entities, avail_w, fs)}]

    lookup = {c["id"]: c for c in compartments or []}
    groups, unassigned = {}, []
    for e in entities:
        cid = e.get("compartment") or ""
        if cid in lookup:
            groups.setdefault(cid, []).append(e)
        else:
            unassigned.append(e)

    bands = []
    if unassigned:
        rows = _pack_rows(unassigned, avail_w, fs)
        bands.append({"id": "not_specified", "label": "cellular localization not specified",
                      "style": "dashed", "rows": rows})
    order = sorted([c for c in lookup.values() if c["id"] in groups],
                   key=lambda c: (c.get("order", 99), c["id"]))
    for c in order:
        bands.append({"id": c["id"], "label": c.get("label") or c["id"],
                      "style": c.get("style"), "rows": _pack_rows(groups[c["id"]], avail_w, fs)})
    return bands


def _entity_box_h(band_style, fs):
    return 44.0 if band_style == "membrane" else line_h(fs) + 10.0


def mechanism_height(bands, fs, gap=10.0):
    total = 0.0
    for b in bands:
        row_h = line_h(fs) + 16.0
        h = len(b["rows"]) * row_h + 14.0
        if b.get("label"):
            h += 22.0
        if b["style"] == "membrane":
            h = max(h, 56.0)
        total += h
    return total + gap * max(0, len(bands) - 1)


def mechanism_rows(entities, avail_w, fs, compartments=None):
    bands = mechanism_bands(entities, avail_w, fs, compartments)
    # legacy callers only need a rough row count; return total packed rows
    return sum(len(b["rows"]) for b in bands)


def layout_mechanism(entities, relations, rect, style, compartments=None):
    if not entities:
        return None
    x, y, w, h = rect
    fs = float(style["body_size"])
    avail = w - 16.0
    bands = mechanism_bands(entities, avail, fs, compartments)
    pos = {}
    band_meta = []
    row_h = line_h(fs) + 16.0
    yc = y + 8.0
    for b in bands:
        label_h = 22.0 if b.get("label") else 0.0
        bh = len(b["rows"]) * row_h + 14.0 + label_h
        membrane_cy = None
        if b["style"] == "membrane":
            bh = max(bh, 56.0)
            membrane_cy = yc + bh / 2.0
        b["y0"], b["y1"] = round(yc, 1), round(yc + bh, 1)
        rows_y = yc + label_h
        for r, row in enumerate(b["rows"]):
            total = sum(lw for _, lw in row) + 16.0 * (len(row) - 1)
            cx = x + 8.0 + (avail - total) / 2.0  # center the row horizontally
            for e, lw in row:
                eh = _entity_box_h(b["style"], fs)
                if membrane_cy is not None:
                    ey = membrane_cy - eh / 2.0
                else:
                    ey = rows_y + r * row_h + (row_h - eh) / 2.0
                pos[e["id"]] = (round(cx, 1), round(ey, 1), round(lw, 1), round(eh, 1))
                cx += lw + 16.0
        band_meta.append({
            "id": b["id"], "label": b["label"], "style": b["style"],
            "y0": b["y0"], "y1": b["y1"],
            "membrane_cy": round(membrane_cy, 1) if membrane_cy is not None else None,
        })
        yc = b["y1"] + 10.0
    return {"x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "h": round(h, 1),
            "nodes": pos, "edges": relations, "bands": band_meta}
