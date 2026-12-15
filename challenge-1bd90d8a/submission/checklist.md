# Figure audit checklist

This checklist is the reusable review standard the Skill applies after every
render. Each item maps to an automated check in `figskill/verify.py`; items the
code cannot decide on its own are marked **(human)** and must be confirmed
before delivery. `checks.json` labels every check with its checkpoint class
(`entity|spatial|encoding|labels|editable|export`) and severity (`hard|soft`);
a hard fail gates `status` to `incomplete`, a soft finding never blocks a
correct figure. `status=complete` additionally requires that every
`output_contract` field carries a value and that every required deliverable
exists and really opens; advisory `warn`/`unverified` findings never lower the
status on their own.

## 1. Source data integrity

- [ ] Source file is read, never overwritten; original filename/sheet/sha256 recorded.
- [ ] Every numeric mark maps to a source row and column (no orphan marks).
- [ ] Empty cells, non-numeric values and censored cells are isolated with an explicit reason — never silently coerced, never treated as zero.
- [ ] Censored cells (`<0.01`) keep their bound; missing cells (`N.D.`) appear as `role=skipped` in `mapping.csv`.
- [ ] Category label of each mark equals the source row's x-column cell (row-shift check).
- [ ] Duplicate category labels stay 1:1 with their rows (no silent aggregation).
- [ ] PDF-embedded tables are recovered (`#p<t>t<k>` naming) and listed in sources.
- [ ] Reported outliers (>5 SD) are flagged as advisory, never removed.

## 2. Value-to-mark correctness

- [ ] Bar heights, point positions, line vertices and error bars match source values.
- [ ] Geometry is re-derived from the delivered SVG's own tick labels, not from renderer records.
- [ ] Line/scatter points and heatmap cells exist as bound vector primitives in the SVG (not collapsed into one path).
- [ ] Numeric x-axes (dose / time) plot points at their true values, not category indices; x log scale only when asked and positive.
- [ ] Error bars state their semantics: SD, SEM or CI (CI low/high pairs drawn one-sided per bound).
- [ ] Units and magnitudes are carried from the source column to the axis label.
- [ ] Category order in the figure equals the source order.

## 3. Annotation correctness

- [ ] Every significance marker has two real groups and a p-value source.
- [ ] Marker convention: * p<0.05, ** p<0.01, *** p<0.001, ns.
- [ ] Sample size n is shown when the source provides it.
- [ ] Gene/protein/species/compound names are spelled exactly as in the source.
- [ ] Legend entries correspond one-to-one with plotted series.
- [ ] Statistics are computed only from raw replicates; summary-only sources never spawn an invented test.
- [ ] If notes contain p-value text that failed to parse, the check stays `unverified` for a human glance instead of guessing. **(human)**

## 4. Axis and scale hygiene

- [ ] Bar charts start at zero unless a log scale is required and declared.
- [ ] Log scale is only used when all values are positive.
- [ ] No truncated axis that exaggerates differences without annotation.

## 5. Editability and export

- [ ] SVG labels are real `<text>`, not outlined paths.
- [ ] SVG contains no embedded raster `<image>` (heatmaps draw vector cells).
- [ ] Every mark group carries `data-role/series/category/value/source`.
- [ ] Image edits (rename/recolor/palette) only touch listed targets: `edit_record.json` proves non-target elements are byte-identical.
- [ ] PNG is rendered at target dpi (default 300) and is measurably non-blank.
- [ ] PDF embeds fonts (`/FontFile*` present, no `/Type3`).
- [ ] Every rendered character is covered by the resolved font (fontTools cmap).
- [ ] A style change re-runs the audit and proves mark values did not move.
- [ ] `reproduce.json` records library versions and per-export sha256.
- [ ] `spec.json` + `chart_data.csv` + `run_command.txt` allow an identical re-run of the delivered figure.
- [ ] `mapping.csv` (mark → cell) and `cell_index.json` (cell → marks) agree; no plotted mark lacks a source cell.
- [ ] Every required deliverable really opens: SVG parses with `<text>`, PNG decodes, PDF has header and trailer, PPTX is a valid OOXML package.
- [ ] `result.json` mirrors every `output_contract` field with a real value; `status_reason` explains any non-complete status.

## 6. Layout and readability

- [ ] Long tick labels are rotated (evidenced by actual `rotate(` transforms in the SVG).
- [ ] Legend does not overlap data; panels align.
- [ ] CJK and special glyphs (µ, ±, ×, °) render without missing-glyph boxes.

## The 28 automated checks

| check | class | severity | what it verifies |
|---|---|---|---|
| glyph_coverage | entity | hard | every rendered character in the resolved font's cmap |
| category_order_preserved | spatial | soft | figure order equals source row order |
| label_overlap_heuristic | spatial | soft | long labels rotated in the delivered SVG |
| value_matches_source | encoding | hard | mark value equals its source cell |
| category_matches_source | encoding | hard | mark label equals its source row's x cell |
| error_bars_match_source | encoding | hard | error magnitude equals its source cell |
| bar_geometry_reconstructs_value | encoding | hard | bar height re-derived from the SVG's own y-scale |
| point_geometry_reconstructs_value | encoding | hard | point/line circle cy re-derived from the SVG's own y-scale |
| axis_baseline_zero | encoding | soft | zero baseline unless log/line/scatter |
| null_and_negative_handled | encoding | hard | nulls isolated explicitly, negatives retained |
| values_complete | encoding | hard | plotted + isolated == every source cell |
| marks_present | encoding | hard | chart task drew data marks; source-less task fails instead of an empty figure |
| label_glyphs_renderable | labels | hard | every rendered label resolves to a real glyph under the CJK font chain |
| mark_x_position_matches | spatial | hard | numeric-x point/scatter mark cx vs the SVG's own x-tick scale (log included) |
| box_geometry_reconstructs_stats | encoding | hard | box quartile edges measured from the delivered SVG vs per-box stats |
| data_within_axes | spatial | soft | task axis ranges honoured; trimmed/capped marks flagged (cap annotated with the true value) |
| n_annotation_matches_source | labels | soft | n annotations against the source n column |
| pptx_valid_and_editable | export | soft | PPTX zip integrity + native slide text (16:9, editable table + SVG part) |
| axis_unit_present | labels | hard | unit carried into the axis label |
| legend_series_correspond | labels | soft | legend entries match plotted series |
| significance_source_valid | labels | hard | brackets grounded in real category labels |
| statistics_reported | labels | soft | computed only from raw replicates, never from aggregates |
| labels_rendered_as_text | editable | hard | SVG label text, none outlined |
| svg_no_raster | editable | hard | no embedded raster images |
| exports_complete | export | hard | svg/png/pdf all present and non-empty |
| pdf_font_embedded | export | hard | `/FontFile*` present, no Type3 |
| png_dpi_and_nonblank | export | hard | PNG dpi ≥ target, measurable ink |
| bidirectional_mapping_resolvable | encoding | hard | every plotted mark resolves to a source file/row/column; reverse index written to `cell_index.json` |

## Float tolerance basis

- Data-layer comparison: `rel_tol=1e-9, abs_tol=1e-12` (far above IEEE-754 double round-off).
- In-cell uncertainty cells (`mean ± sd`, `median (Q1–Q3)`, `× 10^n`) are parsed as measurements; both the value and the spread are verified against the cell text.
- Bar geometry reconstruction: `rel_tol=1e-3, abs_tol=0.5` pt (matplotlib path rounding is ~1e-6 pt).
- Point geometry reconstruction: `abs_tol=2.5` pt at the rendered circle size (r=2.4).
- Completeness denominator: plotted + explicitly isolated marks must equal source cells (categories × series).