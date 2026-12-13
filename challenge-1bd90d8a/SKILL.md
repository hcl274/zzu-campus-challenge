---
name: source-value-chart
description: >-
  Use when a scientific data chart must be generated or edited from real source
  tables (CSV/TSV/XLSX/JSON/PDF tables) or reported values, and every visual
  mark must be traceable back to its source row and column. Produces an
  editable SVG with data-* source bindings, PNG/PDF exports, an
  element-to-cell mapping, and a deterministic 27-check consistency audit
  grouped into six classes (scientific entities, spatial relations, data
  encoding, legend/labels, editable source, export formats) with a hard-fail
  status gate. Handles SD/SE/CI error bars, significance brackets, units, CJK
  labels, numeric/log axes, journal style presets, data-preserving restyle,
  source-preserving SVG edits with untouched-element proof, and honest
  statistics computed only from raw replicates. Runs offline with
  numpy/pandas/matplotlib only (PDF tables via optional pypdf/pdftotext fallback).
---

# Source-bound scientific data figure Skill

Turn a real data table into a publication-grade figure where **every mark
reaches back to a source cell**, and prove it. The pipeline is deterministic
and offline; the agent only has to (1) run it, (2) sanity-check the inferred
chart, and (3) correct the spec when the automatic inference needs a nudge.

Two modes share this entry point:

- **Draw mode** (default): source table(s) → chart → audit → deliverables.
- **Edit mode**: an existing `figure.svg` plus a task that asks for label or
  colour changes → the SVG is edited in place (minimal diff, untouched
  elements proven byte-identical) → `edited.svg` + previews + `result.json`.
  The pipeline enters this mode automatically when the case carries an SVG
  material and the task asks to 编辑/修改/替换/rename/recolor — or when
  `chart_type` is `edit`.

## Runtime contract (platform)

- Input: `/input/case.json`, `/input/task.md`, and material files next to them.
- Work area: `/app/work` (intermediate files; never mutate `/input`).
- Output: `/app/output` (final deliverables).
- The Skill files (`SKILL.md`, `figskill/`, `styles/`, `checklist.md`) are
  installed together; run commands from the directory that contains `figskill/`.
- Never fabricate source data, scores, or software state. The real files under
  `/input` are the only facts.

## Workflow

1. **Read the case.** Open `/input/case.json`. It has `case_id`,
   `task_instruction` (or `task`), `materials` (data files and/or notes;
   now including **tables inside a PDF** — see below), an optional
   `chart_type`, and an `output_contract`. Read every material file — the
   actual CSV/XLSX/notes, not the labels.
2. **Run the pipeline once:**
   ```bash
   python3 -m figskill.run --input /input --task /input/task.md \
       --work /app/work --out /app/output
   ```
   This reads and audits the data, infers a chart spec, renders
   `figure.svg` + `figure.png` + `figure.pdf`, binds marks to source cells,
   runs the audit, and writes `result.json`, `mapping.csv/json`,
   `checks.json`, `caption.txt`, `report.md`.
3. **Review the inference** printed by the command and in `report.md`. Check
   that the chart type, x/y columns, units, error-bar semantics and
   significance markers match `task.md` and the notes. If anything is wrong,
   write a correction file `spec.json` and re-run:
   ```bash
   python3 -m figskill.run --input /input --work /app/work \
       --out /app/output --spec spec.json
   ```
   `spec.json` merges over the auto spec. Useful keys:
   `chart_type` (`bar|line|scatter|box|heatmap`), `x.column`, `x.categories`,
   `series[].name/column/values/errors/error_type`, `y.label`, `y.unit`,
   `y.scale` (`linear|log`), `significance`, `style`, `export`.
4. **Fix failures.** Read `checks.json`. A `fail` result is a real defect
   (value mismatch, error-bar mismatch, geometry drift, missing unit, missing
   export); correct the spec and re-run until `checks_fail == 0`.
5. **Restyle without touching data (when asked).** Change only the style
   preset or an override file, then re-run the audit to prove the numbers did
   not move:
   ```bash
   python3 -m figskill.restyle --input /input --work /app/work \
       --out /app/output --style compact --prev /app/output
   ```
   The command compares every mark value against the previous `mapping.json`
   and fails loudly if any value changed.
6. **Confirm the deliverables** in `/app/output`: `result.json` (mirrors every
   `output_contract` field plus the structured audit), editable `figure.svg`,
   `figure.png`, `figure.pdf`, `mapping.csv`, `checks.json`, `caption.txt`.

## Style and layout edits

- Presets: `styles/nature.json` (7 pt, colour-blind-safe), `styles/compact.json`
  (6.5 pt, grid), plus journal templates `styles/science.json`,
  `styles/cell-press.json`, `styles/plos.json`, `styles/ieee.json` and
  `styles/cn-journal.json` (GB/T 7713-style Chinese journal defaults).
  Select with `--style <name>`, or just mention the journal in the task text —
  the pipeline detects it and picks the preset automatically.
- One-off overrides: write `overrides.json` with any of `font_size`,
  `label_size`, `tick_size`, `legend_size`, `line_width`, `colors` (array),
  `bar_edge`, `capsize`, `grid`, `transparent`, `dpi`, `size_in` (also
  `width_mm`, `journal`, `description` for templates), then pass
  `--style-overrides overrides.json`.
- Labels, legend position and canvas size are layout concerns; changing them
  re-renders from the *same* data and re-runs the audit, so data can never be
  altered by a style edit.

## Editing an existing figure (no data, no invention)

When the case supplies an SVG and asks for a label/colour change, the pipeline
runs `figskill.edit` under the hood: every -edit keeps exact-text matching
existing elements (renames are dropped rather than guessed), colour changes are
applied to `data-series`/`data-category` elements, palettes cycle over
categories, and `edit_record.json` proves every non-target element stayed
byte-identical (`untouched_verified`) while `edited.pdf/png` previews are
rendered via cairosvg → pdftocairo → rsvg → inkscape → soffice → pdftoppm
(whichever exists, with PDF metadata zeroed for determinism).

## PDF data tables

A material PDF containing a table is recovered automatically: layout mode
computed from operator positions, column gaps clustered (≥2-space heuristic)
to rebuild same-cell-count blocks. Recovered tables join the normal CSV/XLSX
tables (`name` gets a `#p1t1` page/table suffix, `sheet` becomes `page N`),
the notes text is preserved, and `parse_warnings` records anything ambiguous.
Cascade: pypdf → `pdftotext -layout`. If nothing is recovered the pipeline
continues from the notes and says so instead of inventing numbers.

## Statistics in captions (honest by construction)

- When the case contains **raw replicates** (a long-format table with ≥2
  groups of real measurements), the caption gains a computed sentence:
  pairwise Welch t (or Mann–Whitney U when samples barely overlap) vs a
  detected control, Cohen's d, exact p values — `statistics.json` carries the
  numbers; no scipy required.
- When the source is **summary-only** (mean ± SD rows), no test is computed:
  the caption states that significance comes from the source text only.
  Fabricating a test from aggregates would be dishonest, and the audit checks
  exactly this (`statistics_reported`).

## What the audit checks

`checks.json` reports 27 checks, each labelled with one of the six
challenge checkpoint classes (`entity|spatial|encoding|labels|editable|export`)
and a severity (`hard|soft`). A hard fail gates `status` to `incomplete`;
soft findings (layout heuristics) never block a correct figure.
`result.json` carries `checkpoint_audit` — a per-class pass/fail/warn
roll-up — and `missing_information`/`uncertainty`/`exceptions`:

- **encoding**: value-vs-source, category-label vs source row (catches a row
  shift with equal values), error-bar source, bar-geometry reconstruction from
  the delivered SVG's own tick labels, point/circle geometry against the same
  SVG-tick scale, baseline zero, null/negative handling, completeness
  denominator (plotted + explicitly isolated = every source cell), and
  `marks_present` (a chart task that recovered no data refuses to pass rather
  than delivering an empty figure), `label_glyphs_renderable` (every rendered
  label resolves to a real glyph under the CJK font chain — no tofu),
  `mark_x_position_matches` (log-x scatter/line points checked against the
  SVG's own x ticks), `box_geometry_reconstructs_stats` (quartile edges
  measured from the delivered SVG), `data_within_axes` (explicit task axis
  ranges are honoured and trimmed/capped marks are flagged), and
  `n_annotation_matches_source` (n labels against the source n column). Value cells may carry their own
  uncertainty — ``10.42 ± 11.07``, ``0.71 (0.25–1.29)`` (Median Q1–Q3, drawn
  as asymmetric error bars), ``3.42 × 10^5``, and explicit CI low/high column
  pairs become asymmetric bounds — and every matched cell is verified against
  the source text.  Exports include an editable 16:9 PPTX slide deck
  (hand-written OOXML: title + figure + native table + embedded SVG part for
  vector re-import), audited for zip integrity and slide text.
- **labels**: axis unit, legend-series correspondence, significance grounding
  against real category labels, statistics honesty (`statistics_reported`).
- **entity**: per-glyph font coverage of every rendered text.
- **spatial**: category order preserved, long-label overlap heuristic
  (verified against actual 45° rotation in the SVG).
- **editable**: labels are `<text>` (svg.fonttype=none), no raster `<image>`;
  line/scatter/heatmap marks are materialized as bound vector primitives
  (`<circle>`/`<rect>` with `data-*`) when matplotlib would collapse them.
- **export**: svg/png/pdf present, PDF fonts embedded, PNG dpi/non-blank.

The geometry checks re-derive the numeric scale **from the delivered SVG's own
tick labels** (least-squares; linear and `10^n` mathtext log ticks), so they
do not trust the renderer's recorded axis limits. Tolerances are documented in
`checklist.md`.

The delivered SVG keeps text as `<text>` and never embeds raster `<image>`
(heatmaps use vector `pcolormesh` with a vector colorbar). SVG ids are
deterministic (`svg.hashsalt` fixed), and `reproduce.json` records the library
versions plus the sha256 of every export for auditability.

Numeric x-axes (dose / time courses) are plotted at their true values and get
a log scale when the task asks and the values span decades; censored cells
(`<0.01`) keep their detection bound and missing cells (`N.D.`, `n/a`) are
skipped and recorded as isolated marks (`role=skipped` in `mapping.csv`) —
never coerced to zero. Duplicate category labels are kept 1:1 with their
source rows — no silent aggregation. Significance is parsed from both English
("A higher than B, p<0.01") and Chinese ("与B相比，A显著升高 (p<0.01)") forms,
including a shared reference stated once at sentence start.

## Error handling and limits

- Missing data file or non-numeric cells: reported in `exceptions` /
  `uncertainty`, mark isolated with an explicit reason, pipeline continues.
- Censored cells (`<0.01`, `>100`): plotted at their bound and flagged; missing
  cells (`N.D.`, `n/a`, `-`): isolated and counted in `values_complete` — never
  coerced to zero.
- Unknown error-bar semantics (SD/SE/CI not identifiable): treated as reported
  spread and flagged in `uncertainty`. CI lower/upper column pairs are
  detected and drawn one-sided per bound.
- Notes contain p-value-like text that failed to parse: the
  `significance_source_valid` check stays `unverified` asking for a human
  glance instead of guessing a bracket (e.g. Chinese note vs English
  category labels).
- No CJK font found, or characters the resolved font cannot cover: warning
  recorded (`glyph_coverage`), Latin output still produced.
- Negative values with a bar chart: bars drawn from zero downward; a log scale
  is refused for non-positive data.
- Edit mode with no matching targets: no edit is guessed — the figure is
  returned untouched with `not_applied` reasons, status `partial`.
- Budget: the pipeline is one or two Python invocations (~seconds). Do not
  iterate more than a few times; a partial but honest result is better than a
  late one.

## Minimal example

Given `/input/case.json`:

```json
{
  "case_id": "demo-001",
  "task_instruction": "Draw a bar chart with SD error bars and significance.",
  "materials": ["expression.csv", "material.md"],
  "chart_type": "bar",
  "output_contract": {"editable_source": "", "exports": "", "case_id": ""}
}
```

Run the pipeline once. `/app/output` will contain the editable SVG (labels as
`<text>`, bars as `<g data-value=... data-source=...>`), PNG/PDF exports,
`mapping.csv`, `checks.json`, `caption.txt`, `report.md`, and a `result.json`
whose `output_contract` fields are filled and mirrored at the root.
