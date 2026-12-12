#!/usr/bin/env python3
"""Verify that every claim in deck_spec is backed by the paper text.

Two deterministic gates, both read-only and honest:

1. verbatim quotes — every evidence `source.quote` must occur (after whitespace
   normalization) in the paper text of the cited page (or its neighbours, since
   pdftotext page breaks can split a sentence).
2. numeric_unbacked — a number stated on a slide (title/claim/bullets) must be
   present in at least one evidence quote on the *same* slide. Numbers that are
   figure/table/page references or years are ignored.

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
# tokens that legitimately reference the paper's own structure, not a data claim
_REF_WORDS = {"fig", "figure", "table", "p", "page", "pp", "eq", "equation",
              "ref", "slide", "case", "n", "supplement", "s"}


def _norm(s):
    s = str(s).lower()
    s = re.sub(r"-\s+", "", s)  # dehyphenate "posi-\ntive" -> "positive"
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def _page_index(paper):
    """page number -> normalized full text."""
    idx = {}
    for p in paper.get("pages", []):
        idx[p.get("page")] = _norm(p.get("text", ""))
    # also a global blob for fallback searching
    return idx


def _check_quote(quote, page, idx):
    q = _norm(quote)
    if not q:
        return None  # no quote to check
    for pg in (page, page - 1, page + 1):
        if pg in idx and q in idx[pg]:
            return True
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
        # skip numbers embedded in identifiers: "COVID-19", "Eq.3", "N=12"
        before = blob[start - 1] if start > 0 else ""
        after = blob[end] if end < len(blob) else ""
        if (('a' <= before.lower() <= 'z') or before == '-') or \
           (('a' <= after.lower() <= 'z') or after == '-'):
            continue
        tok = m.group(0)
        # skip years
        if re.fullmatch(r"(19|20)\d{2}", tok):
            continue
        # skip figure/table/page/eq refs: look at the preceding word
        pre = blob[:m.start()].rsplit()[-1].rstrip(".,;:()[]") if blob[:m.start()].strip() else ""
        if pre.lower() in _REF_WORDS:
            continue
        out.add(tok)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", default="work/verify_report.json")
    args = ap.parse_args()

    paper = read_json(args.paper)
    spec = read_json(args.spec)
    idx = _page_index(paper)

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

        # numeric_unbacked gate
        for num in sorted(_slide_numbers(s)):
            needle = re.sub(r",", ".", num)  # "6,000" -> "6.000" for matching
            backed = any(needle in q for q in quote_blob)
            if not backed:
                issues.append({"slide": n, "type": "numeric_unbacked",
                               "detail": num})

    report = {
        "verified_quotes": verified,
        "issue_count": len(issues),
        "issues": issues,
    }
    write_json(report, args.out)
    print(f"verified_quotes={verified} issues={len(issues)}")
    for it in issues:
        print(f"  [{it['type']}] slide {it['slide']}: {it['detail'][:80]}")


if __name__ == "__main__":
    main()
