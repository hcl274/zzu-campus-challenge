"""Real SVG -> PNG/PDF rendering with a fallback chain + verification.

Order: cairosvg -> rsvg-convert -> inkscape -> LibreOffice(+poppler/gs),
then a matplotlib fallback so a PNG/PDF still exists if no SVG rasterizer is
present.  Each step records which renderer succeeded and the verification
result so the export evidence is reproducible.
"""

import os
import shutil
import subprocess


def _which(cmd):
    return shutil.which(cmd)


def _run(args, timeout=180):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except Exception as e:
        return -1, "", str(e)


def _try_cairosvg_png(svg_path, png_path, dpi):
    try:
        import cairosvg
    except Exception:
        return None
    try:
        cairosvg.svg2png(url=svg_path, write_to=png_path, dpi=dpi)
        return "cairosvg"
    except Exception:
        return None


def _try_cairosvg_pdf(svg_path, pdf_path):
    try:
        import cairosvg
    except Exception:
        return None
    try:
        cairosvg.svg2pdf(url=svg_path, write_to=pdf_path)
        return "cairosvg"
    except Exception:
        return None


def _try_rsvg(svg_path, png_path, dpi):
    if not _which("rsvg-convert"):
        return None
    rc, _, _ = _run(["rsvg-convert", "-d", str(dpi), "-p", str(dpi), "-o", png_path, svg_path])
    return "rsvg-convert" if rc == 0 else None


def _try_inkscape(svg_path, png_path, dpi):
    if not _which("inkscape"):
        return None
    rc, _, _ = _run(["inkscape", svg_path, "--export-type=png",
                     "--export-filename", png_path, "--export-dpi", str(dpi)])
    return "inkscape" if rc == 0 else None


def _soffice_to_pdf(svg_path, pdf_path):
    if not _which("soffice"):
        return None
    outdir = os.path.dirname(pdf_path) or "."
    rc, _, _ = _run(["soffice", "--headless", "--convert-to", "pdf",
                     "--outdir", outdir, svg_path], timeout=240)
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
        rc, _, _ = _run(["pdftoppm", "-png", "-r", str(dpi), "-singlefile",
                         pdf_path, png_path[:-4]])
        return "pdftoppm" if rc == 0 else None
    if _which("gs"):
        rc, _, _ = _run(["gs", "-q", "-dBATCH", "-dNOPAUSE", f"-r{dpi}",
                         "-sDEVICE=png16m", f"-sOutputFile={png_path}", pdf_path])
        return "ghostscript" if rc == 0 else None
    return None


def render_png(svg_path, png_path, scene=None, dpi=300):
    for fn in (_try_cairosvg_png, _try_rsvg, _try_inkscape):
        r = fn(svg_path, png_path, dpi)
        if r:
            return True, r, ""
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
    if scene is not None:
        if _matplotlib_png(scene, png_path, dpi):
            return True, "matplotlib-fallback", "no SVG rasterizer; used matplotlib preview"
    return False, None, "no SVG->PNG renderer available"


def render_pdf(svg_path, pdf_path, scene=None):
    r = _try_cairosvg_pdf(svg_path, pdf_path)
    if r:
        return True, r, ""
    if _which("rsvg-convert"):
        rc, _, _ = _run(["rsvg-convert", "-f", "pdf", "-o", pdf_path, svg_path])
        if rc == 0:
            return True, "rsvg-convert", ""
    r = _soffice_to_pdf(svg_path, pdf_path)
    if r:
        return True, r, ""
    if scene is not None:
        if _matplotlib_pdf(scene, pdf_path):
            return True, "matplotlib-fallback", "no SVG->PDF; used matplotlib vector PDF"
    return False, None, "no SVG->PDF renderer available"


def _draw_matplotlib(scene, ax=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "Noto Sans", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    W = scene["canvas"]["width"]
    H = scene["canvas"]["height"]
    if ax is None:
        fig, ax = plt.subplots(figsize=(W / 100, H / 100))
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    from matplotlib.patches import FancyBboxPatch
    for p in scene["panels"]:
        ax.add_patch(FancyBboxPatch((p["x"], p["y"]), p["w"], p["h"],
                                    boxstyle="round,pad=0,rounding_size=8",
                                    linewidth=1.2, edgecolor="#33475b", facecolor="#fbfcfe"))
        ax.text(p["x"] + 14, p["y"] + 30, p["heading"], fontsize=12, va="top",
                color="#1f2733", weight="bold")
        yy = p["y"] + 46
        for ln in p["lines"][:8]:
            ax.text(p["x"] + 14, yy, ln, fontsize=8.5, va="top", color="#1f2733")
            yy += 16
    if scene["mechanism"]:
        m = scene["mechanism"]
        for eid, (x, y, w, h) in m["nodes"].items():
            ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=4",
                                        linewidth=1.1, edgecolor="#1f2733", facecolor="#f4f7fb"))
    return ax.figure


def _matplotlib_png(scene, png_path, dpi):
    try:
        fig = _draw_matplotlib(scene)
        fig.savefig(png_path, dpi=dpi, format="png", bbox_inches="tight")
        import matplotlib.pyplot as plt
        plt.close(fig)
        return True
    except Exception:
        return False


def _matplotlib_pdf(scene, pdf_path):
    try:
        fig = _draw_matplotlib(scene)
        fig.savefig(pdf_path, format="pdf", bbox_inches="tight")
        import matplotlib.pyplot as plt
        plt.close(fig)
        return True
    except Exception:
        return False


# ---------- verification ----------
def verify_svg(path):
    if not os.path.exists(path):
        return {"exists": False}
    with open(path, "r", encoding="utf-8") as f:
        head = f.read(4000)
    return {"exists": True, "kind": "svg", "valid": "<svg" in head,
            "size": os.path.getsize(path)}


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
    info = {"exists": True, "kind": "pdf", "valid": magic[:5] == b"%PDF-",
            "size": os.path.getsize(path)}
    if _which("pdfinfo"):
        rc, out, _ = _run(["pdfinfo", path])
        if rc == 0:
            for line in out.splitlines():
                if line.startswith("Pages:"):
                    try:
                        info["pages"] = int(line.split(":")[1].strip())
                    except ValueError:
                        pass
                if line.startswith("Page size:"):
                    info["page_size"] = line.split(":", 1)[1].strip()
    return info
