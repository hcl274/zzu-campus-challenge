#!/usr/bin/env python3
"""Deterministic evidence gates for a deck_spec against the paper text.

Seven read-only, honest gates. Every finding carries a stable `type` so the
gain_check A/B self-test can count "detectors that fired":

1. unverified_quote   — a `source.quote` must occur verbatim (dehyphenated) in the
                        cited page (or its neighbours).
2. numeric_unbacked   — a number stated on the slide must appear in a same-slide quote.
3. dangling_ref       — `source.figure/table/equation` must exist in paper.json.
4. no_evidence        — a slide with a claim/bullets must carry at least one evidence.
5. density            — slide exceeds bullet-count / total-char density ceilings.
6. schematic_as_data  — a slide that states a quantitative result while its only asset
                        is a schematic/overview figure (示意图被当实验数据).
7. notes_copy_body    — speaker notes that near-duplicate the on-slide body text.

Block anchors (`source.anchor` = "p05-b012") and figure-label variants
(Fig. 2 / Figure 2 / Fig 2b / S1 / 图2 / 表1) are normalized before matching.

Usage:
    python3 scripts/verify_evidence.py --paper work/paper.json \
        --spec work/deck_spec.json --out work/verify_report.json
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from common import read_json, write_json

_NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")
_REF_WORDS = {"fig", "figure", "table", "p", "page", "pp", "eq", "equation",
              "ref", "slide", "case", "n", "supplement", "s"}
_SCHEMATIC_WORDS = {"schematic", "overview", "workflow", "pipeline", "示意图",
                    "流程图", "技术路线", "总览", "示意"}
# prior-work / baseline attribution markers (T1: 前人工作归属门)
_PRIOR_WORK_MARKERS = ("et al", "baseline", "state-of-the-art", "sota", "prior work",
                       "先前", "已有", "前人", "现有方法", "已有研究", "研究表明", "基线",
                       "文献", "报道", "reported", "proposed by", "compared with")
# strong causal verbs that a "correlational" claim must not use
_CAUSAL_VERBS = ("导致", "引起", "使得", "造成", "improve", "improves", "increase",
                 "increases", "cause", "causes", "induce", "enhance", "enhances")

DENSITY_MAX_BULLETS = 7
DENSITY_MAX_CHARS = 720  # total visible text per slide (title+claim+bullets)
# number + unit/stat token: 40%, p=0.003, n=12, 12±3, 420 nm, 2-fold, 0.5 ms
_NUM_UNIT_RE = re.compile(
    r"(?<![A-Za-z0-9])"
    r"(?:p\s*[<>=≤≥]\s*)?\d+(?:[.,]\d+)?(?:±\d+(?:[.,]\d+)?)?"
    r"(?:\s*(?:%|‰|ppm|ppb|s|ms|us|μs|ns|h|min|day|nm|μm|mm|cm|m|km|kg|g|mg|"
    r"μg|mol|mM|μM|nM|°C|K|Hz|kHz|MHz|GHz|V|mV|W|J|eV|fold|x|times|×|±))?"
    r"(?!\d)")


def _norm(s):
    s = str(s).lower()
    s = re.sub(r"-\s+", "", s)  # dehyphenate "posi-\ntive" -> "positive"
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def _page_index(paper):
    idx = {}
    for p in paper.get("pages", []):
        idx[p.get("page")] = _norm(p.get("text", ""))
    return idx


def _fig_labels(paper):
    """normalized figure/table/equation label -> original label."""
    out = {}
    for key in ("figures", "tables", "equations"):
        for f in paper.get(key, []):
            lab = f.get("label") or f.get("number") or f.get("id")
            if not lab:
                continue
            out[_norm_label(lab)] = lab
    return out


def _norm_label(lab):
    """Fig. 2b -> fig2b ; Figure 2 -> fig2 ; S1 -> s1 ; 图2 -> fig2 ; 表1 -> tab1."""
    s = str(lab).lower().strip()
    s = re.sub(r"\s+", "", s)
    s = s.replace(".", "")
    if s.startswith("fig") or s.startswith("图"):
        return "fig" + s.lstrip("fig图")
    if s.startswith("tab") or s.startswith("table") or s.startswith("表"):
        return "tab" + re.sub(r"^(tab|table|表)", "", s)
    if s.startswith("eq") or s.startswith("equation") or s.startswith("公式"):
        return "eq" + re.sub(r"^(eq|equation|公式)", "", s)
    return s


def _check_quote(quote, page, idx):
    q = _norm(quote)
    if not q:
        return None
    for pg in (page, page - 1, page + 1):
        if pg in idx and q in idx[pg]:
            return True
    return False


def _check_anchor(anchor, paper):
    """'p05-b012' -> page 5 block 12; return True if the block exists."""
    if not anchor:
        return None
    m = re.match(r"p(\d+)-b(\d+)", str(anchor).lower())
    if not m:
        return None
    pg, blk = int(m.group(1)), int(m.group(2))
    for p in paper.get("pages", []):
        if p.get("page") == pg:
            blocks = p.get("blocks") or []
            if blocks:
                for b in blocks:
                    bm = re.match(r"p(\d+)-b(\d+)", str(b.get("id", "")).lower())
                    if bm and int(bm.group(1)) == pg and int(bm.group(2)) == blk:
                        return True
                return False
            return True  # no block segmentation: page-level anchor counts as present
    return False


def _slide_numbers(slide):
    blob = " ".join(filter(None, [
        slide.get("title", ""), slide.get("claim", ""),
        *[b.get("text", b) if isinstance(b, dict) else str(b)
          for b in slide.get("bullets", [])],
    ]))
    out = set()
    for m in _NUM_RE.finditer(blob):
        start, end = m.start(), m.end()
        before = blob[start - 1] if start > 0 else ""
        after = blob[end] if end < len(blob) else ""
        if (('a' <= before.lower() <= 'z') or before == '-') or \
           (('a' <= after.lower() <= 'z') or after == '-'):
            continue
        tok = m.group(0)
        if re.fullmatch(r"(19|20)\d{2}", tok):
            continue
        pre = blob[:start].rsplit()[-1].rstrip(".,;:()[]") if blob[:start].strip() else ""
        if pre.lower() in _REF_WORDS:
            continue
        out.add(tok)
    return out


def _notes_text(notes):
    if isinstance(notes, str):
        return notes
    if isinstance(notes, dict):
        return " ".join(filter(None, [
            notes.get("spoken", ""), notes.get("transition", "")]))
    return ""


def _slide_body_text(slide):
    parts = [slide.get("title", ""), slide.get("claim", "")]
    parts += [b.get("text", b) if isinstance(b, dict) else str(b)
              for b in slide.get("bullets", [])]
    return " ".join(parts)


def _slide_full_blob(slide):
    """All visible slide text: body + table cells + asset captions."""
    parts = [_slide_body_text(slide)]
    t = slide.get("table") or {}
    parts += list(t.get("headers") or [])
    for row in t.get("rows") or []:
        parts += [str(c) for c in row]
    parts += [a.get("caption", "") for a in (slide.get("assets") or [])]
    return " ".join(filter(None, parts))


def _num_unit_tokens(slide):
    """Number+unit/stat tokens (e.g. 40%, p=0.003, n=12, 420 nm) from the slide."""
    blob = _slide_full_blob(slide)
    toks = []
    for m in _NUM_UNIT_RE.finditer(blob):
        tok = m.group(0).strip()
        # drop bare years
        core = re.search(r"\d+(?:[.,]\d+)?", tok)
        if core and re.fullmatch(r"(19|20)\d{2}", core.group(0)) and not re.search(
                r"[%‰±×x°CKSsHhVWJnmμ]", tok):
            continue
        # skip page/figure/table references like "Fig. 2", "Table 1", "n=12" style refs
        pre = blob[:m.start()].rstrip()
        if pre:
            w = pre.rsplit()[-1].rstrip(".,;:()[]").lower()
            if w in _REF_WORDS:
                continue
        toks.append(tok)
    return toks


def _has_prior_work_marker(text):
    t = str(text).lower()
    return any(m in t for m in _PRIOR_WORK_MARKERS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", default="work/verify_report.json")
    args = ap.parse_args()

    paper = read_json(args.paper)
    spec = read_json(args.spec)
    idx = _page_index(paper)
    fig_labels = _fig_labels(paper)

    issues = []
    verified = 0
    for s in spec.get("slides", []):
        n = s.get("n")
        quote_blob = []
        for e in s.get("evidence", []):
            src = e.get("source", {}) or {}
            q = src.get("quote")
            pg = src.get("page")
            if q:
                ok = _check_quote(q, pg, idx)
                if ok:
                    verified += 1
                else:
                    issues.append({"slide": n, "type": "unverified_quote",
                                   "detail": q[:80]})
            if q:
                quote_blob.append(_norm(q))

            # dangling figure/table/equation references
            for k in ("figure", "table", "equation"):
                lab = src.get(k)
                if lab and _norm_label(lab) not in fig_labels:
                    issues.append({"slide": n, "type": "dangling_ref",
                                   "detail": f"{k}={lab}"})

            # block anchor existence
            if src.get("anchor"):
                if _check_anchor(src["anchor"], paper) is False:
                    issues.append({"slide": n, "type": "dangling_ref",
                                   "detail": f"anchor={src['anchor']}"})

        # numeric_unbacked gate: number+unit tokens (title/claim/bullets/table/caption)
        # must appear in a same-slide quote (unit preserved).
        quote_blob_norm = [re.sub(r",", ".", q) for q in quote_blob]
        for tok in _num_unit_tokens(s):
            needle = re.sub(r",", ".", tok).replace(" ", "")
            if not any(needle in q.replace(" ", "") for q in quote_blob_norm):
                issues.append({"slide": n, "type": "numeric_unbacked",
                               "detail": tok})

        # prior-work attribution gate (T1): a numbered claim that reads as prior
        # work / baseline but is marked this_paper (or unmarked).
        for b in (s.get("bullets") or []):
            btext = b.get("text", b) if isinstance(b, dict) else str(b)
            attrib = (b.get("attribution") if isinstance(b, dict) else None) or "this_paper"
            if (_has_prior_work_marker(btext) and _NUM_RE.search(btext)
                    and attrib != "prior_work"):
                issues.append({"slide": n, "type": "prior_work_unattributed",
                               "detail": btext[:70]})

        # strength-inflation gate: correlational evidence must not use causal verbs.
        for e in (s.get("evidence") or []):
            if e.get("strength") == "correlational":
                claim_txt = (s.get("title", "") + " " + s.get("claim", "")).lower()
                hit = next((v for v in _CAUSAL_VERBS if v in claim_txt), None)
                if hit:
                    issues.append({"slide": n, "type": "strength_inflated",
                                   "detail": f"correlational claim uses causal verb '{hit}'"})

        # no-evidence page
        has_content = s.get("claim") or s.get("bullets") or s.get("title")
        has_evidence = bool(s.get("evidence"))
        has_assets = bool(s.get("assets"))
        if has_content and not has_evidence and not has_assets:
            issues.append({"slide": n, "type": "no_evidence",
                           "detail": (s.get("title") or "")[:60]})

        # density ceilings
        nb = len(s.get("bullets") or [])
        chars = len(_slide_body_text(s))
        if nb > DENSITY_MAX_BULLETS or chars > DENSITY_MAX_CHARS:
            issues.append({"slide": n, "type": "density",
                           "detail": f"{nb} bullets, {chars} chars"})

        # schematic-as-data heuristic
        numbers = _slide_numbers(s)
        assets = s.get("assets") or []
        if numbers and assets and not s.get("table"):
            schematic = any(
                any(w in str(a.get("caption", "")).lower() for w in _SCHEMATIC_WORDS)
                for a in assets
            )
            data_fig = any(not any(w in str(a.get("caption", "")).lower()
                                   for w in _SCHEMATIC_WORDS) for a in assets)
            if schematic and not data_fig:
                issues.append({"slide": n, "type": "schematic_as_data",
                               "detail": "numeric claim on schematic-only slide"})

        # notes copy body
        body = _norm(_slide_body_text(s))
        notes = _norm(_notes_text(s.get("notes")))
        if notes and len(notes) >= 24:
            overlap = notes[:60]
            if overlap in body or body[:60] in notes:
                issues.append({"slide": n, "type": "notes_copy_body",
                               "detail": notes[:60]})

    # slide-limit gate (production): deck must not exceed the audience/time budget.
    max_slides = (spec.get("meta") or {}).get("max_slides")
    n_slides = len(spec.get("slides", []))
    if max_slides and n_slides > max_slides:
        issues.append({"slide": 0, "type": "slide_limit",
                       "detail": f"{n_slides} slides vs max {max_slides}"})

    report = {
        "verified_quotes": verified,
        "issue_count": len(issues),
        "issues": issues,
        "issue_types": sorted({i["type"] for i in issues}),
    }
    write_json(report, args.out)
    print(f"verified_quotes={verified} issues={len(issues)}")
    for it in issues:
        print(f"  [{it['type']}] slide {it['slide']}: {it['detail'][:80]}")


if __name__ == "__main__":
    main()
