---
name: source-value-chart
description: >-
  Use when a scientific data chart must be generated or edited from real source
  tables (CSV/TSV/XLSX/JSON) or reported values, and every visual mark must be
  traceable back to its source row and column. Produces an editable SVG with
  data-* source bindings, real PNG/PDF exports, an element-to-cell mapping, and
  a deterministic consistency audit (bar heights, error bars, axis units,
  legend, significance markers, scientific names, truncation). Handles SD/SE/CI
  error bars, significance brackets, units, CJK labels and data-preserving
  restyle. Runs offline with numpy/pandas/matplotlib only.
---

# Source-bound scientific data figure Skill

Turn a real data table into a publication-grade figure where **every mark
reaches back to a source cell**, and prove it. The pipeline is deterministic
and offline; the agent only has to (1) run it, (2) sanity-check the inferred
chart, and (3) correct the spec when the automatic inference needs a nudge.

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
   `task_instruction` (or `task`), `materials` (data files and/or notes),
   an optional `chart_type`, and an `output_contract`. Read every material
   file — the actual CSV/XLSX/notes, not the labels.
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
  (6.5 pt, grid). Select with `--style <name>`.
- One-off overrides: write `overrides.json` with any of `font_size`,
  `label_size`, `tick_size`, `legend_size`, `line_width`, `colors` (array),
  `bar_edge`, `capsize`, `grid`, `transparent`, `dpi`, `size_in`, then pass
  `--style-overrides overrides.json`.
- Labels, legend position and canvas size are layout concerns; changing them
  re-renders from the *same* data and re-runs the audit, so data can never be
  altered by a style edit.

## What the audit checks

`checks.json` reports pass/fail/warn/unverified for 18 checks: value-vs-source,
category-label vs source row (catches a row shift with equal values),
error-bar source, bar-geometry reconstruction, axis unit, legend-series
correspondence, category order, significance grounding, label rendering
(CJK-safe), axis baseline, label-overlap heuristic, export completeness,
null/negative handling, completeness denominator, SVG no-raster (vector-only),
PDF font embedding, PNG dpi/non-blank, and per-glyph font coverage.

The geometry check re-derives the numeric scale **from the delivered SVG's own
tick labels** (least-squares; linear and `10^n` mathtext log ticks), so it does
not trust the renderer's recorded axis limits. Tolerances are documented in
`checklist.md`.

The delivered SVG keeps text as `<text>` and never embeds raster `<image>`
(heatmaps use vector `pcolormesh` with a vector colorbar). SVG ids are
deterministic (`svg.hashsalt` fixed), and `reproduce.json` records the library
versions plus the sha256 of every export for auditability.

Numeric x-axes (dose / time courses) are detected and plotted at their true
values; censored cells (`<0.01`) keep their detection bound and missing cells
(`N.D.`, `n/a`) are skipped — never coerced to zero. Significance is parsed from
both English ("A higher than B, p<0.01") and Chinese ("与B相比，A显著升高
(p<0.01)") forms, including a shared reference stated once at sentence start.

## Error handling and limits

- Missing data file or non-numeric cells: reported in `exceptions` /
  `uncertainty`, mark skipped, pipeline continues.
- Censored cells (`<0.01`, `>100`): plotted at their bound and flagged; missing
  cells (`N.D.`, `n/a`, `-`): skipped and counted in `values_complete` — never
  coerced to zero.
- Unknown error-bar semantics (SD/SE/CI not identifiable): treated as reported
  spread and flagged in `uncertainty`.
- No CJK font found, or characters the resolved font cannot cover: warning
  recorded (`glyph_coverage`), Latin output still produced.
- Negative values with a bar chart: bars drawn from zero downward; a log scale
  is refused for non-positive data.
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
