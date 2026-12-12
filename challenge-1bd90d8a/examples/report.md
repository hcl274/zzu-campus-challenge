# Figure report

- case_id: SYNTH-bar-001
- chart type: bar
- series: Expression
- source files: expression.csv

## Caption

bar of Expression in a.u.. Expression (n=5; error bars show SD). Verification: 17 pass, 0 warn, 0 fail.

## Verification summary

- [PASS] value_matches_source: 5 marks compared (0 censored), 0 mismatches (rel_tol=1e-09, abs_tol=1e-12)
- [PASS] category_matches_source: 5 category labels compared, 0 mismatches
- [PASS] error_bars_match_source: 5 error values compared, 0 mismatches
- [PASS] bar_geometry_reconstructs_value: 5 bars measured from delivered SVG (svg_ticks scale), 0 deviate (rel_tol=0.001, abs_tol=0.5 pt)
- [PASS] axis_unit_present: y-axis label 'Expression (a.u.)' should carry unit 'a.u.'
- [UNVERIFIED] legend_series_correspond: single series; no legend required
- [PASS] category_order_preserved: 5 categories, order matches source = True
- [PASS] significance_source_valid: 4 significance markers; groups resolve = True
- [PASS] labels_rendered_as_text: 6 key labels; 0 not found in SVG text
- [PASS] axis_baseline_zero: baseline appropriate for chart type/scale
- [PASS] label_overlap_heuristic: category count/length within heuristic threshold
- [PASS] exports_complete: formats svg/png/pdf present = True
- [PASS] null_and_negative_handled: 4 null marks skipped explicitly, 0 negative values retained
- [PASS] values_complete: 5/5 source cells mapped to marks
- [PASS] svg_no_raster: delivered SVG contains no embedded raster <image>
- [PASS] pdf_font_embedded: PDF font embedding: embedded=yes, Type3=no
- [PASS] png_dpi_and_nonblank: PNG dpi=299.9994 (target 300.0), pixel_std=70.89
- [PASS] glyph_coverage: 0 characters not covered by the resolved font

## Files

- figure.svg — editable vector source (labels are real <text>, marks carry data-* attributes)
- figure.png — 300 dpi raster preview
- figure.pdf — print-ready vector with embedded fonts
- mapping.csv / mapping.json — element -> source row/column
- checks.json — machine-readable audit
- caption.txt — auto-generated figure caption
