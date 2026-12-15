"""Real SVG -> PNG/PDF rendering with a fallback chain + verification.

Order: cairosvg -> rsvg-convert -> inkscape -> LibreOffice(+poppler/gs),
then a matplotlib fallback so a PNG/PDF still exists if no SVG rasterizer is
present.  Each step records which renderer succeeded and the verification
result so the export evidence is reproducible.
"""

import os
import re
import shutil
import subprocess
import zlib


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


def _soffice_profile(tag=""):
    """LibreOffice user profile.  A warm shared profile keeps conversion fast; a
    per-process profile is the fallback when the shared one is locked by a
    concurrent run (which otherwise silently costs us the export)."""
    import tempfile
    base = os.path.join(tempfile.gettempdir(), "lo-ga-profile")
    if not tag:
        return base
    return f"{base}-{os.getpid()}-{tag}"


def _soffice_convert(src, outdir, timeout=240):
    """soffice --convert-to pdf with a warm-profile attempt and two fallbacks."""
    attempts = [_soffice_profile(), _soffice_profile("a"), _soffice_profile("b")]
    rc = 1
    for i, prof in enumerate(attempts):
        rc, _, _ = _run(["soffice", f"-env:UserInstallation=file://{prof}",
                         "--headless", "--convert-to", "pdf", "--outdir", outdir, src],
                        timeout=timeout)
        if rc == 0:
            return 0
    return rc


def _soffice_to_pdf(svg_path, pdf_path):
    if not _which("soffice"):
        return None
    outdir = os.path.dirname(pdf_path) or "."
    rc = _soffice_convert(svg_path, outdir)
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


def soffice_pdf(src, outdir, timeout=240):
    """Convert any LibreOffice-readable file to PDF (warm profile + fallbacks)."""
    if not _which("soffice"):
        return None
    os.makedirs(outdir, exist_ok=True)
    if _soffice_convert(src, outdir, timeout) != 0:
        return None
    produced = os.path.join(outdir, os.path.splitext(os.path.basename(src))[0] + ".pdf")
    return produced if os.path.isfile(produced) and os.path.getsize(produced) > 0 else None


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
    """Byte-level PNG check: signature, chunk walk to IEND, IHDR size, pHYs->DPI."""
    if not os.path.exists(path):
        return {"exists": False}
    with open(path, "rb") as f:
        data = f.read()
    info = {"exists": True, "kind": "png", "size": len(data)}
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        info["valid"] = False
        info["error"] = "bad PNG signature"
        return info
    pos, chunks, truncated = 8, [], False
    while pos + 8 <= len(data):
        length = int.from_bytes(data[pos:pos + 4], "big")
        ctype = data[pos + 4:pos + 8].decode("latin1")
        pos += 8
        if pos + length + 4 > len(data):
            truncated = True
            chunks.append(ctype)
            break
        cdata = data[pos:pos + length]
        pos += length + 4  # data + CRC
        chunks.append(ctype)
        if ctype == "IHDR" and len(cdata) >= 8:
            info["width"] = int.from_bytes(cdata[0:4], "big")
            info["height"] = int.from_bytes(cdata[4:8], "big")
        if ctype == "pHYs" and len(cdata) >= 9:
            info["ppu_x"] = int.from_bytes(cdata[0:4], "big")
            info["ppu_y"] = int.from_bytes(cdata[4:8], "big")
            info["pixel_unit"] = cdata[8]
            if cdata[8] == 1:  # per metre
                info["dpi"] = round(int.from_bytes(cdata[0:4], "big") * 0.0254)
        if ctype == "IEND":
            break
    info["has_iend"] = chunks and chunks[-1] == "IEND"
    info["truncated"] = truncated
    info["valid"] = (not truncated) and info["has_iend"]
    # cross-check with Pillow when available
    try:
        from PIL import Image
        with Image.open(path) as im:
            info["pillow_size"] = list(im.size)
            info.setdefault("width", im.size[0])
            info.setdefault("height", im.size[1])
    except Exception:
        pass
    return info


def verify_pdf(path):
    """Byte-level PDF check: %PDF header, %%EOF tail, MediaBox, fonts, text ops."""
    if not os.path.exists(path):
        return {"exists": False}
    with open(path, "rb") as f:
        data = f.read()
    info = {"exists": True, "kind": "pdf", "size": len(data)}
    info["valid"] = data.lstrip()[:5] == b"%PDF-"
    info["eof"] = b"%%EOF" in data[-2048:]
    info["mediabox"] = b"/MediaBox" in data
    info["fontfile"] = b"/FontFile" in data       # Type1
    info["fontfile2"] = b"/FontFile2" in data     # TrueType (subset)
    info["fontfile3"] = b"/FontFile3" in data     # OpenType CFF
    info["fonts_embedded"] = info["fontfile"] or info["fontfile2"] or info["fontfile3"]
    has_text = (b"Tj" in data) or (b"TJ" in data)
    if not has_text:
        # FlateDecode streams are compressed: decompress and re-scan
        for m in re.finditer(rb"stream\r?\n", data):
            start = m.end()
            end = data.find(b"endstream", start)
            if end == -1:
                continue
            raw = data[start:end].strip()
            try:
                dec = zlib.decompress(raw)
            except Exception:
                continue
            if b"Tj" in dec or b"TJ" in dec:
                has_text = True
                break
    info["has_text_operators"] = has_text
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
