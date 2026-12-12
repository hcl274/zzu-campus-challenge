# Figure audit checklist

This checklist is the reusable review standard the Skill applies after every
render. Each item maps to an automated check in `figskill/verify.py`; items the
code cannot decide on its own are marked **(human)** and must be confirmed
before delivery.

## 1. Source data integrity

- [ ] Source file is read, never overwritten; original filename/sheet/sha256 recorded.
- [ ] Every numeric mark maps to a source row and column (no orphan marks).
- [ ] Empty cells and non-numeric values are reported, not silently coerced.
- [ ] Censored cells (`<0.01`) keep their bound; missing cells (`N.D.`) are skipped, never zero.
- [ ] Category label of each mark equals the source row's x-column cell (row-shift check).
- [ ] Reported outliers (>5 SD) are flagged as advisory, never removed.

## 2. Value-to-mark correctness

- [ ] Bar heights, point positions, line vertices and error bars match source values.
- [ ] Geometry is re-derived from the delivered SVG's own tick labels, not from renderer records.
- [ ] Numeric x-axes (dose / time) plot points at their true values, not category indices.
- [ ] Error bars state their semantics: SD, SEM or CI; if the source does not say, say so.
- [ ] Units and magnitudes are carried from the source column to the axis label.
- [ ] Category order in the figure equals the source order.

## 3. Annotation correctness

- [ ] Every significance marker has two real groups and a p-value source.
- [ ] Marker convention: * p<0.05, ** p<0.01, *** p<0.001, ns.
- [ ] Sample size n is shown when the source provides it.
- [ ] Gene/protein/species/compound names are spelled exactly as in the source.
- [ ] Legend entries correspond one-to-one with plotted series.

## 4. Axis and scale hygiene

- [ ] Bar charts start at zero unless a log scale is required and declared.
- [ ] Log scale is only used when all values are positive.
- [ ] No truncated axis that exaggerates differences without annotation.

## 5. Editability and export

- [ ] SVG labels are real `<text>`, not outlined paths.
- [ ] SVG contains no embedded raster `<image>` (heatmaps draw vector cells).
- [ ] Every mark group carries `data-role/series/category/value/source`.
- [ ] PNG is rendered at target dpi (default 300) and is measurably non-blank.
- [ ] PDF embeds fonts (`/FontFile*` present, no `/Type3`).
- [ ] Every rendered character is covered by the resolved font (fontTools cmap).
- [ ] A style change re-runs the audit and proves mark values did not move.
- [ ] `reproduce.json` records library versions and per-export sha256.

## 6. Layout and readability

- [ ] Long tick labels are rotated or abbreviated when they would overlap.
- [ ] Legend does not overlap data; panels align.
- [ ] CJK and special glyphs (µ, ±, ×, °) render without missing-glyph boxes.

## Float tolerance basis

- Data-layer comparison: `rel_tol=1e-9, abs_tol=1e-12` (far above IEEE-754 double round-off).
- SVG geometry reconstruction: `rel_tol=1e-3, abs_tol=0.5` pt (matplotlib path rounding is ~1e-6 pt).
- Completeness denominator: plotted non-null marks must equal source cells (categories × series).
