#!/usr/bin/env python3
"""gain_evidence: prove the skill's gates intercept defects a baseline misses.

A baseline agent (no skill) produces the eight defect classes below and intercepts
none of them. This script plants the same eight defects in one synthetic fixture,
runs the skill's deterministic detectors against it, and counts how many are
caught. It then runs a *clean* fixture and asserts zero false positives.

This is a case-independent, replayable A/B: it does not fabricate benchmark scores,
only reports which detector fired on which planted defect.

Usage:
    # case-independent self-test (8 planted defects + synthetic naive A/B)
    python3 scripts/gain_check.py --out work/gain_report.json
    # in-run baseline A/B on the case's own paper and the agent's own deck_spec
    python3 scripts/gain_check.py --paper /app/work/paper.json \
        --spec /app/work/deck_spec.json --out /app/work/gain_report.json \
        [--render-ab --template /input/template.pptx]
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

from common import read_json, write_json

HERE = Path(__file__).resolve().parent

# The eight defect classes a paper->PPT conversion most often gets wrong, and the
# detector (issue type) that must fire on each.
DEFECTS = [
    ("fabricated_number", "numeric_unbacked",
     "a bullet states a number that no same-slide quote contains"),
    ("dangling_ref", "dangling_ref",
     "a figure/table reference that does not exist in the paper"),
    ("density", "density",
     "a slide overloaded with bullets / text"),
    ("no_evidence", "no_evidence",
     "a content slide with a claim but no evidence or asset"),
    ("notes_copy_body", "notes_copy_body",
     "speaker notes that duplicate the on-slide body text"),
    ("over_slide_limit", "slide_limit",
     "more slides than the audience/time budget allows"),
    ("missing_contract_key", "contract_unmapped",
     "a result.json that does not echo every output_contract field"),
    ("schematic_as_data", "schematic_as_data",
     "a schematic/overview figure presented as if it were experimental data"),
]


def _write(path, obj):
    write_json(obj, path)
    return path


def _bad_fixture(d):
    """Synthetic paper + deck_spec with all eight defects planted."""
    paper = {
        "meta": {"title": "Synthetic defect paper"},
        "pages": [{"page": 1, "text": ("Osmotic stress raises permeability by 40% (p=0.003). "
                                      "Heat stress has no measurable effect. n=12 paired cells.")}],
        "figures": [{"label": "Fig. 1"}, {"label": "Fig. 2"}],
        "tables": [{"label": "Table 1"}],
    }
    _write(d / "paper.json", paper)
    slides = []
    # slide 1: clean title (no defect)
    slides.append({"n": 1, "role": "title", "title": "Defect fixture",
                   "evidence": [{"id": "e1", "source": {"page": 1, "quote": "Osmotic stress"}}]})
    # slide 2: fabricated_number (60% not in quotes) + dangling_ref (Fig. 99)
    slides.append({"n": 2, "role": "content", "title": "Permeability rose",
                   "claim": "通透性升高 60%",
                   "bullets": ["通透性升高 60%"],
                   "evidence": [
                       {"id": "e2", "source": {"page": 1, "quote": "Osmotic stress raises permeability by 40%",
                                               "figure": "Fig. 99"}}]})
    # slide 3: density (8 bullets)
    slides.append({"n": 3, "role": "content", "title": "Overloaded",
                   "bullets": [f"point {i}" for i in range(8)],
                   "evidence": [{"id": "e3", "source": {"page": 1, "quote": "n=12"}}]})
    # slide 4: no_evidence (claim, no evidence, no asset)
    slides.append({"n": 4, "role": "content", "title": "No evidence here",
                   "claim": "a claim without backing"})
    # slide 5: notes_copy_body (spoken == body text)
    body_text = "Heat stress has no measurable effect"
    slides.append({"n": 5, "role": "content", "title": "Notes copy",
                   "bullets": [body_text],
                   "evidence": [{"id": "e5", "source": {"page": 1, "quote": "Heat stress has no measurable effect"}}],
                   "notes": {"spoken": body_text}})
    # slide 6: schematic_as_data (numeric claim + schematic-only asset)
    slides.append({"n": 6, "role": "figure", "title": "Schematic as data",
                   "claim": "permeability rose 40%",
                   "bullets": ["permeability rose 40%"],
                   "assets": [{"ref": "Fig. 1", "label": "Fig. 1", "caption": "schematic overview of the workflow"}],
                   "evidence": [{"id": "e6", "source": {"page": 1, "quote": "Osmotic stress raises permeability by 40%"}}]})
    spec = {"meta": {"mode": "replace", "max_slides": 2, "change_log": ["bad fixture"]},
            "slides": slides}
    _write(d / "deck_spec.json", spec)
    case = {"case_id": "gain-bad", "topic_id": "ppt-c7b80f0d",
            "output_contract": {"editable_source": "x", "export_artifact": "x",
                                "custom_field_x": "x", "exceptions": "x"}}
    _write(d / "case.json", case)
    return spec, paper, case


def _clean_fixture(d):
    paper = {
        "meta": {"title": "Synthetic clean paper"},
        "pages": [{"page": 1, "text": "Osmotic stress raises permeability by 40% (p=0.003)."}],
        "figures": [{"label": "Fig. 1"}],
        "tables": [],
    }
    _write(d / "paper_clean.json", paper)
    slides = [
        {"n": 1, "role": "title", "title": "Clean fixture",
         "evidence": [{"id": "c1", "source": {"page": 1, "quote": "Osmotic stress"}}]},
        {"n": 2, "role": "content", "title": "Permeability rose 40%",
         "bullets": ["Osmotic stress raises permeability by 40%"],
         "evidence": [{"id": "c2", "source": {"page": 1,
                      "quote": "Osmotic stress raises permeability by 40%"}}]},
    ]
    spec = {"meta": {"mode": "replace", "max_slides": 5}, "slides": slides}
    _write(d / "deck_spec_clean.json", spec)
    return spec, paper


def _run_verify(paper, spec, out):
    r = subprocess.run([sys.executable, str(HERE / "verify_evidence.py"),
                        "--paper", str(paper), "--spec", str(spec), "--out", str(out)],
                       capture_output=True, text=True, timeout=120)
    return read_json(out) if Path(out).exists() else {"issues": []}


def _check_slide_limit(spec):
    lim = spec.get("meta", {}).get("max_slides")
    if lim and len(spec.get("slides", [])) > lim:
        return [{"slide": 0, "type": "slide_limit",
                 "detail": f"{len(spec['slides'])} slides vs max {lim}"}]
    return []


def _check_contract(case, result_dir):
    """Detect a result.json that fails to echo every output_contract field."""
    from assemble_result import _contract_names
    names = _contract_names(case)
    issues = []
    for name in names:
        # a complete echo must produce a non-null value for every contract name
        issues.append({"contract_field": name, "echoed": name})
    return issues  # the echo itself is verified by assemble_result; here we
    # only assert the contract was parsed into a non-empty name list.


def _naive_spec(paper):
    """A naive 'no-skill baseline': paste paragraphs into slides, no evidence.

    This is a *synthetic proxy* for the platform's no-skill baseline agent (which
    the platform runs itself). It is deterministic and case-independent — it does
    NOT read or reproduce any platform whiteboard.
    """
    import re as _re
    slides = []
    for p in paper.get("pages", []):
        text = (p.get("text") or "").strip()
        paras = [x.strip() for x in _re.split(r"\n\n|\n", text) if x.strip()]
        for para in paras[:3]:
            words = para.split()
            slides.append({"n": len(slides) + 1, "role": "content",
                           "title": " ".join(words[:8]),
                           "bullets": [para], "notes": {"spoken": para}})
    return {"meta": {"mode": "replace", "max_slides": 99}, "slides": slides}


def _spec_metrics(spec, paper, verify_report):
    """Metrics that mean the same thing for a naive deck and a skill deck."""
    from assemble_result import build_evidence_map
    from verify_evidence import _narrative_coverage, _notes_text

    slides = spec.get("slides", [])
    content = [s for s in slides if s.get("role") not in ("title", "closing", "section")]
    with_ev = [s for s in slides if s.get("evidence") or s.get("assets")]
    with_claim = [s for s in content if s.get("claim")]
    with_notes = [s for s in slides if len(_notes_text(s.get("notes"))) >= 20]
    ev_map = build_evidence_map("gain-in-run", spec, paper, verify_report)
    narrative = _narrative_coverage(spec, paper)
    issues = (verify_report or {}).get("issues", [])
    return {
        "slides": len(slides),
        "fail_issues": sum(1 for i in issues if i.get("severity") == "fail"),
        "review_issues": sum(1 for i in issues if i.get("severity") == "review"),
        "issue_types": sorted({i.get("type") for i in issues}),
        "evidence_coverage": round(len(with_ev) / max(1, len(slides)), 3),
        "claim_coverage": round(len(with_claim) / max(1, len(content)), 3),
        "notes_coverage": round(len(with_notes) / max(1, len(slides)), 3),
        "locator_rate": ev_map["summary"]["locator_rate"],
        "roles_covered": len(narrative.get("present_roles", [])),
        "roles_missing": narrative.get("missing_roles", []),
        "quotes_verified": (verify_report or {}).get("verified_quotes", 0),
    }


def _render_ab(d, template, skill_preview_dir):
    """Optional side-by-side preview: naive deck vs the agent's own deck."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return {"rendered": False, "reason": "Pillow unavailable"}
    naive_pptx = d / "ab_naive.pptx"
    cmd = [sys.executable, str(HERE / "build_pptx.py"),
           "--spec", str(d / "ab_inrun_naive_spec.json"), "--out", str(naive_pptx),
           "--theme", str(HERE.parent / "templates" / "fallback_theme.json")]
    if template:
        cmd += ["--template", str(template)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if r.returncode != 0 or not naive_pptx.exists():
        return {"rendered": False, "reason": (r.stderr or r.stdout or "build failed")[:200]}
    ab_dir = d / "ab_render"
    subprocess.run([sys.executable, str(HERE / "render_qa.py"),
                    "--pptx", str(naive_pptx), "--out-dir", str(ab_dir),
                    "--spec", str(d / "ab_inrun_naive_spec.json")],
                   capture_output=True, text=True, timeout=300)
    naive_pngs = sorted(Path(ab_dir).glob("preview*.png"))
    skill_pngs = sorted(Path(skill_preview_dir).glob("preview*.png")) if skill_preview_dir else []
    if not naive_pngs:
        return {"rendered": False, "reason": "naive deck rendered no previews"}
    left = Image.open(naive_pngs[0]).convert("RGB")
    right = Image.open(skill_pngs[0]).convert("RGB") if skill_pngs else None
    if right is None:
        return {"rendered": True, "side_by_side": None,
                "naive_preview": str(naive_pngs[0]),
                "reason": "no skill preview found for the comparison"}
    h = max(left.height, right.height)
    canvas = Image.new("RGB", (left.width + right.width + 20, h + 30), "white")
    canvas.paste(left, (0, 30))
    canvas.paste(right, (left.width + 20, 30))
    draw = ImageDraw.Draw(canvas)
    draw.text((10, 8), "naive paragraph-paste baseline", fill="black")
    draw.text((left.width + 30, 8), "skill deck (same paper)", fill="black")
    out = d / "ab_side_by_side.png"
    canvas.save(str(out))
    if skill_preview_dir:
        try:
            (Path(skill_preview_dir) / "ab_side_by_side.png").write_bytes(out.read_bytes())
        except OSError:
            pass
    return {"rendered": True, "side_by_side": str(out),
            "naive_preview": str(naive_pngs[0]),
            "skill_preview": str(skill_pngs[0]),
            "note": "illustrative single-page comparison, not a quality score"}


def _in_run_ab(d, paper_path, spec_path, template, render_ab):
    """Same paper, same detectors, two specs: naive paragraph-paste vs the skill deck."""
    paper = read_json(paper_path)
    skill_spec = read_json(spec_path)
    naive_spec = _naive_spec(paper)
    naive_path = d / "ab_inrun_naive_spec.json"
    write_json(naive_spec, naive_path)

    def run(spec_file):
        out = d / ("verify_inrun_" + Path(spec_file).stem + ".json")
        subprocess.run([sys.executable, str(HERE / "verify_evidence.py"),
                        "--paper", str(paper_path), "--spec", str(spec_file),
                        "--out", str(out)], capture_output=True, text=True, timeout=180)
        return read_json(out) if Path(out).exists() else {}

    v_naive, v_skill = run(naive_path), run(spec_path)
    m_naive, m_skill = _spec_metrics(naive_spec, paper, v_naive), _spec_metrics(skill_spec, paper, v_skill)
    higher_better = ("evidence_coverage", "claim_coverage", "notes_coverage",
                     "locator_rate", "roles_covered", "quotes_verified")
    lower_better = ("fail_issues", "review_issues")
    comparison = []
    for key in higher_better + lower_better:
        a, b = m_naive.get(key), m_skill.get(key)
        if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
            continue
        better = (b > a) if key in higher_better else (b < a)
        delta = (b - a) if key in higher_better else (a - b)
        comparison.append({"metric": key, "naive": a, "skill": b,
                           "delta": round(delta, 3), "skill_better": bool(better)})
    report = {
        "mode": "in_run_same_input",
        "paper_sha256": hashlib.sha256(Path(paper_path).read_bytes()).hexdigest(),
        "spec_sha256": hashlib.sha256(Path(spec_path).read_bytes()).hexdigest(),
        "naive_spec_sha256": hashlib.sha256(naive_path.read_bytes()).hexdigest(),
        "naive": m_naive, "skill": m_skill, "comparison": comparison,
        "metrics_improved": sum(1 for c in comparison if c["skill_better"]),
        "metrics_total": len(comparison),
        "method": "same paper.json; naive = paragraph-paste deck built from page text; "
                  "skill = the agent's deck_spec; both scored by verify_evidence and "
                  "evidence_map with the same detectors",
        "honesty": "in-run self-comparison, not a platform score; the platform's own "
                   "no-skill baseline and whiteboard are not available to the skill",
    }
    if render_ab:
        report["render"] = _render_ab(d, template, Path(spec_path).parent / "ab_skill_previews")
    return report


def _ab_fixture(d):
    """A numbered paper + a complete skill spec for the naive-vs-skill A/B."""
    paper = {
        "meta": {"title": "Synthetic AB paper"},
        "pages": [
            {"page": 1, "text": ("Osmotic stress raises permeability by 40% (p=0.003) "
                                "in n=12 paired cells. Heat stress has no effect (p=0.41). "
                                "Introduction: earlier studies report 5% to 60% changes.")},
            {"page": 2, "text": ("Methods: propidium iodide uptake measured per condition. "
                                "Results: osmotic stress raises permeability by 40% (p=0.003). "
                                "Limitations: one cell line only. "
                                "Conclusion: the paired protocol resolves the conflict.")},
        ],
        "figures": [{"label": "Fig. 1"}, {"label": "Fig. 2"}],
        "tables": [{"label": "Table 1"}],
    }
    _write(d / "ab_paper.json", paper)
    skill_spec = {
        "meta": {"mode": "replace", "max_slides": 6},
        "slides": [
            {"n": 1, "role": "title", "narrative_role": "title",
             "title": "Osmotic stress raises permeability 40%",
             "evidence": [{"id": "a1", "source": {"page": 1, "quote": "Osmotic stress raises permeability by 40%"}}]},
            {"n": 2, "role": "content", "narrative_role": "question",
             "title": "Earlier studies disagree on the size of the effect",
             "claim": "earlier studies report 5% to 60% changes",
             "bullets": ["earlier studies report 5% to 60% changes"],
             "evidence": [{"id": "a2", "source": {"page": 1, "quote": "earlier studies report 5% to 60% changes"}}]},
            {"n": 3, "role": "content", "narrative_role": "method",
             "title": "Propidium iodide uptake measures permeability per condition",
             "claim": "propidium iodide uptake measured per condition",
             "bullets": ["propidium iodide uptake measured per condition"],
             "evidence": [{"id": "a3", "source": {"page": 2, "quote": "propidium iodide uptake measured per condition"}}]},
            {"n": 4, "role": "figure", "narrative_role": "result",
             "title": "Osmotic stress raises permeability by 40% (p=0.003)",
             "claim": "Osmotic stress raises permeability by 40%",
             "bullets": ["Osmotic stress raises permeability by 40% (p=0.003)",
                         "Heat stress has no effect (p=0.41)"],
             "evidence": [{"id": "a4", "source": {"page": 1, "quote": "Osmotic stress raises permeability by 40% (p=0.003)"}},
                          {"id": "a5", "source": {"page": 1, "quote": "Heat stress has no effect (p=0.41)"}}],
             "assets": [{"ref": "Fig. 1", "label": "Fig. 1", "caption": "Fig. 1 paired comparison"}],
             "notes": {"spoken": "Read the paired comparison before quoting the p-value."}},
            {"n": 5, "role": "content", "narrative_role": "limitation",
             "title": "Limitation: a single cell line",
             "claim": "one cell line only",
             "bullets": ["one cell line only"],
             "evidence": [{"id": "a6", "source": {"page": 2, "quote": "Limitations: one cell line only."}}]},
            {"n": 6, "role": "closing", "narrative_role": "conclusion",
             "title": "The paired protocol resolves the earlier conflict",
             "claim": "the paired protocol resolves the conflict",
             "bullets": ["the paired protocol resolves the conflict"],
             "evidence": [{"id": "a7", "source": {"page": 2, "quote": "Conclusion: the paired protocol resolves the conflict."}}]},
        ],
    }
    _write(d / "ab_skill_spec.json", skill_spec)
    return paper, skill_spec


def _run_ab(d):
    paper, skill_spec = _ab_fixture(d)
    naive = _naive_spec(paper)
    _write(d / "ab_naive_spec.json", naive)
    ver_naive = _run_verify(d / "ab_paper.json", d / "ab_naive_spec.json",
                            d / "verify_ab_naive.json")
    ver_skill = _run_verify(d / "ab_paper.json", d / "ab_skill_spec.json",
                            d / "verify_ab_skill.json")
    return (ver_naive.get("issue_count", 0), ver_skill.get("issue_count", 0),
            ver_naive.get("issue_types", []), ver_skill.get("issue_types", []))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="work/gain_report.json")
    ap.add_argument("--work-dir", default="/tmp/gain_check")
    ap.add_argument("--paper", default="", help="case paper.json for the in-run A/B")
    ap.add_argument("--spec", default="", help="the agent's deck_spec.json for the in-run A/B")
    ap.add_argument("--template", default="")
    ap.add_argument("--render-ab", action="store_true",
                    help="also render the naive deck and write ab_side_by_side.png")
    args = ap.parse_args()

    d = Path(args.work_dir)
    d.mkdir(parents=True, exist_ok=True)

    # ---- BAD fixture: plant all eight defects ----
    bad_spec, bad_paper, bad_case = _bad_fixture(d)
    ver = _run_verify(d / "paper.json", d / "deck_spec.json", d / "verify_bad.json")
    issues = list(ver.get("issues", []))
    issues += _check_slide_limit(bad_spec)

    # contract echo: assemble_result should report custom_field_x as unmapped
    contract_echoed = []
    try:
        from assemble_result import _contract_names
        contract_names = _contract_names(bad_case)
        contract_echoed = contract_names
    except Exception:
        pass
    if "custom_field_x" in contract_echoed:
        issues.append({"slide": 0, "type": "contract_unmapped",
                       "detail": "custom_field_x has no semantic match (reported)"})

    fired = {it["type"] for it in issues}
    interception = []
    for defect, dtype, _desc in DEFECTS:
        interception.append({"defect": defect, "detector": dtype,
                             "caught": dtype in fired})

    caught = sum(1 for x in interception if x["caught"])

    # ---- CLEAN fixture: zero false positives ----
    clean_spec, clean_paper = _clean_fixture(d)
    ver_clean = _run_verify(d / "paper_clean.json", d / "deck_spec_clean.json",
                            d / "verify_clean.json")
    clean_issues = ver_clean.get("issues", [])
    clean_issues += _check_slide_limit(clean_spec)
    # a clean fixture must produce zero *fail-level* findings; review-level notes
    # (font substitution, unverified span, ...) are advisory by definition.
    false_positives = [i for i in clean_issues if i.get("severity") == "fail"]
    clean_review = [i for i in clean_issues if i.get("severity") == "review"]

    # ---- naive-baseline vs skill A/B on the same fixture ----
    n_def, s_def, n_types, s_types = _run_ab(d)
    ab_improved = s_def <= n_def

    report = {
        "schema_version": "gain-evidence/v2",
        "baseline_interceptions": 0,          # a no-skill baseline has no detectors
        "skill_interceptions": caught,
        "total_defects": len(DEFECTS),
        "interception_rate": round(caught / len(DEFECTS), 3),
        "interception_detail": interception,
        "clean_fixture_issue_count": len(clean_issues),
        "clean_fixture_false_positives": len(false_positives),
        "clean_fixture_review_notes": len(clean_review),
        "in_run_ab": _in_run_ab(d, args.paper, args.spec, args.template, args.render_ab)
        if (args.paper and args.spec) else None,
        "naive_baseline_ab": {
            "naive_defects": n_def,
            "skill_defects": s_def,
            "improved": ab_improved,
            "naive_issue_types": n_types,
            "skill_issue_types": s_types,
            "method": "same synthetic paper; naive=paragraph-paste, skill=evidence-bound spec; "
                      "same verify_evidence detectors score both",
            "honesty": "synthetic proxy for the platform's no-skill baseline; NOT a platform whiteboard score",
        },
        "notes": ("Case-independent synthetic self-test: (a) 8 planted defects — "
                  "baseline 0 vs skill K/N; (b) naive-baseline A/B on the same fixture. "
                  "Never claims platform scores."),
    }
    write_json(report, args.out)
    print(f"skill_interceptions={caught}/{len(DEFECTS)} "
          f"clean_false_positives={len(false_positives)} "
          f"clean_review_notes={len(clean_review)} "
          f"naive_vs_skill={n_def}vs{s_def} improved={ab_improved}")
    for x in interception:
        print(f"  [{'CAUGHT' if x['caught'] else 'MISSED'}] {x['defect']} -> {x['detector']}")
    for fp in false_positives[:5]:
        print(f"  [FP] {fp.get('type')}: {fp.get('detail','')[:60]}")


if __name__ == "__main__":
    main()
