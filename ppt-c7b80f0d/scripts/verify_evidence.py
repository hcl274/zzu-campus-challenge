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

from common import read_json, read_text, write_json

_NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")
_REF_WORDS = {"fig", "figure", "table", "p", "page", "pp", "eq", "equation",
              "ref", "slide", "case", "n", "supplement", "s"}
_SCHEMATIC_WORDS = {"schematic", "overview", "workflow", "pipeline", "示意图",
                    "流程图", "技术路线", "总览", "示意"}
# prior-work / baseline attribution markers (T1: 前人工作归属门)
_PRIOR_WORK_MARKERS = ("et al", "baseline", "state-of-the-art", "sota", "prior work",
                       "previously", "先前", "已有", "前人", "现有方法", "已有研究",
                       "研究表明", "基线", "文献", "报道", "reported by", "previous work")
# self-reference cues: a numbered sentence about OUR result is not "unattributed
# prior work" even when it mentions SOTA/baseline ("our model achieves a new SOTA").
_SELF_REF = ("our ", "we ", "this paper", "this work", "this study",
             "本文", "我们", "本工作", "本研究", "本方法", "our model", "our method",
             "our approach", "our framework", "our system", "authors'", "author's",
             "the authors", "the proposed", "our proposed")
# strong causal verbs that a "correlational" claim must not use
_CAUSAL_VERBS = ("导致", "引起", "使得", "造成", "improve", "improves", "increase",
                 "increases", "cause", "causes", "induce", "enhance", "enhances")

DENSITY_MAX_BULLETS = 7
DENSITY_MAX_CHARS = 720  # total visible text per slide (title+claim+bullets)

# fail = 必须修（正确性/可核验性硬伤）；review = 记入 uncertainty 即可（归属/措辞判断，避免 agent 空转）。
_SEVERITY = {
    "unverified_quote": "fail",
    "numeric_unbacked": "fail",
    "numeric_unverified_span": "review",
    "dangling_ref": "fail",
    "ref_unverified": "review",
    "no_evidence": "fail",
    "density": "fail",
    "empty_slide": "fail",
    "empty_claim": "review",
    "schematic_as_data": "fail",
    "slide_limit": "fail",
    "missing_role": "fail",
    "missing_role_edit": "review",
    "narrative_order": "review",
    "figure_coverage": "review",
    "notes_copy_body": "review",
    "prior_work_unattributed": "review",
    "strength_inflated": "review",
    "key_token_lost": "fail",
    "required_content": "fail",
    "requirement_unverified": "review",
}

# Narrative roles a talk needs, and the paper-section / wording signals that make
# a role required for *this* paper. A review article has no "method" section, so
# it is not required there; an empirical paper without a limitation statement is
# not forced to invent one.
_ROLE_SIGNALS = (
    ("question", r"introduction|background|related\s*work|引言|绪论|背景|相关工作|研究问题"),
    ("method", r"\bmethods?\b|materials\s+and\s+methods|experimental\s+(section|design)|"
               r"protocol|方法|材料与方法|实验设计|实验方法"),
    ("result", r"\bresults?\b|findings|实验结果|结果|主要发现"),
    ("limitation", r"limitation|limitations|caveat|边界|局限|限制|不足"),
    ("conclusion", r"conclusions?|summary|discussion|结论|总结|小结|讨论"),
)
_ROLE_ORDER = ("title", "question", "method", "result", "discussion", "limitation",
               "conclusion")


# number + REQUIRED unit/stat/magnitude token: 40%, p=0.003, n=12, 420 nm,
# 3.5 days, 12±3, 2×, 2x, 2-fold, 16K, 340M. The unit is mandatory (bare numbers
# are NOT matched), whitespace is a single space/NBSP (never a line break), and a
# trailing word-boundary keeps "m" from matching "million", "W" from "We",
# "s" from "samples", "min" from "minimum", etc.
_UNIT = (r"%|‰|ppm|ppb|×|x|fold|times|"
         r"nm|μm|µm|mm|cm|km|kg|mg|μg|µg|mol|mM|μM|µM|nM|kHz|MHz|GHz|eV|ms|μs|µs|ns|min|day|hr|hrs|"
         r"K|M|B|k|b|s|m|g|V|W|J|Hz|h|N|°C")
_NUM_UNIT_RE = re.compile(
    r"(?<![A-Za-z0-9])"
    r"(?:(?:p|P|n|N)\s*[<>=≤≥]\s*)?"
    r"\d+(?:[.,]\d+)?"
    r"(?:"
    r"[ \u00A0]?(?:" + _UNIT + r")(?![A-Za-z])"
    r"|±\s*\d+(?:[.,]\d+)?"
    r")"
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


_GENERIC_TITLE = re.compile(
    r"^(?:\d+(?:\.\d+)*\s*)?(?:results?(?:\s*(?:and\s+discussion|continued|cont\.?))?|"
    r"methods?|materials(?:\s+and\s+methods)?|introduction|background|related\s+work|"
    r"overview|summary|conclusions?|discussion|experiments?|approach|"
    r"结果|实验结果|方法|材料与方法|引言|背景|综述|概述|总结|结论|讨论|实验|方法与材料)\s*$",
    re.IGNORECASE)


def _is_generic_title(title):
    """True for a label that asserts nothing ('Results', '3 方法')."""
    if not title:
        return True
    return bool(_GENERIC_TITLE.match(str(title).strip()))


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
    blob = _slide_full_blob(slide).lower()  # units/magnitudes are case-insensitive
    toks = []
    for m in _NUM_UNIT_RE.finditer(blob):
        tok = m.group(0).strip()
        # bare year with a trailing spurious unit letter (e.g. "2009 m" from a
        # line-wrapped "2009\nmillion") — drop; real measurements are never a 4-digit
        # year followed by a single-letter SI unit.
        core = re.search(r"\d+(?:[.,]\d+)?", tok)
        if core and re.fullmatch(r"(19|20)\d{2}", core.group(0)) and re.search(
                r"[A-Za-z]+$", tok):
            continue
        # skip references like "Fig. 2", "Table 1" (unit regex rarely matches these,
        # but a "2" in "Fig. 2" could pair with a following word)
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
def _has_self_ref(text):
    t = str(text).lower()
    return any(m in t for m in _SELF_REF)


def _contains_value(quote_norm, needle):
    """Value must occur as a whole token, not a digit-run substring.

    "9%" must NOT match "19%" (the '9' is preceded by '1'); "1.5m" must not match
    "11.5m". quote_norm is already lowercased + space-stripped.
    """
    q = quote_norm.replace(" ", "")
    m = re.search(re.escape(needle), q)
    if not m:
        return False
    pre = q[m.start() - 1] if m.start() > 0 else ""
    return not pre.isdigit()


def _extract_key_tokens(text):
    """Fig/Table/Eq labels + number-with-unit tokens that a starting deck must keep."""
    toks = set()
    for m in re.finditer(r"(?i)\b(?:fig(?:ure)?\.?\s*\d+[a-z]?|table\.?\s*\d+|eq\.?\s*\d+)\b", text):
        toks.add(re.sub(r"\s+", "", m.group(0)).lower())
    blob = text.lower()
    for m in _NUM_UNIT_RE.finditer(blob):
        toks.add(m.group(0).strip())
    return toks


def _deck_text(pptx_path):
    """All visible text in a PPTX (stdlib zipfile+XML, no python-pptx needed)."""
    import zipfile
    parts = []
    try:
        with zipfile.ZipFile(pptx_path) as z:
            for name in z.namelist():
                if name.startswith("ppt/slides/slide") and name.endswith(".xml"):
                    xml = z.read(name).decode("utf-8", "ignore")
                    parts += re.findall(r"<a:t>([^<]*)</a:t>", xml)
    except Exception:
        return ""
    return " ".join(parts)


def _deck_spec_blob(spec):
    parts = []
    for s in spec.get("slides", []):
        parts.append(s.get("title", ""))
        parts.append(s.get("claim", ""))
        parts += [b.get("text", b) if isinstance(b, dict) else str(b)
                  for b in (s.get("bullets") or [])]
        parts.append(_notes_text(s.get("notes")))
        t = s.get("table") or {}
        parts += list(t.get("headers") or [])
        for row in t.get("rows") or []:
            parts += [str(c) for c in row]
    return _norm(" ".join(filter(None, parts)))


# --------------------------------------------------------------------------- #
# Narrative coverage: which story roles the paper requires, and which the deck has
# --------------------------------------------------------------------------- #
def _paper_text_blob(paper):
    return _norm(" ".join(p.get("text", "") for p in paper.get("pages", [])))


def _section_role(section):
    """Map a paper section name ('3.2 Results', 'Materials and Methods') to a role."""
    s = _norm(section)
    if not s:
        return None
    for role, pattern in _ROLE_SIGNALS:
        if re.search(pattern, s):
            # 'discussion' is a signal for conclusion; keep the more specific one
            if role == "conclusion" and re.search(r"discussion|讨论", s) and \
                    not re.search(r"conclusion|summary|结论|总结|小结", s):
                return "discussion"
            return role
    return None


def _required_roles(paper):
    """Roles this paper makes necessary: title always, plus every role whose
    wording actually occurs in the paper text."""
    blob = _paper_text_blob(paper)
    required = ["title"]
    for role, pattern in _ROLE_SIGNALS:
        if re.search(pattern, blob):
            required.append(role)
    # a paper that never says "result" still needs one evidence page
    if "result" not in required and len(paper.get("pages", [])) >= 2:
        required.append("result")
    return required


def _slide_role(slide):
    """Best available narrative role for one slide, with the evidence used."""
    explicit = slide.get("narrative_role")
    if explicit:
        return str(explicit).lower(), "narrative_role"
    sections = []
    for e in slide.get("evidence") or []:
        src = e.get("source") or {}
        if src.get("section"):
            sections.append(src["section"])
    for sec in sections:
        role = _section_role(sec)
        if role:
            return role, f"section:{sec}"
    blob = _norm(_slide_body_text(slide))
    for role, pattern in _ROLE_SIGNALS:
        if re.search(pattern, blob):
            return role, "title/claim wording"
    if slide.get("role") == "title":
        return "title", "role=title"
    return None, "unclassified"


def _narrative_coverage(spec, paper):
    slides = spec.get("slides", [])
    present, basis = [], []
    for i, s in enumerate(slides):
        role, why = _slide_role(s)
        basis.append({"slide": s.get("n") or i + 1, "role": role,
                      "deck_role": s.get("role"), "basis": why,
                      "title": (s.get("title") or "")[:80]})
        if role and role not in present:
            present.append(role)
    required = _required_roles(paper)
    missing = [r for r in required if r not in present]
    # order check: first occurrence of each role must follow the canonical order
    first = {}
    for row in basis:
        if row["role"] and row["role"] not in first:
            first[row["role"]] = row["slide"]
    order_rows = [r for r in _ROLE_ORDER if r in first]
    out_of_order = []
    for a, b in zip(order_rows, order_rows[1:]):
        if first[a] > first[b]:
            out_of_order.append(f"{a}(p{first[a]}) after {b}(p{first[b]})")
    # declared omissions keep the thread honest instead of silently dropping a section
    declared = []
    meta_narr = (spec.get("meta") or {}).get("narrative") or {}
    for item in meta_narr.get("omitted_sections") or []:
        if isinstance(item, dict):
            declared.append({"section": item.get("section"),
                             "reason": item.get("reason", "")})
        else:
            declared.append({"section": str(item), "reason": ""})
    section_rows = []
    for sec in paper.get("sections") or []:
        name = sec.get("heading") or sec.get("title") or sec.get("name") or ""
        if not name:
            continue
        role = _section_role(name)
        covered = [r["slide"] for r in basis if r["role"] == role]
        section_rows.append({"section": name, "role": role,
                             "covered_by_slides": covered,
                             "status": "covered" if covered else
                             ("declared_omitted" if any(
                                 d["section"] and str(d["section"]).lower() in str(name).lower()
                                 for d in declared) else "omitted")})
    return {
        "required_roles": required,
        "present_roles": present,
        "missing_roles": missing,
        "role_basis": basis,
        "out_of_order": out_of_order,
        "declared_omissions": declared,
        "section_coverage": section_rows,
    }


def _ref_in_page_text(label, pages, idx):
    """A figure/table label may be absent from the extracted inventory but still
    printed on the cited page ('Fig. 1. ...'). Text presence is weaker evidence
    than an inventory hit, so the caller records it as text-verified."""
    lab = _norm(label)
    if not lab:
        return False
    variants = {lab, lab.replace(" ", "")}
    for pg in pages:
        text = idx.get(pg)
        if not text:
            continue
        norm_text = text.replace(" ", "")
        if any(v in text or v.replace(" ", "") in norm_text for v in variants):
            return True
    return False


def _cited_pages(slide):
    pages = set()
    for e in slide.get("evidence") or []:
        pg = (e.get("source") or {}).get("page")
        if isinstance(pg, int):
            pages.update({pg, pg - 1, pg + 1})
    return sorted(p for p in pages if p > 0)



_STOP = {"the", "a", "an", "of", "and", "or", "in", "on", "for", "to", "with",
         "should", "must", "require", "requirement", "need", "ensure", "include",
         "provide", "present", "using", "each", "every", "any", "all", "as", "is",
         "are", "be", "this", "that", "your", "you", "we", "our", "it", "its",
         "they", "their", "will", "have", "has", "also", "at", "by", "from"}
_CJK_STOP = {"论文", "研究", "学术", "演讲", "汇报", "幻灯片", "生成", "制作", "转换", "分析",
             "提取", "包含", "提供", "使用", "需要", "要求", "确保", "应当", "内容", "信息",
             "结果", "方法", "结论", "背景", "限制", "一个", "进行", "以及", "或者", "可以",
             "应该", "必须", "所有", "每个", "这些", "那些", "根据", "通过", "对于", "关于",
             "我们", "本文", "本工作"}
_INSTRUCTION_STOP = {
    # words that describe the *task* rather than the science: matching them
    # would "verify" a requirement with an unrelated sentence.
    "slide", "slides", "page", "pages", "deck", "paper", "talk", "audience",
    "source", "sources", "verifiable", "deliver", "delivered", "deliverable",
    "provide", "include", "contain", "carry", "state", "report", "render",
    "template", "file", "files", "output", "result", "results", "content",
    "presentation", "speaker", "notes", "minutes", "minute", "max", "limit",
    "幻灯片", "页面", "论文", "汇报", "讲稿", "备注", "模板", "文件", "输出",
    "内容", "来源", "提供", "包含", "陈述", "渲染", "听众", "分钟", "上限",
}
_MUST_RE = re.compile(r"必须|要求|需要|确保|应当|should|must|require|need to|ensure", re.I)



def _task_requirements(task_path, case_path):
    """Concrete must-requirements from task.md + case.json, each with a keyword."""
    reqs = []
    # duration budget (case.json)
    if case_path and Path(case_path).exists():
        case = read_json(case_path)
        dur = case.get("duration_min") or case.get("durationMinutes") or case.get("duration")
        if isinstance(dur, (int, float)) and dur > 0:
            reqs.append({"text": f"总时长≈{dur} min", "kind": "duration", "dur": dur})
        lim = case.get("max_slides") or case.get("slide_limit") or case.get("maxSlides")
        if isinstance(lim, int) and lim > 0:
            reqs.append({"text": f"页数≤{lim}", "kind": "slide_count", "max": lim})
    # explicit must-sentences in task.md -> representative content keywords
    text = ""
    if task_path and Path(task_path).exists():
        text = read_text(task_path)
    for sent in re.split(r"[。；\n.?!]", text):
        sent = sent.strip()
        if len(sent) < 8 or not _MUST_RE.search(sent):
            continue
        words = re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z]{3,}", sent)
        words = [w for w in words
                 if w.lower() not in _STOP and w.lower() not in _INSTRUCTION_STOP
                 and w not in _CJK_STOP]
        # keep the science words only; several candidates reduce false misses
        if words:
            reqs.append({"text": sent[:80], "kind": "keyword",
                         "keywords": words[:4], "kw": words[0]})
    return reqs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", default="work/verify_report.json")
    ap.add_argument("--starting-deck", default="")  # edit case: key tokens must be preserved
    ap.add_argument("--task", default="")           # task.md: explicit must-requirements
    ap.add_argument("--case", default="")           # case.json: audience/duration/pages
    args = ap.parse_args()

    paper = read_json(args.paper)
    spec = read_json(args.spec)
    idx = _page_index(paper)
    fig_labels = _fig_labels(paper)

    issues = []
    verified = 0
    text_verified_refs = []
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

            # dangling figure/table/equation references. An empty inventory (the
            # pdftotext fallback cannot localize figures) is *not* proof of a
            # dangling reference, so the label is also looked up in the page text.
            for k in ("figure", "table", "equation"):
                lab = src.get(k)
                if not lab or _norm_label(lab) in fig_labels:
                    continue
                if _ref_in_page_text(lab, _cited_pages(s), idx):
                    text_verified_refs.append({"slide": n, "ref": lab})
                    continue
                if not fig_labels:
                    issues.append({"slide": n, "type": "ref_unverified",
                                   "detail": f"{k}={lab} (paper index has no "
                                             f"figure/table inventory)"})
                else:
                    issues.append({"slide": n, "type": "dangling_ref",
                                   "detail": f"{k}={lab}"})

            # block anchor existence
            if src.get("anchor"):
                if _check_anchor(src["anchor"], paper) is False:
                    issues.append({"slide": n, "type": "dangling_ref",
                                   "detail": f"anchor={src['anchor']}"})

        # numeric_unbacked gate: number+unit tokens (title/claim/bullets/table/caption)
        # must appear in a same-slide quote (unit preserved). Both sides lowercased;
        # whole-token match so "9%" does not pass via "19%".
        # A token that is absent from the quoted span but *is* printed on a cited
        # page is a weaker finding (the number is real, the quote span is too
        # narrow) -> review, not a correctness failure.
        quote_blob_norm = [re.sub(r",", ".", q) for q in quote_blob]
        for tok in _num_unit_tokens(s):
            needle = re.sub(r",", ".", tok).replace(" ", "").lower()
            if any(_contains_value(q, needle) for q in quote_blob_norm):
                continue
            on_page = any(_contains_value(_norm(idx.get(pg, "")), needle)
                          for pg in _cited_pages(s) if pg in idx)
            issues.append({"slide": n,
                           "type": "numeric_unverified_span" if on_page
                           else "numeric_unbacked",
                           "detail": tok + (" (present on cited page, outside quote)"
                                            if on_page else "")})

        # prior-work attribution gate (T1): a numbered claim that reads as prior
        # work / baseline but is marked this_paper (or unmarked). Self-referential
        # sentences ("our model achieves a new SOTA") are the paper's own result.
        for b in (s.get("bullets") or []):
            btext = b.get("text", b) if isinstance(b, dict) else str(b)
            attrib = (b.get("attribution") if isinstance(b, dict) else None) or "this_paper"
            if (_has_prior_work_marker(btext) and _NUM_UNIT_RE.search(btext)
                    and attrib != "prior_work" and not _has_self_ref(btext)):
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

        # page-structure gates: a page must carry something, and a content page
        # must carry one assertion - either an explicit `claim` or a conclusion
        # style title. A generic label ("Results", "方法") with no claim is the
        # classic "paragraph dump" page.
        if not any([s.get("title"), s.get("claim"), s.get("bullets"),
                    s.get("assets"), s.get("table")]):
            issues.append({"slide": n, "type": "empty_slide",
                           "detail": "no title/claim/bullets/asset/table"})
        elif (not s.get("claim") and s.get("role") in ("content", "figure", "table",
                                                       "two_column")
              and _is_generic_title(s.get("title"))):
            issues.append({"slide": n, "type": "empty_claim",
                           "detail": f"generic title, no claim: {(s.get('title') or '')[:50]}"})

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

    # ---- narrative-coverage gate: the paper's own spine must be paginated.
    # "Main line present" is a rubric item, so it is checked structurally rather
    # than left to the agent's judgement: every role the paper makes necessary
    # needs at least one slide, in a speakable order.
    narrative = _narrative_coverage(spec, paper)
    # In edit mode the starting deck may already carry a role the spec does not
    # restate (e.g. a preserved method page). A role that the *starting deck*
    # never had either is a content gap -> fail; a role the original did have but
    # the new spec dropped is a real loss -> fail; only a role absent from both
    # sides of an edit is advisory, because the task may be a partial edit.
    start_text = ""
    if args.starting_deck and Path(args.starting_deck).exists():
        start_text = _deck_text(args.starting_deck)
    start_blob = _norm(start_text)
    for role in narrative["missing_roles"]:
        if args.starting_deck:
            pattern = dict((r, p) for r, p in _ROLE_SIGNALS).get(role, "")
            if pattern and not re.search(pattern, start_blob):
                issues.append({"slide": 0, "type": "missing_role_edit",
                               "detail": f"role '{role}' absent from both the spec and the "
                                         f"starting deck (edit task may be partial)"})
                continue
        issues.append({"slide": 0, "type": "missing_role",
                       "detail": f"required narrative role '{role}' has no slide"})
    if narrative["out_of_order"]:
        issues.append({"slide": 0, "type": "narrative_order",
                       "detail": "; ".join(narrative["out_of_order"][:3])})
    paper_figs = len(paper.get("figures") or [])
    paper_tabs = len(paper.get("tables") or [])
    used_refs = {r.get("ref") for r in text_verified_refs}
    used_refs |= {a.get("ref") for s in spec.get("slides", []) for a in (s.get("assets") or [])}
    used_refs |= {(e.get("source") or {}).get("figure")
                  for s in spec.get("slides", []) for e in (s.get("evidence") or [])}
    used_refs |= {(e.get("source") or {}).get("table")
                  for s in spec.get("slides", []) for e in (s.get("evidence") or [])}
    if paper_figs and not any(r for r in used_refs if r):
        issues.append({"slide": 0, "type": "figure_coverage",
                       "detail": f"paper has {paper_figs} figure(s); no slide cites one"})

    # ---- edit-case key-token preservation: the starting deck's figure/table/eq
    # labels and number+unit tokens must survive into the final spec (no data loss).
    if args.starting_deck and Path(args.starting_deck).exists():
        start_text = _deck_text(args.starting_deck)
        start_toks = _extract_key_tokens(start_text)
        spec_blob = _deck_spec_blob(spec).replace(" ", "").replace(".", "")
        lost = []
        for t in start_toks:
            tn = t.replace(" ", "").replace(".", "")
            core = re.search(r"\d+(?:[.,]\d+)?", tn)
            if core:
                if core.group(0).replace(",", ".") not in spec_blob.replace(",", "."):
                    lost.append(t)
            elif tn not in spec_blob:
                lost.append(t)
        for t in sorted(lost)[:12]:
            issues.append({"slide": 0, "type": "key_token_lost",
                           "detail": f"starting-deck token lost: {t}"})

    # ---- required-content gate: explicit task/case requirements must be met.
    # Numeric requirements (duration, slide count) are checkable; a free-text
    # "must mention X" sentence is only checkable by keyword, which is not proof
    # of absence - so a miss is reported for review instead of failing the run.
    spec_blob_all = _norm(" ".join(
        _slide_full_blob(s) + " " + _notes_text(s.get("notes"))
        for s in spec.get("slides", [])))
    for req in _task_requirements(args.task, args.case):
        if req.get("kind") == "duration":
            total = sum(int(s.get("duration_sec") or 0) for s in spec.get("slides", []))
            if total and abs(total / 60 - req["dur"]) / req["dur"] > 0.25:
                issues.append({"slide": 0, "type": "required_content",
                               "detail": f"总时长 {total/60:.0f}min vs 要求≈{req['dur']}min"})
        elif req.get("kind") == "slide_count":
            if req.get("max") and n_slides > req["max"]:
                issues.append({"slide": 0, "type": "required_content",
                               "detail": f"{n_slides} slides vs task max {req['max']}"})
        else:
            kws = [k for k in (req.get("keywords") or []) if k]
            if not any(k.lower() in spec_blob_all for k in kws):
                issues.append({"slide": 0, "type": "requirement_unverified",
                               "detail": f"task sentence not matched by keyword: "
                                         f"{req['text'][:60]}"})

    # dedupe identical findings (same type+slide+detail) before severity tagging
    seen = set()
    uniq = []
    for it in issues:
        k = (it.get("type"), it.get("slide"), it.get("detail"))
        if k in seen:
            continue
        seen.add(k)
        uniq.append(it)
    issues = uniq

    # tag severity so the agent fixes fail-level and notes review-level
    for it in issues:
        it["severity"] = _SEVERITY.get(it["type"], "fail")

    # one pass/fail row per gate family: the "which checks ran" record the
    # rubric asks for, readable without parsing the issue list.
    _GATES = (
        ("verbatim_quotes", "引文逐字可核", {"unverified_quote"}),
        ("numbers_backed", "数字+单位有据", {"numeric_unbacked", "numeric_unverified_span"}),
        ("refs_resolve", "图表引用可解析", {"dangling_ref", "ref_unverified"}),
        ("evidence_per_page", "每页有证据", {"no_evidence"}),
        ("density", "单页密度", {"density", "empty_slide", "empty_claim"}),
        ("figure_semantics", "示意图不当数据", {"schematic_as_data"}),
        ("notes", "讲稿不复制正文", {"notes_copy_body"}),
        ("attribution", "前人工作归属/强度", {"prior_work_unattributed", "strength_inflated"}),
        ("slide_limit", "页数/时长预算", {"slide_limit", "required_content"}),
        ("narrative", "主线角色齐全", {"missing_role", "narrative_order", "figure_coverage"}),
        ("task_requirements", "题面要求", {"requirement_unverified"}),
        ("edit_preservation", "起始稿关键 token 保全", {"key_token_lost"}),
    )
    gates = []
    for gid, label, types in _GATES:
        hits = [i for i in issues if i.get("type") in types]
        fails = [i for i in hits if i.get("severity") == "fail"]
        if fails:
            gates.append({"gate": gid, "label": label, "status": "fail",
                          "detail": "; ".join(str(i.get("detail"))[:60] for i in fails[:2])})
        elif hits:
            gates.append({"gate": gid, "label": label, "status": "review",
                          "detail": "; ".join(str(i.get("detail"))[:60] for i in hits[:2])})
        else:
            gates.append({"gate": gid, "label": label, "status": "pass", "detail": ""})

    report = {
        "verified_quotes": verified,
        "issue_count": len(issues),
        "fail_count": sum(1 for i in issues if i.get("severity") == "fail"),
        "review_count": sum(1 for i in issues if i.get("severity") == "review"),
        "issues": issues,
        "issue_types": sorted({i["type"] for i in issues}),
        "gates": gates,
        "narrative_coverage": narrative,
        "refs_text_verified": text_verified_refs,
        "refs_unverified": not bool(fig_labels) and bool(
            [r for r in text_verified_refs]),
        "task_requirements": _task_requirements(args.task, args.case),
    }

    write_json(report, args.out)
    print(f"verified_quotes={verified} issues={len(issues)}")
    for it in issues:
        print(f"  [{it['type']}] slide {it['slide']}: {it['detail'][:80]}")


if __name__ == "__main__":
    main()
