"""Real rendering: PPTX → PDF (LibreOffice) → PNG page previews (pdftoppm)."""
from __future__ import annotations

import glob
import os
import shutil
import subprocess


def render_previews(pptx_path: str, out_dir: str) -> dict:
    info = {"pdf": None, "pngs": [], "status": "ok", "error": None}

    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        info["status"] = "failed"
        info["error"] = "LibreOffice (soffice) not found; PDF/PNG preview not produced"
        return info

    try:
        subprocess.run(
            [soffice, "--headless", "--convert-to", "pdf", "--outdir", out_dir, pptx_path],
            check=True, capture_output=True, text=True, timeout=300,
        )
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
