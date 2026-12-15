"""Real SVG -> PNG/PDF rendering with a fallback chain and verification.

Order of preference: cairosvg -> rsvg-convert -> inkscape ->
LibreOffice (+poppler/ghostscript).  A matplotlib fallback is provided so a
raster/vector preview still exists even when no SVG rasterizer is present.
Each step reports *which* renderer succeeded and the verification result.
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


def _try_cairosvg(svg_path, png_path, scale):
    try:
        import cairosvg
    except Exception:
        return None
    try:
        cairosvg.svg2png(url=svg_path, write_to=png_path, scale=scale)
        return "cairosvg"
    except Exception:
        return None


def _try_rsvg(svg_path, png_path, scale):
    if not _which("rsvg-convert"):
        return None
    rc, out, err = _run(["rsvg-convert", "-z", str(scale), "-o", png_path, svg_path])
    return "rsvg-convert" if rc == 0 else None


def _try_inkscape(svg_path, png_path, dpi):
    if not _which("inkscape"):
        return None
    rc, out, err = _run(["inkscape", svg_path, "--export-type=png",
                         "--export-filename", png_path, "--export-dpi", str(dpi)])
    return "inkscape" if rc == 0 else None


def _soffice_to_pdf(svg_path, pdf_path):
    if not _which("soffice"):
        return None
    outdir = os.path.dirname(pdf_path) or "."
    # One private user profile per process avoids the "another instance is
    # running" lock when several cases run in parallel, without paying the
    # first-run profile initialisation on every single conversion.
    if not hasattr(_soffice_to_pdf, "_profile"):
        _soffice_to_pdf._profile = "file:///tmp/lo-profile-%d" % os.getpid()
    profile = _soffice_to_pdf._profile
    for attempt in range(2):
        rc, out, err = _run(["soffice", "-env:UserInstallation=" + profile,
                             "--headless", "--convert-to", "pdf",
                             "--outdir", outdir, svg_path], timeout=240)
        if rc == 0:
            break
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
        if rc == 0:
            return "pdftoppm"
    if _which("gs"):
        rc, out, err = _run(["gs", "-q", "-dBATCH", "-dNOPAUSE",
                             f"-r{dpi}", "-sDEVICE=png16m",
                             f"-sOutputFile={png_path}", pdf_path])
        if rc == 0:
            return "ghostscript"
    return None


def render_png(svg_path, png_path, diagram=None, scale=2.0, dpi=150):
    r = _try_cairosvg(svg_path, png_path, scale)
    if r:
        return True, r, ""
    r = _try_rsvg(svg_path, png_path, scale)
    if r:
        return True, r, ""
    r = _try_inkscape(svg_path, png_path, dpi)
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
    if diagram is not None:
        if _matplotlib_png(diagram, png_path, dpi):
            return True, "matplotlib-fallback", "SVG rasterizer unavailable; used matplotlib preview"
    return False, None, "no SVG->PNG renderer available"


def render_pair(svg_path, png_path, pdf_path, diagram=None, dpi=300):
    """Render PDF first, then derive PNG from that PDF.

    One LibreOffice round-trip produces both deliverables (the previous code
    ran the SVG->PDF conversion twice: once inside render_png's fallback and
    once for the PDF itself).  Falls back to an independent PNG render when the
    PDF path fails.
    """
    pdf_ok, pdf_renderer, pdf_note = render_pdf(svg_path, pdf_path, diagram)
    png_ok, png_renderer, png_note = False, None, ""
    if pdf_ok:
        r2 = _pdf_to_png(pdf_path, png_path, dpi)
        if r2:
            png_ok, png_renderer = True, "%s->%s" % (pdf_renderer, r2)
    if not png_ok:
        png_ok, png_renderer, png_note = render_png(svg_path, png_path, diagram, dpi=dpi)
    return png_ok, png_renderer, png_note, pdf_ok, pdf_renderer, pdf_note


def render_pdf(svg_path, pdf_path, diagram=None):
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


def _cjk_font_family():
    """Best available CJK-capable family for the matplotlib fallback."""
    try:
        from matplotlib import font_manager
        names = {f.name for f in font_manager.fontManager.ttflist}
        for cand in ("Noto Sans CJK SC", "Noto Sans CJK TC", "Noto Sans CJK JP",
                     "Noto Sans CJK KR", "WenQuanYi Zen Hei", "SimHei", "Microsoft YaHei",
                     "Source Han Sans SC", "Source Han Sans CN"):
            if cand in names:
                return cand
        for name in sorted(names):
            if "CJK" in name or "Han" in name:
                return name
    except Exception:
        pass
    return "DejaVu Sans"


def _draw_matplotlib(diagram):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
    try:
        plt.rcParams["font.family"] = _cjk_font_family()
        plt.rcParams["axes.unicode_minus"] = False
    except Exception:
        pass
    nodes = diagram.get("nodes", [])
    edges = diagram.get("edges", [])
    positions = diagram.get("positions", {})
    routes = diagram.get("routes", {})
    canvas = diagram.get("canvas", {})
    fig, ax = plt.subplots(figsize=(max(6, canvas.get("width", 600) / 90),
                                    max(4, canvas.get("height", 400) / 90)))
    ax.set_xlim(0, canvas.get("width", 600))
    ax.set_ylim(canvas.get("height", 400), 0)
    ax.axis("off")
    for e in edges:
        pts = routes.get(e["id"]) or []
        if len(pts) >= 2:
            arrowstyle = "-|>" if e.get("arrow") == "tee" else ("->" if e.get("arrow") == "arrow" else "-")
            ax.add_patch(FancyArrowPatch(pts[0], pts[-1], arrowstyle=arrowstyle,
                                         mutation_scale=12, color="#33475b", linewidth=1.2,
                                         linestyle="--" if e.get("line") == "dashed" else "-"))
        elif e["source"] in positions and e["target"] in positions:
            x1, y1, w1, h1 = positions[e["source"]]
            x2, y2, w2, h2 = positions[e["target"]]
            arrowstyle = "-|>" if e.get("arrow") == "tee" else ("->" if e.get("arrow") == "arrow" else "-")
            ax.add_patch(FancyArrowPatch((x1 + w1 / 2, y1 + h1 / 2), (x2 + w2 / 2, y2 + h2 / 2),
                                         arrowstyle=arrowstyle, mutation_scale=12,
                                         color="#33475b", linewidth=1.2))
    for n in nodes:
        if n["id"] in positions:
            x, y, w, h = positions[n["id"]]
            ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=1,rounding_size=4",
                                        linewidth=1.2, edgecolor="#33475b", facecolor="#eef3f8"))
            ax.text(x + w / 2, y + h / 2, n["label"], ha="center", va="center", fontsize=9)
    return fig


def _matplotlib_png(diagram, png_path, dpi):
    try:
        fig = _draw_matplotlib(diagram)
        fig.savefig(png_path, dpi=dpi, format="png", bbox_inches="tight")
        import matplotlib.pyplot as plt
        plt.close(fig)
        return True
    except Exception:
        return False


def _matplotlib_pdf(diagram, pdf_path):
    try:
        fig = _draw_matplotlib(diagram)
        fig.savefig(pdf_path, format="pdf", bbox_inches="tight")
        import matplotlib.pyplot as plt
        plt.close(fig)
        return True
    except Exception:
        return False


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
            if "dpi" in im.info:
                info["dpi"] = list(im.info["dpi"])[:2]
    except Exception:
        pass
    try:
        from PIL import Image
        with Image.open(path) as im:
            small = im.convert("RGB").resize((160, 160))
            px = list(small.getdata())
            total = len(px) or 1
            # background colour: the corner pixel
            bg = px[0]
            nonbg = sum(1 for p in px if abs(p[0] - bg[0]) + abs(p[1] - bg[1]) + abs(p[2] - bg[2]) > 24)
            info["nonbg_ratio"] = round(nonbg / total, 4)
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
    if _which("pdffonts"):
        rc, out, err = _run(["pdffonts", path])
        if rc == 0:
            lines = [l for l in out.splitlines() if l.strip() and not l.startswith("name")]
            fonts = []
            for l in lines:
                parts = l.split()
                # columns: name type [subtype] encoding emb sub uni object-id(2 tokens);
                # parse from the right so "Type 1" and multi-token names do not shift them
                if len(parts) >= 8:
                    fonts.append({"name": parts[0], "type": " ".join(parts[1:-6]),
                                  "emb": parts[-5], "sub": parts[-4], "uni": parts[-3]})
            info["fonts"] = fonts
            info["fonts_embedded"] = all(f["emb"] == "yes" for f in fonts) if fonts else None
            info["fonts_substituted"] = [f["name"] for f in fonts if f["emb"] != "yes"]
    return info


def verify_svg(path):
    if not os.path.exists(path):
        return {"exists": False}
    with open(path, "r", encoding="utf-8") as f:
        text = f.read(2000)
    return {"exists": True, "kind": "svg", "valid": "<svg" in text, "size": os.path.getsize(path)}
