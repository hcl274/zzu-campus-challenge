"""Content extraction: paper text + starting-deck inventory (source of truth)."""
import os
import re
import subprocess
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from . import utils


def extract_paper_text(path):
    """Return raw text of a paper (PDF via pdftotext; txt/md read directly)."""
    if path is None:
        return ""
    path = str(path)
    low = path.lower()
    if low.endswith(".pdf"):
        for tool in ("pdftotext",):
            if __import__("shutil").which(tool):
                out = subprocess.run(
                    [tool, "-layout", path, "-"],
                    capture_output=True, text=True, timeout=120,
                )
                if out.returncode == 0:
                    return out.stdout
                break
        # fallback: pypdf
        try:
            from pypdf import PdfReader
            return "\n\n".join((p.extract_text() or "") for p in PdfReader(path).pages)
        except Exception:
            return ""
    try:
        return open(path, "r", encoding="utf-8", errors="replace").read()
    except Exception:
        return ""


def _first_nonempty(lines):
    for ln in lines:
        if ln.strip():
            return ln.strip()
    return ""


def parse_paper(text):
    """Lightweight structural parse of a paper into a content dictionary."""
    text = text or ""
    lines = [ln.rstrip() for ln in text.splitlines()]
    nonempty = [ln.strip() for ln in lines if ln.strip()]
    title = _first_nonempty(nonempty)
    # abstract
    abstract = ""
    m = re.search(r"(?im)^\s*(abstract|摘要)\s*[:\-—]?\s*\n?(.{0,6000}?)(?=^\s*(1\.?\s|introduction|引言|keywords|关键词|^\s*$\s*1))", text)
    if m:
        abstract = utils.norm(m.group(2))[:2000]
    # sections by common heading markers
    sections = []
    heading_re = re.compile(
        r"^\s*((?:\d+(?:\.\d+)*\.?)\s+.{2,120}|(?:abstract|introduction|methods?|results?|discussion|conclusion|references?|acknowledg?ments?|引言|方法|结果|讨论|结论|参考文献|致谢)[\s:：\-—].{0,120})\s*$",
        re.I | re.M,
    )
    pos = [(m.start(), m.group(1).strip()) for m in heading_re.finditer(text)]
    for i, (start, heading) in enumerate(pos):
        end = pos[i + 1][0] if i + 1 < len(pos) else len(text)
        body = text[start:end]
        # strip the heading line itself
        body_lines = body.splitlines()
        if body_lines and heading in body_lines[0]:
            body = "\n".join(body_lines[1:])
        sections.append({"heading": heading, "text": utils.norm(body)[:4000]})
    # figures / tables captions
    figures, tables = [], []
    for pat, bucket in (
        (re.compile(r"(?i)(fig(?:ure)?\.?\s*\d+[a-z]?)[.:\s\-–—]*(.{5,400})"), figures),
        (re.compile(r"(?i)(table\.?\s*\d+[a-z]?)[.:\s\-–—]*(.{5,400})"), tables),
    ):
        for m in pat.finditer(text):
            bucket.append({"id": m.group(1).replace(" ", ""), "caption": utils.norm(m.group(2))[:400]})
    # references
    refs = re.findall(r"(?m)^\s*\[(\d+)\]\s*(.{5,400})$", text)
    references = [f"[{n}] {utils.norm(t)}" for n, t in refs[:80]]
    return {
        "title": title,
        "authors": "",
        "abstract": abstract,
        "sections": sections,
        "figures": figures[:60],
        "tables": tables[:60],
        "references": references,
    }


def _cell_text(cell):
    return utils.norm(cell.text)


_P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
_C_NS = "http://schemas.openxmlformats.org/drawingml/2006/chart"


def _complex_object_counts(slide, n_pictures):
    """Count charts/groups/connectors/OLE in a starting-deck slide's shape tree."""
    from lxml import etree
    co = {"charts": 0, "groups": 0, "connectors": 0, "ole": 0, "pictures": n_pictures}
    try:
        for el in slide.shapes._spTree.iter():
            q = etree.QName(el)
            if q.namespace == _P_NS and q.localname == "cxnSp":
                co["connectors"] += 1
            elif q.namespace == _P_NS and q.localname == "grpSp":
                co["groups"] += 1
            elif q.namespace == _C_NS and q.localname == "chart":
                co["charts"] += 1
            elif q.localname == "oleObj":
                co["ole"] += 1
    except Exception:
        pass
    return co


def extract_deck(path, work_dir):
    """Extract per-slide content from a starting deck; save images to work_dir/media."""
    media_dir = os.path.join(work_dir, "media")
    os.makedirs(media_dir, exist_ok=True)
    prs = Presentation(path)
    slides = []
    for i, slide in enumerate(prs.slides, 1):
        title = ""
        body = []
        images = []
        tables = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                if shape == slide.shapes.title:
                    title = utils.norm(shape.text_frame.text)
                    continue
                # split into paragraphs so overflow logic can move individual bullets
                for para in shape.text_frame.paragraphs:
                    ptext = utils.norm(para.text)
                    if ptext:
                        body.append(ptext)
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    img = shape.image
                    ext = img.ext or "png"
                    fn = f"slide{i}_img{len(images)+1}.{ext}"
                    fp = os.path.join(media_dir, fn)
                    with open(fp, "wb") as f:
                        f.write(img.blob)
                    images.append({
                        "path": fp,
                        "w_emu": shape.width, "h_emu": shape.height,
                        "aspect": round(shape.width / shape.height, 4) if shape.height else None,
                    })
                except Exception as e:
                    images.append({"path": None, "error": str(e)})
            if getattr(shape, "has_table", False) and shape.has_table:
                rows = [[_cell_text(c) for c in row.cells] for row in shape.table.rows]
                tables.append({"rows": len(rows), "cols": len(rows[0]) if rows else 0, "data": rows})
        notes = ""
        try:
            if slide.has_notes_slide:
                notes = utils.norm(slide.notes_slide.notes_text_frame.text)
        except Exception:
            notes = ""
        slides.append({
            "index": i,
            "title": title,
            "body": body,
            "images": images,
            "tables": tables,
            "notes": notes,
            "complex_objects": _complex_object_counts(
                slide, len([im for im in images if im.get("path")])),
            "source": f"起始演示稿 第{i}页",
        })
    return {"path": str(path), "slides": slides}


def build_inventory(paper_path, deck_path, work_dir):
    inv = {"paper": None, "deck": None}
    if paper_path:
        text = extract_paper_text(paper_path)
        inv["paper"] = parse_paper(text)
        inv["paper"]["path"] = str(paper_path)
    if deck_path:
        inv["deck"] = extract_deck(deck_path, work_dir)
    return inv
