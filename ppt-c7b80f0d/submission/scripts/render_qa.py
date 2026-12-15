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
import re
import shutil
import subprocess
from pathlib import Path

from common import read_json, write_json

# Every finding carries a severity so the final status can be decided from
# evidence instead of "any issue at all". `fail` = a delivered defect the agent
# must fix; `review` = advisory (font substitution, unchecked because a library
# is missing, text that may have been reflowed) — reported, never status-blocking.
_SEVERITY = {
    "render_failed": "fail",
    "overflow": "fail",
    "blank_page": "fail",
    "slide_count": "fail",
    "no_title": "fail",
    "bullet_missing": "fail",
    "notes_leaked": "fail",
    "empty_notes": "fail",
    "no_notes_slide": "fail",
    "reopen_failed": "fail",
    "template_size_mismatch": "fail",
    "text_to_review": "review",
    "font_substitutions": "review",
    "unchecked": "review",
    "no_body_layout": "review",
    "layout_fraction_low": "review",
    "theme_font_mismatch": "review",
}



def _squash(t):
    return re.sub(r"\s+", "", str(t)).lower()


def _run(cmd, timeout=300):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _render_pdf(pptx, out_dir, renderer):
    """Render PPTX -> PDF. Prefers WPS CLI (better CJK fidelity), then LibreOffice.

    Returns (pdf_path, error, backend).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf = out_dir / (Path(pptx).stem + ".pdf")

    # WPS CLI (kwpsconvert ppt2pdf <in> <outdir>) — present in some eval containers.
    wps = shutil.which("kwpsconvert") or shutil.which("kwps") or shutil.which("wps")
    if wps and renderer in ("auto", "soffice", "wps"):
        try:
            r = _run([wps, "ppt2pdf", str(pptx), str(out_dir)], timeout=300)
            if r.returncode == 0 and pdf.exists():
                return pdf, None, "wps"
        except Exception:
            pass

    if renderer in ("auto", "soffice"):
        exe = shutil.which("soffice") or shutil.which("libreoffice")
        if not exe:
            return None, "no soffice/libreoffice/wps on PATH", None
        attempts = [
            [exe, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(pptx)],
        ]
        # LibreOffice sometimes fails on a shared user profile lock (parallel
        # runs). Retry once with a private profile before declaring failure.
        import tempfile
        with tempfile.TemporaryDirectory(prefix="lo-profile-") as prof:
            attempts.append([exe, f"-env:UserInstallation=file://{prof}",
                             "--headless", "--convert-to", "pdf",
                             "--outdir", str(out_dir), str(pptx)])
            last_err = "soffice failed"
            for cmd in attempts:
                r = _run(cmd)
                if r.returncode == 0 and pdf.exists():
                    return pdf, None, "soffice"
                last_err = (r.stderr or r.stdout or last_err)[:400]
            return None, last_err, "soffice"
    return None, f"unknown renderer {renderer}", None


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


def _make_contact_sheet(previews, out_dir, cols=4):
    """Tile all page previews into one image so the agent can inspect the whole
    deck in a single model request (saves budget vs opening page PNGs one by one)."""
    if not previews:
        return None
    try:
        import pymupdf as fitz
        pixmaps = []
        for p in previews:
            d = fitz.open(p)
            pixmaps.append((d[0].rect.width, d[0].rect.height, d[0].get_pixmap(dpi=100)))
            d.close()
        cw = max(w for w, _, _ in pixmaps)
        ch = max(h for _, h, _ in pixmaps)
        cols = min(cols, len(pixmaps))
        rows = (len(pixmaps) + cols - 1) // cols
        doc = fitz.open()
        sheet = doc.new_page(width=cw * cols, height=ch * rows)
        for i, (w, h, pix) in enumerate(pixmaps):
            r = fitz.Rect((i % cols) * cw, (i // cols) * ch,
                          (i % cols) * cw + w, (i // cols) * ch + h)
            sheet.insert_image(r, stream=pix.tobytes("png"))
        out = Path(out_dir) / "contact_sheet.png"
        doc[0].get_pixmap(dpi=72).save(str(out))
        doc.close()
        return str(out)
    except Exception:
        return None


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
        spec_slides = spec.get("slides", []) if spec else []
        expected = len(spec_slides)
        if expected is not None and n != expected:
            issues.append({"page": 0, "type": "slide_count",
                           "detail": f"{n} slides vs spec {expected}"})
        for i, slide in enumerate(prs.slides):
            if not spec_slides:
                break
            slide_text = " ".join(sh.text_frame.text for sh in slide.shapes
                                  if sh.has_text_frame)
            # match spec slide by title first (robust to mode=edit reorder), then position
            s = None
            for s_cand in spec_slides:
                t = s_cand.get("title", "")
                if t and _squash(t[:30]) in _squash(slide_text):
                    s = s_cand
                    break
            if s is None:
                s = spec_slides[i] if i < len(spec_slides) else None
            if s is not None:
                if s.get("title"):
                    title = s["title"]
                    found = any(
                        sh.has_text_frame and title[:30] in sh.text_frame.text
                        for sh in slide.shapes
                    )
                    if not found:
                        issues.append({"page": i + 1, "type": "no_title",
                                       "detail": title[:60]})
                # gate K: the delivered deck must contain the planned body, not
                # an empty slide that passed planning. Spot-check the first bullet.
                if s.get("bullets"):
                    slide_text_sq = _squash(slide_text)
                    first = s["bullets"][0]
                    probe = first.get("text", first) if isinstance(first, dict) else str(first)
                    if len(probe) >= 6 and _squash(probe[:18]) not in slide_text_sq:
                        issues.append({"page": i + 1, "type": "bullet_missing",
                                       "detail": probe[:50]})
                if s.get("notes"):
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
                        norm = lambda t: "".join(t.split()).lower()
                        if norm(spoken[:40]) in norm(slide_text):
                            issues.append({"page": i + 1, "type": "notes_leaked",
                                           "detail": spoken[:60]})
    except Exception as e:
        issues.append({"page": 0, "type": "reopen_failed", "detail": str(e)})
    return issues


def _check_pdf_text(pdf, spec):
    """Detect planned text missing from the rendered PDF text layer.

    Font substitution, dropped glyphs and clipping all manifest as text present in
    the deck but absent from the PDF text layer. Squash-normalized substring check
    per planned line (title + bullets).
    """
    issues = []
    if not spec:
        return issues
    try:
        import pymupdf as fitz
        doc = fitz.open(str(pdf))
        for i, s in enumerate(spec.get("slides", [])):
            if i >= doc.page_count:
                continue
            pdf_text = _squash(doc[i].get_text())
            lines = [s.get("title", "")]
            lines += [b.get("text", b) if isinstance(b, dict) else str(b)
                      for b in (s.get("bullets") or [])]
            for line in lines:
                line = (line or "").strip()
                if len(line) >= 4 and not line.startswith("Sources:"):
                    if _squash(line) not in pdf_text:
                        issues.append({"page": i + 1, "type": "text_to_review",
                                       "detail": line[:60]})
        doc.close()
    except Exception as e:
        issues.append({"page": 0, "type": "unchecked",
                       "detail": f"pdf text check: {e}"})
    return issues


def _check_blank_pages(pdf):
    """Near-blank rendered pages (no text and no images)."""
    issues = []
    try:
        import pymupdf as fitz
        doc = fitz.open(str(pdf))
        for i, page in enumerate(doc):
            if not page.get_text().strip() and not page.get_images():
                issues.append({"page": i + 1, "type": "blank_page",
                               "detail": "no text and no images"})
        doc.close()
    except Exception:
        pass
    return issues


def _check_template_fit(pptx, template, spec):
    """Audit whether the deck actually inherits the given template.

    Checks measurable identity, not layout *names* (a deck that only copied names
    would otherwise pass trivially): slide size, theme fonts, layout reuse fraction,
    and content slides landing on body-less layouts.
    """
    issues = []
    if not template or not Path(template).exists():
        return issues
    try:
        from pptx import Presentation
        from pptx.enum.shapes import PP_PLACEHOLDER
        from build_pptx import _probe_theme

        deck = Presentation(str(pptx))
        tpl = Presentation(str(template))

        if (deck.slide_width != tpl.slide_width or
                deck.slide_height != tpl.slide_height):
            issues.append({"page": 0, "type": "template_size_mismatch",
                           "detail": (f"deck {deck.slide_width}x{deck.slide_height} "
                                      f"vs template {tpl.slide_width}x{tpl.slide_height}")})

        df, tf = _probe_theme(deck), _probe_theme(tpl)
        for key in ("body_latin", "body_ea", "title_latin", "title_ea"):
            if df.get(key) and tf.get(key) and df[key] != tf[key]:
                issues.append({"page": 0, "type": "theme_font_mismatch",
                               "detail": f"{key}: deck={df[key]} template={tf[key]}"})
                break

        tpl_layouts = {l.name for m in tpl.slide_masters for l in m.slide_layouts}
        n = len(deck.slides._sldIdLst)
        used = sum(1 for s in deck.slides if s.slide_layout.name in tpl_layouts)
        if n and used / n < 0.9:
            issues.append({"page": 0, "type": "layout_fraction_low",
                           "detail": f"{used}/{n} slides reuse template layouts"})

        if spec:
            for i, slide in enumerate(deck.slides):
                s = spec["slides"][i] if i < len(spec.get("slides", [])) else None
                if s and s.get("role") in ("content", "figure", "table") and s.get("bullets"):
                    has_body = any(
                        ph.placeholder_format.type in
                        (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT, PP_PLACEHOLDER.TABLE)
                        for ph in slide.placeholders
                    )
                    if not has_body:
                        issues.append({"page": i + 1, "type": "no_body_layout",
                                       "detail": slide.slide_layout.name})
    except Exception as e:
        issues.append({"page": 0, "type": "unchecked",
                       "detail": f"template fit: {e}"})
    return issues


def _check_fonts(template):
    """Report theme fonts absent from the host's font list (fc-list).

    Metric-compatible substitutes (Carlito->Calibri, Liberation Sans->Arial,
    Liberation Serif->Times New Roman, Caladea->Cambria) are not flagged: they
    preserve layout even though the glyph metrics match.
    """
    issues = []
    if not template or not Path(template).exists():
        return issues
    _COMPAT = {"Calibri": {"Carlito"}, "Cambria": {"Caladea"},
               "Arial": {"Liberation Sans"}, "Times New Roman": {"Liberation Serif"}}
    try:
        from pptx import Presentation
        from build_pptx import _probe_theme
        t = _probe_theme(Presentation(str(template)))
        fonts = {v for k, v in t.items() if k.endswith(("_latin", "_ea")) and v}
        r = _run(["fc-list", ":", "family"], timeout=30)
        available = set()
        if r.returncode == 0:
            for line in r.stdout.splitlines():
                available.add(line.strip())
        for f in sorted(fonts):
            if not f:
                continue
            if any(f in a for a in available):
                continue
            if any(any(sub in a for a in available) for sub in _COMPAT.get(f, set())):
                continue
            issues.append({"page": 0, "type": "font_substitutions",
                           "detail": f"theme font not found by fc-list: {f}"})
    except Exception:
        pass
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--spec", default="")
    ap.add_argument("--template", default="")
    ap.add_argument("--renderer", default="soffice")
    args = ap.parse_args()

    spec = read_json(args.spec) if args.spec and Path(args.spec).exists() else None
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    pdf, render_err, backend = _render_pdf(args.pptx, out_dir, args.renderer)
    previews = []
    issues = []
    contact_sheet = None
    rendered = pdf is not None

    if pdf is None:
        issues.append({"page": 0, "type": "render_failed", "detail": render_err or ""})
    else:
        previews, _ = _render_pngs(pdf, out_dir)
        contact_sheet = _make_contact_sheet(previews, out_dir)
        issues.extend(_check_pdf_bounds(pdf))
        issues.extend(_check_blank_pages(pdf))
        issues.extend(_check_pdf_text(pdf, spec))
        issues.extend(_check_pptx_structure(args.pptx, spec))
        issues.extend(_check_template_fit(args.pptx, args.template, spec))
        issues.extend(_check_fonts(args.template))

    # tag severity so downstream (assemble_result / status_policy) can separate
    # "must fix" defects from advisory findings.
    for it in issues:
        it.setdefault("severity", _SEVERITY.get(it.get("type"), "fail"))

    report = {
        "status": "ok" if rendered else "render_failed",
        "rendered": rendered,
        "render_backend": backend,
        "pdf": str(pdf) if pdf else None,
        "previews": previews,
        "preview_count": len(previews),
        "contact_sheet": contact_sheet if rendered else None,
        "issues": issues,
        "issue_count": len(issues),
        "issue_types": sorted({i.get("type") for i in issues}),
        "fail_count": sum(1 for i in issues if i.get("severity") == "fail"),
        "review_count": sum(1 for i in issues if i.get("severity") == "review"),
        "versions": _versions(),
        "template": args.template or None,
    }
    write_json(report, out_dir / "qa_report.json")
    print(f"rendered={rendered} backend={backend} previews={len(previews)} issues={len(issues)}")
    for it in issues:
        print(f"  [{it['type']}] p{it['page']}: {it['detail'][:120]}")

    return 0 if rendered else 1


def _versions():
    """Record tool/library versions for the render_and_version_log."""
    out = {}
    for exe in ("soffice", "libreoffice", "kwpsconvert", "pdftotext", "pdftoppm"):
        p = shutil.which(exe)
        if p:
            r = _run([p, "--version"], timeout=30)
            out[exe] = (r.stdout or r.stderr or "").strip().splitlines()[0][:80]
    try:
        import pptx
        out["python_pptx"] = getattr(pptx, "__version__", "unknown")
    except Exception:
        out["python_pptx"] = "missing"
    try:
        import pymupdf
        out["pymupdf"] = getattr(pymupdf, "__version__", "unknown")
    except Exception:
        out["pymupdf"] = "missing"
    return out


if __name__ == "__main__":
    raise SystemExit(main())
