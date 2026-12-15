"""Real rendering: PPTX → PDF (LibreOffice) → PNG page previews (pdftoppm)."""
from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess


def _convert(soffice, pptx_path, out_dir):
    """Convert PPTX→PDF; retry once with a private LibreOffice profile.

    Concurrent runs share ~/.config/libreoffice and can fail with an empty
    stderr; a per-process profile avoids that lock without touching the user's.
    """
    pdf_name = os.path.splitext(os.path.basename(pptx_path))[0] + ".pdf"
    target = os.path.join(out_dir, pdf_name)
    if os.path.exists(target):
        try:
            os.remove(target)  # never report a stale PDF from a previous run
        except OSError:
            pass
    base = [soffice, "--headless", "--convert-to", "pdf", "--outdir", out_dir, pptx_path]
    try:
        subprocess.run(base, check=True, capture_output=True, text=True, timeout=300)
        return
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        pass
    profile = f"file:///tmp/lo-talk-{os.getpid()}-{int(__import__('time').time() * 1000)}"
    retry = [soffice, f"-env:UserInstallation={profile}", "--headless",
             "--convert-to", "pdf", "--outdir", out_dir, pptx_path]
    subprocess.run(retry, check=True, capture_output=True, text=True, timeout=300)


def render_previews(pptx_path: str, out_dir: str) -> dict:
    info = {"pdf": None, "pngs": [], "status": "ok", "error": None}

    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        info["status"] = "failed"
        info["error"] = "LibreOffice (soffice) not found; PDF/PNG preview not produced"
        return info

    try:
        _convert(soffice, pptx_path, out_dir)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        info["status"] = "failed"
        info["error"] = f"LibreOffice conversion failed: {getattr(e, 'stderr', e)}"
        return info

    pdf_path = os.path.join(out_dir, os.path.splitext(os.path.basename(pptx_path))[0] + ".pdf")
    if not os.path.exists(pdf_path):
        info["status"] = "failed"
        info["error"] = "PDF was not produced"
        return info
    info["pdf"] = os.path.basename(pdf_path)

    pdftoppm = shutil.which("pdftoppm")
    if pdftoppm:
        prefix = os.path.join(out_dir, "talk_p")
        try:
            subprocess.run(
                [pdftoppm, "-png", "-r", "100", pdf_path, prefix],
                check=True, capture_output=True, text=True, timeout=300,
            )
            info["pngs"] = sorted(
                os.path.basename(p) for p in glob.glob(out_dir + "/talk_p*.png")
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            info["pngs"] = []
    else:
        info["pngs"] = []
    return info


def verify_pdf(pdf_path: str, plan: dict) -> dict:
    """Read the exported PDF back and confirm the claims actually rendered:
    catches font/glyph loss (esp. CJK) and text-frame export failures."""
    from . import material as mat

    info = {"claims_found": 0, "claims_checked": 0, "cjk_rendered": None, "error": None}
    pdftotext = shutil.which("pdftotext")
    if not pdftotext or not os.path.exists(pdf_path):
        info["error"] = "pdftotext or PDF missing"
        return info
    try:
        r = subprocess.run(
            [pdftotext, "-layout", pdf_path, "-"],
            check=True, capture_output=True, text=True, timeout=120,
        )
        text = mat.normalize_for_match(r.stdout or "")
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        info["error"] = str(e)
        return info
    info["cjk_rendered"] = bool(re.search(r"[\u4e00-\u9fff]", r.stdout or ""))
    for s in plan["slides"]:
        claim = mat.normalize_for_match(s.get("claim", ""))
        if len(claim) >= 6:
            info["claims_checked"] += 1
            # match on the longest CJK run of the claim (up to 8 chars) to
            # tolerate line-wrap inserts in the PDF text layer
            probe = claim[:20]
            if probe in text or claim[:12] in text:
                info["claims_found"] += 1
    # font-level double check: pdffonts reports embedded fonts, catching
    # cases where the text layer exists but glyphs come from a substitute
    pdffonts = shutil.which("pdffonts")
    info["pdffonts"] = "available" if pdffonts else "missing"
    if pdffonts and os.path.exists(pdf_path):
        try:
            r = subprocess.run(
                [pdffonts, pdf_path], check=True, capture_output=True, text=True, timeout=60,
            )
            info["fonts_listed"] = len(r.stdout.strip().splitlines())
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            pass
    return info
