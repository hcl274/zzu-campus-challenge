"""Deterministic autopilot: extract a complete talk plan from the material
without model input.

The plan is a safe seed the harness model edits (every judgment field is
flagged in ``human_confirm``); it also builds a full deliverable when the
model produces nothing. Quotes are verbatim sentences from the material, so
material-truth gates pass by construction; judgment fields use conservative
defaults and are never presented as model-quality work.
"""
from __future__ import annotations

import json
import os
import re

from . import caseio
from .material import load_material_texts

MAX_CLAIM = 40      # CJK chars kept for an autopilot claim (first clause)
MAX_BULLET = 26     # CJK chars kept for an autopilot bullet
NUM_RE = re.compile(r"(?<![A-Za-z0-9/×·.])(<|>|≤|≥|~|≈)?\s*(\d{1,6}(?:[.,]\d{1,6})?(?:×10\^[-−]?\d{1,2})?)\s*(%|％)?")
UNIT_WHITELIST = [
    "mW/cm²", "sites/g", "mAh/g", "mol/L", "mg/mL", "m/s", "km/h",
    "%", "％", "倍", "V", "mV", "kV", "W", "mW", "kW", "A", "mA", "mAh",
    "s", "ms", "h", "min", "cm", "mm", "nm", "µm", "cm²", "m²", "g", "mg",
    "°C", "K", "Hz", "MHz", "GHz", "dB", "bit", "x", "X",
    "BLEU", "R2", "MAPE", "F1", "FID", "AUROC", "AUC", "RMSE", "MAE",
]
UNIT_RE = re.compile(
    r"\s*(" + "|".join(re.escape(u) for u in sorted(UNIT_WHITELIST, key=len, reverse=True)) + r")(?![A-Za-z])"
)


LINE_DROP_RE = re.compile(
    r"provided proper attribution|creative commons|grants permission|@|\*|∗|^http|license|"
    r"grateful|countless|listing order|thank|google brain|university of|department of|"
    r"institute of", re.IGNORECASE
)
AUTHOR_SPLIT_RE = re.compile(r"\s+[*∗@‡]\s+|\s+[*∗@‡]\s*$")


def _clean_tail(q):
    """arXiv pages glue the title, IDs, author block and 'Abstract ...' into
    one run. Delete the ID token, keep only the text after the author block,
    strip the Abstract label and markdown/list markers."""
    q = re.sub(r"arxiv:\S+", " ", q, flags=re.IGNORECASE)
    if re.search(r"[*∗@‡]", q):
        parts = AUTHOR_SPLIT_RE.split(q)
        q = parts[-1] if parts else q
    q = re.sub(r"^\s*[\w.+-]+@[\w.-]+\s*", " ", q)
    q = re.sub(r"^\s*(abstract|摘要)[:\s]+", "", q, flags=re.IGNORECASE)
    q = re.sub(r"^\s*[#*-]+\s*", "", q)
    q = re.sub(r"^\s*\d+[.)、]\s*", "", q)
    q = re.sub(r"^(结果|方法|贡献|局限|讨论|结论|背景与问题)[：:.\-–—\s]*\d*[.)、]?\s*", "", q)
    q = re.sub(r"^(研究|论文|项目|会议)?标题[：:]\s*", "", q)
    return q


SECTION_START_RE = re.compile(
    r"^(machine translation|results?|discussion|conclusion|related work|introduction|"
    r"experiments?|training|evaluation|analysis|model architecture|background|"
    r"method)\b", re.IGNORECASE
)


def _strip_header(q):
    """Remove numbered section headers ('6    Results 6.1    Machine
    Translation …'), but never a content sentence that just starts with
    'Experiments …'. Iterates because pdftotext -layout pads multiple
    number/word tokens in front of the real text."""
    for _ in range(4):
        orig = q
        q = re.sub(
            r"^(results?|experiments?|discussion|conclusion|introduction|related work|"
            r"method|analysis|training|evaluation)[\s:.]*\d+(\.\d+)?[\s:.]*",
            "", q, flags=re.IGNORECASE,
        )
        if q == orig:
            q = re.sub(r"^\s*\d+(\.\d+)?[\s:.]*", "", q)
            if q == orig:
                break
        q = SECTION_START_RE.sub("", q, count=1)
    return q


def _split_sentences(text: str, limit=300):
    """Collapse line breaks, then split: CJK punctuation directly; English
    periods when followed by an uppercase letter or a section number; lines
    starting with list/section markers become sentence boundaries so markdown
    materials do not glue adjacent items. License/author/email/
    acknowledgment runs are dropped."""
    text = re.sub(r"\n+\s*(?=[#*-])", "。", str(text))
    text = re.sub(r"\n+", " ", text)
    parts = re.split(r"(?<=[。；;！？!?])\s*", text)
    out = []
    for p in parts:
        subs = re.split(r"(?<=[A-Za-z0-9%)\]π·])\.\s+(?=[A-Z0-9])", p)
        for q in subs:
            if LINE_DROP_RE.search(q):
                continue
            q = _clean_tail(q)
            q = _strip_header(q)
            q = re.sub(r"\s+", " ", q).strip()
            if len(q) < 8 or q in out:
                continue
            out.append(q)
            if len(out) >= limit:
                return out
    return out


def _extract_title(text: str):
    """Title from raw lines: a short title-case line (or a CJK line with
    标题/论文名 label, else the longest marker-free CJK line) that is not
    license/authors; pdftotext keeps the real title on its own line."""
    best = ""
    labeled = ""
    for line in re.split(r"\n+", str(text)):
        line = line.strip()
        if len(line) < 6 or LINE_DROP_RE.search(line) or "arxiv:" in line.lower():
            continue
        if line.startswith(("#", "-", "*")):
            continue
        if _title_like(line):
            return line
        cjk_chars = re.findall(r"[\u4e00-\u9fff]", line)
        if len(cjk_chars) < 8:
            continue
        if re.search(r"标题", line) and not labeled:
            labeled = re.sub(r"^(研究|论文|项目|会议)?标题[：:]\s*", "", line)
        elif len(cjk_chars) > len(re.findall(r"[\u4e00-\u9fff]", best)):
            best = line
    return labeled or best
CJK_WORDS = ["问题", "瓶颈", "挑战", "提出", "采用", "设计", "基于", "方法", "局限",
             "尚未", "有待", "未知", "贡献", "意义", "表明", "证明", "达到", "优于",
             "提高", "误差", "精度", "对照", "公平", "泛化"]


def _has_number(s):
    return bool(re.search(r"\d", s))


def _markers(s, cjk, latin):
    """Exact CJK substrings + word-boundary Latin tokens (no substring
    accidents like 'significant' containing 'fig')."""
    if any(w in s for w in cjk):
        return True
    if latin:
        rx = re.compile(
            r"\b(" + "|".join(re.escape(w) for w in sorted(latin, key=len, reverse=True)) + r")\b",
            re.IGNORECASE,
        )
        return bool(rx.search(s))
    return False


def _title_like(s):
    """English: title case (every non-stopword capitalized). CJK: short,
    punctuation-free line."""
    s = s.strip()
    if re.search(r"[\u4e00-\u9fff]", s):
        return len(s) < 40 and not re.search(r"[，。；：！？,.]", s)
    stops = {"a", "an", "the", "and", "of", "for", "with", "in", "on", "by",
             "to", "is", "are", "via", "using"}
    words = [w for w in re.split(r"\s+", s) if w]
    if not 2 <= len(words) <= 10:
        return False
    content = [w for w in words if w.lower() not in stops]
    return all(w[0].isupper() for w in content if w) and len(content) >= 1


def _numbers_in(s):
    """Return [{display, value}] where display is a verbatim token of s.
    Units are attached only from a whitelist so '2014 English-to-German'
    yields '2014', not '2014 English-'."""
    out = []
    for m in NUM_RE.finditer(s):
        core = m.group(2).replace(",", "")
        try:
            if "×10^" in core:
                mant, exp = core.split("×10^")
                value = float(mant) * 10 ** int(exp)
            else:
                value = float(core)
        except (ValueError, OverflowError):
            continue
        sign, tail = m.group(1) or "", m.group(3) or ""
        display = f"{sign}{m.group(2)}{tail}"
        um = UNIT_RE.match(s, m.end())
        if um:
            display = display + " " + um.group(1)
        out.append({"display": display, "value": value})
    return out


def _kpi_worthy(num):
    """KPI cards only for measured numbers: no bare years, no bare single
    digits (those come from citations or fractions like '1/4')."""
    disp = str(num.get("display", "")).strip()
    if re.fullmatch(r"(19|20)\d{2}", disp):
        return False
    if re.fullmatch(r"[<≥≤>≈~-]?\d", disp):
        return False
    return True


def _clip(s, n):
    s = str(s).strip()
    if len(s) <= n:
        return s
    cut = s[: n - 1].rstrip("，,。;；:：")
    # never leave an opened （… or (… dangling mid-word
    if cut.count("（") > cut.count("）"):
        j = s.find("）", n - 1)
        if 0 <= j < n + 20:
            cut = s[: j + 1]
    if cut.count("(") > cut.count(")"):
        j = s.find(")", n - 1)
        if 0 <= j < n + 20:
            cut = s[: j + 1]
    return cut + "…"


def _title_from(claim):
    return _clip(claim, 20)


def _keep_numbers(p, n):
    """Clip to n chars but never cut off a trailing measured number."""
    p = str(p)
    if len(p) <= n:
        return p
    m = list(NUM_RE.finditer(p))
    if m:
        return _clip(p, max(n, m[-1].end() + 6))
    return _clip(p, n)


def _clauses(s, claim_max=MAX_CLAIM, bullet_max=MAX_BULLET):
    """Claim = the first clause that carries a measured number and is not a
    preamble ('On the WMT 2014 task,' is a preamble, not a claim); other
    clauses become bullets. CJK without numbers keeps the first clause."""
    parts = [p.strip() for p in re.split(r"[，,；;]", s) if p.strip()]
    if not parts:
        return s, []
    claim = parts[0]
    rest = list(parts[1:])
    preamble = re.compile(
        r"^(on|in|for|under|after|at) the .*(task|dataset|corpus|condition|setting|benchmark)\s*$",
        re.IGNORECASE,
    )
    digit_parts = [i for i, p in enumerate(parts) if re.search(r"\d", p)]
    # citation clauses ('(Vaswani et al., 2017)') are not claims
    candidates = [i for i in digit_parts
                  if not re.match(r"^[\(（]?[A-Za-z][A-Za-z. ]+,?\s*\d{4}[\)）]?$|^\d{4}[\)）.,;]", parts[i])]
    for i in candidates:
        if i == 0 and preamble.search(parts[0]):
            continue
        claim = parts[i]
        rest = [p for j, p in enumerate(parts) if j != i]
        break
    if len(claim) > claim_max:
        # never clip a measured number out of the claim
        m = list(NUM_RE.finditer(claim))
        keep = claim_max
        if m:
            keep = max(claim_max, m[-1].end() + 6)
        claim = _clip(claim, keep)

    bullets = [_keep_numbers(p, bullet_max) for p in rest]
    return claim, bullets


def build_autopilot_plan(case, task_text, mat_texts, input_dir="") -> dict:
    """case: normalized case dict; mat_texts: material.load_material_texts output."""
    lang = (case or {}).get("language") or "zh"
    audience = (case or {}).get("audience") or "interdisciplinary"
    goal = (case or {}).get("goal") or "explain_to_cross_field"
    cons = (case or {}).get("constraints") or {}
    total = cons.get("total_minutes") or 12.0
    qa_incl = bool(cons.get("qa_included", False))
    qa_min = cons.get("qa_minutes", 2.0 if qa_incl else 0.0)
    max_slides = cons.get("max_slides") or 8

    joined = "\n".join(v.get("text", "") for v in mat_texts.values() if v.get("text"))
    sents = _split_sentences(joined)
    fname = next(iter(mat_texts), "material.md")

    # page index per material, so evidence locators carry real page numbers
    pages_by_mat = {}
    for k, v in mat_texts.items():
        txt = v.get("text") or ""
        pages_by_mat[k] = txt.split("\f") if "\f" in txt else [txt]

    def _find_page(quote):
        head = re.sub(r"\s+", "", str(quote))[:24]
        if not head:
            return None, None
        for k, pages in pages_by_mat.items():
            for i, pg in enumerate(pages, 1):
                if head in re.sub(r"\s+", "", pg):
                    return k, i
        return None, None

    def loc(quote):
        k, p = _find_page(quote)
        if k and p:
            return f"{k} · 第{p}页"
        return f"{fname} · autopilot"

    def _measurable(s):
        """A real result sentence: a measured-looking number (not a citation
        or figure number) plus a metric/measure word, and not hyperparameter
        or configuration chatter."""
        body = re.sub(r"\[[^\]]*\]", " ", s)
        if not re.search(r"\d{2,}|[0-9]\.[0-9]", body):
            return False
        toks = re.findall(r"\d+(?:\.\d+)?", body)
        if toks and all(re.fullmatch(r"(19|20)\d{2}", t) for t in toks):
            return False  # only years/citations — not measured results
        if "shown in" in s.lower() or s[:1].islower():
            return False
        if re.match(r"^[\(（]\s*\d{4}|^\d{4}[\)）.,;]|^[A-Z][a-z]+ et al\.|^[\(（][A-Z][a-z]+ et al\.", s):
            return False  # citation-led related-work sentence, not our result
        if len(re.findall(r"\d+(?:\.\d+)?", body)) > 6:
            return False
        if re.search(r"warmup|learning rate|dropout|regularization|label smoothing|"
                     r"hyperparameter|adam|optimizer|wavelength|residual|\bd(model|k|v)\b|"
                     r"attention heads|hidden size|feed-forward|batch size", s, re.IGNORECASE):
            return False
        cjk_markers = ["达到", "优于", "提高", "误差", "精度", "半波", "电流密度",
                       "功率密度", "容量", "衰减", "效率", "保持率", "首次", "循环"]
        if re.search(r"[\u4e00-\u9fff]", s):
            cjk_markers += ["=", "≈"]  # '=' is noise in English math-heavy papers
        return _markers(s, cjk_markers,
                        ["achieve", "achieves", "outperform", "outperforms",
                         "improve", "improves", "bleu", "r2", "mape", "score",
                         "accuracy", "error", "state-of-the-art", "results",
                         "performance"])

    problem = [s for s in sents if _markers(s, ["问题", "瓶颈", "挑战"], ["problem", "limited", "however", "remains", "challenge", "constraint"])][:2]
    methods = [s for s in sents if _markers(s, ["提出", "采用", "设计", "基于", "方法"], ["propose", "proposed", "we introduce", "method", "architecture", "approach"])][:3]
    results = [s for s in sents if _measurable(s)][:4]
    if not results:
        results = [s for s in sents if re.search(r"\d{2,}|[0-9]\.[0-9]", re.sub(r"\[[^\]]*\]", " ", s))][:4]
    limits = [s for s in sents if _markers(s, ["局限", "尚未", "有待", "未知"], ["future work", "limit", "cannot", "unknown", "remains to be", "precludes"])][:3]
    contribs = [s for s in sents if _markers(s, ["贡献", "意义", "表明", "证明", "提出", "首次"], ["novel", "first", "demonstrate", "show", "significantly", "potential"]) and not re.match(r"^[A-Z][a-z]{1,12},", s)][:2]
    if not contribs:
        contribs = [s for s in sents if _markers(s, [], ["results", "experimental", "conclusion"]) and not re.match(r"^[A-Z][a-z]{1,12},", s)][:2]

    title = (case or {}).get("title") or ""
    if not title:
        title = _extract_title(joined) or (sents[0] if sents else "学术汇报")
    if not problem:
        problem = [sents[1]] if len(sents) > 1 else [title]
    if not methods:
        methods = [sents[2]] if len(sents) > 2 else problem[:1]
    if not limits:
        limits = [s for s in sents if _markers(s, ["数据", "验证"], ["dataset", "validated", "validated"])][:2]

    def src_item(text, quote=None):
        q = quote or text
        return {"text": _clip(text, 120), "locator": loc(q), "quote": q}

    source = {
        "title": title, "authors": "", "material_files": list(mat_texts.keys()),
        "problem": src_item(problem[0]) if problem else src_item(title),
        "motivation": src_item(problem[1]) if len(problem) > 1 else src_item(title),
        "methods": [src_item(s) for s in methods] or [src_item(title)],
        "results": [dict(src_item(s), id=f"r{i+1}") for i, s in enumerate(results)],
        "contributions": [src_item(s) for s in contribs] or [src_item(results[-1] if results else title)],
        "limitations": [src_item(s) for s in limits],
    }

    slides = []
    sid = 0

    def add(section, title_txt, claim_src, bullets, evidence_quotes, priority,
            layout_hint="", strength="moderate", context=""):
        nonlocal sid
        sid += 1
        claim, auto_bullets = _clauses(claim_src)
        bullets = bullets + auto_bullets
        bullets = [b for b in bullets if b and b not in claim][:3]
        if not title_txt:
            title_txt = _title_from(claim)
        core = f"先给出结论：{_clip(claim, 80)}。"
        if context:
            core += f"再衔接：{_clip(context, 50)}。"
        slides.append({
            "id": f"s{sid}", "section": section,
            "title": _clip(title_txt, 28), "claim": claim,
            "bullets": [_keep_numbers(b, MAX_BULLET) for b in bullets],
            "figure_refs": [],
            "layout_hint": layout_hint,
            "evidence": [{"locator": loc(q), "quote": q, "strength": strength}
                         for q in evidence_quotes[:3]],
            "priority": priority, "tradeoff_reason": "autopilot seed — 模型可改写",
            "note": {
                "core": core,
                "reminder": "（autopilot 草稿）讲稿按种子生成，须按听众改写讲法，不得复读页面。",
                "transition": "下一节。", "compressible": "", "glossary": [],
                "reading_seconds": 0,
            },
        })

    def neighbor_of(sentence):
        try:
            idx = sents.index(sentence)
            return sents[idx + 1] if idx + 1 < len(sents) else ""
        except ValueError:
            return ""

    add("title", title, title, [f"{audience} · {total} 分钟"], [title], 1.0,
        layout_hint="title", context=neighbor_of(title))
    add("problem", "研究背景与问题", problem[0] if problem else title,
        [problem[1]] if len(problem) > 1 else [],
        ([problem[0]] if problem else [title]) + ([problem[1]] if len(problem) > 1 else []),
        1.0, context=neighbor_of(problem[0]))
    if methods:
        add("method", "方法与设计", methods[0], methods[1:3], methods, 0.7,
            context=neighbor_of(methods[0]))
    for i, r in enumerate(results):
        nums = [n for n in _numbers_in(r) if _kpi_worthy(n)][:4]
        add("results", "", r, [], [r], 1.0, layout_hint="kpi" if nums else "comparison",
            strength="strong", context=neighbor_of(r))
        if nums:
            slides[-1]["evidence"][0]["key_numbers"] = nums
    if limits:
        add("conclusion", "已知局限与研究边界", "；".join(limits), [], limits, 0.7,
            layout_hint="limitation", context=neighbor_of(limits[0]))
    if contribs:
        add("conclusion", "总结与贡献", contribs[0], contribs[1:2], contribs, 1.0,
            context=neighbor_of(contribs[0]))

    # respect max_slides: title + results first, then problem/method/limitation
    if len(slides) > max_slides:
        def rank(s):
            return {"title": 0, "results": 1, "problem": 2, "method": 3,
                    "conclusion": 4, "background": 5}.get(s["section"], 6)
        order = {id(s): i for i, s in enumerate(slides)}
        keep = sorted(slides, key=lambda s: (rank(s), -s["priority"], order[id(s)]))
        slides = sorted(keep[:max_slides], key=lambda s: order[id(s)])

    qa = []
    qid = 0

    def q(question, answer, quotes, kind, answerability, slides_refs, confidence="medium"):
        nonlocal qid
        qid += 1
        qa.append({
            "id": f"q{qid}", "question": question, "answer": answer,
            "evidence": [{"locator": loc(x), "quote": x} for x in quotes[:4]],
            "slides": slides_refs, "confidence": confidence,
            "kind": kind, "answerability": answerability,
        })

    res_ids = [s["id"] for s in slides if s["section"] == "results"]
    lim_ids = [s["id"] for s in slides if s.get("layout_hint") == "limitation"]
    q("该方法的核心机制与设计要点是什么？",
      "；".join(_clip(s, 80) for s in methods) if methods else "见方法与设计页。",
      methods, "mechanism", "answerable", ["s3"] if methods else ["s1"])
    q("关键结果的数据依据是什么？",
      "；".join(_clip(s, 80) for s in results) if results else "见结果页。",
      results, "data", "answerable", res_ids or ["s1"])
    q("与对照/基线的比较是否公平？",
      "基线对比的完整条件以原文证据为准；引文给出论文自身的对照表述。",
      results, "adversarial_confounding", "partially_answerable", res_ids[:1] or ["s1"])
    q("结论能否泛化到其它条件或数据集？",
      ("；".join(_clip(s, 80) for s in limits) + " 原文未验证的范围不能推断。") if limits
      else "原文未验证的范围不能推断。",
      limits or results, "adversarial_generalization", "partially_answerable",
      lim_ids[:1] or ["s1"])
    q("论文未报告的数据（如原始数据或资源细节）是什么？",
      "论文未报告该数据（缺少来源），无法回答。",
      limits or results, "data", "not_answerable", ["s1"])
    q("结论的适用边界在哪里？",
      "；".join(_clip(s, 80) for s in limits) if limits else "以原文证据范围为界。",
      limits or results, "limitation", "partially_answerable", lim_ids[:1] or ["s1"])

    return {
        "case_id": (case or {}).get("case_id", "autopilot"),
        "goal": goal, "audience": audience, "language": lang,
        "assumptions": [
            "autopilot 确定性种子计划：判断字段由模型审查后确认或改写",
            f"听众 {audience}，总时长 {total} 分钟" + (f"（含问答 {qa_min} 分钟）" if qa_incl else ""),
        ],
        "constraints": {
            "total_minutes": total, "qa_included": qa_incl, "qa_minutes": qa_min,
            "max_slides": max_slides,
        },
        "source": source,
        "audience_analysis": {
            "profile": audience, "known_concepts": [], "unknown_concepts": [],
            "focus_questions": ["研究问题是什么？", "关键结果与证据是什么？", "结论的边界在哪里？"],
        },
        "slides": slides, "qa": qa, "omissions": [],
        "autopilot": {
            "generated": True,
            "human_confirm": ["audience_analysis", "slides[].title", "slides[].claim",
                              "slides[].bullets", "slides[].priority", "note.*", "qa[]"],
        },
    }


def run_autopilot(input_dir, work_dir, out_dir, task_path=None):
    """One-command fallback: seed plan -> build -> check -> export. Returns
    (rc, plan)."""
    case = caseio.read_case(os.path.join(input_dir, "case.json"))
    task_text = ""
    if task_path and os.path.exists(task_path):
        with open(task_path, encoding="utf-8") as f:
            task_text = f.read()
    mat_texts = load_material_texts(input_dir, case.get("materials"))
    plan = build_autopilot_plan(case, task_text, mat_texts, input_dir)
    os.makedirs(work_dir, exist_ok=True)
    plan_path = os.path.join(work_dir, "plan.json")
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    from . import run as run_mod
    rc = run_mod.main(["--input", input_dir,
                       "--task", task_path or os.path.join(input_dir, "task.md"),
                       "--plan", plan_path, "--work", work_dir, "--out", out_dir])
    return rc, plan
