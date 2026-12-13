"""Render PPTX to PDF/PNG previews with LibreOffice; report availability."""
import os
import shutil
import subprocess


def _soffice():
    for c in ("soffice", "libreoffice"):
        p = shutil.which(c)
        if p:
            return p
    return None


def render_pdf(pptx_path, out_dir):
    """Convert pptx -> pdf. Returns (pdf_path or None, message)."""
    soffice = _soffice()
    if not soffice:
        return None, "LibreOffice 不可用，无法渲染 PDF"
    os.makedirs(out_dir, exist_ok=True)
    cmd = [
        soffice, "--headless", "--convert-to", "pdf",
        "--outdir", out_dir, pptx_path,
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return None, "LibreOffice 渲染超时"
    base = os.path.splitext(os.path.basename(pptx_path))[0]
    pdf = os.path.join(out_dir, base + ".pdf")
    if os.path.exists(pdf):
        return pdf, "ok"
    return None, f"渲染失败: {r.stderr.strip()[:300]}"


def render_pngs(pdf_path, out_dir, dpi=150):
    """Convert pdf pages to PNG. Returns (list_of_paths, message)."""
    os.makedirs(out_dir, exist_ok=True)
    if shutil.which("pdftoppm"):
        try:
            subprocess.run(
                ["pdftoppm", "-png", "-r", str(dpi), pdf_path,
                 os.path.join(out_dir, "slide")],
                capture_output=True, text=True, timeout=300, check=True,
            )
        except Exception as e:
            return [], f"pdftoppm 失败: {e}"
    else:
        try:
            import pymupdf
            doc = pymupdf.open(pdf_path)
            for i, page in enumerate(doc, 1):
                pix = page.get_pixmap(dpi=dpi)
                pix.save(os.path.join(out_dir, f"slide-{i:02d}.png"))
            doc.close()
        except Exception as e:
            return [], f"PyMuPDF 失败: {e}"
    pngs = sorted(
        os.path.join(out_dir, f) for f in os.listdir(out_dir)
        if f.startswith("slide") and f.endswith(".png")
    )
    return pngs, "ok" if pngs else "无 PNG 输出"


def page_count_pdf(pdf_path):
    try:
        import pymupdf
        doc = pymupdf.open(pdf_path)
        n = doc.page_count
        doc.close()
        return n
    except Exception:
        return None


def _norm_for_match(s):
    import re
    return re.sub(r"[\s·…,.;:，。；：（）()\[\]【】%\-—–~·]", "", str(s)).lower()


def visible_text_audit(pdf_path, pptx_path):
    """Check that each slide's title/body text is actually visible in the
    rendered PDF (not just present in the XML text layer)."""
    import shutil as _sh
    if not pdf_path or not os.path.exists(pdf_path):
        return {"available": False, "note": "无 PDF 可供可见文本审计"}
    if not _sh.which("pdftotext"):
        return {"available": False, "note": "pdftotext 不可用"}
    from pptx import Presentation
    from pptx.enum.shapes import PP_PLACEHOLDER_TYPE
    chrome = (PP_PLACEHOLDER_TYPE.DATE, PP_PLACEHOLDER_TYPE.FOOTER,
              PP_PLACEHOLDER_TYPE.SLIDE_NUMBER)
    prs = Presentation(pptx_path)
    pages = []
    missing_txt = ""
    try:
        r = subprocess.run(["pdftotext", "-layout", pdf_path, "-"],
                           capture_output=True, text=True, timeout=120)
        missing_txt = r.stdout or ""
    except Exception as e:
        return {"available": False, "note": f"pdftotext 失败: {e}"}
    pdf_pages = missing_txt.split("\f")
    for i, slide in enumerate(prs.slides):
        row = {"page": i + 1, "title_visible": None, "body_lines_visible": None,
               "problems": []}
        title = slide.shapes.title.text_frame.text if slide.shapes.title is not None else ""
        body_lines = []
        for shape in slide.shapes:
            if not shape.has_text_frame or shape == slide.shapes.title:
                continue
            try:
                if shape.placeholder_format.type in chrome:
                    continue  # footer/date/page-number are chrome, not content
            except Exception:
                pass
            for para in shape.text_frame.paragraphs:
                t = "".join(r.text for r in para.runs).strip()
                if t:
                    body_lines.append(t)
        ptext = _norm_for_match(pdf_pages[i] if i < len(pdf_pages) else "")
        if title:
            row["title_visible"] = _norm_for_match(title) in ptext
            if not row["title_visible"]:
                row["problems"].append("标题在 PDF 可见文本中未找到")
        else:
            row["title_visible"] = None
        if body_lines:
            hit = sum(1 for b in body_lines if _norm_for_match(b) in ptext)
            row["body_lines_visible"] = round(hit / len(body_lines), 4)
            if hit != len(body_lines):
                row["problems"].append(
                    f"正文 {len(body_lines)-hit}/{len(body_lines)} 行在 PDF 可见文本中未找到"
                )
        else:
            row["body_lines_visible"] = None
        pages.append(row)
    bad = [p for p in pages if p["problems"]]
    return {"available": True, "pages": pages,
            "verdict": "ok" if not bad else "review",
            "problem_pages": [p["page"] for p in bad]}


def font_substitution_audit(pdf_path, declared_fonts):
    """Compare fonts declared in the deck (theme latin/ea/cs) with fonts actually
    embedded in the rendered PDF; report substitution instead of silently claiming
    success. declared_fonts: list of typeface names (may be empty/None)."""
    import re
    import shutil as _sh
    if not pdf_path or not os.path.exists(pdf_path):
        return {"available": False, "note": "无 PDF 可供字体审计"}
    if not _sh.which("pdffonts"):
        return {"available": False, "note": "pdffonts 不可用"}
    try:
        r = subprocess.run(["pdffonts", pdf_path], capture_output=True, text=True,
                           timeout=60)
        out = r.stdout or ""
    except Exception as e:
        return {"available": False, "note": f"pdffonts 失败: {e}"}
    embedded = []
    for line in out.splitlines()[2:]:
        line = line.rstrip()
        if not line or line.startswith(("----", "name")):
            continue
        name = line.split("  ")[0].strip()
        name = re.sub(r"^[A-Z]{6}\+", "", name)  # strip subset prefix
        if name:
            embedded.append(name)
    embedded = sorted(set(embedded))

    def _core(n):
        return re.sub(r"[^a-z0-9]+", "", n.lower())

    declared = [d for d in (declared_fonts or []) if d]
    matched, unmatched = [], []
    for d in declared:
        c = _core(d)
        if any(c in _core(e) or _core(e) in c for e in embedded) or not c:
            matched.append(d)
        else:
            unmatched.append(d)
    # likely substitutions: recognizable system/fallback faces not among declared
    fallback_markers = ("noto", "droid", "dejavu", "liberation", "ubuntu", "freesans",
                        "freeserif", "arial", "helvetica", "times")
    declared_cores = [_core(d) for d in declared if _core(d)]
    likely = sorted({
        e for e in embedded
        if not any(c in _core(e) for c in declared_cores)
        and any(m in _core(e) for m in fallback_markers)
    })
    verdict = "ok" if not unmatched and not likely else "substituted"
    return {"available": True, "declared": declared, "embedded": embedded,
            "matched_declared": matched, "unmatched_declared": unmatched,
            "likely_substituted": likely, "verdict": verdict,
            "note": "声明字体 vs PDF 实际内嵌字体的差异如实记录（换机渲染常见）"}
