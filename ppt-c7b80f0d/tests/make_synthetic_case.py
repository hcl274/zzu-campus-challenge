#!/usr/bin/env python3
"""Build a synthetic (fictional) paper + template + case for local regression.

Nothing here is an official case: the paper text is invented so the pipeline can
be exercised end to end without platform materials. Output layout:

    <out>/input/paper.pdf      3-page fictional paper with sections/figure/table
    <out>/input/template.pptx  minimal master/layout template (title+content)
    <out>/input/case.json      case with an output_contract that declares a status enum
    <out>/input/task.md        work order
    <out>/work/ref_deck_spec.json   a correct reference deck_spec (illustrative)

Usage: python3 tests/make_synthetic_case.py --out /tmp/syn-case
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

PAPER_PAGES = [
    # page 1
    [("Abstract", 16),
     ("Osmotic stress raises membrane permeability by 40% (p=0.003) in n=12 paired cells. "
      "Heat stress has no measurable effect (p=0.41). We propose a paired-stressor protocol "
      "for separating osmotic from thermal effects.", 11),
     ("1 Introduction", 14),
     ("Prior work reports conflicting permeability changes under salt stress. Earlier studies "
      "report 5% to 60% changes depending on the assay. The conflict is unresolved because "
      "stressors were applied together.", 11),
     ("Here we ask whether osmotic and thermal stressors act independently.", 11)],
    # page 2
    [("2 Methods", 14),
     ("Cells were exposed to 0.4 M sorbitol for 10 min at 25 C. Permeability was measured by "
      "propidium iodide uptake. n=12 paired cells per condition. Paired t-test, two-sided.", 11),
     ("Fig. 1. Permeability under osmotic and thermal stress. Error bars show SD.", 10),
     ("3 Results", 14),
     ("Osmotic stress raises permeability by 40% (p=0.003). Heat stress has no measurable "
      "effect (p=0.41). The combined stressor condition shows 41% change, matching osmotic "
      "stress alone.", 11),
     ("Table 1. Permeability change by condition.", 10)],
    # page 3
    [("4 Discussion", 14),
     ("The paired design separates the two stressors. Our result disagrees with the 60% "
      "reported by Lee et al. for combined stress.", 11),
     ("5 Limitations", 14),
     ("Only one cell line was tested, and the 10 min exposure may miss slow adaptation.", 11),
     ("6 Conclusion", 14),
     ("Osmotic stress raises permeability by 40%; thermal stress does not. The paired-stressor "
      "protocol resolves the earlier conflict.", 11)],
]

CASE = {
    "case_id": "synthetic-regression",
    "topic_id": "ppt-c7b80f0d",
    "paper": "paper.pdf",
    "template": "template.pptx",
    "audience": "lab group meeting",
    "duration_min": 6,
    "max_slides": 7,
    "language": "en",
    "output_contract": {
        "editable_source": {"type": "object"},
        "export_artifact": {"type": "object"},
        "page_evidence_map": {"type": "object"},
        "content_map": {"type": "array"},
        "render_and_version_log": {"type": "object"},
        "compliance_checks": {"type": "object"},
        "exceptions": {"type": "array"},
        "status": {"type": "string",
                   "enum": ["complete", "partial", "blocked", "failed"]},
    },
}

TASK_MD = """# Work order (synthetic regression case)

Prepare a 6-minute lab-meeting talk from the paper using the provided template.
Max 7 slides. Every slide must carry a verifiable source in the paper, and the
talk must state the limitation the authors report. Deliver an editable deck, a
rendered PDF with PNG previews, a page-level evidence map and a compliance record.
"""

REF_SPEC = {
    "meta": {
        "paper_title": "Osmotic stress raises membrane permeability",
        "audience": "lab group meeting",
        "duration_min": 6,
        "max_slides": 7,
        "mode": "replace",
        "template": "template.pptx",
        "change_log": ["v1 synthetic reference spec"],
        "narrative": {"arc": "problem-to-solution",
                      "outline": ["question", "method", "result", "limitation", "conclusion"]},
    },
    "slides": [
        {"n": 1, "role": "title", "narrative_role": "title",
         "title": "Osmotic stress raises permeability 40%",
         "subtitle": "Synthetic regression paper (fictional)",
         "evidence": [{"id": "e1", "claim": "title", "source": {"page": 1, "section": "Abstract"}}],
         "notes": {"spoken": "We will separate osmotic from thermal stress with a paired design."},
         "duration_sec": 30},
        {"n": 2, "role": "content", "narrative_role": "question",
         "title": "Stressors were applied together, so the literature conflicts",
         "claim": "Earlier studies report 5% to 60% changes depending on the assay",
         "bullets": ["Earlier studies report 5% to 60% changes depending on the assay",
                     "Stressors were applied together"],
         "evidence": [{"id": "e2", "claim": "conflicting prior results",
                       "strength": "review", "confidence": "high",
                       "attribution": "prior_work",
                       "source": {"page": 1, "section": "Introduction",
                                  "quote": "Earlier studies report 5% to 60% changes depending on the assay"}}],
         "notes": {"spoken": "Name the conflict before proposing the fix."},
         "duration_sec": 50},
        {"n": 3, "role": "content", "narrative_role": "method",
         "title": "A paired-stressor protocol separates the two stressors",
         "claim": "Cells were exposed to 0.4 M sorbitol for 10 min at 25 C",
         "bullets": ["Cells were exposed to 0.4 M sorbitol for 10 min at 25 C",
                     "n=12 paired cells per condition"],
         "evidence": [{"id": "e3", "claim": "protocol", "strength": "stated",
                       "confidence": "high",
                       "source": {"page": 2, "section": "Methods",
                                  "quote": "Cells were exposed to 0.4 M sorbitol for 10 min at 25 C"}}],
         "notes": {"spoken": "Explain why pairing removes the assay confound."},
         "duration_sec": 50},
        {"n": 4, "role": "figure", "narrative_role": "result",
         "title": "Osmotic stress raises permeability by 40% (p=0.003)",
         "claim": "Osmotic stress raises permeability by 40%",
         "bullets": ["Osmotic stress raises permeability by 40% (p=0.003)",
                     "n=12 paired cells"],
         "evidence": [{"id": "e4", "claim": "40% rise", "strength": "stated",
                       "confidence": "high", "attribution": "this_paper",
                       "source": {"page": 2, "section": "Results", "figure": "Fig. 1",
                                  "quote": "Osmotic stress raises permeability by 40% (p=0.003)"}}],
         "assets": [{"ref": "Fig. 1", "label": "Fig. 1", "file": "Fig_1.png",
                     "caption": "Fig. 1 Permeability under stress",
                     "visual_kind": "empirical_data", "attribution": "this_paper"}],
         "notes": {"spoken": "Point at the error bars before quoting the p-value."},
         "duration_sec": 70},
        {"n": 5, "role": "table", "narrative_role": "result",
         "title": "Thermal stress alone shows no measurable effect",
         "claim": "Heat stress has no measurable effect (p=0.41)",
         "bullets": ["Heat stress has no measurable effect (p=0.41)"],
         "table": {"headers": ["Condition", "Change", "p"],
                   "rows": [["Osmotic", "40%", "0.003"], ["Thermal", "n.s.", "0.41"]]},
         "evidence": [{"id": "e5", "claim": "no thermal effect", "strength": "stated",
                       "confidence": "high",
                       "source": {"page": 2, "section": "Results", "table": "Table 1",
                                  "quote": "Heat stress has no measurable effect (p=0.41)"}},
                      {"id": "e5b", "claim": "osmotic 40%",
                       "source": {"page": 2, "section": "Results",
                                  "quote": "Osmotic stress raises permeability by 40% (p=0.003)"}}],
         "notes": {"spoken": "Explain why a null result still needs the paired design."},
         "duration_sec": 60},
        {"n": 6, "role": "content", "narrative_role": "limitation",
         "title": "Limitation: one cell line, 10 min exposure",
         "claim": "Only one cell line was tested and the exposure may miss slow adaptation",
         "bullets": ["Only one cell line was tested"],
         "evidence": [{"id": "e6", "claim": "limitation", "strength": "stated",
                       "confidence": "high", "attribution": "limitation",
                       "source": {"page": 3, "section": "Limitations",
                                  "quote": "Only one cell line was tested, and the 10 min exposure may miss slow adaptation."}}],
         "notes": {"spoken": "Name the boundary before the audience asks."},
         "duration_sec": 50},
        {"n": 7, "role": "closing", "narrative_role": "conclusion",
         "title": "Conclusion: a paired protocol resolves the conflict",
         "claim": "The paired-stressor protocol resolves the earlier conflict",
         "bullets": ["Osmotic stress raises permeability by 40%",
                     "Thermal stress does not"],
         "evidence": [{"id": "e7", "claim": "conclusion", "strength": "stated",
                       "confidence": "high",
                       "source": {"page": 3, "section": "Conclusion",
                                  "quote": "Osmotic stress raises permeability by 40%; thermal stress does not."}}],
         "notes": {"spoken": "Close on the protocol, not on the percentage."},
         "duration_sec": 50},
    ],
}

def make_paper_pdf(path: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    with PdfPages(str(path)) as pdf:
        for page_no, blocks in enumerate(PAPER_PAGES, start=1):
            fig = plt.figure(figsize=(8.27, 11.69))  # A4 portrait
            fig.text(0.08, 0.95, f"Synthetic paper — page {page_no} (fictional)", fontsize=8,
                     color="gray")
            y = 0.90
            for text, size in blocks:
                fig.text(0.08, y, text, fontsize=size, wrap=True)
                y -= 0.055 if size > 12 else 0.075
            # a fake data figure on page 2 so figure cropping has something to find
            if page_no == 2:
                ax = fig.add_axes([0.15, 0.18, 0.7, 0.22])
                ax.bar(["Control", "Osmotic", "Thermal"], [0, 40, 1],
                       yerr=[0, 6, 4], capsize=4, color=["#888", "#1f77b4", "#d62728"])
                ax.set_ylabel("Permeability change (%)")
                ax.set_title("Fig. 1 (fictional data)")
            pdf.savefig(fig)
            plt.close(fig)


def make_template(path: Path):
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    # keep the default template's masters/layouts; drop nothing
    prs.save(str(path))
    _ = Pt  # noqa: F841 (documenting the unit import)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/syn-case")
    args = ap.parse_args()
    out = Path(args.out)
    (out / "input").mkdir(parents=True, exist_ok=True)
    (out / "work").mkdir(parents=True, exist_ok=True)
    make_paper_pdf(out / "input" / "paper.pdf")
    make_template(out / "input" / "template.pptx")
    (out / "input" / "case.json").write_text(
        json.dumps(CASE, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "input" / "task.md").write_text(TASK_MD, encoding="utf-8")
    (out / "work" / "ref_deck_spec.json").write_text(
        json.dumps(REF_SPEC, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"out": str(out), "files": sorted(
        str(p.relative_to(out)) for p in out.rglob("*") if p.is_file())}, ensure_ascii=False))


if __name__ == "__main__":
    main()
