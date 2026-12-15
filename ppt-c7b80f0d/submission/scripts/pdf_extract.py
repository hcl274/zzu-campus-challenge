#!/usr/bin/env python3
"""Extract a structured, page-anchored index from a research-paper PDF.

Output (paper.json) is the single machine-readable fact base the rest of the
pipeline reads: page text, section boundaries, figure/table/equation labels with
captions, references, and (best-effort) cropped figure/table images.

Usage:
    python3 scripts/pdf_extract.py --pdf INPUT.pdf --out work/paper.json \
        [--assets-dir work/assets] [--dpi 200] [--fallback pdftotext]

Deterministic text extraction is preferred; image/region detection is best-effort
and every uncertain field is marked honestly (see ``status`` and ``warnings``).
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

from common import ensure_dir, norm, read_text, write_json

# --------------------------------------------------------------------------- #
# Regular expressions (labels are kept as they appear in the paper)
# --------------------------------------------------------------------------- #
FIG_LABEL = re.compile(
    r"(?i)\b(?:fig(?:ure)?|图)\s*\.?\s*(\d{1,3})(?:\.?(\d{1,3}|[A-Za-z]))?\b"
)
TAB_LABEL = re.compile(r"(?i)\b(?:table|表)\s*\.?\s*(\d{1,3})\b")
EQ_LABEL = re.compile(r"\(\s*(\d{1,3})\s*\)")
SECTION = re.compile(
    r"^\s*((?:\d+(?:\.\d+)*\.?)\s+)?"
    r"(Abstract|Introduction|Related\s+Work|Background|Methods?|Materials?(?:\s+and\s+Methods)?|"
    r"Experimental|Results?(?:\s+and\s+Discussion)?|Discussion|Conclusion|Summary|"
    r"Limitations|Appendix|References|Acknowledg\w*|Supplementary|"
    r"摘要|引言|绪论|相关工作|背景|方法|材料与方法|实验|结果|讨论|结论|总结|局限|附录|参考文献|致谢|补充材料)"
    r"\s*:?\s*$",
    re.IGNORECASE,
)


def _pymupdf_extract(pdf_path, assets_dir, dpi):
    import pymupdf as fitz

    doc = fitz.open(pdf_path)
    if doc.needs_pass:
        # Try empty password once; if that fails, stop and report honestly.
        if not doc.authenticate(""):
            doc.close()
            return {"error": "encrypted", "detail": "PDF requires a password"}
    if doc.page_count == 0:
        # A truncated/corrupt xref can still open but expose 0 pages.
        doc.close()
        return {"error": "unparseable",
                "detail": "PDF opens but has 0 pages (truncated or corrupt xref table)"}

    meta = doc.metadata or {}
    pages = []
    page_texts = []
    image_blocks = []  # (page_index, bbox, xref)

    for pno in range(doc.page_count):
        page = doc[pno]
        text = page.get_text("text")
        page_texts.append({"page": pno + 1, "text": text})
        pages.append(text)
        # block anchors: stable localization IDs (pNN-bMMM) in reading order,
        # so evidence can cite a specific block rather than a whole page.
        blk_items = []
        for block in page.get_text("dict").get("blocks", []):
            if block.get("type") != 0:
                continue
            btxt = " ".join(
                "".join(sp.get("text", "") for sp in ln.get("spans", []))
                for ln in block.get("lines", [])
            ).strip()
            if not btxt:
                continue
            bbox = block.get("bbox", [0, 0, 0, 0])
            blk_items.append((bbox[1], bbox[0], btxt))
        # two-column aware: group by vertical band (20pt) then read left->right
        blk_items.sort(key=lambda t: (round(t[0] / 20), t[1]))
        page_texts[-1]["blocks"] = [
            {"id": f"p{pno + 1:02d}-b{i + 1:03d}", "text": t[2]}
            for i, t in enumerate(blk_items)
        ]
        for img in page.get_images(full=True):
            try:
                rects = page.get_image_rects(img[0])
            except Exception:
                continue
            for r in rects:
                image_blocks.append((pno, r, img[0]))

    # ---- figure / table / equation captions, anchored to page and y position ----
    figures, tables, equations = [], [], []
    for pno in range(doc.page_count):
        page = doc[pno]
        pg = pno + 1
        d = page.get_text("dict")
        lines = []  # (text, y0)
        for block in d.get("blocks", []):
            if block.get("type") != 0:
                continue
            for ln in block.get("lines", []):
                txt = "".join(sp.get("text", "") for sp in ln.get("spans", []))
                bbox = ln.get("bbox", [0, 0, 0, 0])
                lines.append((txt, bbox[1]))
        line_texts = [t for t, _ in lines]
        for i, (s, y0) in enumerate(lines):
            mf = FIG_LABEL.search(s)
            if mf and re.search(r"(?i)fig|图", s):
                suffix = ""
                if mf.group(2):
                    suffix = ("" if mf.group(2).isalpha() else ".") + mf.group(2)
                figures.append({
                    "label": f"Fig. {mf.group(1)}{suffix}",
                    "page": pg,
                    "y0": round(y0, 1),
                    "caption": _caption_block(line_texts, i),
                    "caption_line": s[:240],
                })
            mt = TAB_LABEL.search(s)
            if mt and re.search(r"(?i)table|表", s):
                tables.append({
                    "label": f"Table {mt.group(1)}",
                    "page": pg,
                    "y0": round(y0, 1),
                    "caption": _caption_block(line_texts, i),
                    "caption_line": s[:240],
                })
            if re.match(r"^\s*\(\d{1,3}\)\s*$", s) or (
                len(s) <= 120 and re.match(r"^\s*\(\d{1,3}\)\s*\S", s)
            ):
                if _looks_mathy(s):
                    equations.append({"label": s[:20].strip(), "page": pg, "text": s[:240]})

    figures = _dedup(figures, "label")
    tables = _dedup(tables, "label")

    # ---- associate raster images with figures only (tables stay textual) ----
    for item in figures:
        pno = item["page"] - 1
        cands = [b for b in image_blocks if b[0] == pno]
        cy = item.get("y0")
        # prefer an image lying above the caption on the same page
        above = [b for b in cands if cy is None or b[1].y1 <= cy + 20]
        pool = above or cands
        if not pool and item["page"] > 1:
            pool = [b for b in image_blocks if b[0] == pno - 1]
        if pool:
            best = max(pool, key=lambda b: (b[1].width * b[1].height))
            item["image_rect"] = [round(v, 1) for v in
                                  (best[1].x0, best[1].y0, best[1].x1, best[1].y1)]
            if assets_dir:
                try:
                    out_name = re.sub(r"[^A-Za-z0-9]+", "_", item["label"]).strip("_")
                    pix = doc[best[0]].get_pixmap(clip=best[1], dpi=dpi)
                    out_path = Path(assets_dir) / f"{out_name}.png"
                    pix.save(str(out_path))
                    item["asset"] = str(out_path)
                except Exception:
                    item["asset"] = None
        # fallback: no croppable bitmap -> render the caption's whole page so the
        # slide can still show an (explicitly labeled) evidence image instead of
        # silently dropping the figure.
        if not item.get("asset") and assets_dir and 0 <= pno < doc.page_count:
            try:
                out_name = re.sub(r"[^A-Za-z0-9]+", "_", item["label"]).strip("_")
                pix = doc[pno].get_pixmap(dpi=120)
                out_path = Path(assets_dir) / f"{out_name}_page.png"
                pix.save(str(out_path))
                item["asset"] = str(out_path)
                item["asset_fallback"] = "whole_page_render"
            except Exception:
                pass

    # ---- sections ----
    sections = _build_sections(page_texts)

    # ---- references ----
    refs = _extract_references(page_texts)

    # ---- title / authors / abstract ----
    head = _head_meta(page_texts, meta)

    # ---- scanned / no-text-layer detection ----
    warnings = []
    total_chars = sum(len(re.sub(r"\s+", "", p.get("text", ""))) for p in page_texts)
    avg = total_chars / max(1, len(page_texts))
    if avg < 40 or total_chars < 300:
        warnings.append("scanned_or_no_text_layer")
    scanned = bool(warnings)

    doc.close()
    return {
        "source": {"path": str(pdf_path), "filename": Path(pdf_path).name, "pages": len(pages)},
        "meta": head,
        "sections": sections,
        "figures": figures,
        "tables": tables,
        "equations": equations,
        "references": refs,
        "pages": page_texts,
        "warnings": warnings,
        "needs_ocr": scanned,
        "text_chars": total_chars,
    }


def _caption_block(lines, idx, look=6):
    parts = []
    for j in range(idx, min(len(lines), idx + look)):
        t = norm(lines[j])
        if t and len(t) < 8:
            continue
        if t:
            parts.append(t)
        if len(" ".join(parts)) > 400:
            break
    return " ".join(parts)[:600]


def _looks_mathy(s):
    return bool(re.search(r"[=+\-*/∑∫√αβγΔ≈≤≥→∈∂∞±]", s))


def _dedup(items, key):
    seen, out = set(), []
    for it in items:
        if it[key] in seen:
            continue
        seen.add(it[key])
        out.append(it)
    return out


def _build_sections(page_texts):
    sections = []
    current = None
    for pno, pg in enumerate(page_texts):
        for line in pg["text"].splitlines():
            s = norm(line)
            if len(s) > 80:
                continue
            m = SECTION.match(s)
            if m and (current is None or s.lower() != current["heading"].lower()):
                if current:
                    current["end_page"] = pno + 1
                current = {"heading": s, "start_page": pno + 1, "end_page": pno + 1}
                sections.append(current)
                break
    if current:
        current["end_page"] = len(page_texts)
    if not sections:
        sections = [{"heading": "(auto)", "start_page": 1, "end_page": len(page_texts)}]
    return sections


def _extract_references(page_texts):
    refs = []
    started = False
    for pg in page_texts:
        for line in pg["text"].splitlines():
            s = norm(line)
            if re.match(r"^\s*references?\s*:?\s*$", s, re.I) or re.match(r"^\s*参考文献\s*$", s):
                started = True
                continue
            if started and len(s) > 20:
                refs.append({"page": pg["page"], "text": s[:500]})
    return refs[:200]


def _head_meta(page_texts, meta):
    head = {"title": norm(meta.get("title")), "authors": norm(meta.get("author"))}
    first = page_texts[0]["text"] if page_texts else ""
    lines = [norm(l) for l in first.splitlines() if norm(l)]
    if not head["title"] and lines:
        head["title"] = lines[0][:400]
    # abstract: text between "Abstract" and first section heading on page 1
    m = re.search(r"(?is)abstract\s*\n?(.{60,1600})", first)
    if m:
        head["abstract"] = norm(m.group(1))[:1600]
    return head


def _pdftotext_fallback(pdf_path, assets_dir, dpi):
    # Minimal fallback when PyMuPDF is unavailable: page text only.
    try:
        txt = subprocess.run(
            ["pdftotext", "-layout", str(pdf_path), "-"],
            capture_output=True, text=True, timeout=120,
        ).stdout
    except Exception as e:
        return {"error": "no_parser", "detail": str(e)}
    pages = [{"page": i + 1, "text": chunk} for i, chunk in enumerate(txt.split("\f"))]
    total_chars = sum(len(re.sub(r"\s+", "", p["text"])) for p in pages)
    avg = total_chars / max(1, len(pages))
    warnings = ["fallback pdftotext: figures/tables/sections not localized"]
    scanned = avg < 40 or total_chars < 300
    if scanned:
        warnings.append("scanned_or_no_text_layer")
    return {
        "source": {"path": str(pdf_path), "filename": Path(pdf_path).name, "pages": len(pages)},
        "meta": {}, "sections": [], "figures": [], "tables": [], "equations": [],
        "references": [], "pages": pages,
        "warnings": warnings,
        "needs_ocr": scanned,
        "text_chars": total_chars,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", default="work/paper.json")
    ap.add_argument("--assets-dir", default="")
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--fallback", action="store_true")
    args = ap.parse_args()

    if args.assets_dir:
        ensure_dir(args.assets_dir)

    try:
        import pymupdf  # noqa: F401
        result = _pymupdf_extract(args.pdf, args.assets_dir, args.dpi)
    except ImportError:
        result = _pdftotext_fallback(args.pdf, args.assets_dir, args.dpi)
    except Exception as e:  # keep honest status rather than crashing the pipeline
        result = {"error": "extract_failed", "detail": f"{type(e).__name__}: {e}"}

    write_json(result, args.out)
    if "error" in result:
        print(json_status(result))
        sys.exit(1)
    print(json_status(result))


def json_status(result):
    import json
    ok = "error" not in result
    return json.dumps({
        "status": "ok" if ok else result["error"],
        "pages": result.get("source", {}).get("pages"),
        "figures": len(result.get("figures", [])),
        "tables": len(result.get("tables", [])),
        "equations": len(result.get("equations", [])),
        "sections": len(result.get("sections", [])),
        "references": len(result.get("references", [])),
        "warnings": result.get("warnings", []),
    }, ensure_ascii=False)


if __name__ == "__main__":
    main()
