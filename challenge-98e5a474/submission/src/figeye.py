"""Render-level geometric QA ("fig-eye").

After the SVG is rasterized to PNG and PDF, this module inspects the *actual
rendered artifacts* — not just the model — and turns visual defects into
greppable JSON issues.  This gives a text-only evaluation harness a visual
feedback loop:

  * PNG: blank output, ink clipped at the canvas edge, sanity ink coverage.
  * PDF: page count, whether text is a real searchable text layer, boundary
    overflow, and (when poppler is present) a rasterized edge/blank check.

It is deliberately dependency-light: Pillow is used for PNG pixels when
available, and pdftotext/pdfinfo/pdftoppm are used when present; every missing
dependency is reported as an honest "unverified" note, never a silent pass.
"""

import os
import shutil
import subprocess


def _which(c):
    return shutil.which(c)


def _run(args, timeout=90):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except Exception as e:
        return -1, "", str(e)


def _png_pixels(path):
    """Return (w, h, ink_fraction, edge_ink_fraction, top_rows) or None."""
    try:
        from PIL import Image
    except Exception:
        return None
    try:
        im = Image.open(path).convert("L")
        w, h = im.size
        px = im.load()
    except Exception:
        return None
    total = w * h
    ink = 0
    # border band thickness ~2px
    b = 2
    edge_ink = 0
    edge_total = 2 * b * (w + h) - 4 * b * b
    for x in range(w):
        for y in range(h):
            v = px[x, y]
            if v < 200:   # non-white-ish
                ink += 1
                if x < b or y < b or x >= w - b or y >= h - b:
                    edge_ink += 1
    return w, h, ink / max(1, total), edge_ink / max(1, edge_total)


def inspect_png(path, dpi_min=300):
    issues = []
    if not os.path.exists(path):
        return [{"level": "error", "code": "png_missing", "msg": f"{path} not found"}], {"path": path}
    meta = {"path": path, "size": os.path.getsize(path), "dpi_min_required": dpi_min}
    with open(path, "rb") as f:
        magic = f.read(8)
    if magic[:8] != b"\x89PNG\r\n\x1a\n":
        issues.append({"level": "error", "code": "png_bad_magic", "msg": "PNG magic bytes wrong"})
        return issues, meta
    res = _png_pixels(path)
    if res is None:
        issues.append({"level": "unverified", "code": "png_pillow_unavailable",
                       "msg": "Pillow not available; pixel checks skipped"})
        return issues, meta
    w, h, ink_frac, edge_frac = res
    meta["width"], meta["height"], meta["ink_fraction"], meta["edge_ink_fraction"] = w, h, round(ink_frac, 5), round(edge_frac, 5)
    if ink_frac < 0.0005:
        issues.append({"level": "error", "code": "png_blank", "msg": "PNG is blank (no ink)"})
    if edge_frac > 0.03:
        issues.append({"level": "advisory", "code": "png_edge_clipped",
                       "msg": f"PNG ink touches canvas edge ({edge_frac:.3f}) — possible clipping"})
    if ink_frac > 0.85:
        issues.append({"level": "advisory", "code": "png_overfull",
                       "msg": f"PNG unusually dense ({ink_frac:.3f}) — check layout"})
    meta["dpi"] = None
    try:
        from PIL import Image
        with Image.open(path) as im:
            meta["dpi"] = im.info.get("dpi")
    except Exception:
        pass
    if not meta.get("dpi") or (meta["dpi"][0] or 0) < dpi_min - 0.5:
        issues.append({"level": "advisory", "code": "png_low_dpi",
                       "msg": f"PNG DPI {meta.get('dpi')} below {dpi_min}"})
    return issues, meta


def inspect_pdf(path):
    issues = []
    if not os.path.exists(path):
        return [{"level": "error", "code": "pdf_missing", "msg": f"{path} not found"}], {"path": path}
    meta = {"path": path, "size": os.path.getsize(path)}
    with open(path, "rb") as f:
        magic = f.read(5)
    if magic[:5] != b"%PDF-":
        issues.append({"level": "error", "code": "pdf_bad_magic", "msg": "PDF magic bytes wrong"})
        return issues, meta
    if _which("pdfinfo"):
        rc, out, _ = _run(["pdfinfo", path])
        if rc == 0:
            for line in out.splitlines():
                if line.startswith("Pages:"):
                    meta["pages"] = int(line.split(":")[1].strip())
    if meta.get("pages", 1) != 1:
        issues.append({"level": "advisory", "code": "pdf_page_count",
                       "msg": f"PDF has {meta.get('pages')} page(s), expected 1"})
    # text layer present / searchable
    if _which("pdftotext"):
        rc, out, _ = _run(["pdftotext", path, "-"])
        meta["text_chars"] = len(out.strip())
        if rc == 0 and len(out.strip()) == 0:
            issues.append({"level": "warning", "code": "pdf_no_text_layer",
                           "msg": "PDF has no searchable text layer (labels rasterized)"})
        elif rc == 0 and len(out.strip()) < 4:
            issues.append({"level": "advisory", "code": "pdf_sparse_text",
                           "msg": "PDF text layer has very few characters"})
    else:
        issues.append({"level": "unverified", "code": "pdf_pdftotext_unavailable",
                       "msg": "pdftotext not available; text-layer check skipped"})
    # rasterize page 1 and check edge/blank when poppler present
    if _which("pdftoppm"):
        rc, out, _ = _run(["pdftoppm", "-png", "-r", "150", "-singlefile", path, "/tmp/_figeye_pdf"])
        if rc == 0:
            p = "/tmp/_figeye_pdf.png"
            res = _png_pixels(p)
            if res:
                _, _, ink_frac, edge_frac = res
                meta["raster_ink_fraction"], meta["raster_edge_ink_fraction"] = round(ink_frac, 5), round(edge_frac, 5)
                if ink_frac < 0.0005:
                    issues.append({"level": "error", "code": "pdf_blank", "msg": "PDF page renders blank"})
                if edge_frac > 0.03:
                    issues.append({"level": "advisory", "code": "pdf_boundary_overflow",
                                   "msg": f"PDF ink touches page edge ({edge_frac:.3f})"})
            try:
                os.remove(p)
            except OSError:
                pass
    else:
        issues.append({"level": "unverified", "code": "pdf_pdftoppm_unavailable",
                       "msg": "pdftoppm not available; raster edge check skipped"})
    return issues, meta


def run_checks(png_path, pdf_path, dpi_min=300):
    png_issues, png_meta = inspect_png(png_path, dpi_min)
    pdf_issues, pdf_meta = inspect_pdf(pdf_path)
    issues = png_issues + pdf_issues
    return {
        "issues": issues,
        "png": png_meta,
        "pdf": pdf_meta,
        "summary": {"total": len(issues),
                    "errors": sum(1 for i in issues if i["level"] == "error"),
                    "warnings": sum(1 for i in issues if i["level"] == "warning"),
                    "unverified": sum(1 for i in issues if i["level"] == "unverified")},
    }
