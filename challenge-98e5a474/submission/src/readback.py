"""Per-format readback verification: re-read each exported artifact and
report defects as JSON issues (PDF fonts/text-layer/page-size, PNG DPI/size/
blank/edge-bleed, SVG parse/marker/arrow-geometry/typography). Missing tools
or optional imports (numpy, Pillow) yield an honest level:"unverified" issue
— never a crash or fake pass.

API: check_pdf / check_png / check_svg -> (issues, meta); run_all -> dict.
CLI: python3 readback.py <svg> <png> <pdf> [spec.json]"""

import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

try:
  import numpy as _np
except Exception:
  _np = None
try:
  from PIL import Image as _PIL
except Exception:
  _PIL = None

_TIMEOUT = 10          # every subprocess
_PTM = 72.0 / 25.4     # points per millimetre
_NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"

def _issue(level, code, msg):
  return {"level": level, "code": code, "msg": msg}

_e = lambda c, m: _issue("error", c, m)
_w = lambda c, m: _issue("warning", c, m)
_a = lambda c, m: _issue("advisory", c, m)
_i = lambda c, m: _issue("info", c, m)
_u = lambda c, m: _issue("unverified", c, m)

def _run(cmd):  # stdout captured, stderr->DEVNULL, 10s timeout
  if not shutil.which(cmd[0]):
    return -1, f"{cmd[0]} not found"
  try:
    p = subprocess.run(cmd, stdout=subprocess.PIPE,
             stderr=subprocess.DEVNULL, timeout=_TIMEOUT)
    return p.returncode, p.stdout.decode("utf-8", "replace")
  except Exception as e:
    return -1, str(e)

def _poppler(cmd, code, issues):
  rc, out = _run(cmd)
  if rc:
    issues.append(_u(code, f"{cmd[0]} failed"))
    return None
  return out

def _num(v):
  try:
    return float(str(v).strip())
  except Exception:
    return None

def _loc(t):
  return t.rsplit("}", 1)[-1]

def _first(el, tag):
  return next((c for c in el.iter() if _loc(c.tag) == tag), None)

def _by_id(root, eid):
  return next((el for el in root.iter() if el.get("id") == eid), None)

def _attr_num(el, attr, pat):
  v = _num(el.get(attr))
  if v is None:
    m = re.search(pat, el.get("style") or "")
    if m:
      v = float(m.group(1))
  return v

def check_pdf(path, svg_width_mm=None, svg_height_mm=None):
  """Verify a PDF artifact. Returns (issues, meta)."""
  issues, meta = [], {"path": path}
  if not os.path.exists(path):
    return [_e("pdf_missing", f"not found: {path}")], meta
  try:
    if open(path, "rb").read(5) != b"%PDF-":
      return issues + [_e("pdf_bad_magic", "not a PDF")], meta
  except OSError as e:
    return issues + [_e("pdf_unreadable", str(e))], meta
  out = _poppler(["pdffonts", path], "pdf_pdffonts_unavailable", issues)
  if out is not None:
    fonts = []
    for ln in out.splitlines()[2:]:
      emb = (ln[71:75] if len(ln) >= 75 else "").strip()
      if emb not in ("yes", "no"):
        m = re.search(r"\b(yes|no)\b", ln[54:] if len(ln) > 54 else ln)
        emb = m.group(1) if m else ""
      if emb:
        fonts.append(emb)
    no = fonts.count("no")
    meta["fonts"], meta["fonts_not_embedded"] = len(fonts), no
    if no:
      issues.append(_w("pdf_font_not_embedded", f"{no}/{len(fonts)} fonts not embedded"))
  out = _poppler(["pdftotext", path, "-"], "pdf_pdftotext_unavailable", issues)
  if out is not None:
    meta["text_chars"] = len(out.strip())
    if meta["text_chars"] == 0:
      issues.append(_w("pdf_no_text_layer", "PDF has no extractable text layer"))
    elif meta["text_chars"] < 10:
      issues.append(_a("pdf_sparse_text", f"{meta['text_chars']} text chars (<10)"))
  out = _poppler(["pdfinfo", path], "pdf_pdfinfo_unavailable", issues)
  if out is not None:
    m = re.search(r"^Pages:\s+(\d+)", out, re.M)
    if m:
      meta["pages"] = int(m.group(1))
      if meta["pages"] != 1:
        issues.append(_w("pdf_multiple_pages", f"{meta['pages']} pages, expected 1"))
    else:
      issues.append(_u("pdf_pages_unavailable", "pages unreadable"))
    exp = svg_width_mm is not None and svg_height_mm is not None
    m = re.search(r"Page\s+size:\s*([\d.]+)\s*x\s*([\d.]+)", out)
    if m:
      w, h = float(m.group(1)), float(m.group(2))
      meta["page_size_pt"] = [round(w, 2), round(h, 2)]
      if exp:
        ew, eh = svg_width_mm * _PTM, svg_height_mm * _PTM
        if abs(w - ew) > 1.5 or abs(h - eh) > 1.5:
          issues.append(_e("pdf_page_size_mismatch",
                  f"page {w:g}x{h:g}pt vs expected {ew:g}x{eh:g}pt"))
    elif exp:
      issues.append(_u("pdf_page_size_unavailable", "size unreadable"))
  return issues, meta

def _corner_means(gray, w, h):
  """3x3 corner means via downscale (PIL-only fallback)."""
  return [gray.crop((x0, y0, x0 + 3, y0 + 3)).resize((1, 1), _PIL.LANCZOS).getpixel((0, 0))
      for x0, y0 in ((0, 0), (w - 3, 0), (0, h - 3), (w - 3, h - 3))]

def check_png(path, expected_w=None, expected_h=None, dpi_min=200):
  """Verify a PNG artifact (pixels + pHYs/DPI metadata). Returns (issues, meta)."""
  issues, meta = [], {"path": path}
  if not os.path.exists(path):
    return [_e("png_missing", f"not found: {path}")], meta
  try:
    magic = open(path, "rb").read(8)
  except OSError as e:
    return issues + [_e("png_unreadable", str(e))], meta
  if magic != b"\x89PNG\r\n\x1a\n":
    return issues + [_e("png_bad_magic", "not a PNG")], meta
  if _PIL is None:
    return issues + [_u("png_pillow_unavailable", "Pillow not importable")], meta
  try:
    with _PIL.open(path) as im:
      w, h = im.size
      gray = im.convert("L")
      if expected_w is not None and expected_h is not None and \
          (w != int(expected_w) or h != int(expected_h)):
        issues.append(_e("png_size_mismatch",
                f"actual {w}x{h} != expected {expected_w}x{expected_h}"))
      dpi_info = im.info.get("dpi")
      dpix = _num(dpi_info[0]) if isinstance(dpi_info, (tuple, list)) and dpi_info else None
      if not dpix or dpix <= 0:
        meta["dpi"] = None
        issues.append(_a("png_no_dpi_metadata", "no pHYs/DPI metadata"))
      elif dpix < float(dpi_min):
        meta["dpi"] = dpix
        issues.append(_e("png_dpi_low", f"DPI {dpix:g} < required {dpi_min}"))
      else:
        meta["dpi"] = dpix
      if _np is not None:
        a = _np.asarray(gray, dtype=_np.uint8)
        ink = float((a < 250).mean())
        corners = [float(a[:3, :3].mean()), float(a[:3, -3:].mean()),
             float(a[-3:, :3].mean()), float(a[-3:, -3:].mean())]
      else:  # pure-Pillow fallback: histogram + corner crops
        hist = gray.histogram()
        ink = sum(hist[:250]) / max(1, w * h)
        corners = _corner_means(gray, w, h)
      meta["width"], meta["height"] = w, h
      meta["ink_fraction"] = round(ink, 5)
      if ink < 0.002:
        issues.append(_e("png_blank", f"ink {ink * 100:.3f}% < 0.2%"))
      if min(corners) <= 250.0:
        issues.append(_a("png_edge_bleed", f"corner {min(corners):.1f} not white"))
  except Exception as e:
    return issues + [_u("png_read_failed", f"decode failed: {str(e)[:60]}")], meta
  return issues, meta

def _d_endpoint(d):
  """Last point of path 'd' (absolute only; H/V/relative -> None)."""
  if not d or re.search(r"[a-zHV]", d):
    return None
  n = [float(t) for t in re.findall(_NUM, d)]
  return (n[-2], n[-1]) if len(n) >= 2 else None

def _node_centers(root):
  """Entity id -> (cx, cy) from node-* groups."""
  centers = {}
  for el in root.iter():
    if _loc(el.tag) != "g" or not (el.get("id") or "").startswith("node-"):
      continue
    rect = _first(el, "rect")
    if rect is None:
      continue
    w, h = _num(rect.get("width")), _num(rect.get("height"))
    if w is None or h is None:
      continue
    tx = ty = 0.0
    t = (el.get("transform") or "").strip()
    if t:
      m = re.fullmatch(r"translate\(\s*([-\d.]+)[ ,]+([-\d.]+)\s*\)", t)
      if not m:
        continue
      tx, ty = float(m.group(1)), float(m.group(2))
    centers[el.get("id")[5:]] = (tx + (_num(rect.get("x")) or 0) + w / 2,
                  ty + (_num(rect.get("y")) or 0) + h / 2)
  return centers

def check_svg(path, entities=None, relations=None):
  """Verify an editable SVG artifact. Returns (issues, meta)."""
  issues, meta = [], {"path": path}
  if not os.path.exists(path):
    return [_e("svg_missing", f"not found: {path}")], meta
  try:
    with open(path, "r", encoding="utf-8") as f:
      root = ET.fromstring(f.read())
  except Exception as e:
    meta["parse_error"] = str(e)[:100]
    return issues + [_e("svg_parse_failed", f"unparseable: {str(e)[:80]}")], meta
  marker_ids = {m.get("id") for m in root.iter() if _loc(m.tag) == "marker"}
  for el in root.iter():
    tag = _loc(el.tag)
    if tag == "text":  # typography floor
      fs = _attr_num(el, "font-size", r"font-size\s*:\s*([\d.]+)")
      if fs is not None and fs < 5.0:
        issues.append(_a("svg_font_too_small",
                f"<text id='{el.get('id') or '?'}'> font-size {fs:g} < 5pt"))
    if tag in {"path", "rect", "line", "circle", "ellipse", "polyline", "polygon"}:
      sw = _attr_num(el, "stroke-width", r"stroke-width\s*:\s*([\d.]+)")
      if sw is not None and sw < 0.5:
        issues.append(_a("svg_stroke_too_thin",
                f"<{tag} id='{el.get('id') or '?'}'> stroke-width {sw:g} < 0.5"))
    if tag == "g":  # arrow/tee marker on directed edges
      gid, etype = el.get("id") or "", el.get("data-type") or ""
      if gid.startswith("edge-") and etype in {"activates", "causes", "precedes",
                          "regulates", "inhibits"}:
        path = _first(el, "path")
        me = (path.get("marker-end") or "").strip() if path is not None else ""
        m = re.search(r"url\(\s*#([^)\s]+)\s*\)", me)
        ref = m.group(1) if m else None
        if not ref or ref not in marker_ids:
          issues.append(_w("svg_marker_missing",
                  f"{gid} (data-type={etype}): no arrow/tee marker-end"))
  if relations:  # arrow-tip geometry vs semantic source->target
    centers = _node_centers(root)
    checked = skipped = 0
    for rel in relations:
      if not isinstance(rel, dict) or not rel.get("id") or \
          not rel.get("source") or not rel.get("target"):
        skipped += 1
        continue
      rid, src, dst = rel["id"], rel["source"], rel["target"]
      edge = _by_id(root, "edge-%s" % rid)
      path = _first(edge, "path") if edge is not None else None
      if path is None or not (path.get("marker-end") or "").strip():
        skipped += 1
        continue
      tip = _d_endpoint(path.get("d"))
      sc, dc = centers.get(str(src)), centers.get(str(dst))
      if tip is None or sc is None or dc is None:
        skipped += 1
        continue
      checked += 1
      if (tip[0] - dc[0]) ** 2 + (tip[1] - dc[1]) ** 2 > \
          (tip[0] - sc[0]) ** 2 + (tip[1] - sc[1]) ** 2 + 1.0:
        issues.append(_e("marker_geometry_reversed",
                f"edge-{rid}: tip nearer source '{src}' than target '{dst}'"))
    meta["marker_geometry_checked"], meta["marker_geometry_skipped"] = checked, skipped
    if skipped:
      issues.append(_i("marker_geometry_skipped", f"{skipped} relations skipped: no geometry"))
  else:
    issues.append(_i("marker_geometry_skipped", "relations not provided"))
  return issues, meta

def run_all(svg_path, png_path, pdf_path, entities=None, relations=None):
  """Run all per-format checks; aggregate issues and a level summary."""
  si, sm = check_svg(svg_path, entities, relations)
  pi, pm = check_png(png_path)
  fi, fm = check_pdf(pdf_path)
  issues = si + pi + fi
  cnt = lambda lv: sum(1 for i in issues if i["level"] == lv)
  return {"issues": issues,
      "meta": {"svg": sm, "png": pm, "pdf": fm},
      "summary": {"errors": cnt("error"), "warnings": cnt("warning"),
            "unverified": cnt("unverified")}}

def _cli(argv):
  if len(argv) < 4:
    sys.stderr.write("usage: readback.py <svg> <png> <pdf> [spec.json]\n")
    return 2
  entities = relations = None
  if len(argv) > 4:
    try:
      spec = json.load(open(argv[4], encoding="utf-8"))
      entities, relations = spec.get("entities"), spec.get("relations")
    except Exception as e:
      print(json.dumps({"error": f"cannot read spec: {e}"}))
      return 1
  res = run_all(argv[1], argv[2], argv[3], entities, relations)
  print(json.dumps(res, ensure_ascii=False, indent=2))
  return 1 if res["summary"].get("errors") else 0

if __name__ == "__main__":
  sys.exit(_cli(sys.argv))
