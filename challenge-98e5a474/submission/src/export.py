"""Real SVG -> PNG/PDF rendering with a fallback chain and verification.

Order of preference (fastest / most faithful first, then heavier tools):
  cairosvg -> rsvg-convert -> inkscape -> LibreOffice(+poppler/gs)
A matplotlib fallback is provided so a PNG/PDF still exists even if every
SVG rasterizer is absent.  Every step reports *which* renderer succeeded and
the verification result (magic bytes, dimensions, page count) so the evidence
is reproducible.
"""

import os
import shutil
import subprocess
import time


def _which(cmd):
    return shutil.which(cmd)


def _run(args, timeout=120):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except Exception as e:
        return -1, "", str(e)


def _svg_css_width(svg_path):
    """SVG width in CSS px (96 px per inch), for honest DPI-aware rendering."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.parse(svg_path).getroot()
        value = str(root.get("width") or "680").strip().lower()
        import re
        m = re.fullmatch(r"([\d.]+)\s*(px|mm|cm|in|pt)?", value)
        if not m:
            return 680.0
        n = float(m.group(1))
        unit = m.group(2) or "px"
        return n * {"px": 1, "mm": 96/25.4, "cm": 96/2.54,
                    "in": 96.0, "pt": 96/72.0}[unit]
    except Exception:
        return 680.0


def _set_png_dpi(png_path, dpi):
    """Set pHYs only after pixels were rendered at the requested DPI."""
    try:
        from PIL import Image
        with Image.open(png_path) as im:
            im.save(png_path, dpi=(dpi, dpi))
    except Exception:
        pass


def _try_cairosvg(svg_path, png_path, scale, dpi):
    try:
        import cairosvg
    except Exception:
        return None
    try:
        w = max(1, int(round(_svg_css_width(svg_path) * dpi / 96.0)))
        cairosvg.svg2png(url=svg_path, write_to=png_path, output_width=w)
        return "cairosvg"
    except Exception:
        return None


def _try_rsvg(svg_path, png_path, scale, dpi):
    if not _which("rsvg-convert"):
        return None
    rc, out, err = _run(["rsvg-convert", "-z", str(scale), "-o", png_path, svg_path])
    return "rsvg-convert" if rc == 0 else None


def _try_inkscape(svg_path, png_path, scale, dpi):
    if not _which("inkscape"):
        return None
    rc, out, err = _run(["inkscape", svg_path, "--export-type=png",
                         "--export-filename", png_path, "--export-dpi", str(dpi)])
    return "inkscape" if rc == 0 else None


def _soffice_to_pdf(svg_path, pdf_path):
    if not _which("soffice"):
        return None
    outdir = os.path.dirname(pdf_path) or "."
    # isolated user profile avoids concurrent-soffice lock contention
    profile = f"file:///tmp/lo_profile_{os.getpid()}_{int(time.time() * 1000)}"
    rc, out, err = _run(["soffice", "--headless", f"-env:UserInstallation={profile}",
                         "--convert-to", "pdf", "--outdir", outdir, svg_path], timeout=180)
    if rc != 0:
        return None
    base = os.path.splitext(os.path.basename(svg_path))[0] + ".pdf"
    produced = os.path.join(outdir, base)
    if produced != pdf_path and os.path.exists(produced):
        try:
            os.replace(produced, pdf_path)
        except OSError:
            pass
    return "libreoffice" if os.path.exists(pdf_path) else None


def _pdf_to_png(pdf_path, png_path, dpi):
    if _which("pdftoppm"):
        rc, out, err = _run(["pdftoppm", "-png", "-r", str(dpi),
                             "-singlefile", pdf_path, png_path[:-4]])
        return "pdftoppm" if rc == 0 else None
    if _which("gs"):
        rc, out, err = _run(["gs", "-q", "-dBATCH", "-dNOPAUSE",
                             f"-r{dpi}", "-sDEVICE=png16m",
                             f"-sOutputFile={png_path}", pdf_path])
        return "ghostscript" if rc == 0 else None
    return None


def render_png(svg_path, png_path, diagram=None, scale=None, dpi=150):
    """Render SVG to PNG; return (ok, renderer, note)."""
    if scale is None:
        scale = dpi / 96.0
    for fn in (_try_cairosvg, _try_rsvg, _try_inkscape):
        r = fn(svg_path, png_path, scale, dpi)
        if r:
            if r in ("cairosvg", "rsvg-convert"):
                _set_png_dpi(png_path, dpi)
            return True, r, ""
    # LibreOffice -> PDF -> PNG
    tmp_pdf = png_path + ".tmp.pdf"
    r = _soffice_to_pdf(svg_path, tmp_pdf)
    if r:
        r2 = _pdf_to_png(tmp_pdf, png_path, dpi)
        try:
            os.remove(tmp_pdf)
        except OSError:
            pass
        if r2:
            return True, f"libreoffice->{r2}", ""
    # matplotlib fallback (raster preview) if diagram provided
    if diagram is not None:
        if _matplotlib_png(diagram, png_path, dpi):
            return True, "matplotlib-fallback", "SVG rasterizer unavailable; used matplotlib preview"
    return False, None, "no SVG->PNG renderer available"


def render_pdf(svg_path, pdf_path, diagram=None):
    """Render SVG to PDF; return (ok, renderer, note)."""
    # cairosvg can emit PDF directly
    try:
        import cairosvg
        try:
            cairosvg.svg2pdf(url=svg_path, write_to=pdf_path)
            return True, "cairosvg", ""
        except Exception:
            pass
    except Exception:
        pass
    if _which("rsvg-convert"):
        rc, out, err = _run(["rsvg-convert", "-f", "pdf", "-o", pdf_path, svg_path])
        if rc == 0:
            return True, "rsvg-convert", ""
    r = _soffice_to_pdf(svg_path, pdf_path)
    if r:
        return True, r, ""
    if diagram is not None:
        if _matplotlib_pdf(diagram, pdf_path):
            return True, "matplotlib-fallback", "SVG->PDF unavailable; used matplotlib vector PDF"
    return False, None, "no SVG->PDF renderer available"


def _matplotlib_png(diagram, png_path, dpi):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return False
    try:
        fig = _draw_matplotlib(diagram)
        fig.savefig(png_path, dpi=dpi, format="png", bbox_inches="tight")
        plt.close(fig)
        return True
    except Exception:
        return False


def _matplotlib_pdf(diagram, pdf_path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return False
    try:
        fig = _draw_matplotlib(diagram)
        fig.savefig(pdf_path, format="pdf", bbox_inches="tight")
        plt.close(fig)
        return True
    except Exception:
        return False


def _draw_matplotlib(diagram):
    import matplotlib
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
    # prefer a CJK-capable font so Chinese labels survive the fallback preview
    plt.rcParams["font.family"] = ["Noto Sans CJK SC", "WenQuanYi Micro Hei",
                                   "WenQuanYi Zen Hei", "DejaVu Sans"]
    entities = diagram.get("entities", [])
    relations = diagram.get("relations", [])
    compartments = diagram.get("compartments", [])
    positions = diagram.get("positions", {})
    canvas = diagram.get("canvas", {})
    fig, ax = plt.subplots(figsize=(max(6, canvas.get("width", 600) / 90),
                                    max(4, canvas.get("height", 400) / 90)))
    ax.set_xlim(0, canvas.get("width", 600))
    ax.set_ylim(canvas.get("height", 400), 0)
    ax.axis("off")
    for c in compartments:
        bb = c.get("_bbox")
        if not bb:
            continue
        x, y, w, h = bb
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=8",
                                    linewidth=1.1, edgecolor="#9aa8b8",
                                    facecolor="#f5f8fb", linestyle=(0, (4, 3))))
        ax.text(x + 8, y + 14, c.get("label", ""), fontsize=9, fontweight="bold",
                color="#44566c", ha="left", va="top")
    for r in relations:
        if r["source"] in positions and r["target"] in positions:
            x1, y1, w1, h1 = positions[r["source"]]
            x2, y2, w2, h2 = positions[r["target"]]
            arrowstyle = "-|>" if r["arrow"] == "tee" else ("->" if r["arrow"] == "arrow" else "-")
            ax.add_patch(FancyArrowPatch((x1 + w1 / 2, y1 + h1 / 2), (x2 + w2 / 2, y2 + h2 / 2),
                                         arrowstyle=arrowstyle, mutation_scale=12,
                                         color="#33475b", linewidth=1.2))
    for e in entities:
        if e["id"] in positions:
            x, y, w, h = positions[e["id"]]
            ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=1,rounding_size=4",
                                        linewidth=1.2, edgecolor="#33475b", facecolor="#eef3f8"))
            ax.text(x + w / 2, y + h / 2, e["label"], ha="center", va="center", fontsize=9)
    return fig


# ---------- verification ----------

def verify_png(path):
    if not os.path.exists(path):
        return {"exists": False}
    with open(path, "rb") as f:
        magic = f.read(8)
    ok = magic[:8] == b"\x89PNG\r\n\x1a\n"
    info = {"exists": True, "kind": "png", "valid": ok, "size": os.path.getsize(path)}
    try:
        from PIL import Image
        with Image.open(path) as im:
            info["width"], info["height"] = im.size
    except Exception:
        pass
    return info


def verify_pdf(path):
    if not os.path.exists(path):
        return {"exists": False}
    with open(path, "rb") as f:
        magic = f.read(5)
    info = {"exists": True, "kind": "pdf", "valid": magic[:5] == b"%PDF-", "size": os.path.getsize(path)}
    if _which("pdfinfo"):
        rc, out, err = _run(["pdfinfo", path])
        if rc == 0:
            for line in out.splitlines():
                if line.startswith("Pages:"):
                    info["pages"] = int(line.split(":")[1].strip())
    return info


def verify_svg(path):
    if not os.path.exists(path):
        return {"exists": False}
    with open(path, "r", encoding="utf-8") as f:
        text = f.read(2000)
    return {"exists": True, "kind": "svg", "valid": "<svg" in text, "size": os.path.getsize(path)}


def render_tiff(png_path, tiff_path):
    """PNG -> RGB TIFF via Pillow (the only true-CMYK raster path is pre-press,
    so the color mode is honestly recorded as RGB)."""
    try:
        from PIL import Image
        img = Image.open(png_path).convert("RGB")
        img.save(tiff_path, format="TIFF")
        return os.path.exists(tiff_path), "pillow", ""
    except Exception as e:  # noqa: BLE001
        return False, None, f"tiff failed: {str(e)[:120]}"


def render_eps(svg_path, eps_path):
    """SVG -> EPS via inkscape; honest failure when inkscape is absent."""
    if not _which("inkscape"):
        return False, None, "inkscape not available"
    rc, _, err = _run(["inkscape", svg_path, "--export-filename", eps_path], timeout=120)
    if rc == 0 and os.path.exists(eps_path):
        return True, "inkscape", ""
    return False, None, f"eps failed: {err[:120]}"


def verify_tiff(path):
    if not os.path.exists(path):
        return {"exists": False}
    try:
        from PIL import Image
        with Image.open(path) as img:
            return {"exists": True, "format": img.format, "mode": img.mode,
                    "size": img.size,
                    "note": "RGB TIFF; CMYK conversion is a pre-press step"}
    except Exception as e:  # noqa: BLE001
        return {"exists": False, "note": str(e)[:100]}


def verify_eps(path):
    if not os.path.exists(path):
        return {"exists": False}
    head = b""
    try:
        with open(path, "rb") as fh:
            head = fh.read(16)
    except OSError:
        pass
    return {"exists": True, "format": "eps",
            "magic_ok": head.startswith(b"%!PS-Adobe")}
