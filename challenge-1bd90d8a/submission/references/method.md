# Method reference — source-value-chart

Read on demand. `SKILL.md` carries the workflow; this file carries the details
behind each step: style presets, edit-mode rules, PDF table recovery, the full
audit list with tolerances, and the artifact contract.

## 1. Artifacts written per case

| File | Content |
|---|---|
| `result.json` | Mirrors every `output_contract` field + `status`, `status_reason`, `deliverables`, `checkpoint_audit`, `verification`, `evidence`, `sources`, `uncertainty`, `missing_information`, `change_log`, `gain_evidence` |
| `figure.svg` | Editable vector source: labels are real `<text>`, marks carry `data-series/category/role/value/source`, no raster `<image>` |
| `figure.png` / `figure.pdf` | 300 dpi raster preview / print-ready vector with embedded fonts |
| `figure.pptx` | Editable 16:9 slide: title, figure, native table, embedded SVG part (bonus deliverable) |
| `mapping.csv` / `mapping.json` | mark → `source_file`, `source_row`, `source_column`, `source_column_letter`, `source_sha256`, value, error, `source_quote` |
| `cell_index.json` | source cell → mark ids (the reverse direction) |
| `checks.json` | Every check with `class` (six rubric classes), `severity` (`hard|soft`), `note`, `evidence` |
| `spec.json` | The resolved chart spec actually rendered |
| `chart_data.csv` | The frozen table exactly as plotted (raw cell text, verbatim) |
| `run_command.txt` | The exact command for an identical re-run |
| `gain_report.json` (+ `baseline/`) | Same-input comparison against the naive matplotlib baseline (self-test, not a benchmark score) |
| `caption.txt`, `statistics.json` | Caption and, when raw replicates exist, the computed test sentence |
| `report.md`, `reproduce.json` | Human-readable audit summary; library versions + sha256 of every export |

### Status model

`status=complete` requires **all three**, each measured in the same run:

1. no `hard` check failed (`checkpoint_audit.hard_fail == 0`);
2. every `output_contract` field carries a real value (`status_reason` names any gap);
3. every required deliverable exists and really opens (`deliverables`).

Advisory channels (`warn`, `unverified`, `uncertainty`, `exceptions`) never
lower the status on their own. Anything else is `incomplete` with an explicit
`status_reason`; a run that raised writes `status=failed` with the exception.
Edit mode uses `partial` when no requested edit could be applied.

## 2. Style presets and overrides

- Presets: `styles/nature.json` (7 pt, colour-blind-safe), `styles/compact.json`
  (6.5 pt, grid), plus `styles/science.json`, `styles/cell-press.json`,
  `styles/plos.json`, `styles/ieee.json`, `styles/cn-journal.json` (GB/T 7713-style
  Chinese journal defaults). Select with `--style <name>`, or mention the journal
  in the task text — `detect_style_from_task` picks the preset automatically.
- One-off overrides: `overrides.json` with any of `font_size`, `label_size`,
  `tick_size`, `legend_size`, `line_width`, `colors` (array), `bar_edge`,
  `capsize`, `grid`, `transparent`, `dpi`, `size_in` (also `width_mm`, `journal`,
  `description` for templates), passed with `--style-overrides overrides.json`.
- Labels, legend position and canvas size are layout concerns: changing them
  re-renders from the *same* data and re-runs the audit, so a style edit can
  never alter a value.

## 3. Editing an existing figure

When the case supplies an SVG and asks for a label/colour change, the pipeline
runs `figskill.edit`: every edit keeps exact-text matching of existing elements
(renames are dropped rather than guessed), colour changes apply to
`data-series`/`data-category` elements, palettes cycle over categories, and
`edit_record.json` proves every non-target element stayed byte-identical
(`untouched_verified`) while `edited.pdf/png` previews are rendered through
cairosvg → pdftocairo → rsvg → inkscape → soffice → pdftoppm (whichever exists,
PDF metadata zeroed for determinism). Standalone use:

```bash
python3 -m figskill.edit --svg figure.svg --task task.txt --out /app/output
```

## 4. PDF data tables

A material PDF containing a table is recovered automatically: layout mode is
computed from operator positions, column gaps are clustered (≥2-space heuristic)
to rebuild same-cell-count blocks, and candidates are ranked by the share of
numeric cells. Recovered tables join the normal CSV/XLSX tables (`name` gets a
`#p1t1` page/table suffix, `sheet` becomes `page N`), the notes text is
preserved, and `parse_warnings` records anything ambiguous. Cascade:
pypdf → `pdftotext -layout`. If nothing is recovered the pipeline continues
from the notes and says so instead of inventing numbers.

## 5. Statistics in captions (honest by construction)

- With **raw replicates** (long-format table, ≥2 groups of real measurements)
  the caption gains a computed sentence: pairwise Welch t (or Mann–Whitney U
  when samples barely overlap) against a detected control, Cohen's d, exact
  p values — `statistics.json` carries the numbers, no scipy required.
- With **summary-only** sources (mean ± SD rows) no test is computed; the
  caption states that significance comes from the source text only. The
  `statistics_reported` check enforces exactly this.

## 6. The 28 checks and their tolerances

Every check carries one of the six challenge classes (`entity|spatial|encoding|
labels|editable|export`) and a severity. Hard failures gate the status; soft
findings never block a correct figure.

- **encoding** — `value_matches_source`, `category_matches_source` (catches a
  row shift even when values are equal), `error_bars_match_source`,
  `bar_geometry_reconstructs_value`, `point_geometry_reconstructs_value`,
  `box_geometry_reconstructs_stats`, `mark_x_position_matches` (log-x),
  `axis_baseline_zero`, `null_and_negative_handled`, `values_complete`
  (plotted + explicitly isolated = every source cell), `marks_present`,
  `bidirectional_mapping_resolvable`. Value cells may carry their own
  uncertainty — `10.42 ± 11.07`, `0.71 (0.25–1.29)` (Median Q1–Q3, drawn as
  asymmetric error bars), `3.42 × 10^5` — and explicit CI low/high column pairs
  become asymmetric bounds; every matched cell is verified against the source
  text.
- **labels** — `axis_unit_present`, `legend_series_correspond`,
  `significance_source_valid`, `n_annotation_matches_source`,
  `label_glyphs_renderable`, `statistics_reported`.
- **entity** — `glyph_coverage`: per-glyph font coverage of every rendered text.
- **spatial** — `category_order_preserved`, `label_overlap_heuristic` (verified
  against actual 45° rotation in the SVG), `data_within_axes` (explicit task
  axis ranges honoured, trimmed marks flagged).
- **editable** — `labels_rendered_as_text` (`svg.fonttype=none`), `svg_no_raster`;
  line/scatter/heatmap marks are materialized as bound vector primitives
  (`<circle>`/`<rect>` with `data-*`) when matplotlib would collapse them.
- **export** — `exports_complete`, `pdf_font_embedded`, `png_dpi_and_nonblank`,
  `pptx_valid_and_editable`.

Geometry checks re-derive the numeric scale **from the delivered SVG's own tick
labels** (least squares; linear and `10^n` mathtext log ticks), so they do not
trust the renderer's recorded axis limits. Tolerances: data layer
`rel_tol=1e-9, abs_tol=1e-12`; SVG geometry `rel_tol=1e-3, abs_tol=0.5 pt`
(point marks `abs_tol=2.5 pt`). The human-reviewed items are listed in
`checklist.md`.

## 7. Data edge cases

- Numeric x-axes (dose / time courses) are plotted at their true values and get
  a log scale when the task asks and the values span decades.
- Censored cells (`<0.01`) keep their detection bound and are flagged; missing
  cells (`N.D.`, `n/a`) are skipped and recorded as isolated marks
  (`role=skipped` in `mapping.csv`) — never coerced to zero.
- Duplicate category labels stay 1:1 with their source rows; no silent
  aggregation.
- Negative values in a bar chart are drawn from zero downward; a log scale is
  refused for non-positive data.
- Significance is parsed from English ("A higher than B, p<0.01") and Chinese
  ("与B相比，A显著升高 (p<0.01)") forms, including a shared reference stated
  once at sentence start.
- Unknown error-bar semantics are treated as reported spread and flagged in
  `uncertainty`; CI lower/upper column pairs are detected and drawn one-sided
  per bound.

## 8. Minimal example (interface illustration only, synthetic)

`/input/case.json`:

```json
{
  "case_id": "demo-001",
  "task_instruction": "Draw a bar chart with SD error bars and significance.",
  "materials": ["expression.csv", "material.md"],
  "chart_type": "bar",
  "output_contract": {"editable_source": "", "exports": "", "case_id": ""}
}
```

Run the pipeline once. `/app/output` then contains the editable SVG (labels as
`<text>`, bars as `<g data-value=... data-source=...>`), PNG/PDF/PPTX exports,
`mapping.csv`, `cell_index.json`, `checks.json`, `spec.json`,
`chart_data.csv`, `gain_report.json`, `caption.txt`, `report.md` and a
`result.json` whose `output_contract` fields are filled and mirrored at the root.
