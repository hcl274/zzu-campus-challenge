---
name: audience-timed-talk
description: >
  Plan and build an academic research talk from real paper/material so that the
  narrative, depth, terminology and evidence are adapted to a named audience and
  a hard time budget. Produces an editable PPTX with per-slide speaker notes,
  per-slide time estimates, page-level evidence mapping back to the source, and
  evidence-backed Q&A prep. Trigger when the task asks to turn a paper or
  research material into a talk/presentation with a stated audience and/or
  duration, or to prepare speaker notes, a talk time budget, or anticipated
  questions for a presentation. Do not use for producing statistical charts,
  figure artwork, posters, or writing a paper manuscript (separate concerns).
---

# Audience- & time-aware academic talk Skill

This Skill turns real research material into a **speakable, editable, evidence-
traceable talk** — not a compressed copy of the paper. The pipeline is:

```
material → source extraction → audience analysis → content prioritization →
  slide plan (one claim + evidence per page) → time budget → editable PPTX
  + speaker notes + Q&A prep → PDF/PNG render check → result.json
```

The agent does the *semantic* work: read the actual files and decide what the
source really says, who the audience is, and what to keep/cut. A deterministic
Python toolkit (`talkskill/`) does the *mechanical* work: validate the plan,
compute the time budget, build the PPTX and notes, run consistency checks,
render previews, and assemble `result.json`. Never invent scientific content,
numbers, or benchmark scores; the files under `/input` are the only facts.

## 1. Runtime contract (do not change)

- Input: `/input/case.json` and `/input/task.md`, plus material files (PDFs are
  the real sources — parse them; do not trust filenames or labels).
- Work dir: `/app/work` (intermediate `plan.json`).
- Output dir: `/app/output` (editable PPTX, notes, evidence, QA, timing,
  tradeoffs, previews, `result.json`).
- Budget: 64 model requests, 900 s wall time, 16384 tokens per response. Save
  `plan.json` early, then run the toolkit; improve incrementally.
- Skill files are installed under `/skills/weekly-skill/` (entry point
  `run.py`, package `talkskill/`). If that path differs, locate them with
  `find /skills -maxdepth 2 -name run.py`.

## 2. Agent workflow

### Step A — Read the case and material

1. Read `/input/case.json`. Capture `case_id`, `output_contract`, the material
   file list, and any **fixed constraints** (audience, total time, whether Q&A
   is included, slide-count limit, template path, language, goal). These are
   fixed by the organizer — do not change them; record any you cannot find as
   an explicit assumption, never as a fact. The toolkit reads `case.json`
   **alias-tolerantly** (e.g. `duration_min`/`duration_minutes`/`duration_seconds`
   for time, `slide_limit`/`slide_count` for pages, `starting_deck` for
   template) and the case's fixed values override the plan's, so a stale plan
   cannot silently change the organizer's constraints.
2. Read `/input/task.md` and every material file. For PDFs use the platform PDF
   text/render tools. Record each finding with a **locator** (file + page or
   section) and a short **verbatim quote**.

### Step B — Extract the source content

Extract, each with `locator` + `quote`:
`problem`, `motivation`, `methods` (list), `results` (list: one claim each,
figure/table reference, and any measured number/unit), `contributions`,
`limitations`. Keep numbers exactly as written; do not round or reinterpret.

### Step C — Analyze the audience

1. Choose `audience` from the profiles in `assets/audience_profiles.json`:
   `peer`, `interdisciplinary`, `group`, `committee`, `student`, `industry`.
   If the case names an audience, map it to the closest profile and state the
   mapping in `assumptions`.
2. List `known_concepts` (the audience already knows) and `unknown_concepts`
   (each with `term`, a short `gloss`, and its `source_locator`). Missing
   prior knowledge drives background ratio and glossary — this is the core
   differentiator, so be concrete, not generic.
3. List `focus_questions` the audience most wants answered.

### Step D — Prioritize content

Assign every slide a priority tier and record the reason:

| priority | tier | meaning |
|---|---|---|
| 1.0 | must | necessary evidence; do not cut |
| 0.7 | advised | strengthens the talk; cut only if over time |
| 0.4 | compressible | fine to shorten or move to backup |
| 0.0 | drop / backup | leave out of the main deck; appendix |

Write the reason in `tradeoff_reason` (e.g. "method detail exceeds this
audience's needs; moved to Q&A backup").

### Step E — Build the slide plan

One slide = **one claim**. For each slide write:

- `section` — one of `title, intro, background, problem, method, results,
  conclusion, qa_ready`.
- `title` — short action headline (what the page *shows*).
- `claim` — the one spoken sentence the page asserts.
- `bullets` — ≤3 short supports; keep the page information density matched to
  its time budget.
- `figure_refs` — figures/tables from the source this page relies on.
- `evidence` — ≥1 `{locator, quote, strength}` (`strong|moderate|weak`). Every
  number in the claim should appear in a quote; if it does not, fix it.
- `note` — `core` (spoken text), `reminder`, `transition`, `compressible`
  (what to drop first when over time), `glossary` (terms to explain).
- `priority` — see Step D.

Do not turn the abstract/Results section into a page-by-page copy. Arrange the
narrative for the stated audience and goal; the `section_templates.json` gives
per-audience section weightings as guidance, not a rule.

### Step F — Prepare Q&A

Write `qa` items: `question`, `answer` (evidence-backed), `evidence`
(`locator`+`quote`), `slides` (page ids the answer relates to), `confidence`
(`high|medium|low`). Cover limitations, data interpretation, method choices,
and scope. If the source does not answer the question, say the boundary instead
of inventing an answer.

### Step G — Write the plan and run the toolkit

Write `/app/work/plan.json` (schema in §3), then run:

```bash
python3 /skills/weekly-skill/run.py \
  --input /input --task /input/task.md \
  --plan /app/work/plan.json --work /app/work --out /app/output
```

Read the printed summary and `/app/output/result.json`. Fix `error`-level
`checks.issues`, then re-run (idempotent). Keep `partial` results honest: a
talk with a flagged warning is delivered, not silently dropped.

### Step H — Verify the result

1. Open `/app/output/talk.pptx` (or its `talk.pdf`/`talk_p*.png` previews) and
   confirm every page claim, number, and figure reference matches the source.
2. Confirm `notes.md` has core/reminder/time/transition/compressible/evidence/
   glossary per page, and the numbers in notes match the slides.
3. Confirm `timing.json` sums to the fixed total (with Q&A handled per the
   case) and `result.json.status` is `success` or honestly `partial`.

The toolkit runs these **verification gates** and reports them in
`result.json.checks`:

- `quote_not_verbatim` (error for text material, warning for PDF) — every
  evidence `quote` must appear in the actual material, word for word modulo
  whitespace, case, and full-width punctuation.
- `locator_file_unknown` — the locator must reference a known material file.
- `claim_number_not_in_quote` — every number in a slide claim must occur in an
  evidence quote (title slides exempt, being summaries).
- `deck.deterministic` — the deck is built twice and must be reproducible
  (byte- or content-identical).
- `deck_slide_count_mismatch` / `deck_placeholder_residue` / `deck_notes_incomplete`
  — the built deck is reopened and checked as a real product.
- `output_contract` mirror — every original `output_contract` key is echoed in
  `result.json` mapped to its produced file; unmapped keys are listed in
  `unfilled_output_contract`.

## 3. `plan.json` schema (single source of truth)

```json
{
  "case_id": "case-1",
  "goal": "convince_committee",
  "audience": "committee",
  "language": "zh",
  "assumptions": ["audience mapped to 'committee' because task.md says review"],
  "constraints": {
    "total_minutes": 15,
    "qa_included": true,
    "qa_minutes": 3,
    "max_slides": 12,
    "template": "template.pptx"
  },
  "source": {
    "title": "Paper title",
    "authors": "",
    "material_files": ["paper.pdf"],
    "problem": {"text": "", "locator": "paper.pdf p2", "quote": ""},
    "motivation": {"text": "", "locator": "", "quote": ""},
    "methods": [{"text": "", "locator": "", "quote": ""}],
    "results": [{"id": "r1", "claim": "", "figure": "Fig. 2", "locator": "", "quote": ""}],
    "contributions": [{"text": "", "locator": "", "quote": ""}],
    "limitations": [{"text": "", "locator": "", "quote": ""}]
  },
  "audience_analysis": {
    "profile": "committee",
    "known_concepts": ["..."],
    "unknown_concepts": [{"term": "", "gloss": "", "source_locator": ""}],
    "focus_questions": ["..."]
  },
  "slides": [
    {
      "id": "s1", "section": "problem", "title": "Action headline",
      "claim": "One spoken sentence.", "bullets": ["support"],
      "figure_refs": ["Fig. 2"],
      "evidence": [{"locator": "paper.pdf p2", "quote": "verbatim", "strength": "strong"}],
      "priority": 1.0, "tradeoff_reason": "",
      "note": {"core": "", "reminder": "", "transition": "",
               "compressible": "", "glossary": [{"term": "", "gloss": ""}]}
    }
  ],
  "qa": [
    {"id": "q1", "question": "", "answer": "",
     "evidence": [{"locator": "", "quote": ""}],
     "slides": ["s3"], "confidence": "medium"}
  ]
}
```

## 4. Time budget model (honest estimate)

The toolkit estimates speaking time, it does not measure a rehearsal:

- CJK 220 chars/min, English 130 words/min (mid-range presentation rates),
  plus 8 s fixed overhead per slide.
- `est_seconds(slide) = overhead + spoken(title + claim + bullets + note.core +
  note.reminder + note.transition + glossary) + reading_seconds + 4s × figure_refs`.
- The estimate is a **floor** — the minimum time for the written text; a live
  speaker elaborates, so treat a large unused budget as a signal to expand the
  notes (the toolkit flags it as `talk_under_budget`).
- Section weightings per audience come from `audience_profiles.json` and are
  used to sanity-check distribution, not to override the case's fixed total.
- `result.json.timing.is_estimate` is always `true`. If a real run-through is
  recorded later, replace the estimate and note it in `changelog`.

**Overtime rule:** if content exceeds `total_minutes - qa_minutes`, keep all
`priority 1.0` slides; cut the lowest-priority/longest slides to a backup
appendix; recompute. Never delete evidence or hide limitations to meet time. If
the talk is *still* over budget, mark `still_over_budget` and shorten kept
slides instead of dropping required results.

## 5. Editable PPTX rules

- Uses the case-provided template (its master/layout) when `constraints.template`
  points to a real `.pptx` under `/input`; otherwise a clean 16:9 blank deck.
- All text is real editable text boxes (title, body, figure line), never
  rasterized images. CJK runs get the `Noto Sans CJK SC` east-asian typeface so
  rendered PDFs do not drop glyphs.
- Speaker notes are written into the PPTX notes pane **and** `notes.md`.

## 6. Outputs (written to `/app/output`)

`talk.pptx` (editable + notes), `talk.pdf`, `talk_p*.png` (previews),
`notes.md`, `qa.md`, `evidence.json`, `timing.json`, `timing.csv`,
`tradeoffs.md`, `plan.json` (audit copy), `result.json`.

## 7. Error handling

| Situation | Action |
|---|---|
| case.json/task.md unreadable | record in `assumptions`; continue with available material; `status: partial` |
| fixed constraints missing | do not invent them; state the assumption explicitly and pick a safe default |
| a figure/table is missing or low-res | note it in `figure_refs`/`uncertainty`; keep the claim only if the text supports it |
| number in claim not in any quote | fix the quote or soften the claim; the check flags it as `claim_number_not_in_quote` |
| quote not found verbatim in material | re-read the source and copy the exact words; `quote_not_verbatim` (error for text, warning for PDF extraction) |
| locator references an unknown file | fix the locator to a real material file; `locator_file_unknown` |
| plan constraint differs from case.json | the case wins; `constraint_mismatch` records the override |
| template missing | error `template_missing`; build from blank deck only after noting the deviation |
| python-pptx missing | error `deck_build_failed`; plan/notes/QA/timing are still written, deck is marked missing |
| LibreOffice/pdftoppm missing | `render.status=failed` with reason; PPTX still delivered |
| over budget after cutting | error `still_over_budget`; shorten kept slides, do not delete evidence |
| no results extracted | do not fabricate; `status: failed` and explain |

## 8. Scope & limitations

In scope: organizing an existing paper/material into an audience- and
time-aware editable talk with notes, page-level evidence mapping, time budget,
and Q&A prep. Out of scope: producing the statistical charts or figure artwork
itself, writing the paper, and recording actual rehearsal (timing is an
estimate unless a run-through is supplied).

## 9. Minimal example (illustrative — not a graded answer)

Same result, two audiences (see `tests/fixtures/`):

- **Interdisciplinary** — background 25%, glossary for `K_d` and the pathway,
  method depth 15%, emphasizes why the result matters and its scope.
- **Committee** — method depth 20%, conclusion 26%, results each tied to a
  figure with `strong` evidence, Q&A covers limitation and applicability.

Run the toolkit once per plan:

```bash
python3 /skills/weekly-skill/run.py --input /input --task /input/task.md \
  --plan /app/work/plan.json --work /app/work --out /app/output
```

Illustrative `result.json` excerpt (not real scores):

```json
{"case_id": "case-1", "status": "success",
 "timing": {"total_minutes": 15, "estimated_content_seconds": 648, "over_budget": false},
 "checks": {"summary": {"errors": 0, "warnings": 0, "info": 1}},
 "files": {"pptx": "talk.pptx", "pdf": "talk.pdf", "notes": "notes.md"}}
```
