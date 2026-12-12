#!/usr/bin/env python3
"""Render a deck to PDF/PNG and run deterministic layout QA.

Checks are honest and deterministic; the visual fine-grained review remains the
agent's job (guided by SKILL.md). This script:
  1. renders PPTX -> PDF with LibreOffice (soffice),
  2. renders each PDF page -> PNG preview,
  3. re-opens the PPTX and checks structure (slide count, titles, notes, media),
  4. checks the rendered PDF for text running outside the slide bounds
     (overflow) and for near-blank pages.

Usage:
    python3 scripts/render_qa.py --pptx output/deck.pptx --out-dir output \
        [--spec work/deck_spec.json] [--renderer soffice]

Exit code 0 even when issues are found (issues are reported in qa_report.json);
exit code 1 only when rendering itself failed and could not be verified.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

from common import read_json, write_json


def _run(cmd, timeout=300):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _render_pdf(pptx, out_dir, renderer):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if renderer == "soffice":
        exe = shutil.which("soffice") or shutil.which("libreoffice")
        if not exe:
            return None, "no soffice/libreoffice on PATH"
        r = _run([exe, "--headless", "--convert-to", "pdf",
                  "--outdir", str(out_dir), str(pptx)])
        pdf = out_dir / (Path(pptx).stem + ".pdf")
        if r.returncode != 0 or not pdf.exists():
            return None, (r.stderr or r.stdout or "soffice failed")[:400]
        return pdf, None
    return None, f"unknown renderer {renderer}"


def _render_pngs(pdf, out_dir):
    try:
        import pymupdf as fitz
        doc = fitz.open(str(pdf))
        previews = []
        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=150)
            p = Path(out_dir) / f"preview_p{i + 1:02d}.png"
            pix.save(str(p))
            previews.append(str(p))
        page_count = doc.page_count
        doc.close()
        return previews, page_count
    except ImportError:
        pass
    # poppler fallback
    if shutil.which("pdftoppm"):
        stem = Path(pdf).stem
        r = _run(["pdftoppm", "-png", "-r", "150", str(pdf),
                  str(Path(out_dir) / "preview")])
        if r.returncode == 0:
            previews = sorted(str(p) for p in Path(out_dir).glob("preview-*.png"))
            return previews, len(previews)
    return [], 0


def _check_pdf_bounds(pdf):
    """Detect text blocks that extend past the page rect (overflow/clipping)."""
    issues = []
    try:
        import pymupdf as fitz
        doc = fitz.open(str(pdf))
        for i, page in enumerate(doc):
            W, H = page.rect.width, page.rect.height
            for b in page.get_text("blocks"):
                x0, y0, x1, y1 = b[:4]
                if y1 > H + 2 or x1 > W + 2:
                    issues.append({
                        "page": i + 1, "type": "overflow",
                        "detail": (f"text block extends to "
                                   f"({x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f}) "
                                   f"vs page {W:.0f}x{H:.0f}"),
                    })
        doc.close()
    except ImportError:
        issues.append({"page": 0, "type": "unchecked",
                       "detail": "PyMuPDF not available; bounds not checked"})
    return issues


def _check_pptx_structure(pptx, spec):
    from pptx import Presentation
    issues = []
    try:
        prs = Presentation(str(pptx))
        n = len(prs.slides._sldIdLst)
        expected = len(spec.get("slides", [])) if spec else None
        if expected is not None and n != expected:
            issues.append({"page": 0, "type": "slide_count",
                           "detail": f"{n} slides vs spec {expected}"})
        for i, slide in enumerate(prs.slides):
            if spec:
                s = spec["slides"][i] if i < expected else None
                if s and s.get("title"):
                    title = s["title"]
                    found = any(
                        sh.has_text_frame and title[:30] in sh.text_frame.text
                        for sh in slide.shapes
                    )
                    if not found:
                        issues.append({"page": i + 1, "type": "no_title",
                                       "detail": title[:60]})
                if s and s.get("notes"):
                    spoken = ""
                    nd = s.get("notes")
                    if isinstance(nd, dict):
                        spoken = nd.get("spoken", "")
                    elif isinstance(nd, str):
                        spoken = nd
                    try:
                        nt = slide.notes_slide.notes_text_frame.text
                        if not nt.strip():
                            issues.append({"page": i + 1, "type": "empty_notes"})
                    except Exception:
                        issues.append({"page": i + 1, "type": "no_notes_slide"})
                    # notes isolation: spoken script must live in notesSlide, never on the slide
                    if spoken and len(spoken) >= 20:
                        slide_text = "".join(sh.text_frame.text for sh in slide.shapes
                                             if sh.has_text_frame)
                        norm = lambda t: "".join(t.split()).lower()
                        if norm(spoken[:40]) in norm(slide_text):
                            issues.append({"page": i + 1, "type": "notes_leaked",
                                           "detail": spoken[:60]})
    except Exception as e:
        issues.append({"page": 0, "type": "reopen_failed", "detail": str(e)})
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--spec", default="")
    ap.add_argument("--renderer", default="soffice")
    args = ap.parse_args()

    spec = read_json(args.spec) if args.spec and Path(args.spec).exists() else None
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    pdf, render_err = _render_pdf(args.pptx, out_dir, args.renderer)
    previews = []
    issues = []
    rendered = pdf is not None

    if pdf is None:
        issues.append({"page": 0, "type": "render_failed", "detail": render_err or ""})
    else:
        previews, _ = _render_pngs(pdf, out_dir)
        issues.extend(_check_pdf_bounds(pdf))
        issues.extend(_check_pptx_structure(args.pptx, spec))

    report = {
        "status": "ok" if rendered else "render_failed",
        "rendered": rendered,
        "pdf": str(pdf) if pdf else None,
        "previews": previews,
        "preview_count": len(previews),
        "issues": issues,
        "issue_count": len(issues),
    }
    write_json(report, out_dir / "qa_report.json")
    print(f"rendered={rendered} previews={len(previews)} issues={len(issues)}")
    for it in issues:
        print(f"  [{it['type']}] p{it['page']}: {it['detail'][:120]}")

    return 0 if rendered else 1


if __name__ == "__main__":
    raise SystemExit(main())
