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
