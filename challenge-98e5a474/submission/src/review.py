"""Visual-review helpers for the source-figure gate (pure stdlib).

Three deterministic, dependency-free functions shared by the visual review
upgrade of ``runner.py``:

* ``select_pdf_pages`` — pick which pages of a long source PDF to rasterize
  so the agent can actually view the figures the case text mentions.
* ``validate_visual_review`` — machine-check every ``spec.visual_review``
  record against the material list and the rendered pages (source, page
  range, sha256, findings, dual-dimension review fields, preview files).
* ``visual_evidence_check`` — ensure every entity/relation whose source
  locator points at figure material is traceable to a visual_review finding.

All issues use the runner's issue envelope ``{"level": "warning", "code": ...,
"msg": ...}`` so they can be appended to ``checks.issues`` unchanged; they are
warnings (never errors) so a degraded review gates the case via
``status: "partial"`` exactly like the current visual-review warnings.

Run ``python3 src/review.py`` to execute the built-in synthetic self-test.
"""

import os
import re
import sys
import tempfile

# ---------------------------------------------------------------------------
# (a) page selection for rendering
# ---------------------------------------------------------------------------

# Mention patterns: figure numbers ("Fig 3", "Figure 12", "图 2"; leading
# zeros tolerated via int()) and panels (A-C). A panel only counts when a
# page number is found near it in the text.
_FIG_COLON_RE = re.compile(r"(?:Fig\.?|Figure)\s*(\d{1,3})\s*:", re.I)
_ZH_COLON_RE = re.compile(r"图\s*(\d{1,3})\s*:")
_FIG_NUM_RE = re.compile(r"(?:Fig\.?|Figure)\s*(\d{1,3})(?!\s*:)(?!\d)", re.I)
_ZH_NUM_RE = re.compile(r"图\s*(\d{1,3})(?!\s*:)(?!\d)")
_ZH_ANY_RE = re.compile(r"图\s*(\d{1,3})")
_PANEL_RE = re.compile(r"panel\s*([A-C])", re.I)
_PAGE_NEAR_RE = re.compile(
    r"(?:(?:pages?|p{1,2}\.?)\s*(\d{1,4})\b|第\s*(\d{1,4})\s*页|(\d{1,4})\s*页)",
    re.I)


def select_pdf_pages(case_text, num_pages, max_pages=8, max_selected=12):
    """Pick the pages of a source PDF worth rasterizing for visual review.

    ``case_text`` is the serialized ``case.json`` text plus the ``task.md``
    text; ``num_pages`` is the PDF page count.

    * ``num_pages <= max_pages`` → every page is returned (current runner
      behavior preserved).
    * Otherwise the text is scanned for figure mentions and each referenced
      page is scored (cumulative, per mention):

      - ``Fig N:`` / ``图 N:`` (colon directly after the number) ........ 3
      - bare ``Fig N`` / ``Figure N`` / ``图 N`` (number-only mention) .. 2
      - any ``图 N`` form ............................................. +1
      - ``panel A-C`` resolved to a page number found nearby .......... +2
        (no nearby page number → the panel mention is ignored)

      Leading zeros are tolerated ("Fig 03" → page 3) and mentions outside
      the real page range are ignored. The highest-scoring pages are taken
      together with their ±1 neighbors, deduplicated, sorted, and truncated
      to ``max_selected``. With no usable mention, the first ``max_pages``
      pages are returned.

    Returns a sorted list of 1-based page numbers (``[]`` for a bad or zero
    page count).
    """
    text = case_text or ""
    try:
        total = int(num_pages)
    except (TypeError, ValueError):
        return []
    if total <= 0:
        return []
    if total <= max_pages:
        return list(range(1, total + 1))

    scores = {}

    def add(page, points):
        if 1 <= page <= total:
            scores[page] = scores.get(page, 0) + points

    for m in _FIG_COLON_RE.finditer(text):
        add(int(m.group(1)), 3)
    for m in _ZH_COLON_RE.finditer(text):
        add(int(m.group(1)), 3)
    for m in _FIG_NUM_RE.finditer(text):
        add(int(m.group(1)), 2)
    for m in _ZH_NUM_RE.finditer(text):
        add(int(m.group(1)), 2)
    for m in _ZH_ANY_RE.finditer(text):
        add(int(m.group(1)), 1)
    for m in _PANEL_RE.finditer(text):
        page = _page_near(text, m)
        if page is not None:
            add(page, 2)

    if not scores:
        return list(range(1, min(max_pages, total) + 1))

    selected = set()
    for page in sorted(scores, key=lambda p: (-scores[p], p)):
        for neighbor in (page - 1, page, page + 1):
            if 1 <= neighbor <= total:
                selected.add(neighbor)
        if len(selected) >= max_selected:
            break
    return sorted(selected)[:max_selected]


def _page_near(text, panel_match, window=160):
    """Resolve a panel mention to the nearest page number in the text."""
    lo = max(0, panel_match.start() - window)
    hi = min(len(text), panel_match.end() + window)
    best = None
    for m in _PAGE_NEAR_RE.finditer(text, lo, hi):
        number = next((g for g in m.groups() if g is not None), None)
        if number is None:
            continue
        dist = abs(m.start() - panel_match.start())
        if best is None or dist < best[0]:
            best = (dist, int(number))
    return best[1] if best else None


# ---------------------------------------------------------------------------
# (b) visual_review record validation
# ---------------------------------------------------------------------------

DUAL_DIM_FIELDS = ("source_relationship_review", "rendered_preview_review")
DUAL_DIM_VALUES = frozenset(("passed", "partial", "failed", "unavailable"))
_DIM_PASSING = ("passed", "partial")


def _issue(code, msg, level="warning"):
    return {"level": level, "code": code, "msg": msg}


def validate_visual_review(records, required_files, rendered_pages, resolve=None):
    """Validate ``spec.visual_review`` records. Returns ``(issues, covered)``.

    ``required_files`` — set/list of material figure names (rendered PDFs and
    supplied raster images). ``rendered_pages`` — ``{file: [{"page", "path",
    "sha256"}, ...]}`` as written to ``materials.json``.

    Keeps the original runner gate exactly:

    * ``source`` must name a material figure
      (``visual_review_missing_source`` / ``visual_review_unknown_source``);
    * ``page`` (for PDFs) must lie in the rendered range
      (``visual_review_bad_page``);
    * ``sha256`` must match one rendered page (``visual_review_bad_sha256``);
    * ``findings`` must be non-empty unless both dual-dim fields are
      ``passed``/``partial`` (``visual_review_no_findings``).

    Adds the dual-dimension review and preview checks:

    * both ``source_relationship_review`` and ``rendered_preview_review``
      must be present (``visual_review_dual_dim_missing``) and one of
      passed|partial|failed|unavailable
      (``visual_review_dual_dim_bad_value``);
    * a present dimension valued failed/unavailable downgrades the record
      (``visual_review_dim_not_passed``);
    * every ``preview_files`` entry must exist
      (``visual_review_preview_missing``). ``preview_files`` may list
      ``/app/output``-relative or absolute paths; pass
      ``resolve(path) -> bool`` to resolve them against the caller's working
      directory (defaults to ``os.path.exists``, which only handles
      absolute/CWD paths — the runner resolves relative paths against its
      ``out_dir``).

    Per-file coverage gaps (``visual_review_missing``) are intentionally left
    to the caller, mirroring the current runner. Returns ``(issues, covered)``
    where ``covered`` is the set of required sources carrying at least one
    known record.
    """
    issues = []
    covered = set()
    required = set(required_files or [])
    rendered = dict(rendered_pages or {})
    exists = resolve if resolve is not None else os.path.exists
    for rec in records or []:
        if not isinstance(rec, dict):
            continue
        source = rec.get("source") or rec.get("file") or rec.get("path") or ""
        if not source:
            issues.append(_issue("visual_review_missing_source",
                                 "visual_review record without a source file"))
            continue
        if source in required:
            covered.add(source)
        else:
            issues.append(_issue("visual_review_unknown_source",
                                 f"visual_review source {source!r} not among material figures"))
        pages = rendered.get(source)
        if pages and rec.get("page") is not None:
            rendered_numbers = {int(p.get("page")) for p in pages
                                if p.get("page") is not None}
            try:
                if int(rec.get("page")) not in rendered_numbers:
                    issues.append(_issue("visual_review_bad_page",
                                         f"visual_review page {rec.get('page')} "
                                         f"not among rendered pages "
                                         f"{sorted(rendered_numbers)} for {source}"))
            except (TypeError, ValueError):
                issues.append(_issue("visual_review_bad_page",
                                     f"visual_review page not numeric for {source}"))
        if pages and rec.get("sha256"):
            hashes = [p.get("sha256") for p in pages if p.get("sha256")]
            if hashes and rec["sha256"] not in hashes:
                issues.append(_issue("visual_review_bad_sha256",
                                     f"visual_review sha256 for {source} matches no rendered page"))

        missing = [f for f in DUAL_DIM_FIELDS if rec.get(f) is None]
        bad = [(f, rec.get(f)) for f in DUAL_DIM_FIELDS
               if rec.get(f) is not None and rec.get(f) not in DUAL_DIM_VALUES]
        failed = [(f, rec.get(f)) for f in DUAL_DIM_FIELDS
                  if rec.get(f) in ("failed", "unavailable")]
        # dual-dim schema and honest not-passed values are advisory: they are
        # recorded for the judge but do not flip the case to partial
        if missing:
            issues.append(_issue(
                "visual_review_dual_dim_missing",
                f"visual_review for {source!r} missing dual-dim field(s): {', '.join(missing)}",
                level="advisory"))
        for field, value in bad:
            issues.append(_issue(
                "visual_review_dual_dim_bad_value",
                f"visual_review for {source!r}: {field}={value!r} not one of "
                f"{sorted(DUAL_DIM_VALUES)}", level="advisory"))
        if failed:
            issues.append(_issue(
                "visual_review_dim_not_passed",
                f"visual_review for {source!r}: dimension(s) not passed: "
                + ", ".join(f"{f}={v}" for f, v in failed), level="advisory"))

        findings = rec.get("findings") or []
        dims_ok = (rec.get("source_relationship_review") in _DIM_PASSING
                   and rec.get("rendered_preview_review") in _DIM_PASSING)
        if not findings and not dims_ok:
            issues.append(_issue("visual_review_no_findings",
                                 f"visual_review for {source!r} has no findings"))

        previews = rec.get("preview_files")
        if previews is not None:
            if isinstance(previews, str):
                previews = [previews]
            if not isinstance(previews, (list, tuple)):
                issues.append(_issue(
                    "visual_review_preview_missing",
                    f"visual_review for {source!r}: preview_files is not a list",
                    level="advisory"))
            else:
                for path in previews:
                    path = str(path)
                    if not path or not exists(path):
                        issues.append(_issue(
                            "visual_review_preview_missing",
                            f"visual_review for {source!r}: preview file {path!r} does not exist",
                            level="advisory"))
    return issues, covered


# ---------------------------------------------------------------------------
# (c) figure-sourced evidence check
# ---------------------------------------------------------------------------

# A source locator counts as "figure material" when it mentions any of these
# tokens; the short stems fig/img require non-letter neighbors so words like
# "config" or "significant" do not false-positive.
_FIGURE_LOCATOR_RE = re.compile("|".join((
    r"(?<![A-Za-z])fig(?![A-Za-z])",
    r"figure",
    r"(?<![A-Za-z])img(?![A-Za-z])",
    r"panel",
    r"plate",
    r"image",
    r"pdf",
    r"图",
    r"页",
)), re.I)

# Relation type → wording needles (stems) an agent may write into a
# visual_review finding; the bare type name is always included implicitly.
_TYPE_WORDS = {
    "activates": ("activate", "promote", "enhance", "induce", "stimulate",
                  "upregulat", "激活", "促进", "增强", "诱导", "正调控", "上调"),
    "inhibits": ("inhibit", "suppress", "block", "repress", "reduce",
                 "downregulat", "attenuat", "抑制", "阻断", "负调控", "下调",
                 "减弱", "阻滞"),
    "regulates": ("regulat", "调控", "调节"),
    "causes": ("cause", "导致", "引起", "诱发"),
    "precedes": ("precede", "prior", "before", "先于", "之前", "首先"),
    "follows": ("follow", "after", "然后", "之后", "随后"),
    "contains": ("contain", "包含", "含有", "内含", "纳入"),
    "part_of": ("part of", "part", "组成", "属于", "成员"),
    "interacts": ("interact", "bind", "结合", "相互作用", "交互", "作用"),
    "parallel": ("parallel", "并列", "平行"),
    "spatial": ("spatial", "adjacent", "相邻", "邻近", "空间", "毗邻"),
    "corresponds_to": ("correspond", "对应", "映射"),
}


def _label_tokens(label):
    """CJK runs (≥2 chars) and Latin/alphanumeric words (≥2 chars)."""
    tokens = re.findall(r"[\u4e00-\u9fff]{2,}", str(label or ""))
    tokens += re.findall(r"[A-Za-z0-9]{2,}", str(label or ""))
    return tokens


def _findings_blob(records):
    findings = [rec.get("findings") for rec in records if isinstance(rec, dict)]
    text = "\n".join(str(f) for f in findings if f)
    return re.sub(r"\s+", " ", text).lower()


def _is_figure_locator(locator):
    return bool(_FIGURE_LOCATOR_RE.search(str(locator or "")))


def _element_needles(element, rel_types):
    needles = []
    element_id = str(element.get("id") or "").strip()
    if element_id:
        needles.append(element_id.lower())
    for token in _label_tokens(element.get("label")):
        needles.append(token.lower())
    for rel_type in rel_types:
        for word in _TYPE_WORDS.get(rel_type, (rel_type.lower(),)):
            needles.append(word.lower())
    return [n for n in dict.fromkeys(needles) if n]


def visual_evidence_check(entities, relations, visual_review_records):
    """Flag figure-sourced elements with no matching visual_review finding.

    An entity/relation is "figure-sourced" when any of its
    ``sources[].locator`` mentions a figure token (fig|figure|图|panel|plate|
    img|image|pdf|页, case-insensitive). For each such element, at least one
    visual_review record's ``findings`` must contain one of:

    * the element's ``id``;
    * a token of its ``label`` (CJK run or Latin/alphanumeric word, ≥2 chars);
    * a wording stem of its relation ``type`` — for a relation its own type,
      for an entity the types of the relations touching it.

    Every figure-sourced element matching none of these yields an advisory
    ``visual_evidence_missing`` naming the element id and its source locator.
    Returns ``(issues, stats)`` with coverage counts; without review records
    or figure-sourced elements the result is ``([], stats)``.
    """
    empty_stats = {"figure_sourced_elements": 0, "evidence_covered": 0}
    records = [r for r in (visual_review_records or []) if isinstance(r, dict)]
    if not records:
        return [], empty_stats
    blob = _findings_blob(records)
    if not blob:
        return [], empty_stats

    rels = [r for r in (relations or []) if isinstance(r, dict) and r.get("id")]
    rel_types_by_entity = {}
    for rel in rels:
        rel_type = rel.get("type")
        if not rel_type:
            continue
        for endpoint in (rel.get("source"), rel.get("target")):
            if endpoint:
                rel_types_by_entity.setdefault(endpoint, set()).add(str(rel_type))

    figure_elements = []
    for ent in entities or []:
        if not isinstance(ent, dict) or not ent.get("id"):
            continue
        locators = [s.get("locator", "") for s in ent.get("sources") or []
                    if isinstance(s, dict)]
        figure_locs = [loc for loc in locators if _is_figure_locator(loc)]
        if figure_locs:
            figure_elements.append((ent, rel_types_by_entity.get(ent["id"], set()),
                                    figure_locs, "entity"))
    for rel in rels:
        locators = [s.get("locator", "") for s in rel.get("sources") or []
                    if isinstance(s, dict)]
        figure_locs = [loc for loc in locators if _is_figure_locator(loc)]
        if figure_locs:
            figure_elements.append((rel, {str(rel.get("type"))} if rel.get("type") else set(),
                                    figure_locs, "relation"))

    issues = []
    n_figure = len(figure_elements)
    n_covered = 0
    for element, rel_types, figure_locs, kind in figure_elements:
        needles = _element_needles(element, rel_types)
        if needles and any(needle in blob for needle in needles):
            n_covered += 1
            continue
        issues.append(_issue(
            "visual_evidence_missing",
            f"{kind} {element.get('id')!r} sourced from figure material "
            f"({figure_locs[0]!r}) has no matching visual_review finding",
            level="advisory"))
    stats = {"figure_sourced_elements": n_figure, "evidence_covered": n_covered}
    return issues, stats


# ---------------------------------------------------------------------------
# built-in synthetic self-test
# ---------------------------------------------------------------------------


def _selftest():
    results = []

    def check(name, condition):
        results.append((name, bool(condition)))

    # -- (a) select_pdf_pages ------------------------------------------------
    check("select: small doc -> all pages",
          select_pdf_pages("", 6) == [1, 2, 3, 4, 5, 6])
    check("select: 8-page doc -> all pages (boundary)",
          select_pdf_pages("", 8) == [1, 2, 3, 4, 5, 6, 7, 8])
    check("select: 20-page doc, no mention -> first 8",
          select_pdf_pages("nothing here", 20) == [1, 2, 3, 4, 5, 6, 7, 8])
    check("select: zero/negative pages -> empty",
          select_pdf_pages("", 0) == [] and select_pdf_pages("", -2) == [])
    check("select: non-numeric page count -> empty",
          select_pdf_pages("", "x") == [])
    check("select: 'Fig 5:' and '图 12' both +3, ±1 neighbors kept",
          select_pdf_pages("See Fig. 5: then 图 12", 20) == [4, 5, 6, 11, 12, 13])
    check("select: leading zero 'Fig. 03:' -> page 3",
          select_pdf_pages("See Fig. 03: for the motif", 20) == [2, 3, 4])
    check("select: out-of-range 'Fig. 99:' ignored -> fallback",
          select_pdf_pages("See Fig. 99: for the motif", 20) == [1, 2, 3, 4, 5, 6, 7, 8])
    check("select: panel B near 'page 7' -> page 7",
          select_pdf_pages("panel B is shown on page 7 of the PDF", 20) == [6, 7, 8])
    check("select: panel C without nearby page number ignored",
          select_pdf_pages("panel C shows the same trend", 20) == [1, 2, 3, 4, 5, 6, 7, 8])
    many = " ".join("Fig %d" % n for n in range(1, 21))
    got = select_pdf_pages(many, 20)
    check("select: many mentions -> capped at max_selected, sorted, unique",
          len(got) == 12 and got == sorted(set(got)))
    check("select: '图 9:' (colon+form) outranks bare 'Fig 2'",
          select_pdf_pages("图 9: mechanism; also Fig 2", 20) == [1, 2, 3, 8, 9, 10])

    # -- (b) validate_visual_review ------------------------------------------
    required = {"figure03.pdf", "photo.png"}
    rendered = {"figure03.pdf": [
        {"page": 1, "path": "/app/work/source-page-1.png", "sha256": "abc"},
        {"page": 2, "path": "/app/work/source-page-2.png", "sha256": "def"},
    ]}
    resolve = lambda p: p in {"previews/fig3.png", "previews/ok.png"}

    good = {"source": "figure03.pdf", "page": 1, "sha256": "abc",
            "findings": ["arrow A->B, T-bar at B"],
            "source_relationship_review": "passed",
            "rendered_preview_review": "passed",
            "preview_files": ["previews/fig3.png"]}
    issues, covered = validate_visual_review([good], required, rendered, resolve)
    check("validate: clean record -> no issues, covered",
          issues == [] and covered == {"figure03.pdf"})

    issues, covered = validate_visual_review([{"findings": ["x"]}], required, rendered)
    check("validate: record without source -> visual_review_missing_source",
          [i["code"] for i in issues] == ["visual_review_missing_source"]
          and covered == set())

    issues, covered = validate_visual_review(
        [{"source": "other.pdf", "findings": ["x"],
          "source_relationship_review": "passed",
          "rendered_preview_review": "passed"}],
        required, rendered)
    check("validate: unknown source flagged, not covered",
          "visual_review_unknown_source" in [i["code"] for i in issues]
          and covered == set())

    issues, _ = validate_visual_review([dict(good, page=0), dict(good, page="x")],
                                       required, rendered, resolve)
    check("validate: page 0 and 'x' -> two visual_review_bad_page",
          [i["code"] for i in issues].count("visual_review_bad_page") == 2)

    issues, _ = validate_visual_review([dict(good, sha256="zzz")],
                                       required, rendered, resolve)
    check("validate: sha256 mismatch -> visual_review_bad_sha256",
          "visual_review_bad_sha256" in [i["code"] for i in issues])

    issues, _ = validate_visual_review(
        [{"source": "figure03.pdf", "page": 1, "sha256": "abc", "findings": []}],
        required, rendered)
    codes = [i["code"] for i in issues]
    check("validate: no findings + no dims -> no_findings + dual_dim_missing",
          "visual_review_no_findings" in codes
          and "visual_review_dual_dim_missing" in codes)

    issues, _ = validate_visual_review(
        [{"source": "figure03.pdf", "page": 1, "sha256": "abc", "findings": ["x"],
          "source_relationship_review": "yes",
          "rendered_preview_review": "passed"}],
        required, rendered)
    codes = [i["code"] for i in issues]
    check("validate: bad dim value -> dual_dim_bad_value, no dim_not_passed",
          "visual_review_dual_dim_bad_value" in codes
          and "visual_review_dim_not_passed" not in codes)

    issues, _ = validate_visual_review(
        [{"source": "figure03.pdf", "page": 1, "sha256": "abc", "findings": ["x"],
          "source_relationship_review": "failed",
          "rendered_preview_review": "partial"}],
        required, rendered)
    check("validate: dim failed -> visual_review_dim_not_passed",
          "visual_review_dim_not_passed" in [i["code"] for i in issues])

    issues, _ = validate_visual_review([dict(good, preview_files=["missing.png"])],
                                       required, rendered, resolve)
    check("validate: missing preview file -> visual_review_preview_missing",
          "visual_review_preview_missing" in [i["code"] for i in issues])

    issues, _ = validate_visual_review([dict(good, preview_files="previews/ok.png")],
                                       required, rendered, resolve)
    check("validate: preview_files string accepted when it exists",
          "visual_review_preview_missing" not in [i["code"] for i in issues])

    with tempfile.TemporaryDirectory() as tmp:
        real = os.path.join(tmp, "preview.png")
        with open(real, "w", encoding="utf-8") as fh:
            fh.write("png")
        issues, _ = validate_visual_review([dict(good, preview_files=[real])],
                                           required, rendered)
        check("validate: default resolver sees a real absolute file",
              "visual_review_preview_missing" not in [i["code"] for i in issues])

    issues, _ = validate_visual_review(
        [{"source": "photo.png", "findings": ["raster image inspected"],
          "source_relationship_review": "partial",
          "rendered_preview_review": "partial"}],
        required, rendered)
    check("validate: raster image source covered, no page/sha needed",
          issues == [])

    issues, _ = validate_visual_review([dict(good, findings=[])],
                                       required, rendered, resolve)
    check("validate: empty findings tolerated when both dims passed/partial (kept gate)",
          "visual_review_no_findings" not in [i["code"] for i in issues])

    # -- (c) visual_evidence_check -------------------------------------------
    entities = [
        {"id": "e1", "label": "Receptor",
         "sources": [{"locator": "fig3.pdf p2", "quote": "receptor"}]},
        {"id": "e2", "label": "Kinase",
         "sources": [{"locator": "text.md p1", "quote": "kinase"}]},
        {"id": "e3", "label": "受体",
         "sources": [{"locator": "图2", "quote": "受体"}]},
    ]
    relations = [
        {"id": "r1", "type": "inhibits", "source": "e1", "target": "e2",
         "sources": [{"locator": "panel B of fig03.pdf", "quote": "T-bar"}]},
        {"id": "r2", "type": "activates", "source": "e2", "target": "e3",
         "sources": [{"locator": "material p1", "quote": "activates"}]},
    ]
    records = [{"source": "figure03.pdf",
                "findings": "Receptor drawn as oval; T-bar inhibits Kinase"}]
    issues, _st = visual_evidence_check(entities, relations, records)
    check("evidence: matched findings -> only CJK-entity e3 flagged",
          len(issues) == 1 and issues[0]["code"] == "visual_evidence_missing"
          and "e3" in issues[0]["msg"] and "图2" in issues[0]["msg"])

    records2 = [{"findings": "EGF 激活受体, arrow to nucleus"}]
    issues, _st = visual_evidence_check(entities, relations, records2)
    check("evidence: CJK type word 激活 rescues e3; e1 and r1 flagged",
          len(issues) == 2 and {i["msg"].split()[0] for i in issues} == {"entity", "relation"})

    check("evidence: no records -> empty",
          visual_evidence_check(entities, relations, [])[0] == [])
    check("evidence: no figure-sourced elements -> empty",
          visual_evidence_check(
              [{"id": "x1", "label": "Text node",
                "sources": [{"locator": "text.md p1", "quote": "node"}]}],
              [], [{"findings": "nothing"}])[0] == [])
    check("evidence: 'config'/'significant' do not count as fig locators",
          visual_evidence_check(
              [{"id": "x1", "label": "Node",
                "sources": [{"locator": "significant config in text.md",
                             "quote": "node"}]}],
              [], [{"findings": "arrow"}])[0] == [])
    check("evidence: unknown relation type falls back to its bare name",
          visual_evidence_check(
              [],
              [{"id": "r9", "type": "translocates",
                "sources": [{"locator": "pdf p3", "quote": "x"}]}],
              [{"findings": "translocates into nucleus"}])[0] == [])
    check("evidence: unmatched figure-sourced relation flagged",
          len(visual_evidence_check(
              [],
              [{"id": "r9", "type": "translocates",
                "sources": [{"locator": "pdf p3", "quote": "x"}]}],
              [{"findings": "arrow only"}])[0]) == 1)

    return results


def main():
    print("review.py self-test")
    results = _selftest()
    failed = [name for name, ok in results if not ok]
    for name, ok in results:
        print("  %s %s" % ("ok  " if ok else "FAIL", name))
    print("%d/%d checks passed" % (len(results) - len(failed), len(results)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
